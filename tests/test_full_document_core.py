import copy
import json
from pathlib import Path

import pytest
from pipeline.full_document import export_full_document
from pipeline.parsing import load_document

ROOT=Path(__file__).resolve().parents[1]



















def tiny_document():
    from docling_core.types.doc import DoclingDocument, DocItemLabel, Size
    doc=DoclingDocument(name='small test')
    doc.add_page(page_no=1,size=Size(width=100,height=100))
    item=doc.add_text(label=DocItemLabel.TEXT,text='A <script>bad()</script> [label] | 0.5 ± 0.2 — unchanged')
    payload={'doc_id':'test','parse_id':'parse','page_count':1,'tables':[], 'evidence_bundles':[],
             'pages':[{'number':1,'items':[{'id':item.self_ref,'kind':'text','text':item.text}]}]}
    return doc,payload


def test_small_document_safe_literal_text_and_cache_without_pilot(tmp_path):
    doc,payload=tiny_document()
    before=doc.export_to_dict();first=export_full_document(doc,payload,tmp_path)
    markup=(tmp_path/'document.html').read_text()
    assert '<script>' not in markup
    assert '&lt;script&gt;bad()&lt;/script&gt;' in markup
    assert '0.5 ± 0.2 — unchanged' in markup
    assert '[label] |' in markup
    assert first['coverage']['unrepresented_items']==[]
    assert export_full_document(doc,payload,tmp_path)['cache_hit']
    assert doc.export_to_dict()==before


def test_unplaced_text_preserved_with_warning(tmp_path):
    doc,payload=tiny_document();payload['pages'][0]['items']=[]
    result=export_full_document(doc,payload,tmp_path)
    assert result['coverage']['warnings']
    assert 'Parsed content without a represented page location' in (tmp_path/'document.md').read_text()
    assert result['coverage']['unrepresented_items']==[]


def test_duplicate_source_occurrence_rejected(tmp_path):
    doc,payload=tiny_document();payload['pages'][0]['items']*=2
    with pytest.raises(ValueError,match='Duplicate source item'):
        export_full_document(doc,payload,tmp_path)
