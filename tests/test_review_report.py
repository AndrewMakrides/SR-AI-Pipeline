import copy
import json
import re

import pytest

from pipeline.review_report import CHECKS, safe_table_html, write_report


@pytest.fixture
def payload():
    return {'doc_id': 'doc-1', 'parse_id': 'parse-1', 'title': 'Example', 'source_name': 'example.pdf', 'page_count': 1, 'warnings': [], 'pages': [{'number': 1, 'width': 600, 'height': 800, 'image': 'pages/0001.png', 'markdown': '# A title', 'items': []}], 'tables': [{'id': 'table-1', 'pages': [1], 'caption': 'Results', 'footnotes': ['* Reported mean'], 'html': '<table><tr><th colspan="2">Group</th></tr><tr><td>1</td><td>2</td></tr></table>', 'markdown': '| A | B |\n| --- | --- |\n| 1 | 2 |', 'json': {'cells': []}, 'provenance': []}], 'inventory': {'tables': [{'id': 'source-1', 'label': 'Table 1', 'pages': [1]}]}}


def review(payload):
    record = {'status': 'not_reviewed', 'notes': '', 'markdown': 'undecided', 'issue': '', 'checks': {c: 'not_reviewed' for c in CHECKS}}
    return {'version': 1, 'doc_id': payload['doc_id'], 'parse_id': payload['parse_id'], 'records': {'table:table-1': copy.deepcopy(record), 'page:1': copy.deepcopy(record)}, 'missing': [], 'inventory': {'source-1': {'status': 'not_reviewed', 'detected_ids': [], 'notes': ''}}}


def test_html_preserves_valid_spans_only():
    result = safe_table_html('<table><tr><th rowspan="2" colspan="3" style="x" onerror="x">Dose &amp; time</th></tr></table>')
    assert 'rowspan="2" colspan="3"' in result
    assert 'style' not in result and 'onerror' not in result
    assert 'Dose &amp; time' in result


def add_evidence_bundles(payload):
    payload['evidence_bundles'] = [{
        'logical_table_id': 'logical-1', 'title': 'Logical Table 1', 'bundle_id': 'bundle-v1-hash',
        'doc_id': payload['doc_id'], 'parse_id': payload['parse_id'], 'version': '1',
        'fragments': [
            {'fragment_id': 'table-1', 'pages': [1],
             'primary': {'representation': 'anchor', 'html': '<table><tr><th colspan="2" onclick="attack()">Group</th></tr><tr><td>32</td><td>30</td></tr></table><script>attack()</script>', 'reason': 'Pilot source comparison', 'verification_basis': 'source_compared_pilot_policy', 'availability': 'present', 'hash': 'anchor-hash'},
             'alternatives': [{'representation': 'original', 'availability': 'present', 'hash': 'original-hash'}],
             'header_context': [{'id': 'header-1', 'text': 'Group A / Group B', 'page': 1, 'source_fragment_id': 'table-1', 'provenance': [{'page_no': 1}], 'inherited': False}]},
            {'fragment_id': 'table-2', 'pages': [1],
             'primary': {'representation': 'original', 'html': '<table><tr><td>Continuation</td></tr></table>', 'reason': 'Default', 'verification_basis': 'not_evaluated', 'availability': 'present', 'hash': 'continued-hash'},
             'alternatives': [{'representation': 'anchor', 'availability': 'unavailable', 'hash': None}],
             'header_context': [{'id': 'header-1', 'text': 'Group A / Group B', 'page': 1, 'source_fragment_id': 'table-1', 'provenance': [{'page_no': 1}], 'inherited': True}]}
        ],
        'context': [{'id': 'note-1', 'kind': 'footnote', 'text': 'Note: n (%)', 'page': 1, 'provenance': [{'page_no': 1}], 'source_item_ids': ['#/texts/1'], 'source_word_ids': [], 'scope': 'logical_table', 'association_status': 'candidate', 'reason': 'Nearby legend'}],
        'issues': [{'id': 'issue-1', 'type': 'header_ambiguity', 'status': 'unresolved', 'description': 'Inspect continuation headers'}],
        'case_ids': ['case-1'], 'human_review_status': 'not_reviewed', 'selection_status': 'pilot_selected',
    }]
    return payload


def bundle_review(payload):
    return {'version': 1, 'doc_id': payload['doc_id'], 'bundles': {b['logical_table_id']: {'bundle_id': b['bundle_id'], 'status': 'not_reviewed', 'notes': ''} for b in payload['evidence_bundles']}}


def report_payload(text):
    return json.loads(re.search(r'<script type="application/json" id="payload">(.*?)</script>', text, re.S)[1])


@pytest.fixture
def markdown_exports(tmp_path):
    values = {'document.md': '# Assembled\n\n<table><tr><td colspan="2">Group</td></tr></table>\n',
              'document.raw.md': '# Original export\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n'}
    for name, text in values.items():
        (tmp_path / name).write_text(text, encoding='utf-8')
    return values


def test_report_embeds_exact_export_files_without_mutating_evidence(tmp_path, payload, markdown_exports):
    before = copy.deepcopy(payload)
    data = report_payload(write_report(tmp_path, payload).read_text())
    assert data['markdown'] == markdown_exports
    assert data['pages'] == [{'number': 1, 'image': 'pages/0001.png'}]
    assert data['source_name'] == 'example.pdf'
    assert set(data) == {'source_name', 'pages', 'markdown', 'rendered_markdown'}
    assert '<h1>Assembled</h1>' in data['rendered_markdown']['document.md']
    assert 'colspan="2"' in data['rendered_markdown']['document.md']
    assert '<td>1</td>' in data['rendered_markdown']['document.raw.md']
    assert payload == before


def test_raw_markdown_cannot_escape_embedded_data(tmp_path, payload, markdown_exports):
    attack = '</script><script>window.compromised=true</script><img src="https://evil.invalid/a">'
    (tmp_path / 'document.md').write_text(attack)
    payload['source_name'] = attack
    output = write_report(tmp_path, payload).read_text()
    assert attack not in output
    assert report_payload(output)['markdown']['document.md'] == attack
    assert report_payload(output)['source_name'] == attack


@pytest.mark.parametrize('image', ['https://evil.example/image.png', '../outside.png', '/tmp/source.png', 'pages/../../source.png', 'pages/script.svg'])
def test_original_page_paths_must_remain_local(tmp_path, payload, markdown_exports, image):
    payload['pages'][0]['image'] = image
    with pytest.raises(ValueError, match='relative path'):
        write_report(tmp_path, payload)


def test_missing_markdown_does_not_publish_a_partial_report(tmp_path, payload, markdown_exports):
    report = write_report(tmp_path, payload)
    before = report.read_bytes()
    (tmp_path / 'document.raw.md').unlink()
    with pytest.raises(FileNotFoundError):
        write_report(tmp_path, payload)
    assert report.read_bytes() == before


def test_formatted_markdown_rejects_active_html_and_remote_images():
    from pipeline.review_report import render_document_markdown
    result = render_document_markdown('''# Title

<script>alert(1)</script><style>body{display:none}</style>
<img src="https://evil.invalid/a.png"><img src="figures/../../a.png">
<img src="figures/0-p1.png" onerror="alert(2)" alt="Figure">
<a id="title" href="#title" onclick="alert(3)">Local</a>
<a href="javascript:alert(4)">Unsafe</a>''')
    assert '<h1>Title</h1>' in result
    assert '<img src="figures/0-p1.png" alt="Figure">' in result
    assert 'id="reading-title" href="#reading-title"' in result
    for unsafe in ['script', 'style', 'onerror', 'onclick', 'https:', '../', 'alert(']:
        assert unsafe not in result
