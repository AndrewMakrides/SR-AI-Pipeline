"""Context relationships: independent source checkpoints and false-match cases."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
from docling_core.types.doc import DoclingDocument, Size, BoundingBox, ProvenanceItem, TableData, DocItemLabel
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from pipeline.context_enrichment import enrich_document_context


def fixture(tmp_path, text='Two patients did not attend follow-up, so only outcome measures (ABC) were completed via phone',
            note_box=(40,220,360,240), second=False, page_no=1, native=True):
    source = tmp_path/'source.pdf'
    writer = PdfWriter()
    p = writer.add_blank_page(width=400,height=400)
    font = DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    p[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
    lines = [('Measure ABC',40,100),('14 16',220,125)]
    lines += [(text[:60],note_box[0],note_box[1]),(text[60:],note_box[0],note_box[1]+10)]
    stream = DecodedStreamObject()
    stream.set_data(('\n'.join(f'BT /F1 8 Tf {x} {400-y-8} Td ({s.replace(chr(40), chr(92)+chr(40)).replace(chr(41),chr(92)+chr(41))}) Tj ET' for s,x,y in lines) if native else '').encode())
    p[NameObject('/Contents')] = writer._add_object(stream)
    writer.write(source)
    doc = DoclingDocument(name='context tests')
    for n in [1,2]: doc.add_page(page_no=n,size=Size(width=400,height=400))
    def prov(box,page=1,span=(0,0)):
        return ProvenanceItem(page_no=page,bbox=BoundingBox(l=box[0],t=box[1],r=box[2],b=box[3],coord_origin='TOPLEFT'),charspan=span)
    doc.add_table(data=TableData(num_rows=1,num_cols=1,table_cells=[]),prov=prov((40,95,360,215)))
    if second:
        doc.add_table(data=TableData(num_rows=1,num_cols=1,table_cells=[]),prov=prov((40,110,360,214)))
    doc.add_text(label=DocItemLabel.TEXT,text=text,prov=prov(note_box,page_no,(0,len(text))))
    tables=[{'id':f'tables-{i}','provenance':[p.model_dump(mode='json') for p in t.prov],
             'markdown':'Measure ABC 14 16','context_candidates':[]} for i,t in enumerate(doc.tables)]
    return source,doc,tables


def test_qualified_unmarked_note_is_proposed_with_exact_source(tmp_path):
    source,doc,tables=fixture(tmp_path)
    before=doc.model_dump_json()
    result=enrich_document_context(doc,source,tables)['tables-0']
    assert len(result)==1
    note=result[0]
    assert note['text']==doc.texts[0].text
    assert note['source_item_ids']==['#/texts/0'] and note['source_word_ids']
    assert note['scope']=={'fragment_ids':['tables-0']}
    assert note['association_status']=='proposed'
    assert all(p['bbox']['coord_origin']=='TOPLEFT' for p in note['provenance'])
    assert doc.model_dump_json()==before and tables[0]['context_candidates']==[]


@pytest.mark.parametrize('kwargs',[
    {'text':'Table 1 shows the outcome measures for patients assessed at follow-up (ABC).'},
    {'text':'Two patients did not attend follow-up, so only outcome measures (XYZ) were completed via phone'},
    {'note_box':(370,220,395,240)},
    {'note_box':(40,250,360,270)},
    {'second':True},
    {'page_no':2},
    {'native':False},
])
def test_nearby_narrative_wrong_code_columns_competition_and_page_rejected(tmp_path,kwargs):
    source,doc,tables=fixture(tmp_path,**kwargs)
    assert not any(enrich_document_context(doc,source,tables).values())


def test_dimension_mismatch_does_not_attach_native_context(tmp_path):
    source,doc,tables=fixture(tmp_path)
    doc.pages[1].size.width=500
    assert enrich_document_context(doc,source,tables)=={'tables-0':[]}


def test_existing_candidates_retained_without_mutation(tmp_path):
    source,doc,tables=fixture(tmp_path,native=False)
    original={'id':'#/texts/9','kind':'footnote','text':'SD: standard deviation','page':1,
              'provenance':[], 'reason':'Prior source comparison candidate'}
    tables[0]['context_candidates']=[original]
    expected=deepcopy(tables)
    result=enrich_document_context(doc,source,tables)['tables-0'][0]
    assert result['text']==original['text'] and result['source_item_ids']==['#/texts/9']
    result['scope']['fragment_ids'].append('altered')
    assert tables==expected












def test_adjacent_narrative_significance_sentence_is_not_native_legend(tmp_path):
    source,doc,tables=fixture(tmp_path,text='a significant finding was an effect size of 0.8 in the intervention group.')
    assert not enrich_document_context(doc,source,tables)['tables-0']
