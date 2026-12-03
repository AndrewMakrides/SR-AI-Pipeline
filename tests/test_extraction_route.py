"""The opt-in extraction config: the researcher's Responses host for extraction and inclusion (offline).

Live entry paths run end to end with the real OpenAI SDK over an in-memory transport and the real
Jev client over a fake opener: no socket is opened and no key is real.
"""
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import threading

import httpx2
import openai
import pytest
from pypdf import PdfWriter

from config import ExtractionSettings
from main import process_pdf
from pipeline import batch_pipeline, classification, eligibility, extraction_route, study_identity
from pipeline.full_schema_registry import REGISTRY
from pipeline.full_schema_requests import build_full_request
from pipeline.pricing import estimate_response_cost
from pipeline.production_profile import JEV_MODEL, QWEN_BACKUP
from pipeline.runtime_policy import CredentialError, FrozenIntegrityError, model_matches, stop_reason_for
from pipeline.storage import file_hash
from tests.test_portable_runtime import synthetic_source  # noqa: F401  (fixture)
from tests.test_processing import LocalParser

HOST_SECRET = "host-secret-value-9f3c"
JEV_SECRET = "jev-secret-value-41aa"
ENDPOINT = "https://llm.example.test/v1"
MODEL = "example-mini"


def config(tmp_path, body, name="route.toml"):
    path = tmp_path / name
    path.write_text(body)
    return path


def route_text(endpoint=ENDPOINT, model=MODEL, key_env="EXAMPLE_HOST_KEY"):
    return f'[provider]\nendpoint = "{endpoint}"\nmodel = "{model}"\nkey_env = "{key_env}"\n'


ROUTE = extraction_route.parse(route_text())


# ---------------------------------------------------------------- the config file

@pytest.mark.parametrize("endpoint, base", [
    ("https://llm.example.test/v1", "https://llm.example.test/v1"),
    ("https://llm.example.test/v1/", "https://llm.example.test/v1"),
    ("https://llm.example.test/v1/responses", "https://llm.example.test/v1"),
    ("https://LLM.example.test:8443/api/v1/responses/", "https://llm.example.test:8443/api/v1"),
    ("http://localhost:11434/v1", "http://localhost:11434/v1"),
    ("http://127.0.0.1:8080/v1/responses", "http://127.0.0.1:8080/v1"),
    ("http://[::1]:8080/v1", "http://[::1]:8080/v1"),
])
def test_an_endpoint_is_a_base_url_or_the_full_responses_url(endpoint, base):
    route = extraction_route.parse(route_text(endpoint=endpoint))
    assert route["endpoint"] == base and route["responses_url"] == base + "/responses"
    assert extraction_route.validate(route) == route


@pytest.mark.parametrize("endpoint, key_env, model", [
    ("https://api.tokenfactory.nebius.com/v1/responses", "NEBIUS_API_KEY", "deepseek-ai/DeepSeek-V4.1-Flash-1017"),
    ("https://api.openai.com/v1", "OPENAI_API_KEY", "gpt-5.4-mini-2026-03-17"),
    ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "openai/gpt-5.4-mini"),
    ("https://ai-gateway.vercel.sh/v1", "AI_GATEWAY_API_KEY", "alibaba/qwen3.8-flash"),
])
def test_documented_provider_triplets_are_accepted(endpoint, key_env, model):
    route = extraction_route.parse(route_text(endpoint=endpoint, model=model, key_env=key_env))
    assert (route["model"], route["key_env"]) == (model, key_env)
    assert route["gateway_reported_cost"] is (endpoint.startswith("https://ai-gateway.vercel.sh"))


@pytest.mark.parametrize("body, message", [
    (route_text(endpoint="http://llm.example.test/v1"), "https"),
    (route_text(endpoint="ftp://llm.example.test/v1"), "https"),
    (route_text(endpoint="https://user:SECRETPASS@llm.example.test/v1"), "credentials"),
    (route_text(endpoint="https://llm.example.test/v1?api_key=SECRETPASS"), "query"),
    (route_text(endpoint="https://llm.example.test/v1#SECRETPASS"), "fragment"),
    (route_text(endpoint="https:///v1"), "host"),
    (route_text(model="two words"), "model"),
    (route_text(key_env="sk-SECRETPASS"), "key_env"),
    (route_text(key_env="AI_GATEWAY_API_KEY"), "ai-gateway.vercel.sh"),
    (route_text(key_env="NEBIUS_API_KEY"), "api.tokenfactory.nebius.com"),
    (route_text(key_env="OPENAI_API_KEY"), "api.openai.com"),
    (route_text() + 'api_key = "SECRETPASS"\n', "api_key"),
    ('[provider]\nendpoint = "https://llm.example.test/v1"\nmodel = "m"\n', "key_env"),
    (route_text() + '[other]\nx = 1\n', "exactly one"),
    ("endpoint = 'SECRETPASS", "TOML"),
])
def test_a_wrong_config_is_refused_without_echoing_its_values(body, message):
    with pytest.raises(extraction_route.ExtractionRouteError) as refused:
        extraction_route.parse(body)
    assert message in str(refused.value) and "SECRETPASS" not in str(refused.value)


def test_a_missing_config_file_is_named(tmp_path):
    with pytest.raises(extraction_route.ExtractionRouteError, match="Cannot read"):
        extraction_route.load(tmp_path / "absent.toml")


def test_a_frozen_route_that_was_edited_is_refused():
    for change in ({"endpoint": "https://other.example.test/v1"}, {"key_env": "AI_GATEWAY_API_KEY"},
                   {"responses_url": "https://other.example.test/v1/responses"}, {"extra": 1}):
        with pytest.raises(extraction_route.ExtractionRouteError):
            extraction_route.validate({**ROUTE, **change})


def test_the_key_comes_only_from_the_named_variable(monkeypatch):
    monkeypatch.delenv("EXAMPLE_HOST_KEY", raising=False)
    monkeypatch.setenv("AI_GATEWAY_API_KEY", JEV_SECRET)
    with pytest.raises(CredentialError, match="EXAMPLE_HOST_KEY") as missing:
        extraction_route.api_key(ROUTE)
    assert JEV_SECRET not in str(missing.value)
    monkeypatch.setenv("EXAMPLE_HOST_KEY", " ")
    with pytest.raises(CredentialError):
        extraction_route.api_key(ROUTE)
    monkeypatch.setenv("EXAMPLE_HOST_KEY", HOST_SECRET)
    assert extraction_route.api_key(ROUTE) == HOST_SECRET


# ---------------------------------------------------------------- requests and checks

def _packet_request(settings, category="meditation_group"):
    source = {"study_id": "x", "doc_id": "d", "parse_id": "p", "source_pdf": "x.pdf", "report_dir": "r",
              "markdown_sha256": "m", "manifest_sha256": "n", "export_identity": "e", "context_scope": "selected_sections"}
    return build_full_request(category, "# Methods\n\nText.", source, settings)


def test_a_route_request_carries_no_temperature_or_vercel_host_pin():
    extraction = _packet_request(extraction_route.extraction_settings(ROUTE))
    inclusion = eligibility.build_request({"values": {}, "field_availability": {}},
                                          extraction_route.eligibility_settings(ROUTE))
    for request in (extraction, inclusion):
        assert request["model"] == MODEL and "temperature" not in request and "extra_body" not in request
        assert "providerOptions" not in json.dumps(request)
    assert extraction["reasoning"] == {"effort": QWEN_BACKUP.reasoning}
    assert inclusion["reasoning"] == {"effort": QWEN_BACKUP.eligibility_reasoning}
    assert inclusion["max_output_tokens"] == 4000


def test_the_default_qwen_request_is_unchanged():
    request = _packet_request(QWEN_BACKUP.extraction_settings())
    assert request["model"] == "alibaba/qwen3.8-flash" and request["temperature"] == 0.0
    assert request["extra_body"] == {"providerOptions": {"gateway": {"only": ["alibaba"]}}}
    assert request["reasoning"] == {"effort": "low"} and request["max_output_tokens"] == 16000


@pytest.mark.parametrize("returned, custom, matches", [
    ("example-mini", False, True), ("example-mini", True, True), (None, True, True),
    ("example-mini-2026-03-17", True, True), ("example-mini-20260317", True, True),
    ("example-mini-2026-03-17", False, False),
    ("example-mini-pro", True, False), ("example-mini-pro-2026-03-17", True, False),
    ("other-model", True, False), ("example-mini-2026-03", True, False),
])
def test_only_a_custom_route_accepts_the_dated_snapshot_of_its_model(returned, custom, matches):
    assert model_matches("example-mini", returned, dated_alias=custom) is matches
    attempt = {"status": "received", "returned_model": returned, "returned_reasoning": None,
               "requested_reasoning_effort": "low"}
    reason = stop_reason_for(attempts=[attempt], model="example-mini", reasoning="low", dated_alias=custom)
    assert reason == (None if matches else "model_configuration_conflict")


def test_an_omitted_effort_is_not_a_conflict_and_a_changed_one_still_is():
    base = {"status": "received", "returned_model": MODEL, "requested_reasoning_effort": "low"}
    for returned in (None, {}, {"effort": None}, {"effort": "low"}):
        assert stop_reason_for(attempts=[{**base, "returned_reasoning": returned}], model=MODEL,
                               reasoning="low", dated_alias=True) is None
    assert stop_reason_for(attempts=[{**base, "returned_reasoning": {"effort": "high"}}], model=MODEL,
                           reasoning="low", dated_alias=True) == "reasoning_configuration_conflict"


def test_a_host_reported_charge_counts_only_on_the_gateway():
    raw = {"model": MODEL, "usage": {"input_tokens": 10, "output_tokens": 5},
           "providerMetadata": {"gateway": {"cost": "0.5"}}}
    off_gateway = estimate_response_cost(raw, extraction_route.pricing(ROUTE))
    assert off_gateway["estimated_cost_usd"] is None and off_gateway["known_cost_usd"] == 0.0
    gateway = extraction_route.parse(route_text(endpoint="https://ai-gateway.vercel.sh/v1", key_env="AI_GATEWAY_API_KEY"))
    assert estimate_response_cost(raw, extraction_route.pricing(gateway))["estimated_cost_usd"] == 0.5


# ---------------------------------------------------------------- batches, end to end

class Wire:
    """Every request the SDK and the Jev client send, with the answers a host would give."""

    def __init__(self, *, returned_model=None, reasoning="echo"):
        self.responses, self.jev, self.lock = [], [], threading.Lock()
        self.returned_model, self.reasoning = returned_model, reasoning

    def handle(self, request):
        body = json.loads(request.content)
        with self.lock:
            self.responses.append({"url": str(request.url), "authorization": request.headers.get("authorization"),
                                   "headers": dict(request.headers), "body": body})
        name = body["text"]["format"]["name"]
        if name == eligibility.REQUEST_NAME:
            verdict = {"verdict": "met", "fields": "AD", "reason": ""}
            answer = {key: verdict for key in ("design", "intervention", "population", "majority")}
        else:
            values = {key: "N/R" for key in REGISTRY[name].model_keys}
            for key in values:
                if key.endswith("_outcome_present"):
                    values[key] = None
            if name == "comparator_condition":
                values["intervention_type"] = ["N/R", "N/R"]
            answer = {"values": values, "evidence": [], "arm_accounting": "incomplete"}
        returned = {"id": f"resp_{len(self.responses)}", "object": "response", "created_at": 1, "status": "completed",
                    "model": self.returned_model or body["model"], "parallel_tool_calls": False, "tool_choice": "auto",
                    "tools": [], "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                                           "input_tokens_details": {"cached_tokens": 0},
                                           "output_tokens_details": {"reasoning_tokens": 5}},
                    "output": [{"type": "message", "id": "msg", "role": "assistant", "status": "completed",
                                "content": [{"type": "output_text", "text": json.dumps(answer), "annotations": []}]}]}
        if self.reasoning == "echo":
            returned["reasoning"] = body.get("reasoning")
        return httpx2.Response(200, json=returned)

    def install(self, monkeypatch):
        real = openai.OpenAI
        wire = self

        def client(**kwargs):
            return real(**kwargs, http_client=httpx2.Client(transport=httpx2.MockTransport(wire.handle)))
        monkeypatch.setattr(openai, "OpenAI", client)

        class Reply:
            status = 200

            def __init__(self, data):
                self.data = data

            def read(self, limit):
                return self.data[:limit]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        class Opener:
            def open(self, call, timeout):
                request = json.loads(call.data)
                with wire.lock:
                    wire.jev.append({"url": call.full_url, "authorization": call.get_header("Authorization")})
                return Reply(json.dumps({"model": JEV_MODEL, "usage": {"inputTokens": 1000, "outputTokens": 10},
                    "answers": {key: {"type": "boolean", "probability": .9} for key in request["questions"]},
                    "providerMetadata": {"gateway": {"cost": "0.000042"}}}).encode())
        monkeypatch.setattr(classification, "build_opener", lambda *a: Opener())
        monkeypatch.setattr(study_identity, "default_client", lambda: None)
        return self


@pytest.fixture
def batch(tmp_path, monkeypatch):
    """``batch(names, route=None) -> directory``: a prepared, readiness-complete batch under a fake project."""
    monkeypatch.setenv("AI_GATEWAY_API_KEY", JEV_SECRET)
    monkeypatch.setenv("EXAMPLE_HOST_KEY", HOST_SECRET)

    def build(names, route=None):
        project = tmp_path / "project"
        (project / "Input").mkdir(parents=True, exist_ok=True)
        sources = {}
        for number, name in enumerate(names):
            pdf = project / "Input" / (name + ".pdf")
            writer = PdfWriter()
            writer.add_blank_page(width=300 + 10 * number, height=400)
            writer.write(pdf)
            report = process_pdf(str(pdf), project_root=project, parser=LocalParser()).report_path.parent
            sources[file_hash(pdf)] = {"report_dir": str(report)}
        directory = project / "batch"
        batch_pipeline.prepare_batch(directory, project_root=project, sources=sources, parser=LocalParser(),
                                     backup="qwen", extraction_route=route)
        review = json.loads((directory / "source-readiness-template.json").read_text())
        for row in review["papers"]:
            row.update(status="ready", table_pages_checked=True, images_checked=True, reviewer="test")
        (directory / "source-readiness.json").write_text(json.dumps(review))
        return directory
    return build


def _secrets_absent(directory):
    for path in Path(directory).rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert HOST_SECRET.encode() not in data and JEV_SECRET.encode() not in data, path


def test_default_batch_still_sends_qwen_to_the_gateway_with_the_gateway_key(batch, monkeypatch):
    wire = Wire().install(monkeypatch)
    directory = batch(["Alpha"])
    protocol = json.loads((directory / "protocol.json").read_text())
    assert protocol["backup"] == "qwen" and "extraction_route" not in protocol
    report = batch_pipeline.run_batch(directory, live=True)
    assert not report["stop"] and report["papers"][0]["status"] in {"extracted", "partial"}
    assert wire.responses and wire.jev
    for call in wire.responses:
        assert call["url"] == "https://ai-gateway.vercel.sh/v1/responses"
        assert call["authorization"] == "Bearer " + JEV_SECRET
        assert call["body"]["model"] == QWEN_BACKUP.model
    extraction = [c["body"] for c in wire.responses if c["body"]["text"]["format"]["name"] != eligibility.REQUEST_NAME]
    inclusion = [c["body"] for c in wire.responses if c["body"]["text"]["format"]["name"] == eligibility.REQUEST_NAME]
    assert len(inclusion) == 1 and extraction
    assert all(b["temperature"] == 0.0 and b["providerOptions"] == {"gateway": {"only": ["alibaba"]}} for b in extraction + inclusion)
    assert {b["reasoning"]["effort"] for b in extraction} == {"low"} and inclusion[0]["reasoning"] == {"effort": "medium"}
    assert all(c["url"] == classification.JEV_ENDPOINT and c["authorization"] == "Bearer " + JEV_SECRET for c in wire.jev)
    # Qwen rates still price the calls (the gateway-reported charge is absent from these fake answers).
    assert report["totals"]["cost"]["unpriced_attempts"] == 0
    _secrets_absent(directory)


def test_custom_batch_sends_extraction_and_inclusion_to_its_host_and_jev_to_vercel(batch, monkeypatch, tmp_path):
    wire = Wire(returned_model=MODEL + "-2026-03-17", reasoning="omitted").install(monkeypatch)
    monkeypatch.setenv("OPENAI_ORG_ID", "org-inherited")
    route = extraction_route.load(config(tmp_path, route_text(endpoint=ENDPOINT + "/responses")))
    directory = batch(["Alpha"], route=route)
    protocol = json.loads((directory / "protocol.json").read_text())
    assert protocol["backup"] == "custom" and protocol["extraction_route"] == route
    assert protocol["profile"]["provider"] == "custom" and protocol["profile"]["route"] == route
    assert protocol["pricing"]["extraction"]["models"] == {}
    assert protocol["jobs"][0]["eligibility_settings"]["model"] == MODEL

    report = batch_pipeline.run_batch(directory, live=True)
    assert not report["stop"], report["stop"]
    paper = report["papers"][0]
    assert paper["status"] in {"extracted", "partial"} and paper["eligibility"]["value"] in {"Yes", "Yes*", "No"}
    assert paper["eligibility"]["judgement"]["status"] == "received"
    extraction = [c for c in wire.responses if c["body"]["text"]["format"]["name"] != eligibility.REQUEST_NAME]
    inclusion = [c for c in wire.responses if c["body"]["text"]["format"]["name"] == eligibility.REQUEST_NAME]
    assert extraction and len(inclusion) == 1
    for call in wire.responses:
        assert call["url"] == ENDPOINT + "/responses"
        assert call["authorization"] == "Bearer " + HOST_SECRET
        assert "openai-organization" not in call["headers"] and "openai-project" not in call["headers"]
        body = call["body"]
        assert body["model"] == MODEL and "temperature" not in body and "providerOptions" not in body
    assert {c["body"]["reasoning"]["effort"] for c in extraction} == {"low"}
    assert inclusion[0]["body"]["reasoning"] == {"effort": "medium"}
    assert wire.jev and all(c["url"] == classification.JEV_ENDPOINT and c["authorization"] == "Bearer " + JEV_SECRET
                            for c in wire.jev)
    cost = report["totals"]["cost"]
    assert cost["unpriced_attempts"] == len(wire.responses) and cost["estimated_cost_usd"] is None
    assert cost["known_cost_usd"] == pytest.approx(0.000042 * len(wire.jev))
    assert report["extraction_route"] == {"responses_url": ENDPOINT + "/responses", "model": MODEL, "key_env": "EXAMPLE_HOST_KEY"}
    assert "custom Responses endpoint" in report["papers"][0]["workflow"]["extracted_by"]
    _secrets_absent(directory)

    # Offline delivery needs no key, recomputes the same accounting and says where the calls went.
    monkeypatch.delenv("EXAMPLE_HOST_KEY")
    monkeypatch.delenv("AI_GATEWAY_API_KEY")
    monkeypatch.setattr(openai, "OpenAI", lambda **_: pytest.fail("offline export opened a client"))
    again = batch_pipeline.export_batch(directory)
    assert again["totals"]["cost"] == cost
    assert "Extraction route: **example-mini at https://llm.example.test/v1/responses" in (directory / "report.md").read_text()


INHERITED_HEADERS = "Authorization: Bearer inherited-ambient-token\nX-Inherited-Tenant: other-service\nOpenAI-Organization: org-ambient"


def _ask(made):
    made.responses.create(model=MODEL, input="ping", text={"format": {"type": "json_schema", "name": "probe",
                                                                     "schema": {"type": "object"}}})


def test_a_route_client_ignores_inherited_custom_headers_and_keeps_its_own_key(monkeypatch):
    """The real SDK reads OPENAI_CUSTOM_HEADERS at construction; none of it reaches a researcher's host."""
    seen = []

    def handle(request):
        seen.append(dict(request.headers))
        return httpx2.Response(500, json={})   # the request itself is all this test needs
    real = openai.OpenAI
    monkeypatch.setattr(openai, "OpenAI", lambda **kw: real(**kw, http_client=httpx2.Client(transport=httpx2.MockTransport(handle))))
    monkeypatch.setenv("EXAMPLE_HOST_KEY", HOST_SECRET)
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", INHERITED_HEADERS)
    monkeypatch.setenv("OPENAI_ORG_ID", "org-inherited")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "proj-inherited")
    # Clients built side by side share one environment; each is cleaned on its own instance.
    made, errors = [], []

    def build():
        try:
            made.append(extraction_route.client(ROUTE))
        except Exception as exc:   # pragma: no cover - reported below
            errors.append(exc)
    threads = [threading.Thread(target=build) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors and len(made) == 8
    for one in made:
        with pytest.raises(openai.APIStatusError):
            _ask(one)
    assert len(seen) == 8
    for headers in seen:
        assert headers["authorization"] == "Bearer " + HOST_SECRET
        assert "x-inherited-tenant" not in headers
        assert "openai-organization" not in headers and "openai-project" not in headers
        assert "inherited-ambient-token" not in json.dumps(headers)
    # Nothing was changed process-wide: the environment still holds what it held, and a client the
    # route does not build (the historical path) still sees the inherited headers as before.
    import os
    assert os.environ["OPENAI_CUSTOM_HEADERS"] == INHERITED_HEADERS and os.environ["OPENAI_ORG_ID"] == "org-inherited"
    seen.clear()
    with pytest.raises(openai.APIStatusError):
        _ask(openai.OpenAI(max_retries=0, base_url=ENDPOINT, api_key="unrelated"))
    assert seen[0]["x-inherited-tenant"] == "other-service"


def test_a_custom_batch_sends_no_inherited_headers_to_its_host(batch, monkeypatch):
    wire = Wire().install(monkeypatch)
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", INHERITED_HEADERS)
    directory = batch(["Alpha"], route=ROUTE)
    report = batch_pipeline.run_batch(directory, live=True)
    assert not report["stop"], report["stop"]
    assert wire.responses
    for call in wire.responses:
        assert call["url"] == ENDPOINT + "/responses" and call["authorization"] == "Bearer " + HOST_SECRET
        assert "x-inherited-tenant" not in call["headers"] and "openai-organization" not in call["headers"]
    _secrets_absent(directory)


def test_a_custom_host_serving_the_production_model_id_runs(batch, monkeypatch, capsys):
    """A route whose model id equals the historical production id is still a custom route: the batch
    passes the model on and every call goes to the alternate host, not the default provider."""
    from pipeline.production_profile import PRODUCTION
    wire = Wire().install(monkeypatch)
    route = extraction_route.parse(route_text(endpoint="https://mirror.example.test/api/v1", model=PRODUCTION.model))
    directory = batch(["Alpha"], route=route)
    report = batch_pipeline.run_batch(directory, live=True)
    assert not report["stop"], report["stop"]
    assert report["papers"][0]["status"] in {"extracted", "partial"}
    assert wire.responses and {c["url"] for c in wire.responses} == {"https://mirror.example.test/api/v1/responses"}
    assert {c["body"]["model"] for c in wire.responses} == {PRODUCTION.model}
    assert {c["authorization"] for c in wire.responses} == {"Bearer " + HOST_SECRET}
    started = json.loads((directory / "started.json").read_text())
    assert (started["provider"], started["model"]) == ("custom", PRODUCTION.model)
    # Progress lines do not show the unpriced host calls as free.
    out = capsys.readouterr().out
    assert "known (host calls unpriced)" in out


def test_progress_labels_only_custom_batches_as_partly_unpriced():
    from pipeline import progress
    custom, default = [], []
    progress.BatchProgress({"jobs": [], "backup": "custom"}, write=custom.append)("delivered", {"known_cost_usd": 0.0})
    progress.BatchProgress({"jobs": [], "backup": "qwen"}, write=default.append)("delivered", {"known_cost_usd": 0.0})
    assert "$0.00 known (host calls unpriced)" in custom[0]
    assert default[0].endswith("$0.00 · extracted_studies.xlsx")


def test_resume_keeps_the_frozen_route_for_later_papers(batch, monkeypatch):
    wire = Wire().install(monkeypatch)
    directory = batch(["Alpha", "Bravo"], route=ROUTE)
    batch_pipeline.run_batch(directory, live=True, only=batch_pipeline.parse_only(["Alpha"]))
    first = len(wire.responses)
    report = batch_pipeline.run_batch(directory, live=True, resume=True)
    assert not report["stop"] and len(wire.responses) > first
    assert {p["status"] for p in report["papers"]} <= {"extracted", "partial"}
    assert {c["url"] for c in wire.responses} == {ENDPOINT + "/responses"}
    assert {c["authorization"] for c in wire.responses} == {"Bearer " + HOST_SECRET}
    started = json.loads((directory / "started.json").read_text())
    assert (started["provider"], started["model"], started["host"]) == ("custom", MODEL, None)


def test_a_missing_route_key_stops_before_any_call(batch, monkeypatch):
    wire = Wire().install(monkeypatch)
    directory = batch(["Alpha"], route=ROUTE)
    monkeypatch.delenv("EXAMPLE_HOST_KEY")
    with pytest.raises(CredentialError, match="EXAMPLE_HOST_KEY"):
        batch_pipeline.run_batch(directory, live=True)
    assert wire.responses == [] and wire.jev == [] and not (directory / "started.json").exists()


def test_a_dated_alias_is_still_refused_on_the_default_profile(batch, monkeypatch):
    Wire(returned_model=QWEN_BACKUP.model + "-2026-03-17").install(monkeypatch)
    directory = batch(["Alpha"])
    report = batch_pipeline.run_batch(directory, live=True)
    assert report["stop"]["reason"] == "model_configuration_conflict"


def test_a_different_model_from_a_custom_host_still_stops(batch, monkeypatch):
    Wire(returned_model="other-model").install(monkeypatch)
    directory = batch(["Alpha"], route=ROUTE)
    report = batch_pipeline.run_batch(directory, live=True)
    assert report["stop"]["reason"] == "model_configuration_conflict"


def test_overrides_cannot_move_a_custom_batch_to_another_provider(batch, monkeypatch):
    Wire().install(monkeypatch)
    directory = batch(["Alpha"], route=ROUTE)
    for override in ({"provider": "gateway"}, {"model": QWEN_BACKUP.model}, {"provider": "gateway", "host": "alibaba"}):
        with pytest.raises(ValueError, match="conflict"):
            batch_pipeline.run_batch(directory, live=True, **override)


@pytest.mark.parametrize("damage", ["route", "pricing", "profile", "settings"])
def test_an_inconsistent_frozen_route_is_an_integrity_error(batch, damage):
    directory = batch(["Alpha"], route=ROUTE)
    protocol = json.loads((directory / "protocol.json").read_text())
    if damage == "route":
        protocol["extraction_route"]["endpoint"] = "https://other.example.test/v1"
    elif damage == "pricing":
        from config import GATEWAY_API_PRICING
        protocol["pricing"]["extraction"] = GATEWAY_API_PRICING
    elif damage == "profile":
        protocol["profile"]["provider"] = "gateway"
    else:
        protocol["settings"]["temperature"] = 0.0
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline._verify_route(protocol)
    stripped = {k: v for k, v in json.loads((directory / "protocol.json").read_text()).items() if k != "extraction_route"}
    with pytest.raises(FrozenIntegrityError):
        batch_pipeline._verify_route(stripped)


def test_inclusion_on_a_custom_route_never_falls_back_to_qwen_prices(batch):
    directory = batch(["Alpha"], route=ROUTE)
    job = json.loads((directory / "protocol.json").read_text())["jobs"][0]
    with pytest.raises(ValueError, match="frozen protocol"):
        batch_pipeline._apply_eligibility({"values": {}, "field_availability": {}}, job, None, None)


# ---------------------------------------------------------------- the command lines

def test_prepare_takes_the_config_and_run_refuses_it(tmp_path, monkeypatch, capsys):
    seen = {}
    monkeypatch.setattr(batch_pipeline, "prepare_batch", lambda directory, **kw: seen.update(kw) or {
        "batch_id": "b", "nominal_llm_calls_maximum": 15, "transport_attempts_maximum": 45, "new_jev_calls_maximum": 15})
    batch_pipeline.main(["prepare", str(tmp_path / "b"), "--extraction-config", str(config(tmp_path, route_text()))])
    assert seen["extraction_route"] == ROUTE and seen["backup"] == "qwen"
    assert "example-mini at https://llm.example.test/v1/responses (key from EXAMPLE_HOST_KEY)" in capsys.readouterr().out
    batch_pipeline.main(["prepare", str(tmp_path / "c")])
    assert seen["extraction_route"] is None
    for argv in (["run", str(tmp_path / "b"), "--live", "--extraction-config", "x.toml"],
                 ["prepare", str(tmp_path / "d"), "--extraction-config", str(config(tmp_path, "nonsense = [", "bad.toml"))]):
        with pytest.raises(SystemExit) as refused:
            batch_pipeline.main(argv)
        assert refused.value.code == 2


_SPEC = importlib.util.spec_from_file_location("run_new_papers_route", Path(__file__).resolve().parents[1] / "scripts/run_new_papers.py")
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)


def _runner_offline(monkeypatch, root):
    monkeypatch.setattr(runner, "ROOT", root)
    monkeypatch.setattr(runner, "load_gateway_key", lambda: True)
    monkeypatch.setattr(runner, "processed_doc_ids", lambda: set())
    monkeypatch.setattr(runner.source_checks, "processed_index", lambda root: [])
    for name, value in (("readiness_review", lambda batch: None), ("update_master", lambda name: None),
                        ("refresh_reports", lambda: None)):
        monkeypatch.setattr(runner, name, value)


def test_the_one_command_run_shows_the_route_and_claims_no_price(tmp_path, monkeypatch, capsys):
    pool = tmp_path / "papers"
    pool.mkdir()
    (pool / "paper.pdf").write_bytes(b"%PDF-1.4")
    _runner_offline(monkeypatch, tmp_path)
    monkeypatch.setenv("EXAMPLE_HOST_KEY", HOST_SECRET)
    chosen, prompts = {}, []
    monkeypatch.setattr(batch_pipeline, "prepare_batch", lambda directory, **kw: chosen.update(kw) or {
        "jobs": [{"paper": "paper"}], "not_prepared": [], "nominal_llm_calls_maximum": 15, "new_jev_calls_maximum": 15})
    monkeypatch.setattr(batch_pipeline, "verify_batch", lambda *a, **k: None)
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "no")
    with pytest.raises(SystemExit, match="Not started"):
        runner.main(["--pdfs", str(pool), "--extraction-config", str(config(tmp_path, route_text()))])
    out = capsys.readouterr().out
    assert chosen["extraction_route"] == ROUTE and chosen["backup"] == "qwen"
    assert "Extraction and inclusion: example-mini at https://llm.example.test/v1/responses (key from EXAMPLE_HOST_KEY)" in out
    assert f"Jev passage routing: {JEV_MODEL} on Vercel AI Gateway /v1/evaluate (key from AI_GATEWAY_API_KEY)" in out
    assert "Cost not estimated for example-mini" in out and "Estimated cost $" not in out and HOST_SECRET not in out
    runner.main(["--pdfs", str(pool), "--extraction-config", str(config(tmp_path, route_text())), "--dry-run"])
    assert "cost not estimated" in capsys.readouterr().out


def test_the_one_command_run_without_a_config_is_unchanged(tmp_path, monkeypatch, capsys):
    pool = tmp_path / "papers"
    pool.mkdir()
    (pool / "paper.pdf").write_bytes(b"%PDF-1.4")
    _runner_offline(monkeypatch, tmp_path)
    chosen = {}
    monkeypatch.setattr(batch_pipeline, "prepare_batch", lambda directory, **kw: chosen.update(kw) or {
        "jobs": [{"paper": "paper"}], "not_prepared": [], "nominal_llm_calls_maximum": 15, "new_jev_calls_maximum": 15})
    monkeypatch.setattr(batch_pipeline, "verify_batch", lambda *a, **k: None)
    monkeypatch.setattr("builtins.input", lambda prompt: "no")
    with pytest.raises(SystemExit, match="Not started"):
        runner.main(["--pdfs", str(pool)])
    out = capsys.readouterr().out
    assert chosen["extraction_route"] is None and chosen["backup"] == "qwen"
    assert "Model: alibaba/qwen3.8-flash on Vercel AI Gateway" in out
    assert "Estimated cost $0.05 and about 2 minutes (at most 15 extraction calls and 15 Jev calls)." in out


@pytest.mark.parametrize("problem", ["absent key", "bad config", "missing file"])
def test_the_one_command_run_stops_before_selection_on_a_wrong_config_or_key(tmp_path, monkeypatch, problem):
    _runner_offline(monkeypatch, tmp_path)
    monkeypatch.setattr(runner, "pdfs_in", lambda folder: pytest.fail("selected papers"))
    monkeypatch.delenv("EXAMPLE_HOST_KEY", raising=False)
    if problem == "absent key":
        path = config(tmp_path, route_text())
    elif problem == "bad config":
        path = config(tmp_path, route_text(endpoint="http://llm.example.test/v1"))
    else:
        path = tmp_path / "absent.toml"
    with pytest.raises(SystemExit) as stopped:
        runner.main(["--extraction-config", str(path), "--dry-run"])
    if problem == "absent key":
        assert "EXAMPLE_HOST_KEY" in str(stopped.value.code) and "no calls made" in str(stopped.value.code)
    else:
        assert stopped.value.code == 2


def test_the_eligibility_settings_round_trip_through_the_job():
    settings = ExtractionSettings(**json.loads(json.dumps(asdict(extraction_route.eligibility_settings(ROUTE)))))
    assert settings.temperature is None and settings.host is None and settings.model == MODEL
    settings.validate()


def test_the_team_summary_names_a_custom_route_model(tmp_path):
    spec = importlib.util.spec_from_file_location("team_summary_route", Path(__file__).resolve().parents[1] / "scripts/team_summary.py")
    summary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summary)
    (tmp_path / "Output/deliveries/master").mkdir(parents=True)
    (tmp_path / "Output/deliveries/master/included-batches.json").write_text(json.dumps({"batches": ["c"]}))
    (tmp_path / "Output/batches/c/records").mkdir(parents=True)
    (tmp_path / "Output/batches/c/protocol.json").write_text(json.dumps({"created_utc": "2026-12-03", "jobs": [],
        "backup": "custom", "extraction_route": ROUTE}))
    assert summary.collect(tmp_path)["model"] == MODEL


def test_a_custom_full_run_takes_no_historical_prices(tmp_path, synthetic_source):
    from pipeline import full_schema_runtime as runtime
    from config import NEBIUS_API_PRICING
    project, pdf, report, routes = synthetic_source
    profile = {"model": MODEL, "provider": "custom", "route": ROUTE, "temperature": None, "reasoning": "low"}
    category = "meditation_group"
    with pytest.raises(ValueError, match="own unpriced snapshot"):
        runtime.prepare_full_run(tmp_path / "priced", report_dir=report, source_pdf=pdf, packets={category: routes[category]},
                                 categories=[category], project_root=project, profile=profile,
                                 pricing_snapshot=NEBIUS_API_PRICING)
    protocol = runtime.prepare_full_run(tmp_path / "unpriced", report_dir=report, source_pdf=pdf,
                                        packets={category: routes[category]}, categories=[category],
                                        project_root=project, profile=profile)
    assert json.loads((tmp_path / "unpriced/pricing.json").read_text())["models"] == {}
    assert protocol["provider"] == "custom" and protocol["settings"]["temperature"] is None
    with pytest.raises(ValueError, match="cannot be replaced"):
        runtime.prepare_full_run(tmp_path / "renamed", report_dir=report, source_pdf=pdf, packets={category: routes[category]},
                                 categories=[category], project_root=project, profile=profile, provider="gateway")
