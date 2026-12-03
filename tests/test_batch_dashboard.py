"""The batch dashboard's figures come straight from saved records and the batch log (offline)."""
import importlib.util
import json
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location("batch_dashboard", Path(__file__).resolve().parents[1] / "scripts/batch_dashboard.py")
dashboard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dashboard)


def _attempt(category, cost, *, tokens=(1000, 200, 300, 100), status="received", complete=True):
    total_in, cached, total_out, reasoning = tokens
    return {"category": category, "status": status, "duration_s": 5.0, "returned_model": "m",
            "usage": {"input_tokens": total_in, "input_tokens_details": {"cached_tokens": cached},
                      "output_tokens": total_out, "output_tokens_details": {"reasoning_tokens": reasoning}},
            "cost_estimate": {"known_cost_usd": cost, "complete": complete}}


def test_a_batch_summary_counts_started_papers_retries_tokens_cost_and_logged_run_time(tmp_path):
    batch = tmp_path / "Output/batches/b1"
    (batch / "records").mkdir(parents=True)
    (batch / "protocol.json").write_text(json.dumps({"created_utc": "2026-11-04T10:00:00", "jobs": [{}] * 19}))
    record = {"status": "extracted", "timing": {"end_to_end_s": 61.0},
              "attempts": {"extraction": [_attempt("other", 0.01), _attempt("other", 0.02), _attempt("study", 0.0, complete=False)],
                           "eligibility": [_attempt("eligibility", 0.001)],
                           "routing": [{"status": "completed", "duration_s": 0.4,
                                        "cost_estimate": {"known_cost_usd": 0.001, "complete": True, "components": {"input": {"tokens": 5000}}}}]}}
    (batch / "records" / "p1.json").write_text(json.dumps(record))
    (batch / "batch.jsonl").write_text("\n".join(json.dumps(e) for e in (
        {"utc": "2026-11-04T10:00:00+00:00", "event": "batch_started"}, {"utc": "2026-11-04T10:02:00+00:00", "event": "delivered"},
        {"utc": "2026-11-04T11:00:00+00:00", "event": "delivered"})) + "\n")   # a later offline re-delivery is not run time
    summary = dashboard.batch_summary(batch, kind="new")
    assert summary["papers"] == 1 and summary["statuses"] == {"extracted": 1}
    assert summary["calls"] == 5 and summary["retries"] == 1 and summary["unpriced"] == 1
    assert summary["wall_seconds"] == 120 and summary["paper_seconds"] == [61.0]
    other = summary["categories"]["other"]
    assert other["calls"] == 2 and round(other["cost"], 3) == 0.03 and other["input"] == 2000 and other["reasoning"] == 200
    assert summary["categories"]["Jev routing"]["jev_input"] == 5000


def test_the_page_embeds_the_data_and_marks_new_paper_runs(tmp_path):
    for name in ("b1", "b2"):
        batch = tmp_path / "Output/batches" / name
        (batch / "records").mkdir(parents=True)
        (batch / "protocol.json").write_text(json.dumps({"created_utc": "2026-11-04", "jobs": []}))
        (batch / "records" / "p.json").write_text(json.dumps({"status": "extracted", "attempts": {}}))
    listing = tmp_path / "Output/deliveries/master/included-batches.json"
    listing.parent.mkdir(parents=True)
    listing.write_text(json.dumps({"batches": ["b2"]}))
    out, data = dashboard.build(tmp_path / "dash.html", root=tmp_path)
    assert {b["name"]: b["kind"] for b in data["batches"]} == {"b1": "test", "b2": "new"}
    assert '"name": "b2"' in out.read_text() and "__DATA__" not in out.read_text()
