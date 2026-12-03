"""The team summary counts each master paper once and lists only papers no batch extracted (offline)."""
import importlib.util
import json
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location("team_summary", Path(__file__).resolve().parents[1] / "scripts/team_summary.py")
summary = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(summary)


def _record(directory, name, doc_id, status, filled, cost, doi=None):
    record = {"paper": name, "doc_id": doc_id, "status": status, "available_model_fields": filled, "expected_model_fields": 70,
              "timing": {"end_to_end_s": 60}, "cost": {"known_cost_usd": cost}, "values": {"doi": doi}, "attempts": {}}
    (directory / "records" / f"{name}.json").write_text(json.dumps(record))


def test_each_paper_counts_once_by_its_best_result_and_a_later_copy_clears_a_set_aside(tmp_path):
    (tmp_path / "Output/deliveries/master").mkdir(parents=True)
    (tmp_path / "Output/deliveries/master/included-batches.json").write_text(json.dumps({"batches": ["a", "b"]}))
    for name, not_prepared in (("a", [{"paper": "10.1000_x.1", "doc_id": "d9", "stage": "parse"},
                                      {"paper": "625", "doc_id": "d8", "stage": "routing"}]), ("b", [])):
        directory = tmp_path / "Output/batches" / name
        (directory / "records").mkdir(parents=True)
        (directory / "protocol.json").write_text(json.dumps({"created_utc": "2026-11-05", "jobs": [], "not_prepared": not_prepared,
                                                             **({"backup": "qwen"} if name == "b" else {})}))
    a, b = tmp_path / "Output/batches/a", tmp_path / "Output/batches/b"
    _record(a, "P1", "d1", "failed", 0, 0.01)
    _record(b, "P1", "d1", "extracted", 70, 0.10)
    _record(b, "P2", "d2", "partial", 60, 0.10)
    _record(b, "P3", "d3", "partial", 20, 0.05, doi="10.1000/x.1|issn:1234-5678")   # another copy of the set-aside 10.1000_x.1
    data = summary.collect(tmp_path)
    assert {p["paper"]: p["outcome"] for p in data["papers"]} == {"P1": "Complete", "P2": "Nearly complete", "P3": "Incomplete"}
    assert [o["paper"] for o in data["outstanding"]] == ["625"]
    assert data["stops"] == 1 and round(data["cost"], 2) == 0.26 and (data["filled"], data["expected"]) == (150, 210)
    assert data["model"] == "DeepSeek V4.1 Flash and Qwen 3.8 Flash"


def test_the_page_says_papers_run_one_at_a_time():
    assert "our papers run at once" not in summary.PAGE and "one at a time" in summary.PAGE
