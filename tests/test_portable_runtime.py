"""Current production paths using generated sources, not local research artifacts."""
from copy import deepcopy
import json
from pathlib import Path
from threading import Barrier, Lock

from openpyxl import load_workbook
import pytest
from pypdf import PdfWriter

from config import ExtractionSettings
from main import process_pdf
from pipeline import batch_pipeline, full_schema_runtime as runtime
from pipeline.credentials import project_credential
from pipeline.excel_export import export_workbook
from pipeline.extraction import load_source
from pipeline.extraction_sections import assemble_packet, split_sections
from pipeline.full_schema_registry import REGISTRY
from pipeline.runtime_policy import fatal_reason, reasoning_status, validate_profile
from pipeline.storage import file_hash
from tests.test_processing import LocalParser
from tests.test_excel_export import record


@pytest.fixture
def synthetic_source(tmp_path):
    project = tmp_path / "project"
    (project / "Input").mkdir(parents=True)
    pdf = project / "Input/study_id_0017.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=400)
    writer.write(pdf)
    parsed = process_pdf(str(pdf), project_root=project, parser=LocalParser())
    report = parsed.report_path.parent
    markdown, _, _ = load_source(report, pdf, project)
    sections = split_sections(markdown)
    packet = assemble_packet(sections, [section["id"] for section in sections])
    routes = {category: {"category": category, "status": "completed", "threshold": .20,
                         "packet": deepcopy(packet)} for category in REGISTRY}
    return project, pdf, report, routes


class FictionalClient:
    def __init__(self, category, *, on_call=None, malformed=False):
        self.category, self.on_call, self.malformed = category, on_call, malformed
        self.responses, self.calls = self, []

    def create(self, **request):
        self.calls.append(request)
        if self.on_call:
            self.on_call()
        values = {key: "N/R" for key in REGISTRY[self.category].model_keys}
        for key in values:
            if key.endswith("_outcome_present"):
                values[key] = None
        if self.category == "comparator_condition":
            values["intervention_type"] = ["N/R", "N/R"]
        if self.malformed:
            values["participant_n"] = {"invalid": "shape"}
        return {"id": "fictional-" + self.category, "status": "completed",
                "model": request["model"], "reasoning": request["reasoning"],
                "usage": {"input_tokens": 100, "output_tokens": 50,
                          "input_tokens_details": {"cached_tokens": 0},
                          "output_tokens_details": {"reasoning_tokens": 20}},
                "output": [{"type": "message", "content": [{"type": "output_text", "text":
                    json.dumps({"values": values, "evidence": [], "arm_accounting": "incomplete"})}]}]}


@pytest.mark.parametrize("error_type,expected", [(ValueError, None), (RuntimeError, None)])
def test_comparator_local_handoff_failure_is_saved_and_recovered(synthetic_source, monkeypatch, error_type, expected):
    _assert_handoff_failure(synthetic_source, monkeypatch, error_type, expected)


def test_comparator_typed_integrity_failure_is_saved_and_recovered(synthetic_source, monkeypatch):
    from pipeline.runtime_policy import FrozenIntegrityError
    _assert_handoff_failure(synthetic_source, monkeypatch, FrozenIntegrityError, "frozen_integrity_error")


def _assert_handoff_failure(source, monkeypatch, error_type, expected):
    project, pdf, report, routes = source
    directory = project / "handoff"
    runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf,
                             packets=routes, project_root=project)
    monkeypatch.setattr(runtime, "decide_comparator_group_2", lambda *a: {"action": "run_with_handoff"})
    def fail(*args):
        raise error_type("Identity handoff references unavailable source")
    monkeypatch.setattr(runtime, "_resolve_handoff", fail)
    clients = {c: FictionalClient(c) for c in REGISTRY}
    result = runtime.run_full_prepared(directory, clients=clients)
    assert result["fatal_stop_reason"] == expected
    row = result["categories"][runtime.GATE_TARGET]
    assert row["error_type"] == error_type.__name__ and row["fatal_stop_reason"] == expected
    assert clients[runtime.GATE_TARGET].calls == []
    assert bool((directory / "STOP.json").exists()) == bool(expected)
    # Force offline recovery from the category artifacts, before a terminal run.json.
    (directory / "run.json").unlink()
    recovered = runtime.report_full_run(directory)
    assert recovered["fatal_stop_reason"] == expected
    assert recovered["categories"][runtime.GATE_TARGET] == row


@pytest.mark.parametrize("returned_effort,expected", [("low", None), ("high", "reasoning_configuration_conflict")])
def test_recover_response_two_uses_saved_retry_effort(synthetic_source, monkeypatch, returned_effort, expected):
    from pipeline import extraction
    project, pdf, report, routes = synthetic_source
    category = "meditation_group"
    batch, protocol = _ready_batch(project, pdf, report)
    job = protocol["jobs"][0]
    directory = Path(job["directory"]) / "extraction"
    runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf,
        packets={category: routes[category]}, categories=[category], project_root=project)
    class RetryClient(FictionalClient):
        def create(self, **request):
            raw = super().create(**request)
            if len(self.calls) == 1:
                raw.update(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
            else:
                raw["reasoning"] = {"effort": returned_effort}
            return raw
    original = extraction.estimate_response_cost
    calls = []
    def interrupt(raw, *args):
        calls.append(raw)
        if len(calls) == 2:
            raise KeyboardInterrupt("after response-2 persistence")
        return original(raw, *args)
    monkeypatch.setattr(extraction, "estimate_response_cost", interrupt)
    with pytest.raises(KeyboardInterrupt):
        runtime.run_full_prepared(directory, clients={category: RetryClient(category)})
    recovered = runtime.report_full_run(directory)
    assert len(recovered["attempts"]) == 2
    assert recovered["attempts"][1]["requested_reasoning_effort"] == "low"
    assert recovered["fatal_stop_reason"] == expected
    assert batch_pipeline._recovered_fatal(directory.parent, {}, recovered, recovered["categories"],
                                          recovered["attempts"], []) == expected
    from pipeline.storage import atomic_json
    atomic_json(batch / "checkpoints" / (job["id"] + ".started.json"), {"utc": "synthetic"})
    delivered = batch_pipeline.export_batch(batch, report_only=True)
    record = batch_pipeline._sealed(batch / "records" / (job["id"] + ".json"))
    assert record["fatal_stop_reason"] == expected
    assert len(delivered["papers"]) == 1


@pytest.mark.parametrize("damage", ["missing", "malformed", "mismatched"])
def test_runtime_and_routed_frozen_verification_is_typed(synthetic_source, damage):
    from pipeline import full_routed_extraction as routed
    from pipeline.runtime_policy import FrozenIntegrityError
    from pipeline.storage import atomic_json, atomic_text
    project, pdf, report, routes = synthetic_source
    directory = project / "frozen"
    runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf,
        packets={"meditation_group": routes["meditation_group"]},
        categories=["meditation_group"], project_root=project)
    frozen = {"files": {}}
    atomic_json(directory / "frozen.json", frozen)
    atomic_text(directory / "frozen.sha256", file_hash(directory / "frozen.json"))
    for name in ("protocol.json", "frozen.json"):
        path = directory / name
        if damage == "missing":
            path.unlink()
        else:
            path.write_text("{" if damage == "malformed" else "{}")
    with pytest.raises(FrozenIntegrityError):
        runtime.run_full_prepared(directory, clients={"meditation_group": FictionalClient("meditation_group")})
    with pytest.raises(FrozenIntegrityError):
        routed._verify_frozen(frozen, directory)


@pytest.mark.parametrize("damage", ["missing", "malformed", "mismatched"])
def test_resolved_handoff_verification_has_typed_integrity(tmp_path, damage):
    from pipeline.runtime_policy import FrozenIntegrityError
    from pipeline.storage import atomic_json, atomic_text, digest
    item = {"request": {"synthetic": True}, "request_sha256": digest({"synthetic": True})}
    path = tmp_path / "resolved" / runtime.GATE_TARGET / "resolved.json"
    atomic_json(path, item)
    atomic_text(path.with_suffix(".sha256"), file_hash(path))
    runtime._verify_resolved(tmp_path, runtime.GATE_TARGET, item)
    if damage == "missing":
        path.unlink()
    else:
        path.write_text("{" if damage == "malformed" else "{}")
    with pytest.raises(FrozenIntegrityError):
        runtime._verify_resolved(tmp_path, runtime.GATE_TARGET, item)


def test_full_runtime_prepares_and_executes_synthetic_fifteen_category_source(synthetic_source):
    project, pdf, report, routes = synthetic_source
    directory = project / "run"
    protocol = runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf,
                                       packets=routes, project_root=project)
    assert protocol["complete_schema"] and protocol["field_count"] == 74
    assert protocol["model_field_count"] == 70
    from pipeline.production_profile import PROFILE_ID, component_versions
    assert protocol["pipeline_profile"] == PROFILE_ID and protocol["components"] == component_versions()
    assert "registry_version" not in protocol and "prompt_version" not in protocol
    assert protocol["settings"]["max_output_tokens"] == 16000
    assert protocol["profile"]["reasoning"] == "medium" and protocol["profile"]["workers"] == 4
    assert protocol["profile"]["threshold"] == .20
    assert protocol["comparator_policy"]["enabled"]
    assert protocol["current_jev_attempts"] == 0
    barrier, lock, started = Barrier(4), Lock(), []
    def first_four():
        with lock:
            started.append(1)
            count = len(started)
        if count <= 4:
            barrier.wait(timeout=10)
    clients = {category: FictionalClient(category, on_call=first_four) for category in REGISTRY}
    result = runtime.run_full_prepared(directory, clients=clients)
    assert result["field_count"] == 74
    assert sum(sum(row["field_availability"].values()) for row in result["categories"].values()) == 70
    assert len(started) == 15  # Incomplete arm accounting must not skip Group 2.
    assert result["peak_concurrency"] == 4
    assert all(len(client.calls) == 1 for client in clients.values())
    assert all(client.calls[0]["max_output_tokens"] == 16000 for client in clients.values())
    saved = json.loads((directory / "extraction.json").read_text())
    assert saved["study_characteristics"]["meets_inclusion_criteria"] is None
    assert saved["other"]["verification"] is None
    reviewer = json.loads((directory / "reviewer_output.json").read_text())
    assert reviewer["canonical_values"] == saved
    assert reviewer["values"]["comparator_condition"]["intervention_type"] == "N/R; N/R"
    assert reviewer["comparator_slots"]["ordered_types"] == ["N/R", "N/R"]
    assert reviewer["field_availability"] == result["field_availability"]
    assert result["reviewer_output"]["contract_version"] == "reviewer-output-v1"
    with pytest.raises(FileExistsError):
        runtime.run_full_prepared(directory, clients=clients)


def test_partial_siblings_survive_current_runtime_and_sealed_source_changes_stop(synthetic_source):
    project, pdf, report, routes = synthetic_source
    category = "meditation_group"
    directory = project / "partial"
    runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf,
                             packets={category: routes[category]}, categories=[category], project_root=project)
    result = runtime.run_full_prepared(directory, clients={category: FictionalClient(category, malformed=True)})
    row = result["categories"][category]
    assert row["status"] == "partial"
    assert row["field_availability"]["participant_n"] is False
    assert sum(row["field_availability"].values()) == 3
    fresh = project / "tampered"
    runtime.prepare_full_run(fresh, report_dir=report, source_pdf=pdf,
                             packets={category: routes[category]}, categories=[category], project_root=project)
    (report / "document.md").write_text("changed")
    client = FictionalClient(category)
    with pytest.raises(ValueError):
        runtime.run_full_prepared(fresh, clients={category: client})
    assert client.calls == [] and not (fresh / "started.json").exists()


def test_bundled_layout_is_answer_free_and_exports_without_golden(tmp_path):
    from pipeline.excel_export import DEFAULT_TEMPLATE
    path = Path(DEFAULT_TEMPLATE)
    before = file_hash(path)
    book = load_workbook(path)
    assert book.sheetnames == ["Sheet1"]
    assert book.active.max_column == 74
    assert all(cell.value is None for row in book.active.iter_rows(min_row=3) for cell in row)
    book.close()
    destination = tmp_path / "reviewer.xlsx"
    result = export_workbook([record()], destination)
    assert result["verification"]["checked_mapped_cells"] == 74
    assert file_hash(path) == before


def test_inventory_deduplicates_synthetic_pdf_bytes_without_reference(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(tmp_path / "a.pdf")
    (tmp_path / "b.pdf").write_bytes((tmp_path / "a.pdf").read_bytes())
    result = batch_pipeline.inventory_pdfs(tmp_path)
    assert len(result["papers"]) == 1
    assert len(result["papers"][0]["aliases"]) == 1


def test_shared_runtime_policy_and_local_credentials_preserve_behavior(tmp_path, monkeypatch):
    assert validate_profile({})["workers"] == 4
    assert ExtractionSettings().max_output_tokens == 16000 and ExtractionSettings().incomplete_retries == 1
    assert reasoning_status([], "medium")["status"] == "unverified"
    # A runaway retry sent at low effort is compared with low, not with the run's medium.
    runaway = [{"status": "received", "returned_reasoning": {"effort": "medium"}, "incomplete_retry": True, "retry_reasoning_effort": "low"},
               {"status": "received", "returned_reasoning": {"effort": "low"}, "requested_reasoning_effort": "low"}]
    assert reasoning_status(runaway, "medium")["status"] == "acknowledged"
    assert fatal_reason(runaway, "medium") is None
    assert reasoning_status([{"status": "received", "returned_reasoning": {"effort": "low"}}], "medium")["status"] == "conflict"
    assert fatal_reason([{"http_status": 401}], "medium") == "authentication_or_configuration_error"
    monkeypatch.setenv("NEBIUS_API_KEY", "inherited-fixture")
    (tmp_path / ".env.nebius.local").write_text("NEBIUS_API_KEY=local-fixture\n")
    import os
    with project_credential(tmp_path):
        assert os.environ["NEBIUS_API_KEY"] == "local-fixture"
    assert os.environ["NEBIUS_API_KEY"] == "inherited-fixture"
    (tmp_path / ".env.nebius.local").write_text("NEBIUS_API_KEY=${NEBIUS_API_KEY}\n")
    with pytest.raises(ValueError):
        with project_credential(tmp_path):
            pytest.fail("Interpolation must never become a hosted credential")


def test_batch_preparation_freezes_fifteen_requests_offline(synthetic_source):
    project, pdf, report, _ = synthetic_source
    sources = {file_hash(pdf): {"report_dir": str(report)}}
    directory = project / "batch"
    protocol = batch_pipeline.prepare_batch(directory, project_root=project, sources=sources, parser=LocalParser())
    assert len(list((directory / "prepared").glob("*/*.json"))) == 15
    assert protocol["settings"]["max_output_tokens"] == 16000 and protocol["settings"]["incomplete_retries"] == 1
    assert protocol["profile"]["packet_policy"] == "lean-packets-v1.1"
    assert protocol["profile"]["workers"] == protocol["profile"]["routing_workers"] == 4
    assert all("Golden Dataset" not in path for path in protocol["source_files"])
    assert batch_pipeline.verify_batch(directory) == protocol
    with pytest.raises(ValueError, match="readiness"):
        batch_pipeline.verify_batch(directory, execution=True)
    with pytest.raises(ValueError, match="--live"):
        batch_pipeline.run_batch(directory)
    with pytest.raises(FileExistsError):
        batch_pipeline.prepare_batch(directory, project_root=project, sources=sources, parser=LocalParser())


def test_runtime_dependency_manifest_contains_only_required_existing_files():
    from config import PROJECT_ROOT
    from pipeline.runtime_files import runtime_files
    paths = runtime_files(PROJECT_ROOT)
    assert paths and len(paths) == len(set(paths))
    assert all(path.is_file() for path in paths)
    assert all(not any(part in {"Input", "Output", "Golden Dataset", "reviews"} for part in path.relative_to(PROJECT_ROOT).parts)
               for path in paths)
    names = {path.name for path in paths}
    assert {"runtime_policy.py", "credentials.py", "response_recovery.py", "field_catalog.json", "extraction_layout.xlsx", "report.html", "report.css", "report.js"} <= names
    assert not {"jev_pilot.py", "programme_runtime.py", "programme_full_replay.py", "output_budget_screen.py"} & names


def test_full_runtime_accepts_production_lean_packets(synthetic_source):
    # Regression: lean packets record their per-category threshold, not the .20 profile fallback.
    from pipeline.programme_routing import lean_policy
    project, pdf, report, routes = synthetic_source
    lean = {}
    for category, route in routes.items():
        policy = lean_policy(category)
        lean[category] = {**route, "threshold": policy["threshold"], "packet_policy": policy}
    lean["other"] = {**routes["other"], "threshold": .20,
                     "packet_policy": {**lean_policy("other"), "mode": "fallback_safeguards"}}
    protocol = runtime.prepare_full_run(project / "lean", report_dir=report, source_pdf=pdf,
                                        packets=lean, project_root=project)
    assert protocol["nominal_llm_calls"] == 15
    bad = {**lean, "study_characteristics": {**lean["study_characteristics"], "threshold": .20}}
    with pytest.raises(ValueError, match="threshold"):
        runtime.prepare_full_run(project / "bad", report_dir=report, source_pdf=pdf,
                                 packets=bad, project_root=project)
    drifted = {**lean, "control_group": {**lean["control_group"],
               "packet_policy": {**lean_policy("control_group"), "threshold": .9}}}
    with pytest.raises(ValueError, match="policy"):
        runtime.prepare_full_run(project / "drift", report_dir=report, source_pdf=pdf,
                                 packets=drifted, project_root=project)


class RunawayClient(FictionalClient):
    """Every attempt comes back capped at max_output_tokens with no visible answer."""

    def create(self, **request):
        self.calls.append(request)
        return {"id": f"runaway-{self.category}-{len(self.calls)}", "status": "incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
                "model": request["model"], "reasoning": request["reasoning"],
                "usage": {"input_tokens": 100, "output_tokens": 16000,
                          "input_tokens_details": {"cached_tokens": 0},
                          "output_tokens_details": {"reasoning_tokens": 16000}},
                "output": []}


def test_a_category_that_never_answers_is_unresolved_blank_and_flagged(synthetic_source):
    project, pdf, report, routes = synthetic_source
    category = "meditation_group"
    directory = project / "runaway"
    runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf,
                             packets={category: routes[category]}, categories=[category], project_root=project)
    client = RunawayClient(category)
    result = runtime.run_full_prepared(directory, clients={category: client})
    row = result["categories"][category]
    assert len(client.calls) == 2 and client.calls[1]["reasoning"]["effort"] == "low"
    assert row["status"] == "failed" and row["unresolved"] is True and not row["values"]
    assert runtime.unresolved_category(row)
    flagged = [f for f in row["findings"] if f["code"] == "unresolved_category"]
    assert sorted(f["field"] for f in flagged) == sorted(REGISTRY[category].model_keys)
    assert "resume" in flagged[0]["message"] and "not a missing-information marker" in flagged[0]["message"]
    assert [f["field"] for f in result["issues"] if f["code"] == "unresolved_category"] == [f["field"] for f in flagged]
    saved = json.loads((directory / "categories" / category / "result.json").read_text())
    assert saved["unresolved"] is True and len(saved["findings"]) == len(row["findings"])
    assert not (directory / "extraction.json").exists() and (directory / "extraction.incomplete.json").exists()
    # A transport failure is not unresolved: its request may have been charged.
    assert not runtime.unresolved_category({**row, "attempts": [{"status": "transport_error"}, {"status": "received"}]})


def test_resume_scope_carries_the_comparator_prerequisites():
    from pipeline.full_routed_extraction import run_full_routed_extraction
    assert batch_pipeline.resume_scope(["meditation_group"]) == ["meditation_group"]
    scope = batch_pipeline.resume_scope(["comparator_group_2"])
    assert set(scope) == {"comparator_group_1", "comparator_condition", "comparator_group_2"}
    assert scope == [c for c in REGISTRY if c in scope]  # registry order, as every protocol scope
    with pytest.raises(ValueError, match="comparator group 1"):
        run_full_routed_extraction(report_dir="report", source_pdf="Input/paper.pdf", categories=["comparator_group_2"])
    with pytest.raises(ValueError, match="scope"):
        run_full_routed_extraction(report_dir="report", source_pdf="Input/paper.pdf", categories=["meditation_group", "unknown"])


def _ready_batch(project, pdf, report, *, nominal_bound=None):
    directory = project / "batch"
    protocol = batch_pipeline.prepare_batch(directory, project_root=project,
                                            sources={file_hash(pdf): {"report_dir": str(report)}}, parser=LocalParser())
    if nominal_bound is not None:
        protocol["nominal_llm_calls_maximum"] = nominal_bound
        batch_pipeline._seal(directory / "protocol.json", protocol)
    review = json.loads((directory / "source-readiness-template.json").read_text())
    review["protocol_sha256"] = file_hash(directory / "protocol.json")
    for row in review["papers"]:
        row.update(status="ready", table_pages_checked=True, images_checked=True, reviewer="test")
    (directory / "source-readiness.json").write_text(json.dumps(review))
    return directory, protocol


def _runner(routes, clients_for, seen):
    """Stands in for run_full_routed_extraction: no routing, frozen requests from the fixture packets."""
    from pipeline.storage import atomic_json

    def run(*, report_dir, source_pdf, project_root, output_dir, live, max_workers, routing_workers,
            pricing_snapshot, jev_pricing, transport_policy, categories=None, model=None):
        seen.append(categories)
        scope = list(REGISTRY) if categories is None else list(categories)
        directory = Path(output_dir)
        directory.mkdir(parents=True)
        protocol = runtime.prepare_full_run(directory / "extraction", report_dir=report_dir, source_pdf=source_pdf,
            packets={c: routes[c] for c in scope}, categories=scope, project_root=project_root,
            pricing_snapshot=pricing_snapshot, transport_policy=transport_policy,
            profile={"model": model} if model is not None else None)
        result = runtime.run_full_prepared(directory / "extraction", clients={c: clients_for(c) for c in scope})
        summary = {"status": result["status"], "fatal_stop_reason": result.get("fatal_stop_reason"),
                   "run_id": protocol["run_id"], "categories": result["categories"]}
        atomic_json(directory / "run.json", summary)
        return directory, summary
    return run


def test_batch_resume_reruns_only_the_unresolved_categories(synthetic_source):
    project, pdf, report, routes = synthetic_source
    directory, protocol = _ready_batch(project, pdf, report, nominal_bound=16)
    job = protocol["jobs"][0]
    seen = []
    first = _runner(routes, lambda c: RunawayClient(c) if c == "meditation_group" else FictionalClient(c), seen)
    delivered = batch_pipeline.run_batch(directory, runner=first)
    paper = delivered["papers"][0]
    assert seen == [None] and paper["status"] == "partial" and paper["available_model_fields"] == 66
    assert paper["unresolved_categories"] == ["meditation_group"] and paper["resume_passes"] == []
    assert paper["review_flags"]["unresolved_category"] == 4 and "meditation_group" not in paper["values"]
    assert "unresolved_category x4" in (directory / "report.md").read_text()
    # Resume: one pass over that category alone, from a new directory under the paper's.
    second = _runner(routes, FictionalClient, seen)
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=second)
    paper = delivered["papers"][0]
    assert seen[1] == ["meditation_group"]
    pass_dir = Path(job["directory"]) / "resume/pass-2"
    assert paper["resume_passes"] == [str(pass_dir)] and (pass_dir / "extraction/extraction.json").exists()
    assert paper["unresolved_categories"] == [] and paper["available_model_fields"] == 70 and paper["status"] == "extracted"
    assert paper["values"]["meditation_group"]["participant_n"] == "N/R"
    record = next(c for c in paper["categories"] if c["category"] == "meditation_group")
    assert record["resume_pass"] == 2 and record["attempts"] == 3 and record["unresolved"] is False
    assert paper["nominal_llm_calls"] == 16 and paper["transport_attempts"] == 17
    assert "unresolved_category" not in paper["review_flags"]
    assert (directory / "checkpoints" / (job["id"] + ".pass-2.started.json")).exists()
    assert (directory / "checkpoints" / (job["id"] + ".pass-2.finished.json")).exists()
    sealed = json.loads((directory / "records" / (job["id"] + ".json")).read_text())
    assert sealed["resume_passes"] == paper["resume_passes"]
    # Nothing left to resume: the runner is not called, and the sealed record is reused.
    def never(**kwargs):
        pytest.fail("A resolved paper must not be re-run")
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=never)
    assert delivered["papers"][0]["available_model_fields"] == 70
    workbook = load_workbook(directory / "extracted_studies.xlsx")
    assert "unresolved_category" not in "".join(str(c.value) for row in workbook["Run status"].iter_rows() for c in row)


def test_batch_run_only_schedules_the_named_paper_and_categories(synthetic_source):
    """A targeted check (2026-11-03): re-run just the calls a rule change was meant to fix."""
    project, pdf, report, routes = synthetic_source
    directory, protocol = _ready_batch(project, pdf, report)
    job = protocol["jobs"][0]
    assert batch_pipeline.parse_only([job["paper"][:4] + "=meditation_group,comparator_group_2", "other"]) == {
        job["paper"][:4]: ["meditation_group", "comparator_group_2"], "other": None}
    with pytest.raises(ValueError, match="exactly one"):
        batch_pipeline.only_targets(protocol, {"no such paper": None})
    with pytest.raises(ValueError, match="unknown categories"):
        batch_pipeline.only_targets(protocol, {job["paper"]: ["not_a_category"]})
    # Comparator group 2 brings its prerequisites, as a resume pass does.
    assert set(batch_pipeline.only_targets(protocol, {job["doc_id"][:8]: ["comparator_group_2"]})[job["id"]]) == {
        "comparator_group_2", *runtime.GATE_PREREQUISITES}
    with pytest.raises(ValueError, match="--only is for run"):
        batch_pipeline.run_batch(directory, resume=True, runner=lambda **kw: None, only={job["paper"]: None})
    seen = []
    delivered = batch_pipeline.run_batch(directory, runner=_runner(routes, FictionalClient, seen),
                                         only={job["paper"][:6].upper(): ["meditation_group"]})
    paper = delivered["papers"][0]
    assert seen == [["meditation_group"]]
    assert paper["status"] == "partial" and "meditation_group" in paper["values"] and paper["unresolved_categories"] == []
    statuses = {c["category"]: c["status"] for c in paper["categories"]}
    assert statuses["meditation_group"] == "attempted" and statuses["other"] == "unattempted"
    assert (directory / "checkpoints" / (job["id"] + ".finished.json")).exists()
    # The batch has started; a second run is refused, and resume finds nothing unresolved to do.
    with pytest.raises(FileExistsError):
        batch_pipeline.run_batch(directory, runner=_runner(routes, FictionalClient, seen))
    batch_pipeline.run_batch(directory, resume=True, runner=_runner(routes, FictionalClient, seen))
    assert seen == [["meditation_group"]]


def test_batch_resume_gives_an_unresolved_category_one_pass_only(synthetic_source):
    project, pdf, report, routes = synthetic_source
    directory, protocol = _ready_batch(project, pdf, report, nominal_bound=16)
    seen = []
    runaway = _runner(routes, lambda c: RunawayClient(c) if c == "meditation_group" else FictionalClient(c), seen)
    batch_pipeline.run_batch(directory, runner=runaway)
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=runaway)
    paper = delivered["papers"][0]
    assert seen == [None, ["meditation_group"]]
    assert paper["unresolved_categories"] == ["meditation_group"] and len(paper["resume_passes"]) == 1
    assert paper["review_flags"]["unresolved_category"] == 4 and paper["transport_attempts"] == 18
    record = next(c for c in paper["categories"] if c["category"] == "meditation_group")
    assert record["resume_pass"] == 2 and record["unresolved"] is True
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=runaway)
    assert seen == [None, ["meditation_group"]]  # no third pass
    assert delivered["papers"][0]["unresolved_categories"] == ["meditation_group"]
