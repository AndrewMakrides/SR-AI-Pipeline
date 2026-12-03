"""Source-based relationships, abstention, integrity, and cache recovery."""
import json
from pathlib import Path
import shutil

import pytest

from pipeline.table_anchors import anchor_candidates
from pipeline.parsing import load_document
from test_source_layout_core import fixture

ROOT=Path(__file__).resolve().parents[1]


def test_cache_reuse_rename_corruption_and_version(tmp_path,monkeypatch):
    source,document=fixture(tmp_path)
    result,first=anchor_candidates(source,document,tmp_path/'cache')
    renamed=tmp_path/'renamed.pdf';shutil.copy2(source,renamed)
    import pipeline.table_anchors as module
    extract=module._extract
    def forbidden(*args):raise AssertionError('Re-extracted cached geometry')
    monkeypatch.setattr(module,'_extract',forbidden)
    assert anchor_candidates(renamed,document,tmp_path/'cache')[0]==result
    assert anchor_candidates(renamed,document,tmp_path/'cache')[1]['hit']
    monkeypatch.setattr(module,'_extract',extract)
    artifact=next((tmp_path/'cache').rglob('candidates.json'));artifact.write_text('{}')
    rebuilt,info=anchor_candidates(source,document,tmp_path/'cache')
    assert rebuilt==result and not info['hit'] and 'invalid_entry' in info['reason']
    artifact.unlink()
    assert not anchor_candidates(source,document,tmp_path/'cache')[1]['hit']
    monkeypatch.setattr(module,'VERSION','changed-rules')
    assert anchor_candidates(source,document,tmp_path/'cache')[1]['key']!=first['key']
    document.tables[0].prov[0].bbox.b+=10
    assert not anchor_candidates(source,document,tmp_path/'cache')[1]['hit']


def test_no_text_and_coordinate_mismatch_abstain(tmp_path):
    source,document=fixture(tmp_path,native=False)
    result,_=anchor_candidates(source,document,tmp_path/'cache')
    assert result['tables-0']['status']=='unavailable'
    assert not result['tables-0']['excerpts'][0]['rows']
    document.pages[1].size.width=500
    result,_=anchor_candidates(source,document,tmp_path/'cache')
    assert result['tables-0']['status']=='unavailable'
    assert result['tables-0']['excerpts']==[]
