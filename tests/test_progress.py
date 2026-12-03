"""Readable live progress for a batch run; batch.jsonl stays the record."""
import json

from pipeline import batch_pipeline, progress
from tests.test_batch_resilience import dispatch, multi_batch  # noqa: F401


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def _printer(protocol=None):
    lines, clock = [], Clock()
    return progress.BatchProgress(protocol or {"jobs": []}, write=lines.append, clock=clock), lines, clock


def test_short_names_keep_author_and_year():
    assert progress.short_name("Eccles et al. - 2021 - Experiences of Mindfulness-Based Cognitive Therapy") == "Eccles 2021"
    assert progress.short_name("10.1007_s00415-024-12327-y") == "10.1007_s00415-024-12327-y"
    assert progress.short_name("x" * 60) == "x" * 39 + "…"


def test_a_paper_reads_as_progress_lines_with_retries_and_a_batch_summary():
    protocol = {"jobs": [{"paper": "Eccles et al. - 2021 - Experiences",
                          "source_flags": [{"code": "source_doi_mismatch", "detail": "…"}]}]}
    show, lines, clock = _printer(protocol)
    show("batch_started", {"scheduled": 2, "model": "deepseek-ai/DeepSeek-V4.1-Flash", "reasoning": "medium", "workers": 4})
    show("paper_started", {"paper": "Eccles et al. - 2021 - Experiences", "pass": 1, "categories": None})
    clock.now = 20
    show("extraction_request_error", {"category": "participant_characteristics", "attempt": 1, "retry": True,
                                      "error_type": "ReadTimeout", "timeout_phase": "read", "http_status": None})
    show("extraction_incomplete_retry", {"category": "other", "attempt": 1})
    clock.now = 41
    show("category_finished", {"category": "participant_characteristics", "status": "extracted", "known_cost_usd": 0.06})
    clock.now = 71
    show("paper_finished", {"paper": "Eccles et al. - 2021 - Experiences", "status": "extracted", "pass": 1, "elapsed_s": 71.2,
                            "known_cost_usd": 0.11, "inclusion": "Yes*", "unresolved_categories": [],
                            "review_flags": {"marker_format": 2, "source_doi_mismatch": 1}})
    text = "\n".join(lines)
    assert "Batch started: 2 papers to run" in lines[0]
    assert "[1/2] Eccles 2021 · started" in text
    assert "participant characteristics: timeout, retrying (attempt 2)" in text
    assert "other: answer hit the output limit, retrying at low effort" in text
    assert "[1/2] Eccles 2021 → extracted · 71s · $0.11 · inclusion Yes* · 3 review flags · source: source_doi_mismatch" in text
    assert lines[-1] == "Batch: 1 done · 0 failed · $0.11 · about 1 min left"


def test_failures_stops_and_delivery_read_plainly():
    show, lines, clock = _printer()
    show("batch_started", {"scheduled": 1})
    show("paper_started", {"paper": "A", "pass": 1, "categories": None})
    show("extraction_request_error", {"category": "meditation_group", "attempt": 3, "retry": False, "http_status": 503})
    show("paper_failed", {"paper": "A", "stage": "extracting answers", "cause": "local processing error"})
    show("batch_stopped", {"reason": "quota_exhausted", "paper": "A"})
    show("delivered", {"papers": 1, "extracted": 0, "partial": 0, "failed": 1, "known_cost_usd": 0.0})
    text = "\n".join(lines)
    assert "meditation group: HTTP 503, no more retries" in text
    assert "[1/1] A ✗ failed while extracting answers (local processing error)" in text
    assert "Batch: 0 done · 1 failed · $0.00" in text
    assert "Batch stopped: quota_exhausted (at A)" in text
    assert "Delivered: 0 extracted, 0 partial, 1 failed · $0.00 · extracted_studies.xlsx" in text


def test_nothing_is_printed_unless_a_batch_run_switches_progress_on(capsys):
    progress.note("category_finished", {"category": "other", "status": "extracted", "known_cost_usd": 0.0})
    assert capsys.readouterr().out == ""


def test_a_printer_error_never_breaks_the_run():
    def broken(event, details):
        raise RuntimeError("terminal gone")
    with progress.reporting(broken):
        progress.note("paper_started", {"paper": "A"})


def test_a_batch_run_prints_readable_progress_and_keeps_batch_jsonl_as_json(multi_batch, capsys):
    directory, protocol, runners = multi_batch(["A", "B"])
    capsys.readouterr()
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    out = capsys.readouterr().out
    assert "Batch started: 2 papers to run" in out
    assert "[1/2] A · started" in out and "[2/2] B → extracted" in out
    assert "Batch: 2 done · 0 failed" in out and "Delivered: 2 extracted" in out
    assert '"event": "paper_started"' not in out
    events = [json.loads(line) for line in (directory / "batch.jsonl").read_text().splitlines()]
    assert [e["event"] for e in events][:2] == ["batch_started", "paper_started"]
    assert events[0]["scheduled"] == 2


def test_category_lines_appear_every_fifth_category_and_whenever_one_fails():
    show, lines, clock = _printer()
    show("batch_started", {"scheduled": 1})
    show("paper_started", {"paper": "A", "pass": 1, "categories": None})
    for number in range(1, 15):
        show("category_finished", {"category": f"c{number}", "status": "failed" if number == 7 else "extracted", "known_cost_usd": 0.01})
    progress_lines = [line for line in lines if "categories ·" in line]
    assert [line.split(" · ")[1] for line in progress_lines] == ["5/15 categories", "7/15 categories", "10/15 categories"]
    assert progress_lines[1].endswith("c7 failed")


def test_a_resumed_run_reports_recovered_papers_apart_and_counts_a_second_pass_once():
    show, lines, clock = _printer()
    show("batch_started", {"scheduled": 0, "resume": True})
    show("paper_recovered", {"paper": "D", "status": "partial", "known_cost_usd": 0.04, "unresolved_categories": ["meditation_group"]})
    show("paper_started", {"paper": "D", "pass": 2, "categories": ["meditation_group"]})
    show("paper_finished", {"paper": "D", "status": "extracted", "pass": 2, "elapsed_s": 9, "known_cost_usd": 0.05,
                            "inclusion": "Yes", "review_flags": {}})
    assert lines[0] == "Batch resumed: 0 new papers to run"
    assert lines[1] == "Recovered from the earlier run: D → partial · $0.04 · unresolved: meditation group"
    assert lines[2] == "[pass 2] D · second pass over 1 category"
    assert lines[-1] == "Batch: 0 done · 0 failed · $0.01"


def test_the_default_printer_flushes_each_line_so_a_redirected_log_shows_progress_live(monkeypatch):
    # run_new_papers.py > file: block buffering held the 38-paper run's progress lines back (2026-11-05).
    import builtins
    calls = []
    monkeypatch.setattr(builtins, "print", lambda *a, **k: calls.append(k))
    progress.BatchProgress({"jobs": []})("batch_started", {"scheduled": 1})
    assert calls and all(k.get("flush") for k in calls)
