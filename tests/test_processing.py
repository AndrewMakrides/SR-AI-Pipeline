"""Behavior checks at input, parser/cache, export, and persistence boundaries."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from pypdf import PdfWriter
from docling_core.types.doc import (
    BoundingBox, DocItemLabel, DoclingDocument, ProvenanceItem, Size, TableCell, TableData)

from config import Settings
from main import process_pdf
from pipeline.cache import ParseCache
from pipeline.models import ParsedDocument
from pipeline.storage import file_hash
from pipeline.validation import inspect_document, validate_input


@pytest.fixture
def project(tmp_path):
    (tmp_path / "Input").mkdir()
    pdf = tmp_path / "Input" / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=400)
    writer.write(pdf)
    return tmp_path


def sample_document():
    doc = DoclingDocument(name="Sample")
    doc.add_page(page_no=1, size=Size(width=300, height=400))
    prov = ProvenanceItem(page_no=1, bbox=BoundingBox(l=10,t=100,r=290,b=200), charspan=(0,10))
    caption = doc.add_text(label=DocItemLabel.CAPTION, text="Table 1. Outcomes", prov=prov)
    cells = [TableCell(text="Grouped header", start_row_offset_idx=0,end_row_offset_idx=1,
                       start_col_offset_idx=0,end_col_offset_idx=2,col_span=2,column_header=True),
             TableCell(text="-1.25",start_row_offset_idx=1,end_row_offset_idx=2,
                       start_col_offset_idx=0,end_col_offset_idx=1),
             TableCell(text="7.3 nmol/L",start_row_offset_idx=1,end_row_offset_idx=2,
                       start_col_offset_idx=1,end_col_offset_idx=2)]
    table = doc.add_table(data=TableData(num_rows=2,num_cols=2,table_cells=cells),
                         caption=caption,prov=prov)
    footnote = doc.add_text(label=DocItemLabel.FOOTNOTE,text="a: Three samples per day.",prov=prov)
    table.footnotes.append(footnote.get_ref())
    return doc


class LocalParser:
    """Deterministic stand-in only for expensive model inference; real Docling data/exports."""
    def __init__(self, fingerprint=None):
        self.calls = 0
        self.fingerprint = fingerprint or {"model": "test-1", "settings": {"ocr": False}}

    def prepare(self):
        return self.fingerprint, {"model_preparation_s": 0.0}

    def parse(self, path):
        self.calls += 1
        return ParsedDocument(sample_document(), [], {"conversion_s": 0.01})


@pytest.mark.parametrize("value,message", [
    ("", "Select a PDF"), ("Input/missing.pdf", "does not exist"),
    ("Input", "not a directory"), ("outside.pdf", "inside"),
])
def test_input_rejections(project, value, message):
    with pytest.raises(ValueError, match=message):
        validate_input(value, project)


def test_input_header_extension_and_symlink(project):
    fake = project / "Input" / "fake.pdf"
    fake.write_text("not pdf")
    with pytest.raises(ValueError, match="header"):
        validate_input(fake, project)
    text = fake.with_suffix(".txt")
    text.write_text("%PDF-")
    with pytest.raises(ValueError, match="extension"):
        validate_input(text, project)
    outside = project / "outside.pdf"
    shutil.copy2(project / "Input/sample.pdf", outside)
    (project / "Input/link.pdf").symlink_to(outside)
    with pytest.raises(ValueError, match="inside"):
        validate_input("Input/link.pdf", project)


def test_path_independent_of_current_directory(project, monkeypatch):
    monkeypatch.chdir(project.parent)
    assert validate_input("Input/sample.pdf", project) == project / "Input/sample.pdf"


def test_parse_export_cache_and_recovery(project):
    parser = LocalParser()
    first = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert parser.calls == 1 and not first.cache_hit
    assert first.report_path.exists()
    data = json.loads((first.report_path.parent / "review_data.json").read_text())
    assert data["timings"]["report_export_s"] >= 0
    assert data["timings"]["total_s"] >= data["timings"]["report_export_s"]
    assert len(data["pages"]) == 1 and len(data["tables"]) == 1
    table = data["tables"][0]
    assert 'colspan="2"' in table["html"]
    assert table["caption"] == "Table 1. Outcomes"
    assert table["footnotes"] == ["a: Three samples per day."]
    assert "-1.25" in table["markdown"] and "7.3 nmol/L" in table["markdown"]
    for extension in ["html","md","json"]:
        assert (first.report_path.parent / "tables" / f"{table['id']}.{extension}").exists()
    cached = list((project / "Output/cache").rglob("document.json"))[0]
    checksum = file_hash(cached)
    first.report_path.unlink()
    (first.report_path.parent / "pages/0001.png").unlink()
    second = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert second.cache_hit and parser.calls == 1
    assert second.parse_id == first.parse_id and file_hash(cached) == checksum
    assert second.report_path.exists() and (second.report_path.parent / "pages/0001.png").exists()
    shutil.copy2(project / "Input/sample.pdf", project / "Input/renamed.pdf")
    renamed = process_pdf("Input/renamed.pdf", project_root=project, parser=parser)
    assert renamed.cache_hit and parser.calls == 1
    # Corruption invalidates reuse and preserves earlier generation for diagnosis.
    cached.write_text('{}')
    third = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert not third.cache_hit and parser.calls == 2 and third.parse_id != first.parse_id
    assert cached.read_text() == '{}'


def test_fingerprint_content_and_force_changes(project):
    parser = LocalParser()
    first = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    forced = process_pdf("Input/sample.pdf", project_root=project, parser=parser, force_reparse=True)
    assert not forced.cache_hit and forced.parse_id != first.parse_id
    parser.fingerprint = {"model": "test-2"}
    changed = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert not changed.cache_hit
    with (project / "Input/sample.pdf").open("ab") as f:
        f.write(b"\n% changed PDF bytes\n")
    content = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert not content.cache_hit and content.doc_id != first.doc_id


def test_incomplete_cache_and_required_artifacts(tmp_path):
    cache = ParseCache(tmp_path, "doc", {"model": "v1"})
    directory, manifest = cache.save({"hello":1}, {}, reusable=False)
    assert cache.lookup()[0] is None
    assert manifest["status"] == "incomplete"
    directory, manifest = cache.save({"hello":1}, {})
    (directory / "diagnostics.json").unlink()
    assert cache.lookup()[0] is None
    (cache.root / "latest.json").write_text("interrupted")
    assert cache.lookup()[0] is None


def test_integrity_and_warning_preservation(project):
    doc = sample_document()
    assert inspect_document(doc, 1) == []
    assert "Page count mismatch" in inspect_document(doc, 2)[0]
    class PartialParser(LocalParser):
        def parse(self, path):
            self.calls += 1
            return ParsedDocument(doc, ["Failed page"], {"conversion_s": 0.01}, "partial_success")
    parser = PartialParser()
    first = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert "Failed page" in first.warnings
    second = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert not second.cache_hit and parser.calls == 2


def test_import_does_not_start_conversion(tmp_path):
    code = "import main; import pipeline.parsing; import pipeline.review_report; print('import-safe')"
    root = Path(__file__).resolve().parents[1]
    import os
    env = dict(os.environ, PYTHONPATH=str(root))
    result = subprocess.run([sys.executable, "-c", code],cwd=tmp_path,env=env,
                            capture_output=True,text=True,check=True)
    assert result.stdout.strip() == "import-safe"
    assert not list(tmp_path.iterdir())


def test_parser_warnings_are_scoped_and_preserved():
    import logging
    from pipeline.telemetry import parsing_warnings
    docling = logging.getLogger("docling.test")
    with parsing_warnings() as warnings:
        docling.warning("Missing OCR text")
        logging.getLogger("unrelated").warning("Other event")
    docling.warning("Outside run")
    assert warnings == ["docling.test: Missing OCR text"]


def test_interrupted_cache_write_is_not_published(tmp_path, monkeypatch):
    import pipeline.cache as cache_module
    from pipeline.storage import atomic_json
    cache = ParseCache(tmp_path, "doc", {"model": "v1"})

    def interrupt(path, value):
        if path.name == "diagnostics.json":
            raise OSError("Simulated interrupted write")
        atomic_json(path, value)

    monkeypatch.setattr(cache_module, "atomic_json", interrupt)
    with pytest.raises(OSError, match="interrupted"):
        cache.save({"text": "Preserve for diagnosis"}, {})
    assert cache.lookup() == (None, "no_complete_entry")
    assert list(cache.root.rglob("document.json"))


def test_model_assets_are_verified_before_cache_identity(tmp_path, monkeypatch):
    from docling.utils import model_downloader
    from pipeline.parsing import PdfParser
    calls = []

    def download(**kwargs):
        calls.append(kwargs["force"])
        kwargs["output_dir"].mkdir(parents=True, exist_ok=True)
        (kwargs["output_dir"] / "weights.bin").write_bytes(b"expected weights")

    monkeypatch.setattr(model_downloader, "download_models", download)
    first = PdfParser(Settings(), tmp_path)
    fingerprint, _ = first.prepare()
    second = PdfParser(Settings(), tmp_path)
    assert second.prepare()[0] == fingerprint and calls == [False]
    (first.assets / "weights.bin").write_bytes(b"corrupt weights")
    repaired = PdfParser(Settings(), tmp_path)
    assert repaired.prepare()[0] == fingerprint and calls == [False, True]


def test_page_spans_do_not_repeat_cross_page_paragraphs():
    from types import SimpleNamespace
    from pipeline.evidence import page_text
    item = SimpleNamespace(text="First page. Second page.", prov=[
        SimpleNamespace(page_no=1,charspan=(0,11)),
        SimpleNamespace(page_no=2,charspan=(12,24))])
    assert page_text(item, 1) == "First page."
    assert page_text(item, 2) == "Second page."


def test_preliminary_failures_survive_cached_reexports(project):
    from pipeline.storage import atomic_json
    parser = LocalParser()
    first = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assessment = {"parse_id": first.parse_id, "reviewer": "Codex preliminary review",
                  "tables": [{"id": "tables-0", "status": "fail", "notes": "Wrong header"}]}
    atomic_json(project / "Output/preliminary_quality_review.json", {first.doc_id: assessment})
    cached = process_pdf("Input/sample.pdf", project_root=project, parser=parser)
    assert cached.cache_hit and parser.calls == 1
    payload = json.loads((cached.report_path.parent / "review_data.json").read_text())
    run = json.loads((cached.report_path.parent / "latest_run.json").read_text())
    assert payload["initial_assessment"] == assessment
    assert run["preliminary_quality_blockers"] is True
    assert run["human_review_status"] == "not_reviewed"
    assert any("Preliminary source comparison" in warning for warning in cached.warnings)
