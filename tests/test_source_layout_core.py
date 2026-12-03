import json
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from docling_core.types.doc import DoclingDocument, Size, BoundingBox, ProvenanceItem, TableData

from pipeline.source_layout import source_layouts


def fixture(tmp_path, native=True):
    source = tmp_path / "source.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=300)
    font = DictionaryObject({NameObject('/Type'):NameObject('/Font'),
                             NameObject('/Subtype'):NameObject('/Type1'),
                             NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):
        DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    if native:
        stream = DecodedStreamObject()
        stream.set_data(b'BT /F1 10 Tf 20 240 Td (Characteristic) Tj 160 0 Td (Group A) Tj 100 0 Td (Group B) Tj ET\n'
                        b'BT /F1 10 Tf 20 220 Td (Years) Tj 160 0 Td (6.85) Tj 100 0 Td (5.72) Tj ET\n'
                        b'BT /F1 10 Tf 20 200 Td (Comorbidities) Tj 160 0 Td (4.69) Tj 100 0 Td (3.19) Tj ET')
        page[NameObject('/Contents')] = writer._add_object(stream)
    writer.write(source)
    document = DoclingDocument(name="Independent source layout")
    document.add_page(page_no=1,size=Size(width=400,height=300))
    document.add_table(data=TableData(num_rows=1,num_cols=1,table_cells=[]),
        prov=ProvenanceItem(page_no=1,bbox=BoundingBox(l=15,t=255,r=360,b=185,coord_origin='BOTTOMLEFT'),charspan=(0,0)))
    return source, document


def test_native_rows_and_cache_recovery(tmp_path, monkeypatch):
    source, document = fixture(tmp_path)
    first, info = source_layouts(source, document, tmp_path / 'cache')
    assert info['hit'] is False
    layout = first['tables-0']
    assert layout['status'] == 'available'
    excerpt = layout['excerpts'][0]
    years = next(line for line in excerpt['text'].splitlines() if 'Years' in line)
    assert '6.85' in years and '5.72' in years and '4.69' not in years
    assert all(w['bbox'][0] < w['bbox'][2] for w in excerpt['words'])
    assert len({w['id'] for w in excerpt['words']}) == len(excerpt['words'])
    import pipeline.source_layout as module
    extraction = module._extract
    def forbidden(*args):
        raise AssertionError('Native PDF re-extracted on cache hit')
    monkeypatch.setattr(module, '_extract', forbidden)
    second, info = source_layouts(source, document, tmp_path / 'cache')
    assert second == first and info['hit']
    monkeypatch.setattr(module, '_extract', extraction)
    artifact = next((tmp_path / 'cache').rglob('layouts.json'))
    artifact.write_text('{}')
    rebuilt, info = source_layouts(source, document, tmp_path / 'cache')
    assert not info['hit'] and 'invalid_entry' in info['reason'] and rebuilt == first
    artifact.unlink()
    assert source_layouts(source, document, tmp_path / 'cache')[1]['hit'] is False


def test_changed_crop_invalidates_only_native_layout(tmp_path):
    source, document = fixture(tmp_path)
    _, first = source_layouts(source, document, tmp_path/'cache')
    document.tables[0].prov[0].bbox.b = 225
    layouts, second = source_layouts(source, document, tmp_path/'cache')
    assert first['key'] != second['key'] and not second['hit']
    assert 'Comorbidities' not in layouts['tables-0']['excerpts'][0]['text']


@pytest.mark.parametrize('mismatch', [False,True])
def test_unavailable_text_never_invented(tmp_path,mismatch):
    source, document = fixture(tmp_path,native=mismatch)
    if mismatch:
        document.pages[1].size.width = 500
    layouts, _ = source_layouts(source, document, tmp_path/'cache')
    assert layouts['tables-0']['status'] == 'unavailable'
    assert layouts['tables-0']['excerpts'] == []
    assert ('dimensions disagree' if mismatch else 'no embedded text') in layouts['tables-0']['warning']
