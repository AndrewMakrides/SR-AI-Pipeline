"""Jev routing tests use injected responses only; no hosted evaluation calls."""
from copy import deepcopy
from io import BytesIO
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import pytest

from config import PROJECT_ROOT
from pipeline.classification import (
    JEV_MODEL, JEV_ENDPOINT, JevClient, prepare_routing, execute_routing,
    select_routed_packet, strict_json, validate_scores, request_preflight,
)
from pipeline.extraction import load_source
from pipeline.extraction_images import ImageEvidence, load_images
from pipeline.storage import digest, file_hash

PRICING = {"version": "test", "currency": "USD", "models": {
    JEV_MODEL: {"input": "0.042", "output": "0"}}}


def source_fixture(tmp_path, blocks):
    """Construct a checked export with explicit per-block page provenance."""
    report = tmp_path / "report"
    report.mkdir()
    pdf = tmp_path / "study.pdf"
    pdf.write_bytes(b"source pdf fixture")
    text = "Export preamble.\n\n"
    items = []
    anchors = []
    images = []
    for i, (page, body) in enumerate(blocks):
        source_id = f"#/texts/{i}"
        anchor = "source-" + hashlib.sha256((str(page) + source_id).encode()).hexdigest()[:20]
        anchors.append(anchor)
        text += f'<a id="{anchor}"></a>\n\n{body}\n\n'
        items.append({"page": page, "source_id": source_id})
    (report / "document.md").write_text(text)
    identity = {"doc_id": file_hash(pdf), "parse_id": "fixture"}
    manifest = {"identity": identity, "identity_hash": digest(identity),
                "artifacts": {"document.md": file_hash(report / "document.md")},
                "coverage": {"items": items, "fragments": []}}
    (report / "document.manifest.json").write_text(json.dumps(manifest))
    source = {"report_dir": str(report), "source_pdf": str(pdf), **identity,
              "manifest_sha256": file_hash(report / "document.manifest.json"),
              "markdown_sha256": file_hash(report / "document.md"),
              "export_identity": digest(identity)}
    return text, source, images, anchors


@pytest.fixture
def prepared(tmp_path):
    text, source, images, _ = source_fixture(tmp_path, [
        (1, "# Current article"), (1, "Author; journal and DOI."),
        (2, "## Methods"), (2, "Study ethics and recruitment."),
        (2, "## Results"), (2, "A"), (2, "B"), (2, "C"), (2, "D"), (2, "E"),
        (3, "## Results"), (3, "A different section instance."),
        (3, "## References"), (3, "University: cited article only.")])
    return prepare_routing(text, source, images)


def response(prepared, probability=0):
    return {"model": JEV_MODEL,
            "answers": {u["id"]: {"type": "boolean", "probability": probability} for u in prepared["units"]},
            "usage": {"inputTokens": 1000, "outputTokens": 100},
            "providerMetadata": {"gateway": {"cost": "0.000042", "generationId": "fixture"}}}


class FakeClient:
    def __init__(self, value):
        self.value, self.calls = value, []
    def evaluate(self, request, *, timeout):
        self.calls.append((request, timeout))
        if isinstance(self.value, Exception):
            raise self.value
        return deepcopy(self.value)


def test_one_batch_lossless_explicit_targets_and_stable_preparation(prepared):
    request = prepared["request"]
    assert request["model"] == JEV_MODEL
    assert set(request) == {"model", "state", "questions"}
    assert "first_author:" in request["state"]["category_definition"]
    assert len(request["questions"]) == len(prepared["units"])
    assert ''.join(b["text"] for b in request["state"]["blocks"]) == Path(prepared["source"]["report_dir"], "document.md").read_text()
    for block_id, question in request["questions"].items():
        assert block_id in question["instructions"]
        assert question["type"] == "boolean"
    again = prepare_routing(Path(prepared["source"]["report_dir"], "document.md").read_text(), prepared["source"], [])
    assert prepared["prepared_sha256"] == again["prepared_sha256"]
    assert "Golden" not in json.dumps(request)
    assert "study_id" not in json.dumps(request)
    assert "eligibility" not in json.dumps(request)


def test_threshold_single_neighbor_pass_and_same_heading_instance(prepared):
    scores = {u["id"]: 0 for u in prepared["units"]}
    # Within first Results: B is block8, C is9, D is10; expand exactly once.
    target = next(u for u in prepared["units"] if u["text"].endswith("C\n\n"))
    scores[target["id"]] = .20
    packet, ledger = select_routed_packet(prepared, scores)
    included = {u["id"] for u in ledger if u["disposition"] == "retain"}
    texts = {u["id"]: u["text"] for u in prepared["units"]}
    assert target["id"] in packet["jev_selected_ids"]
    assert any(texts[i].endswith("B\n\n") for i in included)
    assert any(texts[i].endswith("D\n\n") for i in included)
    assert not any(texts[i].endswith("A\n\n") or texts[i].endswith("E\n\n") for i in included)
    assert not any("different section instance" in texts[i] for i in included)
    assert not any("cited article only" in texts[i] for i in included)
    assert "Omitted source blocks" in packet["markdown"]
    scores[target["id"]] = .199999
    packet, _ = select_routed_packet(prepared, scores)
    assert target["id"] not in packet["selected_ids"]


def test_transitive_source_links_preserve_containing_headings(tmp_path):
    text, source, images, anchors = source_fixture(tmp_path, [
        (1, "# Paper"), (2, "## Context"), (2, "LinkTARGET"),
        (3, "## Finance"), (3, "LinkSECOND"), (3, "Final footnote")])
    text = text.replace("LinkTARGET", f"See [footnote](#{anchors[4]}).").replace("LinkSECOND", f"See [final](#{anchors[5]}).")
    report = Path(source["report_dir"])
    (report / "document.md").write_text(text)
    m = json.loads((report / "document.manifest.json").read_text())
    source["markdown_sha256"] = m["artifacts"]["document.md"] = file_hash(report / "document.md")
    (report / "document.manifest.json").write_text(json.dumps(m))
    source["manifest_sha256"] = file_hash(report / "document.manifest.json")
    prep = prepare_routing(text, source, images)
    scores = {u["id"]: .9 if anchors[2] in u["anchors"] else 0 for u in prep["units"]}
    packet, ledger = select_routed_packet(prep, scores)
    assert "Final footnote" in packet["markdown"] and "## Finance" in packet["markdown"]
    assert any(any(r.startswith("source_link:") for r in d["reasons"]) for d in ledger)


def test_unknown_source_link_fails_before_request(tmp_path):
    text, source, images, _ = source_fixture(tmp_path, [(1, "# Paper"), (2, "[Missing](#source-absent)")])
    with pytest.raises(ValueError, match="unavailable anchor"):
        prepare_routing(text, source, images)


@pytest.mark.parametrize("change", ["markdown", "manifest", "pdf"])
def test_changed_source_fails_without_call(prepared, tmp_path, change):
    paths = {"markdown": Path(prepared["source"]["report_dir"]) / "document.md",
             "manifest": Path(prepared["source"]["report_dir"]) / "document.manifest.json",
             "pdf": Path(prepared["source"]["source_pdf"])}
    paths[change].write_text("changed")
    client = FakeClient(response(prepared))
    result = execute_routing(prepared, tmp_path / "execution", client=client, pricing=PRICING)
    assert result["status"] == "failed" and result["attempts"] == [] and client.calls == []


def test_frozen_request_tampering_fails_without_call(prepared, tmp_path):
    prepared["request"]["questions"]["section-001"]["instructions"] = "changed"
    client = FakeClient(response(prepared))
    result = execute_routing(prepared, tmp_path / "execution", client=client)
    assert result["status"] == "failed" and client.calls == []


def test_context_limits_are_conservative_no_truncation(prepared):
    request = deepcopy(prepared["request"])
    request["state"] = "a" * 32000
    with pytest.raises(ValueError, match="context bound"):
        request_preflight(request)
    request = deepcopy(prepared["request"])
    request["questions"] = {str(i): {"type": "boolean", "instructions": "a" * 200} for i in range(400)}
    with pytest.raises(ValueError, match="context bound"):
        request_preflight(request)


@pytest.mark.parametrize("probability", [-.1, 1.1, True, None, "0.2", float("nan"), float("inf")])
def test_invalid_probability(prepared, probability):
    with pytest.raises(ValueError, match="probability"):
        validate_scores(response(prepared, probability), prepared["request"]["questions"])


@pytest.mark.parametrize("kind", ["missing", "unexpected", "type", "model"])
def test_invalid_response_is_failed_but_billed_once(prepared, tmp_path, kind):
    raw = response(prepared)
    if kind == "missing":
        raw["answers"].pop("section-001")
    elif kind == "unexpected":
        raw["answers"]["section-other"] = {"type": "boolean", "probability": .3}
    elif kind == "type":
        raw["answers"]["section-001"]["type"] = "noul"
    else:
        raw["model"] = "typesafe-ai/jev"
    client = FakeClient(raw)
    directory = tmp_path / "execution"
    result = execute_routing(prepared, directory, client=client, pricing=PRICING)
    assert result["status"] == "failed" and result["packet"] is None
    assert len(client.calls) == len(result["attempts"]) == 1
    assert (directory / "response.json").exists()
    assert len(result["decisions"]) == len(prepared["units"])
    if kind != "model":
        assert result["cost"]["estimated_cost_usd"] == pytest.approx(.000042)


@pytest.mark.parametrize("value", ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', '{"answers":{"a":{},"a":{}}}'])
def test_raw_json_duplicate_and_nonfinite_rejection(value):
    with pytest.raises(ValueError):
        strict_json(value)


def test_success_persists_request_response_and_cost_once(prepared, tmp_path):
    client = FakeClient(response(prepared))
    directory = tmp_path / "execution"
    result = execute_routing(prepared, directory, client=client, pricing=PRICING)
    assert result["status"] == "completed"
    assert len(client.calls) == 1 and client.calls[0][1] == 120
    assert result["cost"]["estimated_cost_usd"] == pytest.approx(.000042)
    assert result["packet"]["context_scope"] == "selected_sections"
    assert len(result["decisions"]) == len(prepared["units"])
    assert (directory / "evidence_packet.md").read_text() == result["packet"]["markdown"]
    assert all("cost" not in decision for decision in result["decisions"])
    with pytest.raises(ValueError, match="already contains"):
        execute_routing(prepared, directory, client=client, pricing=PRICING)
    assert len(client.calls) == 1


def test_timeout_has_no_retry_no_fallback_and_unknown_cost(prepared, tmp_path):
    client = FakeClient(TimeoutError("timed out"))
    result = execute_routing(prepared, tmp_path / "execution", client=client, pricing=PRICING)
    assert result["status"] == "failed" and result["packet"] is None
    assert len(client.calls) == 1
    assert result["cost"]["estimated_cost_usd"] is None
    assert result["cost"]["unpriced_attempts"] == 1


def test_offline_preparation_does_not_create_attempt(prepared, tmp_path):
    result = execute_routing(prepared, tmp_path / "execution", pricing=PRICING)
    assert result["status"] == "prepared" and result["attempts"] == []
    assert result["cost"]["cost_status"] == "not_run"


def test_missing_credential_has_no_transport_attempt(prepared, tmp_path, monkeypatch):
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    result = execute_routing(prepared, tmp_path / "execution", live=True, pricing=PRICING)
    assert result["status"] == "failed" and result["attempts"] == []


def test_native_http_one_post_no_retry_duplicate_json_is_preserved(prepared, tmp_path, monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "fixture-secret")
    class Response:
        status = 200
        def read(self, count): return b'{"model":"typesafe-ai/jev-1.14.0","answers":{"a":{},"a":{}}}'
        def __enter__(self): return self
        def __exit__(self, *args): pass
    opener = Mock()
    opener.open.return_value = Response()
    with patch("pipeline.classification.build_opener", return_value=opener):
        result = execute_routing(prepared, tmp_path / "execution", live=True, pricing=PRICING)
    assert result["status"] == "failed" and opener.open.call_count == 1
    call = opener.open.call_args
    assert call.args[0].full_url == JEV_ENDPOINT and call.args[0].method == "POST"
    assert call.kwargs["timeout"] == 120
    assert '"a":{},"a":{}' in (tmp_path / "execution" / "response.raw.txt").read_text()
    assert all("fixture-secret" not in p.read_text() for p in (tmp_path / "execution").glob("*"))


def test_http_error_no_retry_and_redacts_key(prepared, tmp_path, monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "fixture-secret")
    opener = Mock()
    opener.open.side_effect = HTTPError(JEV_ENDPOINT, 429, "Rate limit", {}, BytesIO(b'error fixture-secret'))
    with patch("pipeline.classification.build_opener", return_value=opener):
        result = execute_routing(prepared, tmp_path / "execution", live=True, pricing=PRICING)
    assert result["status"] == "failed" and opener.open.call_count == 1
    assert result["attempts"][0]["http_status"] == 429
    assert "fixture-secret" not in (tmp_path / "execution" / "response.raw.txt").read_text()




def test_http_failure_retains_returned_billable_usage(prepared, tmp_path, monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "fixture-secret")
    raw = response(prepared)
    raw.pop("answers")
    raw["error"] = "upstream failed after processing"
    opener = Mock()
    opener.open.side_effect = HTTPError(JEV_ENDPOINT, 502, "Failure", {}, BytesIO(json.dumps(raw).encode()))
    with patch("pipeline.classification.build_opener", return_value=opener):
        result = execute_routing(prepared, tmp_path / "execution", live=True, pricing=PRICING)
    assert result["status"] == "failed" and result["packet"] is None
    assert result["cost"]["estimated_cost_usd"] == pytest.approx(.000042)
    assert opener.open.call_count == 1


def test_nested_methods_sections_and_repeated_heading_neighbors(tmp_path):
    text, source, images, anchors = source_fixture(tmp_path, [
        (1, "# Paper"), (2, "## Materials and Methods"),
        (2, "### Sample"), (2, "Source criteria"), (2, "## Results"),
        (2, "Unselected result"), (2, "## Results"), (2, "Second result")])
    prep = prepare_routing(text, source, images)
    scores = {u["id"]: 0 for u in prep["units"]}
    last_first_result = next(u for u in prep["units"] if anchors[5] in u["anchors"])
    scores[last_first_result["id"]] = .8
    packet, _ = select_routed_packet(prep, scores)
    assert "Source criteria" in packet["markdown"]
    assert "Second result" not in packet["markdown"]
    assert anchors[6] not in packet["anchors"]




def test_participant_definition_versions_and_single_batch(prepared, tmp_path):
    markdown = Path(prepared["source"]["report_dir"], "document.md").read_text()
    participant = prepare_routing(markdown, prepared["source"], [], category="participant_characteristics")
    assert participant["category"] == "participant_characteristics"
    assert participant["prompt_version"] == "full-schema-participant_characteristics-jev-v2.1"
    assert participant["routing_version"] == "full-schema-routing-v2.0"
    assert participant["policy_version"] == "participant-jev-selection-v1.0"
    assert participant["units"] == prepared["units"]
    assert participant["request"]["questions"] == prepared["request"]["questions"]
    assert participant["request_sha256"] != prepared["request_sha256"]
    definition = participant["request"]["state"]["category_definition"]
    for field in ("chronic_conditions", "chronic_condition_details", "total_sample_n", "n_at_each_timepoint"):
        assert field in definition
    for meaning in ("complete inclusion and exclusion criteria", "nonoverlapping baseline sum", "complete-dataset", "source conflicts"):
        assert meaning in definition
    assert "Golden" not in json.dumps(participant["request"])
    client = FakeClient(response(participant))
    result = execute_routing(participant, tmp_path / "participant-execution", client=client, pricing=PRICING)
    assert result["status"] == "completed" and result["category"] == "participant_characteristics"
    assert result["routing_version"] == participant["routing_version"]
    assert len(client.calls) == 1


@pytest.mark.parametrize("category", ["comparator_group_1", "unknown", None, []])
def test_unknown_routing_category_fails_before_model(prepared, category):
    with pytest.raises(ValueError, match="routing category"):
        prepare_routing("unused", prepared["source"], [], category=category)


def test_participant_generic_safeguards_retain_criteria_tables_and_followup_context(tmp_path):
    text, source, images, anchors = source_fixture(tmp_path, [
        (1, "# Current paper"),
        (2, "## Eligibility"), (2, "Complete age and language criteria."),
        (2, "## Results"), (2, "Attendance and an ambiguous table group."),
        (3, "## Limitations"), (3, "Analysis population uncertainty."),
        (3, "## Other discussion"), (3, "Complete datasets at follow-up were available."),
        (4, "## Appendix"), (4, "<table><tr><td>Reported subset</td></tr></table>"),
        (4, "## Other appendix"), (4, "| Group | N |\n|---|---|\n| A | 8 |"),
        (5, "## Unrelated"), (5, "Unrelated A"), (5, "Unrelated B"), (5, "Unrelated C"),
        (6, "## References"), (6, "A cited study reported complete datasets at baseline.")])
    prep = prepare_routing(text, source, images, category="participant_characteristics")
    packet, ledger = select_routed_packet(prep, {u["id"]: 0 for u in prep["units"]})
    selected_anchors = set(packet["anchors"])
    assert set(anchors[index] for index in (2, 4, 6, 8, 10, 12)) <= selected_anchors
    assert anchors[15] not in selected_anchors and anchors[18] not in selected_anchors
    by_anchor = {anchor: entry for entry in ledger for anchor in entry["anchors"]}
    assert "participant_source_section" in by_anchor[anchors[2]]["reasons"]
    assert "participant_sample_timepoint_context" in by_anchor[anchors[8]]["reasons"]
    assert "whole_table" in by_anchor[anchors[10]]["reasons"]
    assert "whole_table" in by_anchor[anchors[12]]["reasons"]
    assert packet["jev_selected_ids"] == []


def test_participant_profile_cannot_replay_study_definition(prepared, tmp_path):
    tampered = deepcopy(prepared)
    tampered.update(category="participant_characteristics", routing_version="full-schema-routing-v2.0",
                    prompt_version="full-schema-participant_characteristics-jev-v2.1",
                    policy_version="participant-jev-selection-v1.0")
    tampered["prepared_sha256"] = digest({k: v for k, v in tampered.items() if k not in {"prepared_sha256", "preparation_seconds"}})
    client = FakeClient(response(tampered))
    result = execute_routing(tampered, tmp_path / "tampered-profile", client=client)
    assert result["status"] == "failed" and client.calls == []




@pytest.mark.parametrize("heading", [
    "Abstract", "Materials and Methods", "Participants / Study population", "Patients and recruitment",
    "Eligibility: inclusion/exclusion", "Baseline characteristics and Demographics", "Results / Discussion",
    "Follow-up and retention", "Attrition and participant flow", "Limitations", "Study weak and strong points",
    "Study weaknesses", "Follow–up",
])
def test_participant_complete_generic_sections_include_nested_text(tmp_path, heading):
    text, source, images, anchors = source_fixture(tmp_path, [
        (1, "# Paper"), (2, "## " + heading), (2, "### Detail"),
        (2, "Source detail one."), (2, "Source detail two."), (2, "Source detail three."),
        (3, "## Unrelated"), (3, "Not part of the guarded section.")])
    prep = prepare_routing(text, source, images, category="participant_characteristics")
    packet, ledger = select_routed_packet(prep, {u["id"]: 0 for u in prep["units"]})
    assert set(anchors[1:6]) <= set(packet["anchors"])
    assert anchors[7] not in packet["anchors"]
    detail = next(d for d in ledger if anchors[4] in d["anchors"])
    assert "participant_source_section" in detail["reasons"]
