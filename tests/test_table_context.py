"""Geometry and source attribution tests independent of Docling's detector."""
from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from pipeline.table_context import table_context


class Provenance:
    def __init__(self, box, page=1, span=None, origin='TOPLEFT'):
        self.page_no = page
        self.bbox = NS(l=box[0], t=box[1], r=box[2], b=box[3], coord_origin=origin)
        self.charspan = span

    def model_dump(self, mode='json'):
        return {'page_no': self.page_no, 'bbox': vars(self.bbox).copy(), 'charspan': self.charspan}


def table(id='table-1', box=(50, 100, 300, 300), page=1, captions=(), footnotes=()):
    return NS(self_ref=id, prov=[Provenance(box, page)], captions=[NS(cref=x) for x in captions], footnotes=[NS(cref=x) for x in footnotes])


def text(value, box, id='text-1', page=1, label='text', origin='TOPLEFT'):
    return NS(self_ref=id, text=value, label=label, prov=[Provenance(box, page, (0, len(value)), origin)])


def document(tables, texts):
    return NS(tables=tables, texts=texts, pages={n: NS(size=NS(height=800, width=600)) for n in [1, 2]})


def test_recovers_single_caption_and_footnote_with_source_ids():
    target = table()
    items = [text('Table 1. Baseline characteristics', (50, 80, 280, 95), 'caption'),
             text('*Derived from t-test', (50, 307, 190, 317), 'note')]
    result = table_context(document([target], items), target)
    assert [(r['id'], r['kind'], r['page']) for r in result] == [('caption', 'caption', 1), ('note', 'footnote', 1)]
    assert result[1]['text'] == '*Derived from t-test'
    assert result[1]['provenance'] == [items[1].prov[0].model_dump()]
    assert all('Unverified' in r['reason'] for r in result)


def test_bottom_left_and_top_left_coordinates_equivalent():
    target = table()
    a = text('Note - SD: Standard deviation.', (50, 307, 250, 318))
    b = text(a.text, (50, 493, 250, 482), origin='BOTTOMLEFT')
    first = table_context(document([target], [a]), target)
    second = table_context(document([target], [b]), target)
    assert len(first) == len(second) == 1
    assert first[0]['reason'] == second[0]['reason']


def test_bottom_left_table_geometry_normalizes():
    target = table()
    target.prov[0] = Provenance((50, 700, 300, 500), origin='BOTTOMLEFT')
    candidate = text('RRMS: relapsing-remitting multiple sclerosis.', (50, 307, 290, 317))
    assert len(table_context(document([target], [candidate]), target)) == 1


def test_other_column_footnote_is_not_attached():
    target = table()
    candidate = text('Note - SD: Standard deviation.', (330, 307, 570, 318))
    assert table_context(document([target], [candidate]), target) == []


def test_nearest_of_two_tables_receives_footnote():
    first = table('first', (50, 100, 300, 290))
    second = table('second', (50, 292, 300, 300))
    candidate = text('*Derived from t-test', (50, 307, 190, 317))
    doc = document([first, second], [candidate])
    assert table_context(doc, first) == []
    assert len(table_context(doc, second)) == 1


def test_near_tie_does_not_guess_between_tables():
    first = table('first', (50, 100, 300, 298))
    second = table('second', (50, 150, 300, 300))
    candidate = text('*Derived from t-test', (50, 307, 190, 317))
    doc = document([first, second], [candidate])
    assert table_context(doc, first) == table_context(doc, second) == []


@pytest.mark.parametrize('note_box', [(50, 325, 190, 335), (50, 180, 190, 190), (50, 307, 590, 317), (50, 307, 190, 400)])
def test_footnotes_must_be_bounded_below_table(note_box):
    target = table()
    assert table_context(document([target], [text('*Derived from t-test', note_box)]), target) == []


def test_side_caption_near_top_supported():
    target = table(box=(177, 358, 545, 642))
    candidate = text('Table 1 Baseline patient characteristics', (51, 359, 133, 377), label='caption')
    result = table_context(document([target], [candidate]), target)
    assert len(result) == 1 and result[0]['kind'] == 'caption'
    assert 'beside' in result[0]['reason']


@pytest.mark.parametrize('box', [(51, 400, 133, 418), (1, 359, 100, 377), (177, 290, 400, 305)])
def test_caption_must_be_close_to_table_top(box):
    target = table(box=(177, 358, 545, 642))
    assert table_context(document([target], [text('Table 1 Baseline characteristics', box)]), target) == []


def test_already_linked_items_excluded_even_when_linked_elsewhere():
    target = table()
    other = table('other', (340, 100, 580, 300), captions=['linked-caption'], footnotes=['linked-note'])
    items = [text('Table 1. Baseline characteristics', (50, 80, 280, 95), 'linked-caption'), text('*Derived from t-test', (50, 307, 190, 317), 'linked-note')]
    assert table_context(document([target, other], items), target) == []


def test_existing_link_group_not_replaced_by_candidate():
    target = table(captions=['original-caption'])
    items = [text('Table 1. Baseline characteristics', (50, 80, 280, 95)), text('*Derived from t-test', (50, 307, 190, 317), 'note')]
    result = table_context(document([target], items), target)
    assert [r['kind'] for r in result] == ['footnote']
    assert [r.cref for r in target.captions] == ['original-caption']


def test_exact_provenance_slice_excludes_other_page_narrative():
    target = table(page=2)
    narrative = 'The participants received the mindfulness intervention. '
    note = 'Note - SD: Standard deviation.'
    item = text(narrative + note, (50, 307, 250, 317))
    item.prov = [Provenance((50, 600, 250, 620), 1, (0, len(narrative))), Provenance((50, 307, 250, 317), 2, (len(narrative), len(item.text)))]
    result = table_context(document([target], [item]), target)
    assert len(result) == 1
    assert result[0]['text'] == note
    assert result[0]['provenance'][0]['charspan'] == (len(narrative), len(item.text))
    assert result[0]['page'] == 2


@pytest.mark.parametrize('value', [
    'The participants received mindfulness. Note - SD: Standard deviation.',
    'Table 1 shows the group differences after treatment.',
    'Notes were made in field diaries during sessions.',
    'Two patients attended but did not complete follow-up.',
    'a significant difference was observed between groups.',
    'Data were collected in the clinic after intervention.',
])
def test_generic_or_merged_narrative_is_not_context(value):
    target = table()
    assert table_context(document([target], [text(value, (50, 307, 280, 327))]), target) == []


@pytest.mark.parametrize('span', [(0, 999), (-1, 20), (10, 5), (0, 0)])
def test_invalid_provenance_span_is_not_repaired_or_guessed(span):
    target = table()
    item = text('Note - SD: Standard deviation.', (50, 307, 250, 317))
    item.prov[0].charspan = span
    assert table_context(document([target], [item]), target) == []


def test_unmarked_measurement_legend_requires_repeated_definitions():
    target = table()
    value = 'Asthma measured with ACQ; anxiety measured with HADS; attention measured with ACS.'
    assert len(table_context(document([target], [text(value, (50, 307, 295, 355))]), target)) == 1


def test_nearby_other_page_note_does_not_match():
    target = table()
    item = text('Note - SD: Standard deviation.', (50, 307, 250, 317), page=2)
    assert table_context(document([target], [item]), target) == []


@pytest.mark.parametrize('origin', ['UNKNOWN', None])
def test_unknown_coordinate_origin_declined(origin):
    target = table()
    item = text('*Derived from t-test', (50, 307, 190, 317), origin=origin)
    assert table_context(document([target], [item]), target) == []


def test_candidates_do_not_mutate_canonical_items():
    target = table()
    item = text('*Derived from t-test', (50, 307, 190, 317))
    before = deepcopy(item.prov[0].model_dump())
    result = table_context(document([target], [item]), target)
    result[0]['provenance'][0]['bbox']['l'] = 999
    assert item.prov[0].model_dump() == before
    assert target.captions == target.footnotes == []


@pytest.mark.parametrize('value', ['Data are presented as mean ± SD.', 'Values represent mean (SD).', 'Values are median [range].'])
def test_statistical_summary_legend_recognized(value):
    target = table()
    assert len(table_context(document([target], [text(value, (50, 307, 295, 322))]), target)) == 1


@pytest.mark.parametrize('box', [(50, float('nan'), 250, 320), (50, 307, 250, float('inf')), (50, -10, 250, 0)])
def test_nonfinite_or_out_of_bounds_geometry_rejected(box):
    target = table()
    assert table_context(document([target], [text('Note - SD: Standard deviation.', box)]), target) == []
