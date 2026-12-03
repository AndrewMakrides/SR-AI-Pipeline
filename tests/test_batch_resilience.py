"""Batch runs survive crashes, stale state and partial writes without losing sealed work."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter

from main import process_pdf
from pipeline import batch_pipeline
from pipeline.extraction import load_source
from pipeline.extraction_sections import assemble_packet, split_sections
from pipeline.full_schema_registry import REGISTRY
from pipeline.runtime_policy import CredentialError, FrozenIntegrityError, fatal_reason, stop_reason_for
from pipeline.storage import digest, file_hash
from tests.test_portable_runtime import FictionalClient, RunawayClient, _runner, synthetic_source  # noqa: F401
from tests.test_processing import LocalParser


# Fixtures shared by every resilience test: a batch of several distinct papers, each with its own runner.

class _Runners(dict):
    """Per-paper runners keyed by paper name, with each paper's routes beside them (``runners.routes[name]``)."""

    def __init__(self):
        super().__init__()
        self.routes, self.seen = {}, []


def _routes(report, pdf, project):
    """Every section of the paper's own markdown as one packet for every category (as ``synthetic_source``)."""
    markdown, _, _ = load_source(report, pdf, project)
    sections = split_sections(markdown)
    packet = assemble_packet(sections, [section["id"] for section in sections])
    return {category: {"category": category, "status": "completed", "threshold": .20, "packet": deepcopy(packet)}
            for category in REGISTRY}


@pytest.fixture
def multi_batch(tmp_path, monkeypatch):
    """``multi_batch(names) -> (directory, protocol, runners)``: a prepared, readiness-complete batch of one paper per name."""
    def build(names, **prepare_options):
        project = tmp_path / "project"
        (project / "Input").mkdir(parents=True, exist_ok=True)
        runners, sources = _Runners(), {}
        for number, name in enumerate(names):
            pdf = project / "Input" / (name + ".pdf")
            writer = PdfWriter()
            writer.add_blank_page(width=300 + 10 * number, height=400)   # distinct bytes per paper
            writer.write(pdf)
            report = process_pdf(str(pdf), project_root=project, parser=LocalParser()).report_path.parent
            sources[file_hash(pdf)] = {"report_dir": str(report)}
            runners.routes[name] = _routes(report, pdf, project)
            runners[name] = _runner(runners.routes[name], FictionalClient, runners.seen)
        directory = project / "batch"
        protocol = batch_pipeline.prepare_batch(directory, project_root=project, sources=sources, parser=LocalParser(),
                                                **prepare_options)
        review = json.loads((directory / "source-readiness-template.json").read_text())
        for row in review["papers"]:
            row.update(status="ready", table_pages_checked=True, images_checked=True, reviewer="test")
        (directory / "source-readiness.json").write_text(json.dumps(review))
        return directory, protocol, runners
    return build


def dispatch(runners):
    """A runner that hands each paper to ``runners[name]`` by the stem of its source PDF."""
    def run(**kwargs):
        return runners[Path(kwargs["source_pdf"]).stem](**kwargs)
    return run


def job(protocol, name):
    return next(j for j in protocol["jobs"] if j["paper"] == name)


def job_id(protocol, name):
    return job(protocol, name)["id"]


def wrap(runner, *, before=None, after=None):
    """The runner with a callable run before it and one after it."""
    def run(**kwargs):
        if before is not None:
            before()
        result = runner(**kwargs)
        if after is not None:
            after()
        return result
    return run


def _raising(error):
    def run(**kwargs):
        raise error
    return run


# Task 1: the record seal.

def test_seal_is_one_atomic_file_and_legacy_sidecar_still_reads(tmp_path):
    path = tmp_path / "r.json"
    batch_pipeline._seal(path, {"paper": "A"})
    saved = json.loads(path.read_text())
    assert saved["record_sha256"] == digest({"paper": "A"})
    (path.with_suffix(".sha256")).unlink()          # crash before the sidecar
    assert batch_pipeline._sealed(path) == {"paper": "A"}
    legacy = tmp_path / "old.json"
    legacy.write_text(json.dumps({"paper": "B"}))   # pre-v1.2 record: sidecar only
    legacy.with_suffix(".sha256").write_text(file_hash(legacy) + "\n")
    assert batch_pipeline._sealed(legacy)["paper"] == "B"
    legacy.write_text(json.dumps({"paper": "C"}))
    with pytest.raises(ValueError):
        batch_pipeline._sealed(legacy)


def test_a_wrong_embedded_digest_fails_even_when_the_sidecar_matches(tmp_path):
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"paper": "A", "record_sha256": digest({"paper": "B"})}))
    path.with_suffix(".sha256").write_text(file_hash(path) + "\n")
    with pytest.raises(ValueError):
        batch_pipeline._sealed(path)


def test_a_legacy_record_replaced_mid_read_is_not_returned_as_verified(tmp_path, monkeypatch):
    legacy = tmp_path / "old.json"
    legacy.write_text(json.dumps({"paper": "A"}))
    legacy.with_suffix(".sha256").write_text(file_hash(legacy) + "\n")
    parse = batch_pipeline.strict_json
    def replace_then_parse(text):
        # Another writer lands record B and B's sidecar after the reader took its snapshot of A.
        legacy.write_text(json.dumps({"paper": "B"}))
        legacy.with_suffix(".sha256").write_text(file_hash(legacy) + "\n")
        return parse(text)
    monkeypatch.setattr(batch_pipeline, "strict_json", replace_then_parse)
    with pytest.raises(ValueError):
        batch_pipeline._sealed(legacy)


# Task 2: one stop policy; a local error fails the paper, not the batch.

def test_stop_policy_classifies_only_the_four_stop_causes():
    assert stop_reason_for(CredentialError("x")) == "authentication_or_configuration_error"
    assert stop_reason_for(FrozenIntegrityError("x")) == "frozen_integrity_error"
    assert stop_reason_for(ValueError("ordinary local error")) is None
    assert stop_reason_for(attempts=[{"status": "transport_error", "http_status": 429}]) is None
    assert stop_reason_for(attempts=[{"status": "transport_error", "http_status": 429,
                                      "provider_code": "insufficient_quota"}]) == "quota_exhausted"
    assert stop_reason_for(attempts=[{"status": "transport_error", "http_status": 400}]) is None
    assert stop_reason_for(attempts=[{"status": "transport_error", "http_status": 401}]) == "authentication_or_configuration_error"
    assert stop_reason_for(attempts=[{"status": "transport_error", "http_status": 413}]) == "request_limit_exceeded"
    assert fatal_reason([], "medium", local_error=True) is None


def test_a_local_error_in_one_paper_lets_the_next_paper_run(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B", "C"])
    runners["B"] = _raising(RuntimeError("boom"))
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    statuses = {p["paper"]: p["status"] for p in delivered["papers"]}
    assert statuses == {"A": "extracted", "B": "failed", "C": "extracted"}
    assert not (directory / "STOP.json").exists()
    finished = json.loads((directory / "checkpoints" / (job_id(protocol, "B") + ".finished.json")).read_text())
    assert finished["disposition"]["cause"] == "local processing error" and finished["disposition"]["error_type"] == "RuntimeError"
    assert finished["disposition"]["stage"] == "extracting answers"
    failed = next(p for p in delivered["papers"] if p["paper"] == "B")
    assert failed["fatal_stop_reason"] is None and failed["transport_attempts"] == 0
    events = [json.loads(line) for line in (directory / "batch.jsonl").read_text().splitlines()]
    assert [e["paper"] for e in events if e["event"] == "paper_started"] == ["A", "B", "C"]
    failure = next(e for e in events if e["event"] == "paper_failed")
    assert failure["paper"] == "B" and failure["cause"] == "local processing error"
    assert "boom" not in (directory / "batch.jsonl").read_text()   # only the type, never the message


def test_a_credential_failure_stops_before_the_next_paper(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B", "C"])
    runners["B"] = _raising(CredentialError("rejected"))
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    stop = json.loads((directory / "STOP.json").read_text())
    assert stop["reason"] == "authentication_or_configuration_error" and stop["paper"] == "B"
    assert "rejected" not in json.dumps(stop)
    assert {p["paper"]: p["status"] for p in delivered["papers"]} == {"A": "extracted", "B": "failed", "C": "unattempted"}
    finished = json.loads((directory / "checkpoints" / (job_id(protocol, "B") + ".finished.json")).read_text())
    assert finished["disposition"]["cause"] == "credentials rejected"
    events = [json.loads(line) for line in (directory / "batch.jsonl").read_text().splitlines()]
    assert [e["reason"] for e in events if e["event"] == "batch_stopped"] == ["authentication_or_configuration_error"]
    with pytest.raises(RuntimeError):
        batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))


def test_a_frozen_integrity_error_stops_the_batch_and_a_legacy_stop_still_binds(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B"])
    runners["A"] = _raising(FrozenIntegrityError("changed"))
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert json.loads((directory / "STOP.json").read_text())["reason"] == "frozen_integrity_error"
    assert {p["paper"]: p["status"] for p in delivered["papers"]} == {"A": "failed", "B": "unattempted"}
    # A record written by the previous protocol version still binds through its legacy reason.
    from pipeline.runtime_policy import STOP_REASONS
    assert "frozen_integrity_or_local_configuration_error" in STOP_REASONS
    assert batch_pipeline._recovered_fatal(Path(directory) / "absent", {"fatal_stop_reason": "not_a_stop_reason"}, {}, {}, [], []) is None
    assert batch_pipeline._recovered_fatal(Path(directory) / "absent", {"fatal_stop_reason": "frozen_integrity_or_local_configuration_error"},
                                           {}, {}, [], []) == "frozen_integrity_or_local_configuration_error"


def test_verify_batch_reads_a_previous_protocol_version_offline_only(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(["A"])
    monkeypatch.setattr(batch_pipeline, "VERSION", "batch-extraction-v1.3-fictional")
    with pytest.raises(ValueError, match="Unsupported"):
        batch_pipeline.verify_batch(directory, execution=True)
    monkeypatch.setattr(batch_pipeline, "VERSION", "batch-extraction-v1.3")
    assert batch_pipeline.verify_batch(directory)["version"] == "batch-extraction-v1.3"
    sealed = batch_pipeline._sealed(directory / "protocol.json")
    batch_pipeline._seal(directory / "protocol.json", {**sealed, "version": "batch-extraction-v1.1"})
    assert batch_pipeline.verify_batch(directory)["version"] == "batch-extraction-v1.1"
    with pytest.raises(ValueError, match="Unsupported"):
        batch_pipeline.verify_batch(directory, execution=True)
    monkeypatch.setattr(batch_pipeline, "_project_credential", lambda *args: pytest.fail("requested credentials"))
    for provider in ({"client": object()}, {"live": True}):
        with pytest.raises(ValueError, match="Unsupported"):
            batch_pipeline.eligibility_batch(directory, force=True, **provider)


class TimeoutClient(FictionalClient):
    def create(self, **request):
        import httpx
        import openai
        self.calls.append(request)
        raise openai.APITimeoutError(request=httpx.Request("POST", "https://offline.invalid"))


class DieAtSeal(BaseException):
    pass


def arm_seal_crash(monkeypatch):
    """Crash the next seal after its atomic record, before its compatibility sidecar."""
    original = batch_pipeline._seal
    def seal(path, record):
        monkeypatch.setattr(batch_pipeline, "_seal", original)
        write = batch_pipeline.atomic_text
        def interrupted(sidecar, text):
            if Path(sidecar) == Path(path).with_suffix(".sha256"):
                raise DieAtSeal()
            return write(sidecar, text)
        with monkeypatch.context() as context:
            context.setattr(batch_pipeline, "atomic_text", interrupted)
            return original(path, record)
    monkeypatch.setattr(batch_pipeline, "_seal", seal)


@pytest.mark.parametrize("status,code,expected", [(429, None, None),
    (429, "insufficient_quota", "quota_exhausted"),
    (401, None, "authentication_or_configuration_error")])
@pytest.mark.parametrize("interrupted", [False, True])
def test_cold_jev_real_http_acquisition_preserves_stop_evidence(tmp_path, monkeypatch, status, code, expected, interrupted):
    from urllib.error import HTTPError
    from io import BytesIO
    from pipeline import classification, programme_routing as routing
    from pipeline.full_routed_extraction import _routing_fatal
    from tests.test_programme_routing_core import fixture_source, PRICING
    prepared = routing.prepare_routing(*fixture_source(tmp_path))
    class Opener:
        def open(self, *args, **kwargs):
            raise HTTPError("https://offline.invalid", status, "error", {},
                BytesIO(json.dumps({"error": {"code": code, "message": "SENTINEL-JEV"}}).encode()))
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "fictional")
    monkeypatch.setattr(classification, "build_opener", lambda *a: Opener())
    if interrupted:
        def interrupt(path, text):
            assert path.name == "response.raw.txt"
            raise DieAtSeal()
        monkeypatch.setattr(routing, "atomic_text", interrupt)
        with pytest.raises(DieAtSeal):
            routing.acquire_scores(prepared, tmp_path / "scores", live=True, pricing=PRICING)
        category = prepared["category"]
        job = {"routing_request_sha256": {category: prepared["request_sha256"]}}
        attempts, _ = batch_pipeline._recover_routing(tmp_path / "scores", job, category)
        record = {"attempts": attempts}
    else:
        record = routing.acquire_scores(prepared, tmp_path / "scores", live=True, pricing=PRICING)
    assert _routing_fatal(record) == expected
    assert record["attempts"][0]["http_status"] == status
    assert record["attempts"][0].get("provider_code") == code
    assert "SENTINEL" not in json.dumps(record.get("failure"))


def test_cold_jev_missing_key_is_typed(tmp_path, monkeypatch):
    from pipeline import programme_routing as routing
    from pipeline.full_routed_extraction import _routing_fatal
    from tests.test_programme_routing_core import fixture_source
    prepared = routing.prepare_routing(*fixture_source(tmp_path))
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    record = routing.acquire_scores(prepared, tmp_path / "scores", live=True)
    assert record["failure"]["type"] == "CredentialError"
    assert _routing_fatal(record) == "authentication_or_configuration_error"


@pytest.mark.parametrize("generation", [1, 2])
def test_resume_scans_later_targeted_paper_before_dispatch_even_before_stop(multi_batch, monkeypatch, generation):
    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    if generation == 2:
        runners["Bravo"] = _runner(runners.routes["Bravo"],
            lambda c: RunawayClient(c) if c == "meditation_group" else FictionalClient(c), [])
    batch_pipeline.run_batch(directory, runner=dispatch(runners), only={"Bravo": ["meditation_group"]})
    bravo = job(protocol, "Bravo")
    # A fatal checkpoint can land before STOP or before any run directory exists.
    checkpoint = directory / "checkpoints" / (bravo["id"] + (".pass-2" if generation == 2 else "") + ".finished.json")
    batch_pipeline.atomic_json(checkpoint, {"fatal_stop_reason": "quota_exhausted",
        "run_directory": str(Path(bravo["directory"]) / "resume/pass-2" if generation == 2 else bravo["directory"])})
    seen = []
    def forbidden(**kw):
        seen.append(kw)
        raise AssertionError("dispatch before durable stop scan")
    report = batch_pipeline.run_batch(directory, resume=True, runner=forbidden)
    assert not seen
    assert report["stop"]["reason"] == "quota_exhausted"
    assert next(p for p in report["papers"] if p["paper"] == "Alpha")["status"] == "unattempted"


@pytest.mark.parametrize("status,code,expected", [(401, None, "authentication_or_configuration_error"),
    (429, "insufficient_quota", "quota_exhausted"), (429, None, None)])
def test_eligibility_replay_classifies_recorded_attempts_before_advancing(multi_batch, monkeypatch, status, code, expected):
    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    import httpx
    import openai
    class Client:
        responses = None
        calls = 0
        def __init__(self):
            self.responses = self
        def create(self, **kw):
            self.calls += 1
            response = httpx.Response(status, request=httpx.Request("POST", "https://offline.invalid"))
            raise openai.APIStatusError("SENTINEL-ELIGIBILITY", response=response, body={"code": code})
    client = Client()
    # Avoid time backoff while still using eligibility -> extraction._request.
    from pipeline import eligibility
    original = eligibility.judge
    monkeypatch.setattr(eligibility, "judge", lambda *a, **kw: original(*a, **{**kw, "sleep": lambda _: None}))
    batch_pipeline.eligibility_batch(directory, client=client, force=True)
    stop = batch_pipeline._read(directory / "STOP.json")
    assert (stop or {}).get("reason") == expected
    assert client.calls == (1 if expected else 6)


def test_report_projects_legacy_nested_diagnostics_without_altering_seal(multi_batch):
    directory, protocol, runners = multi_batch(["Alpha"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    path = directory / "records" / (job_id(protocol, "Alpha") + ".json")
    record = batch_pipeline._sealed(path)
    attempt = record["attempts"]["extraction"][0]
    attempt.update(rate_limits={"retry-after": "SENTINEL-HEADER"},
        failure={"type": "RuntimeError", "message": "SENTINEL-JEV"},
        provider_metadata={"nested": {"message": "SENTINEL-NESTED"}})
    record["eligibility"]["judgement"]["failure"] = {"type": "RuntimeError", "message": "SENTINEL-OLD"}
    expected_usage = deepcopy(attempt["usage"])
    attempt["usage"]["output_tokens_details"]["provider_debug"] = "SENTINEL-USAGE"
    record["categories"][0]["returned_reasoning"] = [{"effort": "medium", "summary": "SENTINEL-REASONING"}]
    batch_pipeline._seal(path, record)
    before = path.read_bytes()
    report = batch_pipeline.export_batch(directory, report_only=True)
    assert "SENTINEL" not in json.dumps(report)
    assert "SENTINEL" not in (directory / "report.json").read_text()
    assert path.read_bytes() == before
    assert report["papers"][0]["values"] == record["values"]
    assert report["papers"][0]["attempts"]["extraction"][0]["usage"] == expected_usage


@pytest.mark.parametrize("damage", ["missing", "malformed", "mismatch"])
def test_routing_cache_verification_normalizes_frozen_damage(tmp_path, damage):
    from pipeline import programme_routing as routing, full_routing_cache as cache
    from tests.test_programme_routing_core import fixture_source
    prepared = routing.prepare_routing(*fixture_source(tmp_path))
    cache_dir = tmp_path / "cache"
    entry = cache_dir / cache.cache_key(prepared)
    entry.mkdir(parents=True)
    if damage != "missing":
        (entry / "cache.json").write_text("not json" if damage == "malformed" else "{}")
    with pytest.raises(FrozenIntegrityError):
        cache.acquire_cached_scores(prepared, tmp_path / "acquire", cache_dir=cache_dir)


def test_missing_frozen_prepared_file_is_integrity_at_batch_boundary(multi_batch):
    directory, protocol, runners = multi_batch(["Alpha"])
    Path(next(iter(protocol["prepared_files"]))).unlink()
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert not runners.seen


@pytest.mark.parametrize("returned,expected", [("low", None), ("high", "reasoning_configuration_conflict")])
def test_response_two_recovery_uses_persisted_retry_effort(tmp_path, returned, expected):
    from pipeline.response_recovery import _attempts
    from pipeline.storage import atomic_json
    atomic_json(tmp_path / "request.json", {"reasoning": {"effort": "medium"}})
    atomic_json(tmp_path / "attempts.json", [{"attempt": 1, "status": "received",
        "returned_reasoning": {"effort": "medium"}, "retry_reasoning_effort": "low", "incomplete_retry": True}])
    atomic_json(tmp_path / "response-2.json", {"reasoning": {"effort": returned}})
    attempts, _ = _attempts(tmp_path, None)
    assert attempts[1]["requested_reasoning_effort"] == "low"
    assert stop_reason_for(attempts=attempts) == expected


def test_legacy_eligibility_execution_is_gated_but_report_stays_available(multi_batch):
    directory, protocol, runners = multi_batch(["Alpha"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    batch_pipeline._seal(directory / "protocol.json", {**protocol, "version": "batch-extraction-v1.1"})
    with pytest.raises(ValueError, match="Unsupported"):
        batch_pipeline.eligibility_batch(directory, client=object())
    assert batch_pipeline.export_batch(directory, report_only=True)["papers"][0]["status"] == "extracted"
    workbook = directory / "extracted_studies.xlsx"
    workbook.unlink()
    assert batch_pipeline.export_batch(directory)["papers"][0]["status"] == "extracted"
    assert workbook.is_file()


@pytest.mark.parametrize("generation", [1, 2])
def test_resume_recovers_fatal_attempts_before_stop_and_after_old_seal(multi_batch, generation):
    import httpx
    import openai
    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    bravo = job(protocol, "Bravo")
    class Rejected(FictionalClient):
        def create(self, **kw):
            response = httpx.Response(401, request=httpx.Request("POST", "https://offline.invalid"))
            raise openai.AuthenticationError("fictional", response=response, body=None)
    if generation == 1:
        runners["Bravo"] = wrap(_runner(runners.routes["Bravo"], Rejected, []),
                                after=lambda: (_ for _ in ()).throw(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={"Bravo": ["meditation_group"]})
    else:
        runners["Bravo"] = _runner(runners.routes["Bravo"], RunawayClient, [])
        batch_pipeline.run_batch(directory, runner=dispatch(runners), only={"Bravo": ["meditation_group"]})
        target = Path(bravo["directory"]) / "resume/pass-2"
        batch_pipeline.atomic_json(directory / "checkpoints" / (bravo["id"] + ".pass-2.started.json"), {})
        _runner(runners.routes["Bravo"], Rejected, [])(report_dir=bravo["report_dir"],
            source_pdf=bravo["source_pdf"], project_root=Path(protocol["project_root"]), output_dir=target,
            live=False, max_workers=4, routing_workers=4, pricing_snapshot=protocol["pricing"]["extraction"],
            jev_pricing=protocol["pricing"]["jev"], transport_policy=batch_pipeline.TransportPolicy.from_dict(protocol["transport_policy"]),
            categories=["meditation_group"])
    assert not (directory / "STOP.json").exists()
    before = len(runners.seen)
    report = batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))
    assert len(runners.seen) == before
    assert report["stop"]["reason"] == "authentication_or_configuration_error"
    assert next(p for p in report["papers"] if p["paper"] == "Alpha")["status"] == "unattempted"
    if generation == 2:
        recovered = next(p for p in report["papers"] if p["paper"] == "Bravo")
        assert recovered["resume_passes"] == [str(target)]
        assert any(a.get("resume_pass") == 2 for a in recovered["attempts"]["extraction"])


@pytest.mark.parametrize("code,expected", [(None, "authentication_or_configuration_error"),
                                           ("insufficient_quota", "quota_exhausted")])
def test_normal_batch_stops_on_eligibility_before_dispatching_next_paper(multi_batch, monkeypatch, code, expected):
    import httpx
    import openai
    from pipeline import eligibility
    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    class Rejected:
        def __init__(self):
            self.responses = self
        def create(self, **kw):
            status = 429 if code else 401
            response = httpx.Response(status, request=httpx.Request("POST", "https://offline.invalid"))
            raise openai.APIStatusError("fictional", response=response, body={"code": code})
    client = Rejected()
    apply = batch_pipeline._apply_eligibility
    judge = eligibility.judge
    monkeypatch.setattr(eligibility, "judge", lambda *a, **kw: judge(*a, **{**kw, "sleep": lambda _: None}))
    monkeypatch.setattr(batch_pipeline, "_apply_eligibility", lambda record, job, ignored, pricing, **kw:
        apply(record, job, client, pricing, **kw))
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert report["stop"]["reason"] == expected
    assert len(runners.seen) == 1
    assert next(p for p in report["papers"] if p["paper"] == "Bravo")["status"] == "unattempted"


def test_eligibility_crash_before_record_seal_recovers_fatal_attempts(multi_batch, monkeypatch):
    import httpx
    import openai
    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    from tests.test_eligibility import FakeClient
    batch_pipeline.eligibility_batch(directory, client=FakeClient(), force=True)
    target = directory / "records" / (job_id(protocol, "Alpha") + ".json")
    sealed_before_crash = batch_pipeline._sealed(target)
    class Rejected:
        def __init__(self):
            self.responses = self
        def create(self, **kw):
            response = httpx.Response(401, request=httpx.Request("POST", "https://offline.invalid"))
            raise openai.AuthenticationError("fictional", response=response, body=None)
    original = batch_pipeline._seal
    def interrupt(path, value):
        if Path(path).parent.name == "records":
            raise DieAtSeal()
        return original(path, value)
    monkeypatch.setattr(batch_pipeline, "_seal", interrupt)
    with pytest.raises(DieAtSeal):
        batch_pipeline.eligibility_batch(directory, client=Rejected(), force=True)
    monkeypatch.setattr(batch_pipeline, "_seal", original)
    assert batch_pipeline._sealed(target) == sealed_before_crash
    assert all(file_hash(Path(path)) == hash_value for path, hash_value
               in sealed_before_crash["response_artifacts"].items())
    assert not (directory / "STOP.json").exists()
    report = batch_pipeline.run_batch(directory, resume=True, runner=_raising(AssertionError("unexpected dispatch")))
    assert report["stop"]["reason"] == "authentication_or_configuration_error"
    alpha = next(p for p in report["papers"] if p["paper"] == "Alpha")
    assert alpha["attempts"]["eligibility"][-1]["http_status"] == 401
    assert alpha["cost"]["unpriced_attempts"] == 1


def test_shared_seal_crash_fixture_keeps_atomic_record_readable(tmp_path, monkeypatch):
    path = tmp_path / "sealed.json"
    arm_seal_crash(monkeypatch)
    with pytest.raises(DieAtSeal):
        batch_pipeline._seal(path, {"paper": "fictional"})
    assert not path.with_suffix(".sha256").exists()
    assert batch_pipeline._sealed(path) == {"paper": "fictional"}
    batch_pipeline._seal(path, {"paper": "next"})
    assert path.with_suffix(".sha256").exists()


@pytest.mark.parametrize("code,expected", [("insufficient_quota", "quota_exhausted"), ("rate_limit", None)])
def test_resume_classifies_interrupted_jev_error_body_before_dispatch(multi_batch, code, expected):
    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    bravo = job(protocol, "Bravo")
    category = "meditation_group"

    def interrupted(**kwargs):
        # Crash after response.json, with only the original attempt-start ledger on disk.
        route = Path(kwargs["output_dir"]) / "routing" / category
        request = batch_pipeline._read(directory / "prepared" / bravo["id"] / (category + ".json"))
        batch_pipeline.atomic_json(route / "request.json", request)
        batch_pipeline.atomic_json(route / "attempt.json", {"attempt": 1, "status": "started",
            "request_sha256": digest(request)})
        batch_pipeline.atomic_json(route / "pricing.json", protocol["pricing"]["jev"])
        batch_pipeline.atomic_json(route / "response.json", {"error": {"code": code}})
        raise DieAtSeal()

    runners["Bravo"] = interrupted
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners), only={"Bravo": [category]})
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners), resume=True)
    assert (report.get("stop") or {}).get("reason") == expected
    alpha = next(row for row in report["papers"] if row["paper"] == "Alpha")
    assert alpha["status"] == ("unattempted" if expected else "extracted")


def test_cost_diagnostic_is_private_on_delivery_and_reexport(multi_batch):
    class UnpricedTier(FictionalClient):
        def create(self, **request):
            return {**super().create(**request), "service_tier": "SENTINEL-provider-tier"}

    directory, protocol, runners = multi_batch(["Alpha"])
    runners["Alpha"] = _runner(runners.routes["Alpha"], UnpricedTier, [])
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners), only={"Alpha": ["meditation_group"]})
    record = batch_pipeline._sealed(directory / "records" / (job_id(protocol, "Alpha") + ".json"))
    estimate = record["attempts"]["extraction"][0]["cost_estimate"]
    assert "SENTINEL" in json.dumps(estimate["issues"])
    for report in (delivered, batch_pipeline.export_batch(directory, report_only=True)):
        assert "SENTINEL" not in json.dumps(report)
        attempt = report["papers"][0]["attempts"]["extraction"][0]
        assert attempt["cost_estimate"]["known_cost_usd"] == estimate["known_cost_usd"]
        assert report["papers"][0]["cost"]["unpriced_attempts"] == 1


def test_eligibility_replay_returns_recovered_stop_without_new_call(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(["Alpha"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    leaf = Path(job(protocol, "Alpha")["directory"]) / "eligibility"
    batch_pipeline.atomic_json(leaf / "attempts.json", [{"attempt": 1, "status": "transport_error", "http_status": 401}])
    monkeypatch.setattr(batch_pipeline, "_project_credential", lambda *_: pytest.fail("opened credential"))
    result = batch_pipeline.eligibility_batch(directory, live=True, force=True)
    assert result["stop"]["reason"] == "authentication_or_configuration_error"
    assert result["eligibility_replay"]["skipped"] == []
    delivered = json.loads((directory / "report.json").read_text())["papers"][0]
    assert [a["http_status"] for a in delivered["attempts"]["eligibility"]] == [401]

# Task 3: paper finalization and invocation-level delivery.
def test_whole_batch_work_happens_once_per_invocation(multi_batch, monkeypatch):
    from pipeline import excel_export
    directory, _, runners = multi_batch(list('ABCD'))
    counts = dict(verify_execution=0, deliver=0, export=0)
    def count(name, function):
        def counted(*args, **kwargs):
            counts[name] += kwargs.get('execution', False) if name == 'verify_execution' else 1
            return function(*args, **kwargs)
        return counted
    for module, attr, name in [(batch_pipeline, 'verify_batch', 'verify_execution'),
                               (batch_pipeline, '_deliver', 'deliver'),
                               (excel_export, 'export_workbook', 'export')]:
        monkeypatch.setattr(module, attr, count(name, getattr(module, attr)))
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert counts == dict(verify_execution=1, deliver=1, export=1)
    counts.update(verify_execution=0, deliver=0, export=0)
    batch_pipeline.run_batch(directory, resume=True, runner=_raising(AssertionError('no dispatch')))
    assert counts == dict(verify_execution=1, deliver=1, export=1)
    counts.update(verify_execution=0, deliver=0, export=0)
    batch_pipeline.export_batch(directory, report_only=True)
    assert counts == dict(verify_execution=0, deliver=1, export=0)


@pytest.mark.parametrize('kind', ['pdf', 'report', 'prepared'])
def test_editing_later_paper_input_stops_before_dispatch(multi_batch, kind):
    directory, protocol, runners = multi_batch(['A', 'B'])
    later = job(protocol, 'B')
    target = (Path(later['source_pdf']) if kind == 'pdf' else
              next(Path(later['report_dir']).glob('*.json')) if kind == 'report' else
              directory / 'prepared' / later['id'] / 'meditation_group.json')
    runners['A'] = wrap(runners['A'], after=lambda: target.write_bytes(b'changed'))
    runners['B'] = _raising(AssertionError('must not dispatch'))
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert report['papers'][0]['status'] == 'extracted'


@pytest.mark.parametrize('actual,bound', [('nominal_llm_calls', 'nominal_llm_calls_maximum'),
    ('transport_attempts', 'transport_attempts_maximum'), ('new_jev_calls', 'new_jev_calls_maximum')])
@pytest.mark.parametrize('recover', [False, True])
def test_every_call_bound_stops_before_later_dispatch(multi_batch, monkeypatch, actual, bound, recover):
    directory, protocol, runners = multi_batch(['A', 'B'])
    # Pin a deliberately small approved bound in the synthetic frozen protocol.
    protocol[bound] = 0
    batch_pipeline._seal(directory / 'protocol.json', protocol)
    review = batch_pipeline._read(directory / 'source-readiness.json')
    review['protocol_sha256'] = file_hash(directory / 'protocol.json')
    batch_pipeline.atomic_json(directory / 'source-readiness.json', review)
    calls = []
    for name in runners:
        runners[name] = _metered_runner(runners, name, calls)
    if recover:
        class Interrupted(BaseException):
            pass
        runners['B'] = wrap(runners['B'], after=_raising(Interrupted()))
        with pytest.raises(Interrupted):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'B': ['meditation_group']})
        report = batch_pipeline.run_batch(directory, resume=True, runner=_raising(AssertionError('no later dispatch')))
    else:
        runners['B'] = _raising(AssertionError('no later dispatch'))
        report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert report['totals'][actual] > protocol[bound]
    assert len([p for p in report['papers'] if p['status'] != 'unattempted']) == 1


def test_delivery_failure_is_repairable_without_stop(multi_batch, monkeypatch):
    from pipeline import excel_export
    directory, protocol, runners = multi_batch(['A', 'B'])
    original = excel_export.export_workbook
    def broken(*args, **kwargs):
        raise OSError('private sentinel')
    monkeypatch.setattr(excel_export, 'export_workbook', broken)
    with pytest.raises(OSError):
        batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert not (directory / 'STOP.json').exists()
    assert all((directory / 'checkpoints' / (job_id(protocol, n) + '.finished.json')).exists() for n in 'AB')
    events = (directory / 'batch.jsonl').read_text()
    assert 'delivery_failed' in events and 'private sentinel' not in events
    monkeypatch.setattr(excel_export, 'export_workbook', original)
    assert {p['status'] for p in batch_pipeline.export_batch(directory)['papers']} == {'extracted'}
    assert (directory / 'extracted_studies.xlsx').exists()


def test_scoped_rechecks_and_failure_finalization_precede_dispatch(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['A', 'B', 'C'])
    source_paths = {Path(j['source_pdf']).resolve() for j in protocol['jobs']}
    hashes = {p: 0 for p in source_paths}
    original = batch_pipeline.file_hash
    def hashed(path):
        resolved = Path(path).resolve()
        if resolved in hashes:
            hashes[resolved] += 1
        return original(path)
    monkeypatch.setattr(batch_pipeline, 'file_hash', hashed)
    runners['A'] = _raising(RuntimeError('local failure'))
    def before_b():
        saved = batch_pipeline._sealed(directory / 'records' / (job_id(protocol, 'A') + '.json'))
        assert saved['status'] == 'failed'
        # Whole-inventory check once, plus A and B's own checks before dispatch.
        assert hashes == {Path(j['source_pdf']).resolve(): (1 if j['paper'] == 'C' else 2)
                          for j in protocol['jobs']}
    runners['B'] = wrap(runners['B'], before=before_b)
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert [p['status'] for p in report['papers']] == ['failed', 'extracted', 'extracted']
    assert set(hashes.values()) == {2}


def test_a_genuine_stop_survives_a_simultaneous_bound_failure(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['A', 'B'])
    runners['A'] = _raising(CredentialError('private sentinel'))
    def exceeded(*args):
        raise FrozenIntegrityError('bound')
    monkeypatch.setattr(batch_pipeline, '_check_call_bounds', exceeded)
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert report['stop']['reason'] == 'authentication_or_configuration_error'
    assert report['papers'][1]['status'] == 'unattempted'


def test_safe_live_recovery_keeps_identity_and_eligibility_finalization(multi_batch, monkeypatch):
    from contextlib import nullcontext
    from pipeline import eligibility
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['A'])
    runners['A'] = wrap(runners['A'], after=_raising(DieAtSeal()))
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners))
    record_path = directory / 'records' / (job_id(protocol, 'A') + '.json')
    client = FakeClient()
    def credential(root):
        assert not record_path.exists()  # offline preflight must not seal away live checks
        return nullcontext()
    monkeypatch.setattr(batch_pipeline, '_project_credential', credential)
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: None)
    monkeypatch.setattr(eligibility, 'default_client', lambda: client)
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', _raising(AssertionError('no resubmission')))
    report = batch_pipeline.run_batch(directory, resume=True, live=True)
    assert len(client.calls) == 1
    row = report['papers'][0]
    assert row['transport_attempts'] == 15
    assert len(row['attempts']['eligibility']) == 1
    assert report['totals']['cost']['known_cost_usd'] == row['cost']['known_cost_usd']
    assert record_path.exists()

# Task 3 review regressions use production attempt acquisition and recovery.
def _approve_bounds(directory, protocol, **bounds):
    protocol.update(bounds)
    batch_pipeline._seal(directory / 'protocol.json', protocol)
    review = batch_pipeline._read(directory / 'source-readiness.json')
    review['protocol_sha256'] = file_hash(directory / 'protocol.json')
    batch_pipeline.atomic_json(directory / 'source-readiness.json', review)


def _metered_runner(runners, name, calls, *, runaway=False):
    from pipeline import programme_routing as routing
    def client(category):
        base = RunawayClient if runaway else FictionalClient
        class Counted(base):
            def create(self, **request):
                calls.append((name, 'extraction'))
                return super().create(**request)
        return Counted(category)
    extract = _runner(runners.routes[name], client, [])
    def run(**kw):
        category = 'meditation_group'
        markdown, _, source, images = batch_pipeline.runtime._source(kw['report_dir'], kw['source_pdf'], kw['project_root'])
        prepared = routing.prepare_routing(markdown, source, images, category=category,
                                          profile=dict(REGISTRY[category].jev_profile))
        class RouteClient:
            def evaluate(self, request, timeout):
                calls.append((name, 'routing'))
                raise TimeoutError('offline')
        result = extract(**{**kw, 'categories': [category]})
        routing.acquire_scores(prepared, Path(kw['output_dir']) / 'routing' / category,
                               client=RouteClient(), pricing=kw['jev_pricing'])
        return result
    return run


@pytest.mark.parametrize('bound', ['nominal_llm_calls_maximum', 'transport_attempts_maximum', 'new_jev_calls_maximum'])
def test_recovered_charlie_usage_survives_alpha_finalization(multi_batch, bound):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo', 'Charlie'])
    _approve_bounds(directory, protocol, **{bound: 1})
    calls = []
    for name in runners:
        runners[name] = _metered_runner(runners, name, calls)
    runners['Charlie'] = wrap(runners['Charlie'], after=_raising(DieAtSeal()))
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Charlie': ['meditation_group']})
    report = batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert calls == [('Charlie', 'extraction'), ('Charlie', 'routing'), ('Alpha', 'extraction'), ('Alpha', 'routing')]
    assert all(report['totals'][key] == 2 for key in ['nominal_llm_calls', 'transport_attempts', 'new_jev_calls'])


@pytest.mark.parametrize('recovered', [False, True])
def test_finalization_oserror_cannot_bypass_usage(multi_batch, monkeypatch, recovered):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    _approve_bounds(directory, protocol, nominal_llm_calls_maximum=0)
    calls = []
    runners['Alpha'] = _metered_runner(runners, 'Alpha', calls)
    if recovered:
        runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': ['meditation_group']})
    real = batch_pipeline._seal
    finalizing = False
    real_finalize = batch_pipeline._finalize_paper
    def finalize(*a, **kw):
        nonlocal finalizing
        finalizing = True
        try:
            return real_finalize(*a, **kw)
        finally:
            finalizing = False
    monkeypatch.setattr(batch_pipeline, '_finalize_paper', finalize)
    def transient(*a, **kw):
        if finalizing and Path(a[0]).parent.name == 'records':
            monkeypatch.setattr(batch_pipeline, '_seal', real)
            raise OSError('offline transient')
        return real(*a, **kw)
    monkeypatch.setattr(batch_pipeline, '_seal', transient)
    report = batch_pipeline.run_batch(directory, resume=recovered, runner=dispatch(runners))
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert report['totals']['nominal_llm_calls'] == 1
    assert calls == [('Alpha', 'extraction'), ('Alpha', 'routing')]


@pytest.mark.parametrize('interrupted', [False, True])
@pytest.mark.parametrize('live_like', [False, True])
def test_nominal_counts_each_pass_once_including_presealed_and_interrupted(multi_batch, monkeypatch, interrupted, live_like):
    directory, protocol, runners = multi_batch(['Alpha'])
    calls = []
    runners['Alpha'] = _runner(runners.routes['Alpha'], lambda c: RunawayClient(c), [])
    first = batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': ['meditation_group']})
    assert first['totals']['nominal_llm_calls'] == 1 and first['totals']['transport_attempts'] == 2
    runners['Alpha'] = _runner(runners.routes['Alpha'], FictionalClient, calls)
    if interrupted:
        runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
    def resume(runner):
        if not live_like:
            return batch_pipeline.run_batch(directory, resume=True, runner=runner)
        from contextlib import nullcontext
        from tests.test_eligibility import FakeClient
        monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
        monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: None)
        monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', FakeClient)
        monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', runner)
        return batch_pipeline.run_batch(directory, resume=True, live=True)
    if interrupted:
        with pytest.raises(DieAtSeal):
            resume(dispatch(runners))
        report = resume(_raising(AssertionError('resubmitted')))
    else:
        report = resume(dispatch(runners))
    assert report['totals']['nominal_llm_calls'] == 2
    assert report['totals']['transport_attempts'] == 3
    # Simulate a pre-repair seal with collapsed nominal counters; attempt ledgers win.
    target = directory / 'records' / (job_id(protocol, 'Alpha') + '.json')
    old = batch_pipeline._sealed(target)
    old['nominal_llm_calls'] = 1
    batch_pipeline._seal(target, old)
    assert batch_pipeline.export_batch(directory)['totals']['nominal_llm_calls'] == 2


@pytest.mark.parametrize('recovered', [False, True])
def test_lexical_prepared_membership_blocks_symlink_substitution(multi_batch, monkeypatch, recovered):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    bravo = job(protocol, 'Bravo')
    target = directory / 'prepared' / bravo['id'] / 'meditation_group.json'
    outside = directory / 'outside.json'
    outside.write_text('{}')
    def replace():
        target.unlink()
        target.symlink_to(outside)
    if recovered:
        runners['Bravo'] = wrap(runners['Bravo'], after=_raising(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Bravo': ['meditation_group']})
    runners['Alpha'] = wrap(runners['Alpha'], after=replace)
    runners['Bravo'] = _raising(AssertionError('Bravo dispatched'))
    identity_calls = []
    real_identity = batch_pipeline._resolve_identity
    def identity(j, *a):
        if j['paper'] == 'Bravo' and target.is_symlink() and a[-1] is not None:
            identity_calls.append(j['paper'])
        return real_identity(j, *a)
    monkeypatch.setattr(batch_pipeline, '_resolve_identity', identity)
    report = batch_pipeline.run_batch(directory, resume=recovered, runner=dispatch(runners))
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert not identity_calls


def test_offline_delivery_of_completed_batch_with_historical_nominal_count(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['Alpha'])
    runners['Alpha'] = _runner(runners.routes['Alpha'],
        lambda c: RunawayClient(c) if c == 'meditation_group' else FictionalClient(c), [])
    # Both passes ran under an approval of 16; the protocol is then lowered to 15 offline, as a batch
    # from an earlier release (which counted each category once across passes) would look today.
    _approve_bounds(directory, protocol, nominal_llm_calls_maximum=16)
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    runners['Alpha'] = _runner(runners.routes['Alpha'], FictionalClient, [])
    historical = batch_pipeline.run_batch(directory, runner=dispatch(runners), resume=True)
    assert historical['totals']['nominal_llm_calls'] == 16 and historical['stop'] is None
    _approve_bounds(directory, protocol, nominal_llm_calls_maximum=15)
    path = directory / 'records' / (job_id(protocol, 'Alpha') + '.json')
    seal = file_hash(path)
    for report_only in (True, False):
        report = batch_pipeline.export_batch(directory, report_only=report_only)
        assert report['stop'] is None
        assert report['totals']['nominal_llm_calls'] == 16
        assert report['totals']['transport_attempts'] == 17
        assert report['papers'][0]['available_model_fields'] == 70
        assert file_hash(path) == seal

@pytest.mark.parametrize('recovered', [False, True])
def test_safe_finalization_fault_recovers_offline_and_delivers_once(multi_batch, monkeypatch, recovered):
    from pipeline import excel_export
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    calls = []
    for name in runners:
        runners[name] = _metered_runner(runners, name, calls)
    if recovered:
        runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': ['meditation_group']})
    counts = {'delivery': 0, 'export': 0}
    for attr, module, key in [('_deliver', batch_pipeline, 'delivery'), ('export_workbook', excel_export, 'export')]:
        real = getattr(module, attr)
        def counted(*a, _real=real, _key=key, **kw):
            counts[_key] += 1
            return _real(*a, **kw)
        monkeypatch.setattr(module, attr, counted)
    real = batch_pipeline._seal
    def transient(*a, **kw):
        if Path(a[0]).parent.name == 'records':
            monkeypatch.setattr(batch_pipeline, '_seal', real)
            raise OSError('offline transient')
        return real(*a, **kw)
    monkeypatch.setattr(batch_pipeline, '_seal', transient)
    report = batch_pipeline.run_batch(directory, resume=recovered, runner=dispatch(runners))
    assert counts == {'delivery': 1, 'export': 1}
    assert report['stop'] is None
    assert all(report['totals'][key] == 2 for key in ['nominal_llm_calls', 'transport_attempts', 'new_jev_calls'])
    assert calls == [('Alpha', 'extraction'), ('Alpha', 'routing'), ('Bravo', 'extraction'), ('Bravo', 'routing')]


def test_changed_recovered_input_blocks_live_clients_after_another_paper(multi_batch, monkeypatch):
    from contextlib import nullcontext
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    runners['Bravo'] = wrap(runners['Bravo'], after=_raising(DieAtSeal()))
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Bravo': None})
    bravo = job(protocol, 'Bravo')
    target = directory / 'prepared' / bravo['id'] / 'meditation_group.json'
    outside = directory / 'outside.json'
    outside.write_text('{}')
    def change():
        target.unlink()
        target.symlink_to(outside)
    runners['Alpha'] = wrap(runners['Alpha'], after=change)
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: object())
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', FakeClient)
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', dispatch(runners))
    real = batch_pipeline._record_job
    def record(d, j, identity_client=None, eligibility_client=None, *a, **kw):
        if j['paper'] == 'Bravo' and target.is_symlink():
            assert identity_client is None and eligibility_client is None
        return real(d, j, identity_client, eligibility_client, *a, **kw)
    monkeypatch.setattr(batch_pipeline, '_record_job', record)
    report = batch_pipeline.run_batch(directory, live=True, resume=True)
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert report['totals']['transport_attempts'] == 30


def test_scope_index_preserves_aliases_and_overlapping_roots(multi_batch):
    directory, protocol, _ = multi_batch(['Alpha', 'Bravo'])
    alpha, bravo = protocol['jobs']
    # Shared roots and cross-paper alias membership must accumulate, never overwrite.
    bravo['report_dir'] = alpha['report_dir']
    bravo['all_filenames'].append(alpha['source_pdf'])
    index = batch_pipeline._paper_input_index(directory, protocol)
    for j in protocol['jobs']:
        for name in j['all_filenames']:
            assert name in index[j['id']]
        expected = {name for name in protocol['source_files'] if Path(name).is_relative_to(Path(j['report_dir']))}
        assert expected <= index[j['id']].keys()


def test_scope_and_record_operation_counts(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(list('ABCD'))
    counts = {'scope_resolutions': 0, 'record_reads': 0, 'index_builds': 0}
    real_resolve, real_sealed = Path.resolve, batch_pipeline._sealed
    real_index, real_check = batch_pipeline._paper_input_index, batch_pipeline._verify_paper_inputs
    scoped = False
    def within_scope(function):
        def wrapped(*a, **kw):
            nonlocal scoped
            scoped = True
            counts['index_builds'] += function is real_index
            try:
                return function(*a, **kw)
            finally:
                scoped = False
        return wrapped
    def resolve(path, *a, **kw):
        counts['scope_resolutions'] += scoped
        return real_resolve(path, *a, **kw)
    def sealed(path):
        counts['record_reads'] += Path(path).parent.name == 'records'
        return real_sealed(path)
    monkeypatch.setattr(Path, 'resolve', resolve)
    monkeypatch.setattr(batch_pipeline, '_sealed', sealed)
    monkeypatch.setattr(batch_pipeline, '_paper_input_index', within_scope(real_index))
    monkeypatch.setattr(batch_pipeline, '_verify_paper_inputs', within_scope(real_check))
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert counts == {'scope_resolutions': 0, 'record_reads': 4, 'index_builds': 1}
    assert len(protocol['source_files']) + len(protocol['prepared_files']) == 136
    print({'jobs': 4, 'inventoried_paths': len(protocol['source_files']) + len(protocol['prepared_files']), **counts})


def test_unavailable_authoritative_accounting_stops_before_bravo(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    calls = []
    runners['Alpha'] = _metered_runner(runners, 'Alpha', calls)
    real = batch_pipeline._record_job
    failures = 0
    def unavailable(*a, **kw):
        nonlocal failures
        if failures < 2:
            failures += 1
            raise OSError('temporarily unreadable attempts')
        return real(*a, **kw)
    monkeypatch.setattr(batch_pipeline, '_record_job', unavailable)
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert report['stop']['reason'] == 'frozen_integrity_error'
    assert calls == [('Alpha', 'extraction'), ('Alpha', 'routing')]
    assert report['totals']['transport_attempts'] == 1
    assert report['papers'][1]['status'] == 'unattempted'


def test_recovered_live_rejection_reaches_delivery_once(multi_batch, monkeypatch):
    import httpx
    import openai
    from contextlib import nullcontext
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': None})
    class Rejected:
        responses = None
        calls = 0
        def __init__(self):
            self.responses = self
        def create(self, **kw):
            self.calls += 1
            response = httpx.Response(401, request=httpx.Request('POST', 'https://offline.invalid'))
            raise openai.AuthenticationError('offline', response=response, body=None)
    client = Rejected()
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: None)
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: client)
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', _raising(AssertionError('dispatch after rejection')))
    delivered = []
    real = batch_pipeline._deliver
    def delivery(*a, **kw):
        delivered.append(1)
        return real(*a, **kw)
    monkeypatch.setattr(batch_pipeline, '_deliver', delivery)
    report = batch_pipeline.run_batch(directory, resume=True, live=True)
    assert len(delivered) == client.calls == 1
    assert report['stop']['reason'] == 'authentication_or_configuration_error'
    assert report['papers'][0]['attempts']['eligibility'][0]['http_status'] == 401
    assert report['papers'][1]['status'] == 'unattempted'


def test_input_changed_before_resume_never_opens_clients(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['Alpha'])
    runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners))
    j = job(protocol, 'Alpha')
    target = directory / 'prepared' / j['id'] / 'meditation_group.json'
    outside = directory / 'outside.json'
    outside.write_text('{}')
    target.unlink()
    target.symlink_to(outside)
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: pytest.fail('opened credential'))
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: pytest.fail('opened identity client'))
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: pytest.fail('opened eligibility client'))
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline.run_batch(directory, live=True, resume=True)
    assert not list((directory / 'records').glob('*.json'))


@pytest.mark.parametrize('fault', ['seal', 'interrupt', 'unwritable'])
@pytest.mark.parametrize('recovered', [False, True])
def test_completed_eligibility_survives_finalization_fault(multi_batch, monkeypatch, fault, recovered):
    from contextlib import nullcontext
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    if recovered:
        runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': None})
        runners['Alpha'] = _raising(AssertionError('resubmitted'))
    client = FakeClient()
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: None)
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: client)
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', dispatch(runners))
    target = directory / 'records' / (job_id(protocol, 'Alpha') + '.json')
    real_seal = batch_pipeline._seal
    failures = []
    def seal(path, row):
        if path == target and (fault == 'unwritable' or fault in ('seal', 'interrupt') and not failures):
            failures.append(True)
            raise DieAtSeal() if fault == 'interrupt' else OSError('record unavailable')
        return real_seal(path, row)
    monkeypatch.setattr(batch_pipeline, '_seal', seal)
    if fault == 'interrupt':
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, live=True, resume=recovered)
        monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: pytest.fail('reopened client'))
        report = batch_pipeline.export_batch(directory)
    elif fault == 'unwritable':
        with pytest.raises(OSError):
            batch_pipeline.run_batch(directory, live=True, resume=recovered)
        assert not (directory / 'checkpoints' / (job_id(protocol, 'Bravo') + '.started.json')).exists()
        monkeypatch.setattr(batch_pipeline, '_seal', real_seal)
        report = batch_pipeline.export_batch(directory)
    else:
        report = batch_pipeline.run_batch(directory, live=True, resume=recovered)
    alpha = next(r for r in report['papers'] if r['paper'] == 'Alpha')
    assert alpha['eligibility']['judgement']['status'] == 'received'
    assert len(alpha['attempts']['eligibility']) == 1
    assert alpha['attempts']['eligibility'][0]['cost_estimate']['estimated_cost_usd'] == pytest.approx(.000594)
    assert target.exists()
    saved_hash = file_hash(target)
    again = batch_pipeline.export_batch(directory)
    assert again['papers'][0]['eligibility'] == alpha['eligibility']
    assert file_hash(target) == saved_hash
    assert len(client.calls) == (2 if fault == 'seal' else 1)
    batch_pipeline._verify_record_artifacts(batch_pipeline._sealed(target))


def test_nonterminal_accounting_scans_each_category_once(tmp_path, monkeypatch):
    from pipeline import response_recovery
    scope = ["meditation_group", "other"]
    batch_pipeline.atomic_json(tmp_path / "protocol.json", {"scope": scope})
    scanned = []
    read_attempts = response_recovery._attempts

    def count(leaf, pricing, *, category):
        scanned.append(category)
        return read_attempts(leaf, pricing, category=category)

    monkeypatch.setattr(response_recovery, "_attempts", count)
    assert batch_pipeline._ledger_result(tmp_path)["attempts"] == []
    assert scanned == scope


@pytest.mark.parametrize('presealed', [False, True])
@pytest.mark.parametrize('cap', [1, 3])
def test_terminal_summary_cannot_erase_category_transports(multi_batch, presealed, cap):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo', 'Charlie'])
    _approve_bounds(directory, protocol, transport_attempts_maximum=cap)
    calls = []
    for name in runners:
        runners[name] = _metered_runner(runners, name, calls)
    if not presealed:
        runners['Alpha'] = wrap(runners['Alpha'], after=_raising(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': ['meditation_group']})
    else:
        batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': ['meditation_group']})
    summary = Path(job(protocol, 'Alpha')['directory']) / 'extraction/run.json'
    data = json.loads(summary.read_text())
    data['attempts'] = []
    summary.write_text(json.dumps(data))
    report = batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))
    alpha = next(r for r in report['papers'] if r['paper'] == 'Alpha')
    assert alpha['transport_attempts'] == len(alpha['attempts']['extraction']) == 1
    assert report['totals']['transport_attempts'] == len([c for c in calls if c[1] == 'extraction'])
    assert ('Charlie', 'extraction') in calls if cap == 3 else ('Charlie', 'extraction') not in calls


@pytest.mark.parametrize('point', ['response', 'judgement'])
@pytest.mark.parametrize('forced', [False, True])
def test_eligibility_acquisition_interruption_recovers_current_generation(multi_batch, monkeypatch, point, forced):
    from contextlib import nullcontext
    from tests.test_eligibility import FakeClient, ALL_MET
    from tests.test_study_identity import FakeCrossref
    from pipeline import extraction
    directory, protocol, runners = multi_batch(['Alpha'])
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
    identity = FakeCrossref(items=[])
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: identity)
    client = FakeClient()
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: client)
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', dispatch(runners))
    if forced:
        batch_pipeline.run_batch(directory, live=True)
        checks = {**ALL_MET, 'design': {'verdict': 'possible_concern', 'fields': 'H', 'reason': 'Design unclear'}}
        client = FakeClient(checks)
    module = extraction if point == 'response' else batch_pipeline.eligibility
    real = module.atomic_json
    def interrupt(path, data):
        real(path, data)
        if 'eligibility' in path.parts and path.name == ('response-1.json' if point == 'response' else 'judgement.json'):
            raise DieAtSeal()
    monkeypatch.setattr(module, 'atomic_json', interrupt)
    with pytest.raises(DieAtSeal):
        if forced:
            batch_pipeline.eligibility_batch(directory, client=client, force=True)
        else:
            batch_pipeline.run_batch(directory, live=True)
    monkeypatch.setattr(module, 'atomic_json', real)
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: pytest.fail('opened client'))
    pending = batch_pipeline._sealed(Path(job(protocol, 'Alpha')['directory']) / 'finalization.json')['record']
    report = batch_pipeline.export_batch(directory)
    row = report['papers'][0]
    assert row['eligibility']['judgement']['status'] == ('interrupted' if point == 'response' else 'received')
    assert len(client.calls) == 1
    assert len(row['attempts']['eligibility']) == (2 if forced else 1)
    if forced and point == 'judgement':
        assert row['eligibility']['judgement']['checks']['design']['verdict'] == 'possible_concern'
    assert not (Path(job(protocol, 'Alpha')['directory']) / 'finalization.json').exists()
    assert row['identity'] == pending['identity']
    assert row['values'] == pending['values']
    assert row['cost']['known_cost_usd'] >= .000594
    batch_pipeline._verify_record_artifacts(row)


@pytest.mark.parametrize('change', ['cells', 'criteria', 'request', 'passes'])
def test_eligibility_recovery_rejects_mismatched_evidence(multi_batch, monkeypatch, change):
    from tests.test_eligibility import FakeClient, clean_record
    directory, protocol, _ = multi_batch(['Alpha'])
    j = job(protocol, 'Alpha')
    row = clean_record()
    batch_pipeline._apply_eligibility(row, j, FakeClient(), None)
    if change == 'cells':
        row['values']['study_characteristics']['study_design'] = 'Changed design'
    elif change == 'criteria':
        monkeypatch.setattr(batch_pipeline.eligibility.criteria, 'VERSION', 'changed')
    elif change == 'passes':
        row['resume_passes'] = ['pass-2']
    else:
        path = Path(j['directory']) / 'eligibility/request.json'
        data = json.loads(path.read_text())
        data['model'] = 'changed'
        path.write_text(json.dumps(data))
        staged = batch_pipeline._sealed(Path(j['directory']) / 'finalization.json')['eligibility']
        with pytest.raises(FrozenIntegrityError):
            batch_pipeline._apply_eligibility(row, j, None, None, recovery=staged)
        return
    staged = batch_pipeline._sealed(Path(j['directory']) / 'finalization.json')['eligibility']
    with pytest.raises(FrozenIntegrityError, match="checkpoint binding changed"):
        batch_pipeline._apply_eligibility(row, j, None, None, recovery=staged)
    block = batch_pipeline._apply_eligibility(row, j, None, None)
    assert block['judgement']['status'] == 'not_performed'
    assert len(row['attempts']['eligibility']) == 1  # prior charges survive changed applicability


def test_terminal_summary_edits_preserve_two_pass_retry_evidence(multi_batch):
    directory, protocol, runners = multi_batch(['Alpha'])
    runners['Alpha'] = _runner(runners.routes['Alpha'], lambda c: RunawayClient(c), [])
    batch_pipeline.run_batch(directory, runner=dispatch(runners), only={'Alpha': ['meditation_group']})
    runners['Alpha'] = _runner(runners.routes['Alpha'], FictionalClient, [])
    batch_pipeline.run_batch(directory, runner=dispatch(runners), resume=True)
    run_dir = Path(job(protocol, 'Alpha')['directory'])
    target = directory / 'records' / (job_id(protocol, 'Alpha') + '.json')
    original_hash = file_hash(target)
    for root in [run_dir] + batch_pipeline.resume_passes(run_dir):
        path = root / 'extraction/run.json'
        data = json.loads(path.read_text())
        data['attempts'] = []
        path.write_text(json.dumps(data))
    report = batch_pipeline.export_batch(directory)
    row = report['papers'][0]
    assert report['totals']['nominal_llm_calls'] == 2
    assert report['totals']['transport_attempts'] == len(row['attempts']['extraction']) == 3
    assert sum(c['attempts'] for c in row['categories']) == 3
    assert len({(a.get('resume_pass') or 1, a['category'], a['attempt']) for a in row['attempts']['extraction']}) == 3
    assert file_hash(target) == original_hash


def test_forced_replay_interrupted_after_staging_cannot_reuse_old_success(multi_batch, monkeypatch):
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    batch_pipeline.eligibility_batch(directory, client=FakeClient(), force=True)
    real = batch_pipeline._seal
    def interrupted(path, value):
        real(path, value)
        if path.name == 'finalization.json':
            raise DieAtSeal()
    monkeypatch.setattr(batch_pipeline, '_seal', interrupted)
    with pytest.raises(DieAtSeal):
        batch_pipeline.eligibility_batch(directory, client=FakeClient(), force=True)
    report = batch_pipeline.export_batch(directory)
    assert report["papers"][0]["eligibility"]["judgement"]["status"] == "not_performed"
    assert len(report["papers"][0]["attempts"]["eligibility"]) == 1


def _pending_check(directory, protocol, runners, monkeypatch, *, forced=False, point='record', initial=False):
    from contextlib import nullcontext
    from tests.test_eligibility import FakeClient
    if not initial:
        batch_pipeline.run_batch(directory, runner=dispatch(runners))
    if forced:
        batch_pipeline.eligibility_batch(directory, client=FakeClient())
    client = FakeClient()
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: None)
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: client)
    real = batch_pipeline._seal
    target = directory / 'records' / (protocol['jobs'][0]['id'] + '.json')
    def interrupt(path, value):
        if point == 'record' and path == target or point == 'before_pending' and path.name == 'finalization.json':
            raise DieAtSeal()
        real(path, value)
        if point == 'after_pending' and path.name == 'finalization.json':
            raise DieAtSeal()
    with monkeypatch.context() as crash:
        crash.setattr(batch_pipeline, '_seal', interrupt)
        with pytest.raises(DieAtSeal):
            if initial:
                crash.setattr(batch_pipeline, 'run_full_routed_extraction', dispatch(runners))
                batch_pipeline.run_batch(directory, live=True)
            else:
                batch_pipeline.eligibility_batch(directory, client=client, force=forced)
    return client, target


def test_pending_substitution_rejected_before_publication(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    _pending_check(directory, protocol, runners, monkeypatch)
    alpha, bravo = protocol['jobs']
    pending = Path(alpha['directory']) / 'finalization.json'
    (Path(bravo['directory']) / 'finalization.json').write_bytes(pending.read_bytes())
    target = directory / 'records' / (bravo['id'] + '.json')
    original = target.read_bytes()
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline.export_batch(directory)
    assert target.read_bytes() == original


@pytest.mark.parametrize('forced', [False, True])
@pytest.mark.parametrize('damage', ['judgement', 'empty_judgement', 'attempts', 'missing_request', 'missing_response'])
def test_pending_evidence_reconciles_raw_response(multi_batch, monkeypatch, forced, damage):
    directory, protocol, runners = multi_batch(['Alpha'])
    client, target = _pending_check(directory, protocol, runners, monkeypatch, forced=forced, initial=not forced)
    leaf = Path(batch_pipeline._sealed(Path(protocol['jobs'][0]['directory']) / 'finalization.json')['eligibility']['directory'])
    if damage in ('judgement', 'empty_judgement'):
        data = json.loads((leaf / 'judgement.json').read_text())
        data['checks']['design']['verdict'] = 'possible_concern'
        (leaf / 'judgement.json').write_text(json.dumps(data if damage == 'judgement' else {}))
    elif damage == 'attempts':
        (leaf / 'attempts.json').write_text('[]')
    else:
        (leaf / ('request.json' if damage == 'missing_request' else 'response-1.json')).unlink()
    if damage.startswith('missing'):
        with pytest.raises(FrozenIntegrityError):
            batch_pipeline.export_batch(directory)
    else:
        row = batch_pipeline.export_batch(directory)['papers'][0]
        assert row['eligibility']['judgement']['checks']['design']['verdict'] == 'met'
        assert len(row['attempts']['eligibility']) >= 1
        assert row['cost']['known_cost_usd'] >= .000594
    assert len(client.calls) == 1


def test_ordinary_eligibility_retry_publishes_without_dispatch(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['Alpha'])
    client, _ = _pending_check(directory, protocol, runners, monkeypatch)
    row = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
    assert len(client.calls) == len(row['attempts']['eligibility']) == 1


@pytest.mark.parametrize('point', ['after_pending'])
def test_unstarted_generation_survives_offline_then_live_resume(multi_batch, monkeypatch, point):
    directory, protocol, runners = multi_batch(['Alpha'])
    client, target = _pending_check(directory, protocol, runners, monkeypatch, point=point, initial=True)
    original = target.read_bytes() if target.exists() else None
    batch_pipeline.export_batch(directory)
    assert (target.read_bytes() if target.exists() else None) == original
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', lambda **kw: pytest.fail('extraction repeated'))
    row = batch_pipeline.run_batch(directory, live=True, resume=True)['papers'][0]
    assert len(client.calls) == 1
    assert row['eligibility']['judgement']['status'] == 'received'


@pytest.mark.parametrize("erase_summary", [False, True])
def test_noop_resume_preserves_exact_seal_and_sidecar(multi_batch, erase_summary):
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    target = directory / 'records' / (protocol['jobs'][0]['id'] + '.json')
    original = (target.read_bytes(), target.with_suffix('.sha256').read_bytes())
    if erase_summary:
        summary = Path(protocol['jobs'][0]['directory']) / 'extraction/run.json'
        data = json.loads(summary.read_text())
        data['attempts'] = []
        summary.write_text(json.dumps(data))
    batch_pipeline.run_batch(directory, runner=dispatch(runners), resume=True)
    assert (target.read_bytes(), target.with_suffix('.sha256').read_bytes()) == original


def test_replay_preserves_convention_audit_and_retires_pending(multi_batch, monkeypatch):
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    target = directory / 'records' / (protocol['jobs'][0]['id'] + '.json')
    row = batch_pipeline._sealed(target)
    row['values']['study_characteristics']['country'] = 'United States'
    row['conventions'] = batch_pipeline.reviewer_conventions.apply(row['values'])
    audit = deepcopy(row['conventions'])
    assert audit['changes']
    batch_pipeline._seal(target, row)
    from tests.test_eligibility import FakeClient
    real = batch_pipeline._seal
    with monkeypatch.context() as crash:
        def seal(path, value):
            if path == target:
                raise DieAtSeal()
            return real(path, value)
        crash.setattr(batch_pipeline, '_seal', seal)
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=FakeClient(), force=True)
    row = batch_pipeline.export_batch(directory)['papers'][0]
    assert row['conventions'] == audit
    pending = Path(protocol['jobs'][0]['directory']) / 'finalization.json'
    assert not pending.exists()
    pending.write_text('{')  # crash-era leftover must not invalidate a published generation
    assert batch_pipeline.export_batch(directory)['papers'][0]['conventions'] == audit


@pytest.mark.parametrize('which', ['final', 'directory', 'published_directory', 'published_other_generation'])
def test_other_job_identity_is_rejected(multi_batch, monkeypatch, which):
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    _pending_check(directory, protocol, runners, monkeypatch)
    alpha, bravo = protocol['jobs']
    if which.startswith('published_'):
        with monkeypatch.context() as crash:
            arm_seal_crash(crash)
            with pytest.raises(DieAtSeal):
                batch_pipeline.export_batch(directory)
    if which == 'final':
        src = directory / 'records' / (alpha['id'] + '.json')
        dst = directory / 'records' / (bravo['id'] + '.json')
        dst.write_bytes(src.read_bytes())
    else:
        pending = Path(alpha['directory']) / 'finalization.json'
        data = batch_pipeline._sealed(pending)
        data['eligibility']['directory'] = str(Path(alpha['directory']) / 'eligibility/replay-other'
                                               if which == 'published_other_generation' else Path(bravo['directory']) / 'eligibility')
        batch_pipeline._seal(pending, data)
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline.export_batch(directory)


@pytest.mark.parametrize('damage', ['id', 'model', 'attempt', 'uncertain'])
def test_pending_attempt_identity_never_triggers_repair_call(multi_batch, monkeypatch, damage):
    directory, protocol, runners = multi_batch(['Alpha'])
    client, target = _pending_check(directory, protocol, runners, monkeypatch)
    leaf = Path(protocol['jobs'][0]['directory']) / 'eligibility'
    data = json.loads((leaf / 'attempts.json').read_text())
    if damage == 'id':
        data[0]['response_id'] = 'another-response'
    elif damage == 'model':
        data[0]['returned_model'] = 'another-model'
    elif damage == 'attempt':
        data[0]['attempt'] = 2
    else:
        data = []
        (leaf / 'response-1.json').unlink()
    (leaf / 'attempts.json').write_text(json.dumps(data))
    before = target.read_bytes()
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline.eligibility_batch(directory, client=client)
    assert len(client.calls) == 1
    assert target.read_bytes() == before


@pytest.mark.parametrize('point', ['after_pending'])
def test_forced_unstarted_retry_uses_one_generation(multi_batch, monkeypatch, point):
    directory, protocol, runners = multi_batch(['Alpha'])
    client, target = _pending_check(directory, protocol, runners, monkeypatch, forced=True, point=point)
    before = target.read_bytes()
    batch_pipeline.export_batch(directory, report_only=True)
    assert before == target.read_bytes()
    row = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
    assert len(client.calls) == 1
    assert len(row['attempts']['eligibility']) == 2
    assert row['eligibility']['judgement']['status'] == 'received'


@pytest.mark.parametrize('substitute', [False, True])
def test_substitution_cannot_collapse_usage_and_dispatch_delta(multi_batch, monkeypatch, substitute):
    from contextlib import nullcontext
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo', 'Charlie', 'Delta'])
    _approve_bounds(directory, protocol, transport_attempts_maximum=30)
    calls = []
    for name in runners:
        def factory(category, name=name):
            class Counted(FictionalClient):
                def create(self, **request):
                    calls.append(name)
                    return super().create(**request)
            return Counted(category)
        runners[name] = _runner(runners.routes[name], factory, [])
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.study_identity, 'default_client', lambda: None)
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', FakeClient)
    monkeypatch.setattr(batch_pipeline, 'run_full_routed_extraction', dispatch(runners))
    real = batch_pipeline._seal
    alpha_pending = []
    bravo_target = directory / 'records' / (job_id(protocol, 'Bravo') + '.json')
    with monkeypatch.context() as crash:
        def seal(path, value):
            if path == bravo_target:
                raise DieAtSeal()
            real(path, value)
            if path.name == 'finalization.json' and path.parent == Path(job(protocol, 'Alpha')['directory']):
                alpha_pending.append(path.read_bytes())
        crash.setattr(batch_pipeline, '_seal', seal)
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, live=True)
    assert len(calls) == 30
    if substitute:
        (Path(job(protocol, 'Bravo')['directory']) / 'finalization.json').write_bytes(alpha_pending[0])
        with pytest.raises(FrozenIntegrityError):
            batch_pipeline.run_batch(directory, resume=True, live=True)
        assert len(calls) == 30
        assert not bravo_target.exists()
    else:
        report = batch_pipeline.run_batch(directory, resume=True, live=True)
        assert report['stop']['reason'] == 'frozen_integrity_error'
        assert report['totals']['transport_attempts'] == len(calls) == 45
    assert 'Delta' not in calls


@pytest.mark.parametrize('truncate', [False, True])
def test_published_generation_survives_crash_before_cleanup(multi_batch, monkeypatch, truncate):
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    client = FakeClient()
    with monkeypatch.context() as crash:
        crash.setattr(batch_pipeline, '_retire_finalization', lambda *_: (_ for _ in ()).throw(DieAtSeal()))
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=client)
    target = directory / 'records' / (protocol['jobs'][0]['id'] + '.json')
    before = target.read_bytes(), target.with_suffix('.sha256').read_bytes()
    pending = Path(protocol['jobs'][0]['directory']) / 'finalization.json'
    assert pending.exists()
    if truncate:
        pending.write_text('{')
    row = batch_pipeline.export_batch(directory)['papers'][0]
    assert row['eligibility']['judgement']['status'] == 'received'
    assert len(client.calls) == 1
    assert (target.read_bytes(), target.with_suffix('.sha256').read_bytes()) == before


@pytest.mark.parametrize('forced', [False, True])
@pytest.mark.parametrize('erase_attempts', [False, True])
def test_interrupted_eligibility_retry_keeps_every_charge(multi_batch, monkeypatch, forced, erase_attempts):
    from tests.test_eligibility import FakeClient, response, ALL_MET
    from pipeline import extraction
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    if forced:
        batch_pipeline.eligibility_batch(directory, client=FakeClient())
    class Retrying(FakeClient):
        def create(self, **request):
            self.calls.append(request)
            raw = response(ALL_MET)
            raw['id'] = 'attempt-' + str(len(self.calls))
            raw['reasoning'] = request['reasoning']
            if len(self.calls) == 1:
                raw.update(status='incomplete', incomplete_details={'reason': 'max_output_tokens'})
            return raw
    client = Retrying()
    real = extraction.atomic_json
    with monkeypatch.context() as crash:
        def save(path, data):
            real(path, data)
            if 'eligibility' in path.parts and path.name == 'response-2.json':
                raise DieAtSeal()
        crash.setattr(extraction, 'atomic_json', save)
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=client, force=forced)
    pending = batch_pipeline._sealed(Path(protocol['jobs'][0]['directory']) / 'finalization.json')
    if erase_attempts:
        (Path(pending['eligibility']['directory']) / 'attempts.json').write_text('[]')
    row = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
    assert len(client.calls) == 2
    assert len(row['attempts']['eligibility']) == (3 if forced else 2)
    assert row['eligibility']['judgement']['status'] == 'interrupted'
    assert row['eligibility']['judgement']['attempts'][0]['incomplete_retry']
    assert row['eligibility']['judgement']['attempts'][-1]['requested_reasoning_effort'] == 'low'
    assert sum(a['estimated_cost_usd'] for a in row['attempts']['eligibility']) == pytest.approx(.000594 * (3 if forced else 2))
    batch_pipeline.export_batch(directory)
    assert len(client.calls) == 2


def test_historical_eligibility_attempt_survives_two_forced_replays(multi_batch):
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    client = FakeClient()
    first = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
    target = directory / 'records' / (protocol['jobs'][0]['id'] + '.json')
    legacy = batch_pipeline._sealed(target)
    legacy.pop('eligibility_generation')
    legacy['attempts']['eligibility'][0].pop('eligibility_directory')
    batch_pipeline._seal(target, legacy)
    unit_cost = first['attempts']['eligibility'][0]['estimated_cost_usd']
    for replay in (1, 2):
        row = batch_pipeline.eligibility_batch(directory, client=client, force=True)['papers'][0]
        assert len(row['attempts']['eligibility']) == len(client.calls) == replay + 1
        assert row['cost']['known_cost_usd'] == pytest.approx(first['cost']['known_cost_usd'] + replay * unit_cost)


@pytest.mark.parametrize('forced', [False, True])
@pytest.mark.parametrize('crash_point', ['before_retry', 'during_retry', 'erased_ledger'])
def test_transport_generation_requires_terminal_sequence(multi_batch, monkeypatch, forced, crash_point):
    from tests.test_eligibility import FakeClient, response, ALL_MET
    from pipeline import extraction
    directory, protocol, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    if forced:
        batch_pipeline.eligibility_batch(directory, client=FakeClient())
    target = directory / 'records' / (protocol['jobs'][0]['id'] + '.json')
    root = Path(protocol['jobs'][0]['directory'])

    class Retry(FakeClient):
        def create(self, **request):
            self.calls.append(request)
            if len(self.calls) == 1:
                raise TimeoutError()
            if crash_point == 'during_retry' and len(self.calls) == 2:
                raise DieAtSeal()
            return response(ALL_MET)

    client = Retry()
    monkeypatch.setattr(extraction, '_retry_delay', lambda *args: 0)
    seal = batch_pipeline._seal
    with monkeypatch.context() as crash:
        if crash_point == 'before_retry':
            emit = batch_pipeline.eligibility._Log.emit
            def stop_before_retry(log, event, **details):
                emit(log, event, **details)
                if event == 'extraction_request_error':
                    raise DieAtSeal()
            crash.setattr(batch_pipeline.eligibility._Log, 'emit', stop_before_retry)
        elif crash_point == 'erased_ledger':
            def stop(path, row):
                if path == target:
                    raise DieAtSeal()
                seal(path, row)
            crash.setattr(batch_pipeline, '_seal', stop)
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=client, force=forced)
    leaf = Path(batch_pipeline._sealed(root / 'finalization.json')['eligibility']['directory'])
    calls = len(client.calls)
    if crash_point == 'erased_ledger':
        (leaf / 'attempts.json').write_text('[]')
        row = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
        attempts = row['attempts']['eligibility']
        assert len(attempts) == 2 + forced
        assert attempts[-2]['status'] == 'transport_error'
        assert row['cost']['cost_status'] == 'partial'
        assert row['cost']['unpriced_attempts'] == 1
        assert row['cost']['estimated_cost_usd'] is None
        assert row['eligibility']['judgement']['status'] == 'received'
    else:
        row = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
        assert row['eligibility']['judgement']['status'] == 'interrupted'
        assert row['cost']['unknown_charges_possible']
        assert row['attempts']['eligibility'][-1]['status'] == 'transport_error'
    assert len(client.calls) == calls == (1 if crash_point == 'before_retry' else 2)
    if crash_point != 'erased_ledger':
        row = batch_pipeline.eligibility_batch(directory, client=client, force=True)['papers'][0]
        assert len(client.calls) == calls + 1
        assert row['eligibility']['judgement']['status'] == 'received'
        assert row['cost']['unknown_charges_possible']


@pytest.mark.parametrize('name', ['request.json', 'attempts.json', 'response-1.json', 'judgement.json', 'events.jsonl'])
def test_foreign_generation_file_rejected_before_first_export(multi_batch, monkeypatch, name):
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    client = FakeClient()
    batch_pipeline.eligibility_batch(directory, client=client)
    job = protocol['jobs'][0]
    target = directory / 'records' / (job['id'] + '.json')
    before = target.read_bytes()
    seal = batch_pipeline._seal
    with monkeypatch.context() as crash:
        def stop(path, row):
            if path == target:
                raise DieAtSeal()
            seal(path, row)
        crash.setattr(batch_pipeline, '_seal', stop)
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=client, force=True)
    leaf = Path(batch_pipeline._sealed(Path(job['directory']) / 'finalization.json')['eligibility']['directory'])
    path = leaf / name
    path.unlink()
    path.symlink_to(Path(protocol['jobs'][1]['directory']) / 'eligibility' / name)
    if name == 'response-1.json':
        (leaf / 'attempts.json').write_text('[]')
    for operation in (lambda: batch_pipeline.export_batch(directory),
                      lambda: batch_pipeline.eligibility_batch(directory, client=client, force=True)):
        with pytest.raises(FrozenIntegrityError):
            operation()
    assert target.read_bytes() == before
    assert len(client.calls) == 3


@pytest.mark.parametrize('pending_paper', ['Alpha', 'Bravo'])
@pytest.mark.parametrize('force', [False, True])
@pytest.mark.parametrize('live', [False, True])
def test_all_pending_generations_gate_replay_before_credentials(multi_batch, monkeypatch, pending_paper, force, live):
    from tests.test_eligibility import FakeClient, response, ALL_MET
    directory, protocol, runners = multi_batch(['Alpha', 'Bravo'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    batch_pipeline.eligibility_batch(directory, client=FakeClient())
    job = next(j for j in protocol['jobs'] if j['paper'] == pending_paper)
    root = Path(job['directory'])
    seal = batch_pipeline._seal

    class Unusable(FakeClient):
        def create(self, **request):
            self.calls.append(request)
            raw = response(ALL_MET)
            raw['output'] = []
            return raw

    client = Unusable()
    with monkeypatch.context() as crash:
        def stop(path, row):
            seal(path, row)
            if path == root / 'finalization.json':
                raise DieAtSeal()
        crash.setattr(batch_pipeline, '_seal', stop)
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=client, force=True)
    pending = root / 'finalization.json'
    pending.write_text('{')
    target = directory / 'records' / (job['id'] + '.json')
    before = target.read_bytes()
    # Valid final records remain available offline without consuming staging.
    batch_pipeline.export_batch(directory)
    assert target.read_bytes() == before and pending.read_text() == '{'
    calls = len(client.calls)
    monkeypatch.setattr(batch_pipeline, '_project_credential', lambda *a: pytest.fail('credential opened'))
    monkeypatch.setattr(batch_pipeline.eligibility, 'default_client', lambda: pytest.fail('client opened'))
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline.eligibility_batch(directory, live=live, client=None if live else client, force=force)
    assert len(client.calls) == calls
    assert target.read_bytes() == before and pending.read_text() == '{'


@pytest.mark.parametrize('forced', [False, True])
@pytest.mark.parametrize('settled_negative', [False, True])
def test_terminal_eligibility_generations_allow_authorized_retries(multi_batch, monkeypatch, forced, settled_negative):
    from tests.test_eligibility import FakeClient, response, ALL_MET
    from pipeline import extraction
    directory, _, runners = multi_batch(['Alpha'])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    if forced:
        batch_pipeline.eligibility_batch(directory, client=FakeClient())

    class Retry(FakeClient):
        def create(self, **request):
            self.calls.append(request)
            if len(self.calls) == 1:
                if settled_negative:
                    raise ValueError('synthetic settled failure')
                raise TimeoutError()
            return response(ALL_MET)

    client = Retry()
    monkeypatch.setattr(extraction, '_retry_delay', lambda *args: 0)
    row = batch_pipeline.eligibility_batch(directory, client=client, force=forced)['papers'][0]
    if settled_negative:
        assert row['eligibility']['judgement']['status'] == 'failed'
        assert len(client.calls) == 1
        row = batch_pipeline.eligibility_batch(directory, client=client)['papers'][0]
    assert row['eligibility']['judgement']['status'] == 'received'
    assert len(client.calls) == 2
    assert len(row['attempts']['eligibility']) == 2 + forced
    batch_pipeline.eligibility_batch(directory, client=client)
    assert len(client.calls) == 2


# Task 4: resume merges pass-two answers field by field.

def test_a_partial_second_pass_keeps_first_pass_fields(multi_batch):
    directory, protocol, runners = multi_batch(["A"])
    # Pass two re-runs comparator group 2 with its two prerequisites: three more nominal calls.
    _approve_bounds(directory, protocol, nominal_llm_calls_maximum=18, transport_attempts_maximum=60)
    routes = runners.routes["A"]
    first = _runner(routes, lambda c: RunawayClient(c) if c == "comparator_group_2" else FictionalClient(c), [])
    batch_pipeline.run_batch(directory, runner=first)
    # Pass two: group 2 resolves; its prerequisite comparator_group_1 comes back malformed (3 of 4 fields).
    second = _runner(routes, lambda c: FictionalClient(c, malformed=True) if c == "comparator_group_1" else FictionalClient(c), [])
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=second)
    paper = delivered["papers"][0]
    assert paper["values"]["comparator_group_1"]["participant_n"] == "N/R"      # first-pass value kept
    assert paper["field_availability"]["comparator_group_1"]["participant_n"] is True
    row = next(c for c in paper["categories"] if c["category"] == "comparator_group_1")
    assert row["resume_pass"] == 2 and "participant_n" not in row["fields_from_pass_2"]
    assert paper["available_model_fields"] == 70


# Task 5: reviewer notes and the batch event log.

from openpyxl import load_workbook
from pipeline import failure_notes
from tests.test_excel_export import record


def _base(status, **extra):
    return {**record(), "status": status, "resume_passes": [], "categories": [],
            "attempts": {"extraction": [], "routing": []},
            "cost": {"known_cost_usd": 0.0, "estimated_cost_usd": 0.0, "unpriced_attempts": 0}, **extra}


def timeout_record():
    attempts = [{"category": "meditation_group", "status": "transport_error", "timeout_phase": "read"}] * 3
    return (_base("partial", categories=[{"category": "meditation_group", "available": 0, "expected": 4,
                                           "unresolved": False, "resume_pass": None, "attempts": 3}],
                  attempts={"extraction": attempts, "routing": []},
                  cost={"known_cost_usd": 0.08, "estimated_cost_usd": None, "unpriced_attempts": 3,
                        "unknown_charges_possible": True}), None, None)


def resolved_on_resume_record():
    return (_base("extracted", resume_passes=["pass-2"],
                  categories=[{"category": "meditation_group", "available": 4, "expected": 4, "unresolved": False,
                               "resume_pass": 2, "fields_from_pass_2": ["a", "b", "c", "d"], "attempts": 3}],
                  cost={"known_cost_usd": 0.11, "estimated_cost_usd": 0.11, "unpriced_attempts": 0}), None, None)


def unresolved_after_resume_record():
    return (_base("partial", resume_passes=["pass-2"],
                  categories=[{"category": "meditation_group", "available": 0, "expected": 4, "unresolved": True,
                               "resume_pass": 2, "fields_from_pass_2": [], "attempts": 4}],
                  cost={"known_cost_usd": 0.12, "estimated_cost_usd": 0.12, "unpriced_attempts": 0}), None, None)


def local_failure_record():
    checkpoint = {"status": "failed", "disposition": {"stage": "extracting answers", "cause": "local processing error",
                                                      "error_type": "RuntimeError", "requests_sent": None}}
    return (_base("failed"), checkpoint, None)


def never_started_record():
    return (_base("unattempted", execution_status="not_started"), None,
            {"reason": "authentication_or_configuration_error", "paper": "Other"})


@pytest.mark.parametrize("record_builder, expected_fragments", [
    (timeout_record, ["did not answer before the retries ended", "An additional charge is possible", "Review the blank"]),
    (resolved_on_resume_record, ["second pass recovered", "No follow-up is needed"]),
    (unresolved_after_resume_record, ["Neither pass", "no further automatic attempts"]),
    (local_failure_record, ["could not prepare this paper", "No request was sent", "new batch"]),
    (never_started_record, ["never started", "No request was sent", "Restore access"]),
])
def test_failure_note_uses_fixed_wording(record_builder, expected_fragments):
    note = failure_notes.failure_note(*record_builder())
    assert all(fragment in note for fragment in expected_fragments), note


def test_a_clean_paper_has_no_note():
    assert failure_notes.failure_note(_base("extracted")) == ""


def test_no_secret_reaches_any_output(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B"])
    runners["B"] = _raising(RuntimeError("Authorization: Bearer SENTINEL-sk-123"))
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    texts = [(directory / n).read_text() for n in ("batch.jsonl", "report.md", "report.json")]
    sheet = load_workbook(directory / "extracted_studies.xlsx")["Run status"]
    texts += [c.value for row in sheet.iter_rows() for c in row if isinstance(c.value, str)]
    assert not any("SENTINEL" in t for t in texts)
    notes = {p["paper"]: p["failure_note"] for p in delivered["papers"]}
    assert notes["A"] == "" and "local processing error" in notes["B"] and "No request was sent" in notes["B"]
    header = [c.value for c in sheet[1]]
    assert header[15] == "Reviewer note" and header[16] == "Sheet1 row"
    assert "local processing error" in sheet.cell(3, 16).value
    assert "| Reviewer note |" in (directory / "report.md").read_text()


def test_batch_log_has_one_line_per_paper_event(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    lines = [json.loads(l) for l in (directory / "batch.jsonl").read_text().splitlines()]
    assert [l["event"] for l in lines] == ["batch_started", "paper_started", "paper_finished",
                                           "paper_started", "paper_finished", "delivered"]
    finished = [l for l in lines if l["event"] == "paper_finished"]
    assert all(l["status"] == "extracted" and "elapsed_s" in l and "known_cost_usd" in l for l in finished)


# Task 6: the five-paper stress scenario.

def test_five_paper_scenario_end_to_end(multi_batch, monkeypatch):
    from pipeline import extraction
    monkeypatch.setattr(extraction, "_retry_delay", lambda *args, **kwargs: 0)   # no real waits between retries
    directory, protocol, runners = multi_batch(["A", "B", "C", "D", "E"])
    runners["B"] = _raising(RuntimeError("boom"))
    runners["C"] = _runner(runners.routes["C"], lambda c: TimeoutClient(c) if c == "meditation_group" else FictionalClient(c), [])
    runners["D"] = _runner(runners.routes["D"], lambda c: RunawayClient(c) if c == "meditation_group" else FictionalClient(c), [])
    runners["E"] = wrap(runners["E"], after=lambda: arm_seal_crash(monkeypatch))
    with pytest.raises(DieAtSeal):
        batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert not (directory / "extracted_studies.xlsx").exists()        # died before delivery
    runners["D"] = _runner(runners.routes["D"], FictionalClient, [])
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))
    by = {p["paper"]: p for p in delivered["papers"]}
    assert {n: by[n]["status"] for n in "ABCDE"} == {"A": "extracted", "B": "failed", "C": "partial", "D": "extracted", "E": "extracted"}
    assert by["A"]["failure_note"] == "" and by["E"]["failure_note"] == ""
    assert "local processing error" in by["B"]["failure_note"] and "No request was sent" in by["B"]["failure_note"]
    assert "did not answer" in by["C"]["failure_note"] and "additional charge" in by["C"]["failure_note"]
    assert "second pass recovered" in by["D"]["failure_note"] and by["D"]["resume_passes"]
    assert by["C"]["resume_passes"] == []                              # transport failures get no pass
    assert not (directory / "STOP.json").exists()
    assert delivered["totals"]["transport_attempts"] <= protocol["transport_attempts_maximum"]
    assert delivered["totals"]["nominal_llm_calls"] <= protocol["nominal_llm_calls_maximum"]
    again = batch_pipeline.export_batch(directory)
    assert {p["paper"]: p["failure_note"] for p in again["papers"]} == {n: by[n]["failure_note"] for n in "ABCDE"}
    sheet = load_workbook(directory / "extracted_studies.xlsx")["Run status"]
    assert [c.value for c in sheet[1]][15] == "Reviewer note"
    events = [json.loads(l)["event"] for l in (directory / "batch.jsonl").read_text().splitlines()]
    assert events.count("batch_started") == 2 and events.count("delivered") == 2 and events.count("paper_failed") == 1


# Final-review fixes (2026-11-03).

class HeaderErrorClient(FictionalClient):
    """A provider rejection (HTTP 400) whose response headers carry a sentinel that must never reach disk."""
    status = 400

    def create(self, **request):
        import httpx
        import openai
        self.calls.append(request)
        response = httpx.Response(self.status, headers={"x-ratelimit-remaining-tokens": "SENTINEL-sk-999",
                                                        "retry-after": "SENTINEL-sk-999"},
                                  request=httpx.Request("POST", "https://offline.invalid"))
        raise openai.BadRequestError("rejected", response=response, body=None)


def _texts_under(directory):
    for path in Path(directory).rglob("*"):
        if path.is_file() and path.suffix in {".json", ".jsonl", ".md", ".csv", ".txt"}:
            yield path, path.read_text(errors="replace")


def test_provider_headers_never_reach_any_artifact(multi_batch):
    directory, protocol, runners = multi_batch(["A"])
    runners["A"] = _runner(runners.routes["A"], lambda c: HeaderErrorClient(c) if c == "meditation_group" else FictionalClient(c), [])
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    leaked = [str(p) for p, text in _texts_under(directory) if "SENTINEL" in text]
    assert leaked == []
    assert not (directory / "STOP.json").exists()
    note = delivered["papers"][0]["failure_note"]
    assert "rejected" in note and "could not be reached" not in note


def test_paper_input_index_covers_frozen_routing_cache_entries(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B"])
    entry = Path(job(protocol, "B")["routing_cache"]["meditation_group"]["path"])
    entry.mkdir(parents=True)
    (entry / "scores.json").write_text("{}")
    protocol["source_files"][str(entry / "scores.json")] = file_hash(entry / "scores.json")
    index = batch_pipeline._paper_input_index(directory, protocol)
    assert str(entry / "scores.json") in index[job_id(protocol, "B")]
    assert str(entry / "scores.json") not in index[job_id(protocol, "A")]
    (entry / "scores.json").unlink()
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline._verify_paper_inputs(directory, protocol, job(protocol, "B"), index=index)


@pytest.mark.parametrize("bound,dispatched", [(15, False), (16, True)])
def test_resume_pass_waits_for_approved_call_allowance(multi_batch, bound, dispatched):
    directory, protocol, runners = multi_batch(["A"])
    _approve_bounds(directory, protocol, nominal_llm_calls_maximum=bound)   # before the batch starts
    runners["A"] = _runner(runners.routes["A"], lambda c: RunawayClient(c) if c == "meditation_group" else FictionalClient(c), [])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))          # 15 nominal calls
    runners["A"] = _runner(runners.routes["A"], FictionalClient, runners.seen)
    runners.seen.clear()
    delivered = batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))
    paper = delivered["papers"][0]
    events = [json.loads(l)["event"] for l in (directory / "batch.jsonl").read_text().splitlines()]
    assert not (directory / "STOP.json").exists()
    if dispatched:
        assert runners.seen == [["meditation_group"]] and paper["status"] == "extracted"
        assert "pass_skipped" not in events
    else:
        assert runners.seen == []                                           # the pass would exceed the allowance
        assert paper["unresolved_categories"] == ["meditation_group"] and paper["resume_passes"] == []
        assert "allowance" in paper["failure_note"] and "pass_skipped" in events


@pytest.mark.parametrize("status,code,fragment", [(400, None, "rejected"), (429, None, "rejected"),
                                                  (429, "insufficient_quota", "quota exhausted")])
def test_failure_note_names_the_actual_cause(multi_batch, monkeypatch, status, code, fragment):
    class Client(HeaderErrorClient):
        pass
    Client.status = status

    def create(self, **request):
        import httpx
        import openai
        self.calls.append(request)
        response = httpx.Response(status, request=httpx.Request("POST", "https://offline.invalid"))
        error = openai.APIStatusError("rejected", response=response, body=None)
        error.code = code
        raise error
    Client.create = create
    from pipeline import extraction
    monkeypatch.setattr(extraction, "_retry_delay", lambda *args, **kwargs: 0)
    directory, protocol, runners = multi_batch(["A", "B"])
    runners["A"] = _runner(runners.routes["A"], lambda c: Client(c) if c == "meditation_group" else FictionalClient(c), [])
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    notes = {p["paper"]: p["failure_note"] for p in delivered["papers"]}
    assert fragment in notes["A"], notes["A"]
    if code:
        assert (directory / "STOP.json").exists() and "never started" in notes["B"]
    else:
        assert notes["B"] == ""


def test_failure_note_covers_partial_categories_and_partial_second_pass(multi_batch):
    directory, protocol, runners = multi_batch(["A"])
    runners["A"] = _runner(runners.routes["A"], lambda c: FictionalClient(c, malformed=True) if c == "meditation_group" else FictionalClient(c), [])
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    note = delivered["papers"][0]["failure_note"]
    assert "meditation group" in note and "could not be filled" in note
    row = {**record(), "status": "partial", "resume_passes": ["pass-2"], "attempts": {"extraction": [], "routing": []},
           "categories": [{"category": "meditation_group", "available": 3, "expected": 4, "unresolved": False,
                           "resume_pass": 2, "fields_from_pass_2": ["a", "b", "c"], "attempts": 3}],
           "cost": {"known_cost_usd": 0.1, "estimated_cost_usd": 0.1, "unpriced_attempts": 0}}
    partial = failure_notes.failure_note(row)
    assert "No follow-up" not in partial and "Review the blank" in partial


def test_no_op_resume_does_not_count_papers_as_finished_again(multi_batch):
    directory, protocol, runners = multi_batch(["A", "B"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners))
    events = [json.loads(l)["event"] for l in (directory / "batch.jsonl").read_text().splitlines()]
    assert events.count("paper_finished") == 2 and events.count("paper_recovered") == 2

@pytest.mark.parametrize("point", ["intent", "response", "intent_seal", "intent_legacy_seal"])
def test_interrupted_inclusion_keeps_both_papers_exportable(multi_batch, monkeypatch, point):
    from contextlib import nullcontext
    from pipeline import extraction
    from tests.test_eligibility import FakeClient

    directory, protocol, runners = multi_batch(["Alpha", "Bravo"])
    original = batch_pipeline.run_batch(directory, runner=dispatch(runners))["papers"]
    client = FakeClient()
    create = client.create

    def interrupt_second(**request):
        response = create(**request)
        if point.startswith("intent") and len(client.calls) == 2:
            raise DieAtSeal()
        return response

    save = extraction.atomic_json

    def interrupt_after_response(path, data):
        save(path, data)
        if point == "response" and len(client.calls) == 2 and path.name == "response-1.json":
            raise DieAtSeal()

    with monkeypatch.context() as crash:
        crash.setattr(client, "create", interrupt_second)
        crash.setattr(extraction, "atomic_json", interrupt_after_response)
        with pytest.raises(DieAtSeal):
            batch_pipeline.eligibility_batch(directory, client=client)

    if point.endswith("seal"):
        with monkeypatch.context() as crash:
            arm_seal_crash(crash)
            with pytest.raises(DieAtSeal):
                batch_pipeline.export_batch(directory)
        target = directory / "records" / (protocol["jobs"][1]["id"] + ".json")
        sealed = batch_pipeline._sealed(target)
        if point == "intent_legacy_seal":
            sealed.pop("eligibility_generation", None)
            batch_pipeline._seal(target, sealed)
        else:
            assert sealed.get("eligibility_generation") == str(Path(sealed["artifact_directory"]) / "eligibility")

    for report_only in (False, True):
        report = batch_pipeline.export_batch(directory, report_only=report_only)
        alpha, bravo = report["papers"]
        assert [alpha["values"], bravo["values"]] == [row["values"] for row in original]
        assert alpha["eligibility"]["judgement"]["status"] == "received"
        assert bravo["eligibility"]["judgement"]["status"] == "interrupted"
        assert bravo["workflow"]["meets_inclusion_criteria"] == original[1]["eligibility"]["value"]
        assert "inclusion_judgement_interrupted" in {f["code"] for f in bravo["eligibility"]["findings"]}
        assert bravo["cost"]["unknown_charges_possible"]
        assert report["stop"] is None

    monkeypatch.setattr(batch_pipeline, "_project_credential", lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.eligibility, "default_client", lambda: client)
    monkeypatch.setattr(batch_pipeline.study_identity, "default_client", lambda: None)
    batch_pipeline.run_batch(directory, resume=True, live=True)
    batch_pipeline.eligibility_batch(directory, live=True)
    assert len(client.calls) == 2


# Cleanup (2026-11-04): one pending descriptor and one final record; no pointer file.

@pytest.mark.parametrize("forced", [False, True])
def test_inclusion_check_leaves_only_the_final_record(multi_batch, forced):
    from tests.test_eligibility import FakeClient
    directory, protocol, runners = multi_batch(["Alpha"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    client = FakeClient()
    batch_pipeline.eligibility_batch(directory, client=client)
    if forced:
        batch_pipeline.eligibility_batch(directory, client=client, force=True)
    root = Path(job(protocol, "Alpha")["directory"])
    assert not (root / "eligibility-current.json").exists() and not (root / "eligibility-current.sha256").exists()
    assert not (root / "finalization.json").exists()
    report = batch_pipeline.export_batch(directory)
    row = report["papers"][0]
    assert row["eligibility"]["judgement"]["status"] == "received"
    assert len(row["attempts"]["eligibility"]) == (2 if forced else 1) and len(client.calls) == (2 if forced else 1)


def test_a_paper_is_finalized_from_one_record_build(multi_batch, monkeypatch):
    from contextlib import nullcontext
    from tests.test_eligibility import FakeClient
    from tests.test_study_identity import FakeCrossref
    directory, protocol, runners = multi_batch(["Alpha"])
    monkeypatch.setattr(batch_pipeline, "_project_credential", lambda *_: nullcontext())
    monkeypatch.setattr(batch_pipeline.study_identity, "default_client", lambda: FakeCrossref(items=[]))
    client = FakeClient()
    monkeypatch.setattr(batch_pipeline.eligibility, "default_client", lambda: client)
    monkeypatch.setattr(batch_pipeline, "run_full_routed_extraction", dispatch(runners))
    builds = []
    real = batch_pipeline._recover_run
    monkeypatch.setattr(batch_pipeline, "_recover_run", lambda *a, **k: builds.append(a[0]) or real(*a, **k))
    row = batch_pipeline.run_batch(directory, live=True)["papers"][0]
    assert row["status"] == "extracted" and row["eligibility"]["judgement"]["status"] == "received"
    assert len(client.calls) == 1
    # Delivery re-reads the sealed record; finalization itself recovers the run exactly once.
    assert len(builds) == 1, builds


# Worker-count option (2026-11-04): a rate test needs more than the four production workers.

def test_run_passes_an_explicit_worker_count_to_each_paper(multi_batch):
    directory, protocol, runners = multi_batch(["A"])
    seen = {}
    inner = runners["A"]
    def spy(**kwargs):
        seen.update(max_workers=kwargs["max_workers"], routing_workers=kwargs["routing_workers"])
        return inner(**kwargs)
    runners["A"] = spy
    batch_pipeline.run_batch(directory, runner=dispatch(runners), workers=8)
    assert seen == {"max_workers": 8, "routing_workers": 4}
    started = [json.loads(l) for l in (directory / "batch.jsonl").read_text().splitlines()][0]
    assert started["event"] == "batch_started" and started["workers"] == 8
    with pytest.raises(ValueError, match="workers"):
        batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners), workers=15)


def test_routed_extraction_accepts_up_to_fourteen_workers():
    from pipeline.full_routed_extraction import run_full_routed_extraction
    with pytest.raises(ValueError, match="1 to 14"):
        run_full_routed_extraction(report_dir="report", source_pdf="Input/paper.pdf", max_workers=15)
    with pytest.raises(ValueError, match="1 to 14"):
        run_full_routed_extraction(report_dir="report", source_pdf="Input/paper.pdf", max_workers=0)


def test_model_override_survives_resume_and_received_model_checks(multi_batch):
    model = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    directory, protocol, runners = multi_batch(["A", "B"])
    run = dispatch(runners)
    batch_pipeline.run_batch(directory, runner=run, only={"A": None}, model=model)
    with pytest.raises(ValueError, match="original extraction model"):
        batch_pipeline.run_batch(directory, runner=run, resume=True, model="different")
    report = batch_pipeline.run_batch(directory, runner=run, resume=True)
    assert not report.get("stop")
    assert all(paper["status"] == "extracted" for paper in report["papers"])
    for job in protocol["jobs"]:
        child = next(Path(job["directory"]).glob("**/extraction/protocol.json")).parent
        assert json.loads((child / "protocol.json").read_text())["settings"]["model"] == model
        result = json.loads((child / "run.json").read_text())
        assert {a["returned_model"] for a in result["attempts"]} == {model}
        assert result["extraction_cost"]["unpriced_attempts"] == 0
    starts = [json.loads(line) for line in (directory / "batch.jsonl").read_text().splitlines()]
    assert [e["model"] for e in starts if e["event"] == "batch_started"] == [model, model]


# Provider option (2026-11-04): the same model through the Vercel AI Gateway, with the answering host recorded.

def test_run_passes_the_provider_to_each_paper_and_the_child_records_it(multi_batch):
    from pipeline import full_schema_runtime as runtime
    from config import EXTRACTION_PROVIDERS, GATEWAY_API_PRICING
    directory, protocol, runners = multi_batch(["A"])
    seen = {}
    inner = runners["A"]
    def spy(**kwargs):
        seen["provider"] = kwargs.pop("provider", None)
        seen["model"] = kwargs.pop("model", None)
        seen["pricing"] = kwargs.get("pricing_snapshot", {}).get("version")
        return inner(**kwargs)
    runners["A"] = spy
    batch_pipeline.run_batch(directory, runner=dispatch(runners), provider="gateway", model="deepseek/deepseek-v4.1-flash")
    assert seen == {"provider": "gateway", "model": "deepseek/deepseek-v4.1-flash", "pricing": GATEWAY_API_PRICING["version"]}
    started = [json.loads(l) for l in (directory / "batch.jsonl").read_text().splitlines()][0]
    assert started["provider"] == "gateway" and started["model"] == "deepseek/deepseek-v4.1-flash"
    assert EXTRACTION_PROVIDERS["gateway"] == {"base_url": "https://ai-gateway.vercel.sh/v1", "api_key_env": "AI_GATEWAY_API_KEY"}
    assert GATEWAY_API_PRICING["models"]["deepseek/deepseek-v4.1-flash"]["output"] == "1.20"
    with pytest.raises(ValueError, match="provider"):
        batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners), provider="nebius")
    assert runtime._profile({"reasoning": "medium", "provider": "gateway"})["provider"] == "gateway"
    with pytest.raises(ValueError, match="provider"):
        runtime._profile({"reasoning": "medium", "provider": "elsewhere"})


def test_a_received_attempt_records_the_answering_host(synthetic_source):
    from pipeline import full_schema_runtime as runtime
    project, pdf, report, routes = synthetic_source
    category = "meditation_group"

    class Routed(FictionalClient):
        def create(self, **request):
            raw = super().create(**request)
            raw["providerMetadata"] = {"gateway": {"routing": {"finalProvider": "baseten", "attempts": [{"secret": "SENTINEL"}]}}}
            return raw

    directory = project / "hosted"
    runtime.prepare_full_run(directory, report_dir=report, source_pdf=pdf, packets={category: routes[category]},
                             categories=[category], project_root=project, provider="gateway")
    protocol = json.loads((directory / "protocol.json").read_text())
    assert protocol["provider"] == "gateway"
    result = runtime.run_full_prepared(directory, clients={category: Routed(category)})
    attempt = result["categories"][category]["attempts"][0]
    assert attempt["served_by"] == "baseten"
    assert "SENTINEL" not in json.dumps(attempt)


# Gateway host pinning (2026-11-04): the gateway picks a host unless told which; the pipeline records and prices it.

def test_a_pinned_host_enters_the_request_and_the_answering_host_and_cost_are_recorded(multi_batch):
    from dataclasses import replace
    from config import ExtractionSettings, GATEWAY_API_PRICING
    from pipeline.full_schema_requests import build_full_request
    from pipeline.extraction import _served_by
    from pipeline.pricing import estimate_response_cost
    settings = replace(ExtractionSettings(), model="deepseek/deepseek-v4.1-flash", host="deepseek")
    request = build_full_request("meditation_group", "# Methods\nText.", {"warnings": []}, settings)
    assert request["extra_body"] == {"providerOptions": {"gateway": {"only": ["deepseek"]}}}
    assert "extra_body" not in build_full_request("meditation_group", "# Methods\nText.", {"warnings": []}, ExtractionSettings())
    raw = {"model": "deepseek/deepseek-v4.1-flash", "service_tier": "auto",
           "usage": {"input_tokens": 100, "output_tokens": 50, "input_tokens_details": {"cached_tokens": 0}},
           "provider_metadata": {"gateway": {"routing": {"finalProvider": "deepseek"}, "cost": "0.0000294", "marketCost": "0.0000294"}}}
    assert _served_by(raw) == "deepseek"
    cost = estimate_response_cost(raw, GATEWAY_API_PRICING, {"model": "deepseek/deepseek-v4.1-flash"})
    assert cost["known_cost_usd"] == 0.0000294 and cost["complete"] is True and cost["billing_mode"] == "gateway_reported"
    directory, protocol, runners = multi_batch(["A"])
    seen = {}
    inner = runners["A"]
    def spy(**kwargs):
        seen["host"] = kwargs.pop("host", None); kwargs.pop("provider", None); kwargs.pop("model", None)
        return inner(**kwargs)
    runners["A"] = spy
    batch_pipeline.run_batch(directory, runner=dispatch(runners), provider="gateway", model="deepseek/deepseek-v4.1-flash", host="deepseek")
    assert seen["host"] == "deepseek"
    assert json.loads((directory / "started.json").read_text())["host"] == "deepseek"
    with pytest.raises(ValueError, match="host"):
        batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners), host="fireworks")


# Reasoning effort option (2026-11-04): calibrate a host's thinking budget against the production profile.

def test_run_passes_an_explicit_reasoning_effort_to_each_paper(multi_batch):
    directory, protocol, runners = multi_batch(["A"])
    seen = {}
    inner = runners["A"]
    def spy(**kwargs):
        seen["reasoning"] = kwargs.pop("reasoning", None)
        return inner(**kwargs)
    runners["A"] = spy
    batch_pipeline.run_batch(directory, runner=dispatch(runners), reasoning="low")
    assert seen["reasoning"] == "low"
    assert json.loads((directory / "started.json").read_text())["reasoning"] == "low"
    with pytest.raises(ValueError, match="reasoning"):
        batch_pipeline.run_batch(directory, resume=True, runner=dispatch(runners), reasoning="medium")
    with pytest.raises(ValueError, match="reasoning"):
        batch_pipeline.run_batch(directory, runner=dispatch(runners), reasoning="max")


def test_prepared_qwen_backup_runs_and_recovers_using_only_the_gateway(multi_batch, monkeypatch):
    import openai
    from pipeline import classification, eligibility
    from tests.test_eligibility import ALL_MET, response

    directory, protocol, _ = multi_batch(["Alpha", "Bravo"], backup="qwen")
    model = "alibaba/qwen3.8-flash"
    assert protocol["backup"] == "qwen"
    assert model in protocol["pricing"]["extraction"]["models"]
    calls = []

    class Gateway:
        def __init__(self, *, base_url, api_key, max_retries):
            assert base_url == "https://ai-gateway.vercel.sh/v1"
            assert api_key == "fictional-gateway"
            self.responses = self

        def create(self, **request):
            category = request["text"]["format"]["name"]
            calls.append(category)
            assert request["model"] == model
            assert request["extra_body"] == {"providerOptions": {"gateway": {"only": ["alibaba"]}}}
            assert request["temperature"] == 0
            if category == eligibility.REQUEST_NAME:
                assert request["max_output_tokens"] == 4000 and request["reasoning"]["effort"] == "medium"
                raw = response(ALL_MET)
                raw.update(id=f"eligibility-{calls.count(category)}", model=model, reasoning=request["reasoning"])
            else:
                assert request["max_output_tokens"] == 16000 and request["reasoning"]["effort"] == "low"
                raw = FictionalClient(category).create(**request)
            raw["provider_metadata"] = {"gateway": {"cost": "0.001234", "routing": {"finalProvider": "alibaba"}}}
            return raw

        def close(self):
            pass

    class Jev:
        def evaluate(self, request, *, timeout):
            return {"model": request["model"], "answers": {
                key: {"type": "boolean", "probability": .90} for key in request["questions"]},
                "usage": {"inputTokens": 100, "outputTokens": 10}}

    monkeypatch.setenv("AI_GATEWAY_API_KEY", "fictional-gateway")
    monkeypatch.delenv("NEBIUS_API_KEY", raising=False)
    monkeypatch.setattr(batch_pipeline, "_project_credential", lambda *_: pytest.fail("Opened Nebius credential"))
    monkeypatch.setattr(batch_pipeline.study_identity, "default_client", lambda: None)
    monkeypatch.setattr(classification, "JevClient", Jev)
    monkeypatch.setattr(openai, "OpenAI", Gateway)

    with pytest.raises(ValueError):
        batch_pipeline.run_batch(directory, live=True, provider="nebius")
    assert not (directory / "started.json").exists() and not calls

    # Alpha's received inclusion response is on disk, but the record was not published.
    alpha_record = directory / "records" / (job_id(protocol, "Alpha") + ".json")
    original_seal = batch_pipeline._seal
    def crash_before_publication(path, row):
        if path == alpha_record:
            raise DieAtSeal()
        return original_seal(path, row)

    with monkeypatch.context() as crash:
        crash.setattr(batch_pipeline, "_seal", crash_before_publication)
        with pytest.raises(DieAtSeal):
            batch_pipeline.run_batch(directory, live=True)
    assert calls.count(eligibility.REQUEST_NAME) == 1

    report = batch_pipeline.run_batch(directory, resume=True, live=True)
    assert not report.get("stop") and calls.count(eligibility.REQUEST_NAME) == 2
    for row in report["papers"]:
        paper_dir = Path(job(protocol, row["paper"])["directory"])
        assert json.loads((paper_dir / "frozen.json").read_text())["profile"]["reasoning"] == "low"
        assert json.loads((paper_dir / "run.json").read_text())["settings"]["reasoning_effort"] == "low"
        assert json.loads((paper_dir / "extraction/protocol.json").read_text())["settings"]["reasoning_effort"] == "low"
        assert row["eligibility"]["judgement"]["status"] == "received"
        assert len(row["attempts"]["extraction"]) >= 14
        assert all(c["requested_reasoning"] == "low" for c in row["categories"] if c["attempts"])
        for attempt in row["attempts"]["eligibility"] + row["attempts"]["extraction"]:
            assert attempt["returned_model"] == model
            assert attempt["cost_estimate"]["known_cost_usd"] == pytest.approx(.001234)

    prior_calls = len(calls)
    replay = batch_pipeline.eligibility_batch(directory, live=True, force=True)
    assert len(replay["eligibility_replay"]["checked"]) == 2
    assert calls[prior_calls:] == [eligibility.REQUEST_NAME] * 2
    for row in report["papers"] + replay["papers"]:
        attribution = row["workflow"]["extracted_by"]
        assert "Vercel AI Gateway" in attribution and model in attribution and "Nebius" not in attribution


def test_the_command_line_always_prepares_qwen_and_offers_no_other_model(synthetic_source, monkeypatch):
    from functools import partial
    from pipeline.production_profile import NEW_BATCHES_USE

    project, pdf, report, _ = synthetic_source
    sources = project / "sources.json"
    sources.write_text(json.dumps({file_hash(pdf): {"report_dir": str(report)}}))
    monkeypatch.setattr(batch_pipeline, "prepare_batch",
                        partial(batch_pipeline.prepare_batch, project_root=project, parser=LocalParser()))
    directory = project / "new"
    batch_pipeline.main(["prepare", str(directory), "--input-dir", str(pdf.parent), "--sources", str(sources)])
    protocol = batch_pipeline.verify_batch(directory)
    assert protocol["backup"] == NEW_BATCHES_USE == "qwen" and len(protocol["jobs"]) == 1
    monkeypatch.setattr(batch_pipeline, "run_batch", lambda *a, **k: pytest.fail("started a run"))
    monkeypatch.setattr(batch_pipeline, "eligibility_batch", lambda *a, **k: pytest.fail("replayed the inclusion check"))
    for command, *flags in (("eligibility",), ("eligibility", "--live", "--force"), ("prepare", "--backup", "qwen"), ("resume", "--live", "--force"),
                            ("run", "--live", "--model", "x"), ("run", "--live", "--provider", "nebius"),
                            ("run", "--live", "--host", "x"), ("run", "--live", "--reasoning", "low")):
        with pytest.raises(SystemExit) as rejected:
            batch_pipeline.main([command, str(directory), *flags])
        assert rejected.value.code == 2, (command, flags)
    assert not (directory / "started.json").exists()


def test_the_command_line_starts_exactly_the_run_it_was_asked_for(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(batch_pipeline, "run_batch", lambda *a, **k: calls.append((a, k)) or {"totals": {}})
    monkeypatch.setattr(batch_pipeline, "export_batch", lambda *a, **k: {"totals": {}})
    monkeypatch.setattr(batch_pipeline, "prepare_batch", lambda *a, **k: pytest.fail("prepared"))
    directory = str(tmp_path / "batch")
    asked = {"live": False, "resume": False, "only": None, "workers": None}
    for argv, changed in ((["run", directory], {}), (["run", directory, "--live"], {"live": True}),
                          (["resume", directory, "--live"], {"live": True, "resume": True}),
                          (["run", directory, "--live", "--workers", "3"], {"live": True, "workers": 3}),
                          (["run", directory, "--live", "--only", "Alpha=neural_measures"],
                           {"live": True, "only": batch_pipeline.parse_only(["Alpha=neural_measures"])})):
        calls.clear()
        batch_pipeline.main(argv)
        assert calls == [((Path(directory),), {**asked, **changed})], argv
    calls.clear()
    for argv in (["prepare", directory, "--live"], ["export", directory, "--live"], ["report", directory, "--live"],
                 ["resume", directory, "--live", "--only", "Alpha"]):
        with pytest.raises(SystemExit) as rejected:
            batch_pipeline.main(argv)
        assert rejected.value.code == 2, argv
    for command in ("export", "report"):
        batch_pipeline.main([command, directory])
    assert not calls


# Preparation: one unpreparable paper costs that paper; source checks flag odd files.

def test_prepare_records_a_paper_that_cannot_be_parsed_and_prepares_the_others(multi_batch, monkeypatch):
    real = batch_pipeline._source

    def source(paper, *args):
        if paper["paper"] == "B":
            raise ValueError("Page slices lose or duplicate source text: #/texts/9")
        return real(paper, *args)
    monkeypatch.setattr(batch_pipeline, "_source", source)
    directory, protocol, runners = multi_batch(["A", "B", "C"])
    assert [j["paper"] for j in protocol["jobs"]] == ["A", "C"]
    assert protocol["nominal_llm_calls_maximum"] == 2 * 15
    [skipped] = protocol["not_prepared"]
    assert skipped["paper"] == "B" and skipped["stage"] == "parse" and skipped["error_type"] == "ValueError"
    assert "could not produce a complete, checked text" in skipped["note"] and "No request was sent" in skipped["note"]
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    assert delivered["totals"]["not_prepared"] == 1 and delivered["not_prepared"][0]["paper"] == "B"
    report = (directory / "report.md").read_text()
    assert "Papers not prepared" in report and "| B |" in report


def test_prepare_skips_a_repeat_download_of_a_processed_paper(multi_batch, monkeypatch):
    from pipeline import source_checks

    def index(root):
        # An earlier batch processed another download of A: same text, different file.
        [export] = Path(root).glob("Output/reports/A-*/*/document.md")
        return [("Old download", "f" * 64, source_checks.signature(export.read_text()))]
    monkeypatch.setattr(source_checks, "processed_index", index)
    directory, protocol, runners = multi_batch(["A"])
    assert protocol["jobs"] == [] and protocol["nominal_llm_calls_maximum"] == 0
    [skipped] = protocol["not_prepared"]
    assert skipped["paper"] == "A" and skipped["stage"] == "duplicate"
    assert skipped["duplicate_of"]["paper"] == "Old download" and skipped["duplicate_of"]["overlap"] == 1.0
    assert "already been processed" in skipped["note"] and "Old download" in skipped["note"]


def test_source_flags_reach_the_readiness_template_report_and_run_status_sheet(multi_batch):
    from openpyxl import load_workbook
    directory, protocol, runners = multi_batch(["10.1016_j.pec.2016.08.018", "A"])
    flagged = job(protocol, "10.1016_j.pec.2016.08.018")
    assert "source_doi_mismatch" in [f["code"] for f in flagged["source_flags"]]
    template = json.loads((directory / "source-readiness-template.json").read_text())
    notes = {r["doc_id"]: r["notes"] for r in template["papers"]}
    assert any("10.1016/j.pec.2016.08.018" in n for n in notes[flagged["doc_id"]])
    delivered = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    row = next(p for p in delivered["papers"] if p["paper"] == "10.1016_j.pec.2016.08.018")
    assert row["review_flags"]["source_doi_mismatch"] == 1 and "intended paper" in row["source_note"]
    assert row["failure_note"] == ""
    assert delivered["totals"]["review_flags"]["source_doi_mismatch"] == 1
    sheet = load_workbook(directory / "extracted_studies.xlsx")["Run status"]
    by_paper = {sheet.cell(r, 1).value: r for r in range(2, 4)}
    assert "intended paper" in sheet.cell(by_paper["10.1016_j.pec.2016.08.018"], 16).value
    assert "source_doi_mismatch" in sheet.cell(by_paper["10.1016_j.pec.2016.08.018"], 15).value
    assert "intended paper" in (directory / "report.md").read_text()


def test_prepare_sets_aside_a_paper_whose_routing_request_cannot_be_built(multi_batch, monkeypatch):
    # The 75-paper run of 2026-11-05 stopped in prepare at a 37-page document too long for the Jev request bound.
    from pipeline import programme_routing
    real = programme_routing.prepare_routing

    def prepare_routing(markdown, source, *args, **kwargs):
        if "/B-" in source["report_dir"]:
            raise ValueError("Jev payload exceeds frozen request/per-question context bound")
        return real(markdown, source, *args, **kwargs)
    monkeypatch.setattr(programme_routing, "prepare_routing", prepare_routing)
    directory, protocol, runners = multi_batch(["A", "B", "C"])
    assert [j["paper"] for j in protocol["jobs"]] == ["A", "C"]
    [skipped] = protocol["not_prepared"]
    assert skipped["paper"] == "B" and skipped["stage"] == "routing" and skipped["error_type"] == "ValueError"
    assert "too long" in skipped["note"] and "No request was sent" in skipped["note"]
    assert not list((directory / "prepared").glob("*/"))[2:]   # nothing half-written for B
