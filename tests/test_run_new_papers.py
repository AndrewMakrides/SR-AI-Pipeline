"""The one-command runner for new papers: papers from a folder, selection, the confirmation before a paid run, and the key (offline)."""
import importlib.util
import json
from unittest.mock import Mock
from pathlib import Path

import pytest
from pypdf import PdfWriter

from pipeline.storage import file_hash

_SPEC = importlib.util.spec_from_file_location("run_new_papers", Path(__file__).resolve().parents[1] / "scripts/run_new_papers.py")
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)


def _pdf(path, width=300):
    writer = PdfWriter()
    writer.add_blank_page(width=width, height=400)
    writer.write(path)
    return path


def _offline(monkeypatch, root):
    """ROOT in a temporary folder, the key present, nothing processed: no network, nothing read from the real checkout."""
    monkeypatch.setattr(runner, "ROOT", root)
    monkeypatch.setattr(runner, "load_gateway_key", lambda: True)
    monkeypatch.setattr(runner, "processed_doc_ids", lambda: set())
    monkeypatch.setattr(runner.source_checks, "processed_index", lambda root: [])


def test_papers_come_from_the_folder_given(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "my papers"; folder.mkdir()
    (folder / "one.pdf").write_bytes(b"%PDF-1.4")
    scan = Mock(wraps=runner.pdfs_in)
    monkeypatch.setattr(runner, "pdfs_in", scan)
    _offline(monkeypatch, tmp_path)
    runner.main(["--pdfs", str(folder), "--dry-run"])
    scan.assert_called_once_with(folder)
    assert "one.pdf" in capsys.readouterr().out


@pytest.mark.parametrize("make", [lambda p: None, lambda p: p.mkdir()])
def test_a_missing_or_empty_folder_is_named_plainly(tmp_path, monkeypatch, make):
    folder = tmp_path / "none here"; make(folder)
    _offline(monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as stopped:
        runner.main(["--pdfs", str(folder), "--dry-run"])
    assert "No PDFs found" in str(stopped.value) and str(folder) in str(stopped.value)


@pytest.mark.parametrize("names", [["PAPER.PDF"], ["PAPER.PDF", "other.pdf"]])
def test_a_pdf_with_an_upper_case_extension_is_selected(tmp_path, monkeypatch, capsys, names):
    folder = tmp_path / "papers"; folder.mkdir()
    for i, name in enumerate(names):
        (folder / name).write_bytes(b"%PDF-1.4" + bytes(i))
    _offline(monkeypatch, tmp_path)
    runner.main(["--pdfs", str(folder), "--dry-run"])
    out = capsys.readouterr().out
    assert all(name in out for name in names)


def test_a_folder_given_with_a_tilde_is_found_in_the_home_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = tmp_path / "my papers"; folder.mkdir()
    (folder / "one.pdf").write_bytes(b"%PDF-1.4")
    _offline(monkeypatch, tmp_path)
    runner.main(["--pdfs", "~/my papers", "--dry-run"])
    assert "one.pdf" in capsys.readouterr().out


def test_the_key_comes_from_the_environment_only(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".zshrc").write_text("export AI_GATEWAY_API_KEY=from-profile\n")
    assert runner.load_gateway_key() is False
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "x")
    assert runner.load_gateway_key() is True


def test_there_is_no_drive_step():
    assert not hasattr(runner, "_pull")
    for flag in ("--no-pull",):
        with pytest.raises(SystemExit) as rejected:
            runner.main([flag])
        assert rejected.value.code == 2


@pytest.mark.parametrize("count", ["-1", "0"])
def test_nonpositive_count_is_rejected_before_checking_the_key(monkeypatch, capsys, count):
    monkeypatch.setattr(runner, "load_gateway_key", lambda: pytest.fail("Unexpected credential check"))
    with pytest.raises(SystemExit) as rejected:
        runner.main(["--count", count, "--yes"])
    assert rejected.value.code == 2
    assert "--count must be a positive integer" in capsys.readouterr().err


def test_identical_pdfs_without_text_consume_one_selection_slot(tmp_path, monkeypatch, capsys):
    first = _pdf(tmp_path / "a.pdf")
    (tmp_path / "b.pdf").write_bytes(first.read_bytes())
    _pdf(tmp_path / "c.pdf", width=400)
    _offline(monkeypatch, tmp_path)
    runner.main(["--pdfs", str(tmp_path), "--count", "2", "--dry-run"])
    assert capsys.readouterr().out.splitlines()[-2:] == ["  a.pdf", "  c.pdf"]


def test_selection_skips_processed_papers_and_takes_the_first_new_ones_by_name(tmp_path):
    pool = tmp_path / "pool"
    pool.mkdir()
    papers = [_pdf(pool / f"{name}.pdf", 300 + i) for i, name in enumerate(["c", "a", "d", "b"])]
    processed = {file_hash(pool / "a.pdf")}
    chosen = runner.select_new(runner.pdfs_in(pool), processed, 2, text=lambda path: path.stem * 40)
    assert [p.name for p in chosen] == ["b.pdf", "c.pdf"]
    assert len(papers) == 4


def test_selection_skips_a_second_download_of_the_same_paper_within_the_selection(tmp_path):
    pool = tmp_path / "pool"
    pool.mkdir()
    for i, name in enumerate(["a", "b", "c"]):
        _pdf(pool / f"{name}.pdf", 300 + i)
    texts = {"a": "mindfulness asthma trial outcomes " * 50, "b": "mindfulness asthma trial outcomes " * 50 + "publisher",
             "c": "forest bathing covid fatigue walking " * 50}
    chosen = runner.select_new(runner.pdfs_in(pool), set(), 5, text=lambda path: texts[path.stem])
    assert [p.name for p in chosen] == ["a.pdf", "c.pdf"]


def test_processed_papers_are_extracted_or_partial_records_and_set_aside_papers(tmp_path):
    # The 2026-11-04 50-paper batch stopped after three papers: the 44 it never reached, and the one it
    # stopped on (failed before any request), are still to run; a failed paper runs again in a new batch.
    batch = tmp_path / "Output/batches/old"
    (batch / "records").mkdir(parents=True)
    jobs = [{"id": f"j{i}", "doc_id": c * 64} for i, c in enumerate("acde")]
    (batch / "protocol.json").write_text(json.dumps({"jobs": jobs, "not_prepared": [{"doc_id": "b" * 64}]}))
    for job, status in zip(jobs, ("extracted", "partial", "failed")):
        (batch / "records" / f"{job['id']}.json").write_text(json.dumps({"status": status}))
    found = runner.processed_doc_ids(tmp_path)
    assert found == {"a" * 64, "c" * 64, "b" * 64}


def test_every_new_batch_is_prepared_for_qwen_and_no_other_model_can_be_chosen(tmp_path, monkeypatch, capsys):
    from pipeline import batch_pipeline
    pool = tmp_path / "papers"
    pool.mkdir(parents=True)
    (pool / "paper.pdf").write_bytes(b"%PDF-1.4")
    _offline(monkeypatch, tmp_path)
    chosen = {}
    def prepare(directory, **kwargs):
        chosen.update(kwargs)
        raise SystemExit("prepared")
    monkeypatch.setattr(batch_pipeline, "prepare_batch", prepare)
    with pytest.raises(SystemExit, match="prepared"):
        runner.main(["--pdfs", str(pool), "--yes"])
    assert chosen["backup"] == "qwen"
    assert "qwen3.8-flash" in capsys.readouterr().out
    for choice in ("auto", "qwen", "none"):
        with pytest.raises(SystemExit) as rejected:
            runner.main(["--backup", choice])
        assert rejected.value.code == 2


@pytest.mark.parametrize("answer, starts", [("no", False), ("run", False), ("", False), ("RUN", True)])
def test_nothing_paid_starts_before_the_typed_confirmation(tmp_path, monkeypatch, answer, starts):
    from pipeline import batch_pipeline
    pool = tmp_path / "papers"
    pool.mkdir(parents=True)
    (pool / "paper.pdf").write_bytes(b"%PDF-1.4")
    events = []
    _offline(monkeypatch, tmp_path)
    for name, value in (("readiness_review", lambda batch: None), ("update_master", lambda name: None), ("refresh_reports", lambda: None)):
        monkeypatch.setattr(runner, name, value)
    monkeypatch.setattr(batch_pipeline, "prepare_batch", lambda *a, **k: {
        "jobs": [{"paper": "paper"}], "not_prepared": [], "nominal_llm_calls_maximum": 15, "new_jev_calls_maximum": 15})
    monkeypatch.setattr(batch_pipeline, "verify_batch", lambda *a, **k: None)
    monkeypatch.setattr("builtins.input", lambda prompt: events.append("asked") or answer)
    def run(batch, **kwargs):
        events.append(("run", kwargs))
        return {"stop": None, "papers": [], "totals": {"extracted_papers": 1, "partial_papers": 0, "failed_papers": 0,
                                                      "cost": {"known_cost_usd": 0.05}}}
    monkeypatch.setattr(batch_pipeline, "run_batch", run)
    if starts:
        runner.main(["--pdfs", str(pool)])
        assert events == ["asked", ("run", {"live": True})]
    else:
        with pytest.raises(SystemExit, match="Not started"):
            runner.main(["--pdfs", str(pool)])
        assert events == ["asked"]


def test_selection_skips_a_new_download_of_a_paper_already_processed(tmp_path):
    from pipeline import source_checks
    pool = tmp_path / "pool"
    pool.mkdir()
    for i, name in enumerate(["a", "b"]):
        _pdf(pool / f"{name}.pdf", 300 + i)
    texts = {"a": "van son diabetes emotional problems cognitive therapy follow " * 40, "b": "forest bathing covid fatigue walking " * 50}
    index = [("Van Son et al. - 2014", "f" * 64, source_checks.signature(texts["a"] + " parsed export anchors source"))]
    chosen = runner.select_new(runner.pdfs_in(pool), set(), 5, text=lambda path: texts[path.stem], index=index)
    assert [p.name for p in chosen] == ["b.pdf"]


def test_selection_never_matches_a_file_against_its_own_index_entry(tmp_path):
    from pipeline import source_checks
    pool = tmp_path / "pool"
    pool.mkdir()
    path = _pdf(pool / "a.pdf")
    text = "mindfulness asthma trial outcomes " * 50
    index = [("a (in a stopped batch)", file_hash(path), source_checks.signature(text))]
    assert [p.name for p in runner.select_new(runner.pdfs_in(pool), set(), 5, text=lambda _: text, index=index)] == ["a.pdf"]


def test_a_finished_batch_is_added_to_the_master_and_the_master_rebuilt(monkeypatch):
    from pipeline import master_workbook
    calls = []
    monkeypatch.setattr(master_workbook, "include", lambda name, **_: calls.append(("include", name)))
    monkeypatch.setattr(master_workbook, "build", lambda *a, **_: calls.append(("build",)) or
                        {"path": str(runner.ROOT / "Output/deliveries/master/master_extracted_studies.xlsx"), "total_rows": 9, "rows": {}, "left_out": []})
    assert runner.update_master("batch-x") is True
    assert calls == [("include", "batch-x"), ("build",)]
    monkeypatch.setattr(master_workbook, "build", lambda *a, **_: (_ for _ in ()).throw(OSError("locked")))
    assert runner.update_master("batch-y") is False   # the run still counts; the master can be rebuilt by hand


def test_a_rerun_finds_each_named_paper_in_the_masters_batches(tmp_path):
    (tmp_path / "Output/deliveries/master").mkdir(parents=True)
    (tmp_path / "Output/deliveries/master/included-batches.json").write_text(json.dumps({"batches": ["b1"]}))
    (tmp_path / "Input/b1").mkdir(parents=True)
    _pdf(tmp_path / "Input/b1/836.pdf")
    (tmp_path / "Output/batches/b1").mkdir(parents=True)
    (tmp_path / "Output/batches/b1/protocol.json").write_text(json.dumps({"jobs": [
        {"paper": "836", "source_pdf": str(tmp_path / "Input/b1/836.pdf")}, {"paper": "gone", "source_pdf": str(tmp_path / "x.pdf")}]}))
    assert runner.rerun_sources(["836"], root=tmp_path) == [tmp_path / "Input/b1/836.pdf"]
    import pytest
    with pytest.raises(SystemExit, match="gone, 999"):
        runner.rerun_sources(["836", "gone", "999"], root=tmp_path)


def test_after_a_run_every_report_is_rebuilt_and_a_failing_one_is_named(monkeypatch, capsys, tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in runner.REPORTS:
        body = "def build():\n    return ('x/%s.html', {})\n" % name
        (scripts / f"{name}.py").write_text(body if name != "team_summary" else "def build():\n    raise OSError('locked')\n")
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    assert runner.refresh_reports() == ["batch_dashboard.html", "packet_report.html"]
    assert "Report team_summary not rebuilt (OSError: locked)" in capsys.readouterr().out


def test_an_unknown_user_folder_is_named_plainly(tmp_path, monkeypatch):
    _offline(monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as stopped:
        runner.main(["--pdfs", "~nosuchuser_zz/papers", "--dry-run"])
    assert str(stopped.value) == "No PDFs found in ~nosuchuser_zz/papers."


def test_hidden_pdf_companions_are_not_papers(tmp_path):
    for name in ("paper.pdf", "._paper.pdf"):
        (tmp_path / name).write_bytes(b"%PDF-1.4")
    assert [p.name for p in runner.pdfs_in(tmp_path)] == ["paper.pdf"]
