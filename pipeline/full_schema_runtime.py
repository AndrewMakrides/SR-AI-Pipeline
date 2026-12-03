"""Sealed fifteen-category extraction from verified routed packets.

No classifier, reference workbook or review judgment is read here. Preparation
is offline; execution consumes each sealed run once. The old four prompts and
transport retry rules are retained. This runner does not
implement the progressive strategy, which was not selected for expansion.
"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timezone
import argparse
import json
import os
import re
from pathlib import Path
from threading import Event, Lock
import time
from uuid import uuid4

from config import ExtractionSettings, EXTRACTION_PROVIDERS, NEBIUS_API_PRICING, PROJECT_ROOT
from pipeline import extraction_route
from pipeline import progress
from pipeline.content_review import strict_json
from pipeline.extraction import load_source, _request
from pipeline.extraction_images import load_images, request_images
from pipeline.extraction_sections import assemble_packet, split_sections
from pipeline.extraction_source import input_inventory, source_capabilities
from pipeline.full_schema_models import CATEGORIES
from pipeline.full_schema_registry import REGISTRY
from pipeline.full_schema_requests import build_full_request
from pipeline.output_contract import INFORMATIONAL_CODES, VERSION as OUTPUT_VERSION, process_answers, cross_answer_issues
from pipeline.comparator_gate import (VERSION as GATE_VERSION,
    decide_comparator_group_2, final_contradictions)
from pipeline.pricing import summarize_costs
from pipeline.production_profile import PRODUCTION, PROFILE_ID, component_versions
from pipeline.runtime_policy import validate_profile, reasoning_status, fatal_reason, stop_reason_for, FrozenIntegrityError, CredentialError
from pipeline.runtime_policy import frozen_verification
from pipeline.storage import atomic_json, atomic_text, digest, file_hash
from pipeline.transport import TransportPolicy, AttemptGate, AttemptCancelled

VERSION = "full-schema-runtime-v2.24"
GATE_PREREQUISITES = ("comparator_group_1", "comparator_condition")
GATE_TARGET = "comparator_group_2"
HANDOFF_INSTRUCTION = ("Verify this source-linked comparator slot assignment against the original passages "
    "and attached figures supplied above. It is an operational identity handoff, not an extracted answer. "
    "Extract your own values; preserve disagreement or unresolved identity in comparator-slot evidence.\n")
SOURCE_KEYS = ("doc_id", "parse_id", "markdown_sha256", "manifest_sha256", "export_identity")
SCOPE_WARNING = "Category calls see selected evidence only. Missing-information decisions are packet-scoped and require review."


def _read(path, default=None):
    path = Path(path)
    return strict_json(path.read_text(encoding="utf-8")) if path.is_file() else default


def _now():
    return datetime.now(timezone.utc).isoformat()


def _identity(source, images):
    return {**{key: source[key] for key in SOURCE_KEYS}, "images": [im.metadata() for im in images]}


def _source(report_dir, source_pdf, root):
    markdown, anchors, source = load_source(report_dir, source_pdf, root)
    return markdown, anchors, source, load_images(markdown, anchors, source)


def _profile(profile):
    profile = {} if profile is None else profile
    if not isinstance(profile, dict):
        raise ValueError("Full runtime profile must be an object")
    workers = profile.get("workers", 4)
    if type(workers) is not int or not 1 <= workers <= 14:
        raise ValueError("Full runtime permits one through fourteen workers")
    # Retain the experiment's other profile constraints without changing its
    # fixed four-worker protocol. Explicit runtime experiments may use up to
    # fourteen workers; the normal routed entry point still caps its pool at four.
    effort = profile.get("reasoning", "medium")
    if not isinstance(effort, str) or effort not in {"low", "medium", "high"}:
        raise ValueError("Full runtime permits low, medium or high reasoning")
    # Validate shared constraints without widening the frozen historical
    # programme's medium/high experiment contract. The actual effort is kept
    # in the resolved profile and request, never silently mapped at execution.
    output = profile.get("max_output_tokens", PRODUCTION.max_output_tokens)
    if type(output) is not int or not 4000 <= output <= 32000:
        raise ValueError("Full runtime max_output_tokens must be an integer from 4000 to 32000")
    incomplete = profile.get("incomplete_retries", PRODUCTION.incomplete_retries)
    if type(incomplete) is not int or not 0 <= incomplete <= 2:
        raise ValueError("Full runtime incomplete_retries must be an integer from 0 to 2")
    custom = profile.get("provider") == extraction_route.PROVIDER
    temperature = profile.get("temperature", PRODUCTION.temperature)
    if custom:
        # A researcher's Responses host gets no temperature (not every host accepts one).
        if temperature is not None:
            raise ValueError("A custom extraction route sends no temperature")
        extraction_route.validate(profile.get("route"))
        if profile.get("model") != profile["route"]["model"]:
            raise ValueError("A custom extraction route fixes the model it names")
    elif "route" in profile:
        raise ValueError("Full runtime route applies to the custom provider only")
    elif type(temperature) not in (int, float) or not 0 <= temperature <= 1:
        raise ValueError("Full runtime temperature must be a number from 0 to 1")
    if "model" in profile and (not isinstance(profile["model"], str) or not profile["model"].strip()):
        raise ValueError("Full runtime model must be a non-empty string")
    if not custom and (profile.get("provider", "nebius") not in EXTRACTION_PROVIDERS or profile.get("provider") == "openai"):
        raise ValueError("Full runtime provider must be nebius, gateway or custom")
    if profile.get("host") is not None and profile.get("provider") != "gateway":
        raise ValueError("Full runtime host applies to the gateway provider only")
    shared = {k: v for k, v in profile.items() if k not in {"max_output_tokens", "incomplete_retries", "temperature", "model", "provider", "host", "route"}}
    value = validate_profile({**shared, "workers": 4,
                              "reasoning": "medium" if effort == "low" else effort})
    value["reasoning"] = effort
    value["workers"] = workers
    # Keys stay exactly as given: omitted keys mean the production profile at preparation time
    # and are not added here, so every earlier frozen protocol keeps its identity.
    for key in ("max_output_tokens", "incomplete_retries", "temperature", "model", "provider", "host", "route"):
        if key in profile:
            value[key] = profile[key]
    if value["strategy"] != "independent":
        raise ValueError("Full-schema execution supports the selected independent strategy only")
    return value


def _scope(categories=None):
    chosen = list(CATEGORIES) if categories is None else list(categories)
    if not chosen or len(set(chosen)) != len(chosen) or set(chosen) - set(CATEGORIES):
        raise ValueError("Category scope must contain distinct known categories")
    return [c for c in CATEGORIES if c in chosen]


def _scope_counts(scope):
    model = sum(len(REGISTRY[c].model_keys) for c in scope)
    final = sum(len(REGISTRY[c].fields) for c in scope)
    return {"field_count": final, "model_field_count": model, "workflow_field_count": final-model}


def _expected_threshold(category, route, threshold):
    """A lean packet carries the production per-category policy; anything else uses the profile threshold."""
    policy = route.get("packet_policy")
    if not policy:
        return threshold
    from pipeline.programme_routing import lean_policy
    expected = lean_policy(category)
    if {k: v for k, v in policy.items() if k != "mode"} != {k: v for k, v in expected.items() if k != "mode"}:
        raise ValueError("Packet policy differs from the production lean policy")
    return expected["fallback_threshold"] if policy.get("mode") == "fallback_safeguards" else expected["threshold"]


def _packets(markdown, packets, unavailable, threshold, scope):
    if (not isinstance(packets, dict) or not isinstance(unavailable, dict)
            or set(packets) & set(unavailable) or set(packets) | set(unavailable) != set(scope)):
        raise ValueError("Successful packets and explicit unavailable categories must partition the requested scope")
    if any(not isinstance(v, dict) or not v.get("reason") for v in unavailable.values()):
        raise ValueError("Every unavailable category needs an explicit routing failure reason")
    units = split_sections(markdown)
    for category, route in packets.items():
        if route.get("status") != "completed" or route.get("category") != category:
            raise ValueError("Completed category-matched routing is required")
        if route.get("threshold", .20) != _expected_threshold(category, route, threshold):
            raise ValueError("Packet threshold differs from profile")
        packet = route.get("packet", {})
        reconstructed = assemble_packet(units, packet.get("selected_ids", []))
        if not packet.get("selected_ids") or any(packet.get(k) != reconstructed[k]
                for k in ("markdown", "anchors", "selected_ids", "omitted_ids", "sha256")):
            raise ValueError("Packet differs from original whole source blocks")


def _prompt_contract(scope):
    """The identity every run output records and a resumed protocol must still match."""
    from pipeline.field_catalog import reviewer_catalog_sha256
    return {"pipeline_profile": PROFILE_ID, "components": component_versions(),
        "extraction_definition_sha256": reviewer_catalog_sha256(),
        "category_versions": {c: {"prompt": REGISTRY[c].prompt_version, "evidence": REGISTRY[c].evidence_version} for c in scope}}


def _category_input(category, packet, source, capabilities, images, settings):
    selected, omitted = request_images(packet["markdown"], images)
    inventory = input_inventory(packet["markdown"], packet["anchors"], capabilities, selected, "selected_sections")
    warnings = source.get("warnings", []) + [SCOPE_WARNING]
    if omitted:
        warnings.append(f"{len(omitted)} linked figure(s) exceed the per-request image limit and are supplied as "
                        "their link and caption only; their pixels were not attached (see omitted_image_anchors).")
    scoped = {**source, "context_scope": "selected_sections", "input_inventory": inventory, "warnings": warnings}
    request = build_full_request(category, packet["markdown"], scoped, settings, images=selected, omitted_images=omitted)
    return request, inventory


def prepare_full_run(directory, *, report_dir, source_pdf, packets, profile=None, provider=None,
                     project_root=PROJECT_ROOT, pricing_snapshot=None, unavailable_categories=None,
                     categories=None, comparator_gate=True, transport_policy=None):
    """Freeze all applicable requests; missing routing is never full-context fallback."""
    directory, root = Path(directory).resolve(), Path(project_root).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise FileExistsError("Full run preparation requires a new or empty directory")
    scope = _scope(categories)
    contract = _prompt_contract(scope)
    if type(comparator_gate) is not bool:
        raise ValueError("comparator_gate must be Boolean")
    gate_enabled = comparator_gate and GATE_TARGET in scope
    if gate_enabled and not set(GATE_PREREQUISITES) <= set(scope):
        raise ValueError("Conditional comparator group 2 requires comparator group 1 and comparator condition")
    profile, unavailable = _profile(profile), deepcopy(unavailable_categories or {})
    # Omitted keys mean the production profile; frozen protocols keep their recorded settings.
    settings = replace(ExtractionSettings(), model=profile.get("model", PRODUCTION.model), host=profile.get("host"),
                       reasoning_effort=profile["reasoning"],
                       max_output_tokens=profile.get("max_output_tokens", PRODUCTION.max_output_tokens),
                       incomplete_retries=profile.get("incomplete_retries", PRODUCTION.incomplete_retries),
                       temperature=profile.get("temperature", PRODUCTION.temperature))
    settings.validate()
    if transport_policy is not None:
        if not isinstance(transport_policy, TransportPolicy):
            raise ValueError("transport_policy must be a TransportPolicy or None for legacy settings")
        transport_policy.validate()
    markdown, anchors, source, images = _source(report_dir, source_pdf, root)
    _packets(markdown, packets, unavailable, profile["threshold"], scope)
    capabilities = source_capabilities(markdown, anchors, source)
    custom = profile.get("provider") == extraction_route.PROVIDER
    pricing = deepcopy((extraction_route.pricing(profile["route"]) if custom else NEBIUS_API_PRICING)
                       if pricing_snapshot is None else pricing_snapshot)
    if not isinstance(pricing, dict) or not isinstance(pricing.get("version"), str) or not isinstance(pricing.get("models"), dict):
        raise ValueError("A versioned extraction pricing snapshot is required")
    if custom and pricing != extraction_route.pricing(profile["route"]):
        raise ValueError("A custom extraction route is priced only by its own unpriced snapshot")
    requests, inventories = {}, {}
    for category in scope:
        if category in packets:
            requests[category], inventories[category] = _category_input(
                category, packets[category]["packet"], source, capabilities, images, settings)
    directory.mkdir(parents=True, exist_ok=True)
    atomic_json(directory / "packets.json", deepcopy(packets))
    atomic_json(directory / "unavailable_categories.json", unavailable)
    atomic_json(directory / "pricing.json", pricing)
    gate_policy = {"version": GATE_VERSION, "enabled": gate_enabled,
        "prerequisites": list(GATE_PREREQUISITES), "target": GATE_TARGET,
        "handoff_instruction": HANDOFF_INSTRUCTION,
        "permitted_source_blocks": {c: packets[c]["packet"]["selected_ids"]
            for c in GATE_PREREQUISITES if c in packets},
        "linked_context_policy": "Include original whole source blocks and their explicit source-linked context only"}
    atomic_json(directory / "comparator_policy.json", gate_policy)
    for category, request in requests.items():
        atomic_json(directory / "requests" / f"{category}.json", request)
        atomic_json(directory / "inventories" / f"{category}.json", inventories[category])
        atomic_text(directory / "packets" / f"{category}.md", packets[category]["packet"]["markdown"])
    frozen = {str(p.resolve()): file_hash(p) for p in directory.rglob("*") if p.is_file()}
    for name in ("config.py", "pipeline/full_schema_runtime.py", "pipeline/full_schema_models.py",
            "pipeline/full_schema_registry.py", "pipeline/full_schema_requests.py", "pipeline/full_schema_validation.py",
            "pipeline/extraction.py", "pipeline/extraction_models.py", "pipeline/extraction_validation.py",
            "pipeline/extraction_source.py", "pipeline/extraction_sections.py", "pipeline/extraction_images.py",
            "pipeline/pricing.py", "pipeline/runtime_policy.py", "pipeline/content_review.py",
            "pipeline/output_contract.py", "pipeline/comparator_gate.py", "pipeline/storage.py",
            "pipeline/transport.py", "pipeline/response_recovery.py", "pipeline/extraction_route.py",
            "pipeline/reviewer_schema.py", "pipeline/reviewer_output.py",
            "schemas/v2/field_catalog_reviewer_v1.json", "schemas/v2/field_catalog.json"):
        p = PROJECT_ROOT / name
        frozen[str(p)] = file_hash(p)
    for p in (PROJECT_ROOT / "prompts").rglob("*.py"):
        frozen[str(p)] = file_hash(p)
    if provider is not None:
        if provider not in EXTRACTION_PROVIDERS or provider == "openai":
            raise ValueError("Full runtime provider must be nebius or gateway; a custom route travels in the profile")
        if profile.get("provider") == extraction_route.PROVIDER:
            raise ValueError("A custom extraction route cannot be replaced by a named provider")
        profile = {**profile, "provider": provider}
    protocol = {"version": VERSION, "created_utc": _now(), "project_root": str(root),
        "provider": profile.get("provider", "nebius"),
        "profile": profile, "settings": asdict(settings),
        "transport_policy": transport_policy.to_dict() if transport_policy is not None else None,
        "report_dir": source["report_dir"], "source_pdf": source["source_pdf"], "source": source,
        "source_identity": _identity(source, images), "scope": scope, "schema_version": "v2",
        **contract,
        "complete_schema": scope == list(CATEGORIES), **_scope_counts(scope),
        "comparator_policy": gate_policy,
        "eligibility": "batch_post_extraction", "verification": "not_reviewed", "unavailable_categories": unavailable,
        "request_sha256": {c: digest(r) for c, r in requests.items()},
        "run_ids": {c: uuid4().hex for c in scope}, "run_id": uuid4().hex,
        "nominal_llm_calls": len(requests), "max_transport_attempts": len(requests) * (settings.max_retries + 1 + settings.incomplete_retries),
        "current_jev_attempts": 0, "current_jev_cost_usd": 0.0, "frozen_files": frozen,
        "stop_policy": "Stop future category scheduling on authentication/configuration, unsupported effort/model or frozen-integrity failures. Preserve in-flight responses. No output repairs, semantic retries, replacements or routing fallback.",
        "routing_provenance": {c: {"scores_record_sha256": r.get("scores_record_sha256"),
             "prepared_sha256": r.get("prepared_sha256"), "threshold": r.get("threshold", .20),
             "packet_sha256": r["packet"]["sha256"]} for c, r in packets.items()}}
    atomic_json(directory / "protocol.json", protocol)
    atomic_text(directory / "protocol.sha256", file_hash(directory / "protocol.json") + "\n")
    return protocol


@frozen_verification
def _verify(directory):
    if file_hash(directory / "protocol.json") != (directory / "protocol.sha256").read_text().strip():
        raise FrozenIntegrityError("Frozen full runtime protocol changed")
    protocol = _read(directory / "protocol.json")
    if protocol.get("transport_policy") is not None:
        TransportPolicy.from_dict(protocol["transport_policy"])
    if (protocol.get("version") != VERSION or protocol.get("scope") != _scope(protocol.get("scope"))
            or _profile(protocol["profile"]) != protocol["profile"]):
        raise ValueError("Incompatible full runtime protocol")
    if any(protocol.get(key) != expected for key, expected in
           _prompt_contract(protocol["scope"]).items()):
        raise FrozenIntegrityError("Frozen prompt/evidence contract is incompatible")
    for name, expected in protocol["frozen_files"].items():
        if file_hash(Path(name)) != expected:
            raise FrozenIntegrityError("Frozen full runtime dependency changed: " + name)
    material = _source(protocol["report_dir"], protocol["source_pdf"], Path(protocol["project_root"]))
    if _identity(material[2], material[3]) != protocol["source_identity"]:
        raise FrozenIntegrityError("Frozen source/image identity changed")
    packets = _read(directory / "packets.json")
    _packets(material[0], packets, protocol["unavailable_categories"], protocol["profile"]["threshold"], protocol["scope"])
    return protocol, material


def _finding(category, code, message, kind="structural", field=None):
    return {"category": category, "field": field, "code": code, "message": message,
        "kind": kind, "blocks_completion": kind == "structural", "blocks_runtime_validation": kind in {"structural", "citation"}}


@frozen_verification
def _verify_resolved(directory, category, item):
    path = directory / "resolved" / category / "resolved.json"
    if (file_hash(path) != path.with_suffix(".sha256").read_text().strip()
            or _read(path) != item or digest(item["request"]) != item["request_sha256"]):
        raise FrozenIntegrityError("Resolved comparator handoff changed")


@frozen_verification
def _verify_execution(directory, decision, resolved):
    _verify(directory)
    if decision is not None and _read(directory / "comparator_decision.json") != decision:
        raise FrozenIntegrityError("Comparator decision changed during execution")
    for category, item in resolved.items():
        _verify_resolved(directory, category, item)


def unresolved_category(row):
    """A category whose every attempt was answered by the provider yet nothing could be decoded.

    This is the runaway case (two attempts capped at max_output_tokens) and the malformed-answer
    case. A transport failure is not included: its request may still have been charged, and the
    batch policy never resubmits an uncertain request.
    """
    attempts = row.get("attempts") or []
    return (row.get("execution_status") == "attempted" and not row.get("content_available")
            and bool(attempts) and all(a.get("status") == "received" for a in attempts))


def unresolved_findings(category, row):
    attempts = len(row.get("attempts") or [])
    message = (f"Blank: category '{category}' returned no usable answer after {attempts} attempt(s); "
               "this is not a missing-information marker. A batch resume re-runs the category.")
    return [_finding(category, "unresolved_category", message, "review", field=field)
            for field in REGISTRY[category].model_keys]


def _local_detail(error):
    """The message and code location of a local error; provider and transport errors keep only their type."""
    module = type(error).__module__ or ""
    if module.split(".")[0] in {"openai", "httpx", "httpcore"}:
        return {}
    import traceback
    frames = traceback.extract_tb(error.__traceback__)[-8:]
    return {"detail": str(error)[:1000],
            "location": [f"{Path(frame.filename).name}:{frame.lineno} {frame.name}" for frame in frames]}


class _Log:
    def __init__(self, path):
        self.path = path
    def emit(self, event, **details):
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": event, **details}) + "\n")
        progress.note(event, details)


def _cost(attempts):
    return summarize_costs(attempts) if attempts else {"estimated_cost_usd": 0.0,
        "known_cost_usd": 0.0, "unpriced_attempts": 0, "cost_status": "not_run"}


def _validate_payload(category, raw, packet, inventory, study_id):
    """Decode answers independently; evidence diagnostics never erase siblings."""
    result = process_answers(category, raw, anchors=set(packet["anchors"]),
        anchor_capabilities=inventory["anchor_capabilities"], context_scope="selected_sections",
        study_id=study_id)
    if category == "study_characteristics":
        result["values"].update(study_id=study_id, meets_inclusion_criteria=None)
    return result


def _resolve_handoff(directory, protocol, material, packets, inventories, decision):
    """Add only original identity-supporting source blocks to the target request."""
    handoff = decision.get("handoff")
    if decision["action"] != "run_with_handoff" or not isinstance(handoff, dict):
        return None
    markdown, anchors, source, images = material
    units = split_sections(markdown)
    owners = {anchor: u for u in units for anchor in u["anchors"]}
    selected = set(packets[GATE_TARGET]["packet"]["selected_ids"])
    requirements = handoff.get("source_requirements", [])
    if not requirements:
        raise ValueError("Identity handoff lacks original supporting source")
    for requirement in requirements:
        category = requirement["category"]
        if category not in GATE_PREREQUISITES or category not in inventories:
            raise ValueError("Identity handoff references an unavailable prerequisite")
        caps = inventories[category]["anchor_capabilities"]
        cited, visual = set(requirement["anchors"]), set(requirement["visual_anchors"])
        if not cited or not visual <= cited:
            raise ValueError("Invalid identity handoff citations")
        for anchor in cited:
            if anchor not in caps or anchor not in owners:
                raise ValueError("Identity handoff references unavailable source")
            if not caps[anchor].get("pixels_attached" if anchor in visual else "text_available"):
                raise ValueError("Identity handoff references unavailable text or pixels")
            unit = owners[anchor]
            if unit["id"] not in protocol["comparator_policy"]["permitted_source_blocks"][category]:
                raise ValueError("Identity handoff source is outside the frozen permitted blocks")
            selected.add(unit["id"])
    # Keep explicit source links resolvable without copying a model's paraphrase.
    pending = list(selected)
    indexed = {u["id"]: u for u in units}
    while pending:
        unit = indexed[pending.pop()]
        for anchor in re.findall(r"\]\(#(source-[^)]+)\)", unit["text"]):
            if anchor not in owners:
                raise ValueError("Handoff source contains an unavailable source link")
            target = owners[anchor]["id"]
            if target not in selected:
                selected.add(target)
                pending.append(target)
    packet = assemble_packet(units, selected)
    settings = ExtractionSettings(**protocol["settings"])
    request, inventory = _category_input(GATE_TARGET, packet, source,
        source_capabilities(markdown, anchors, source), images, settings)
    identity = {"slot": handoff["slot"], "source_arm": handoff["source_arm"],
        "source_requirements": requirements}
    addition = "\n\n" + protocol["comparator_policy"]["handoff_instruction"] + json.dumps(identity, ensure_ascii=False)
    content = request["input"][-1]["content"]
    if isinstance(content, str):
        request["input"][-1]["content"] = content + addition
    else:
        content.append({"type": "input_text", "text": addition})
    resolved = {"request": request, "packet": packet, "inventory": inventory,
        "handoff": identity, "base_request_sha256": protocol["request_sha256"][GATE_TARGET],
        "request_sha256": digest(request), "decision_sha256": digest(decision)}
    leaf = directory / "resolved" / GATE_TARGET
    atomic_json(leaf / "resolved.json", resolved)
    atomic_text(leaf / "packet.md", packet["markdown"])
    atomic_text(leaf / "resolved.sha256", file_hash(leaf / "resolved.json") + "\n")
    return resolved


def _conditional_row(protocol, decision):
    values = deepcopy(decision["conditional_values"])
    return {"category": GATE_TARGET, "run_id": protocol["run_ids"][GATE_TARGET],
        "status": "extracted", "execution_status": "skipped_not_applicable",
        "value_origin": "conditional_inapplicability", "values": values,
        "raw_values": None, "raw_evidence": [], "raw_operational_metadata": {},
        "audit": [], "findings": [], "issues": [], "content_available": True,
        "runtime_valid": True, "field_availability": {k: True for k in REGISTRY[GATE_TARGET].model_keys},
        "attempts": [], "model_requested_field_count": 0, "model_returned_field_count": 0,
        "conditional_field_count": len(values), "extraction_cost": _cost([]),
        "decision_sha256": digest(decision), "decision": decision,
        "queue_wait_s": 0.0, "worker_elapsed_s": 0.0, "request_and_retries_s": 0.0,
        "fatal_stop_reason": None}


def _connection(protocol):
    """Base URL and key variable for a protocol's provider; a custom route comes only from the frozen profile."""
    if protocol.get("provider") == extraction_route.PROVIDER:
        return extraction_route.connection(protocol["profile"].get("route"))
    return EXTRACTION_PROVIDERS[protocol.get("provider", "nebius")]


def extractor_attribution(protocol, *, live):
    if protocol.get("provider") == extraction_route.PROVIDER:
        provider = "custom Responses endpoint " + protocol["profile"]["route"]["endpoint"]
    elif protocol.get("provider") == "gateway":
        provider = "Vercel AI Gateway"
    else:
        provider = "Nebius"
    mode = "live" if live else "controlled offline test"
    model = protocol.get("settings", {}).get("model", "unknown")
    return f"Systematic Review Pipeline ({mode}); {provider}; requested model {model}; run {protocol.get('run_id')}"


def run_full_prepared(directory, *, live=False, clients=None, sleep=time.sleep):
    """Execute once, with dynamic bounded scheduling and no comparisons in workers."""
    directory = Path(directory).resolve()
    began = time.perf_counter()
    protocol, material = _verify(directory)
    source_loading_s = time.perf_counter() - began
    applicable = set(protocol["request_sha256"])
    clients = {} if clients is None else clients
    if not isinstance(clients, dict) or set(clients) - applicable:
        raise ValueError("Injected clients must be keyed by requested categories")
    if live and clients:
        raise ValueError("Choose live execution or controlled injected clients")
    if not live and set(clients) != applicable:
        raise ValueError("Controlled execution needs every requested category client")
    if len({id(c) for c in clients.values()}) != len(clients):
        raise ValueError("Each category needs its own client")
    custom = protocol.get("provider") == extraction_route.PROVIDER
    connection = _connection(protocol)
    if live and applicable and custom:
        extraction_route.api_key(protocol["profile"]["route"])
    elif live and applicable and not os.environ.get(connection["api_key_env"]):
        raise CredentialError("Live execution requires the process-local " + connection["api_key_env"])
    if (directory / "STOP.json").exists():
        raise ValueError("This run has stopped")
    with (directory / "started.json").open("x", encoding="utf-8") as handle:
        json.dump({"started_utc": _now(), "protocol_sha256": file_hash(directory / "protocol.json")}, handle)
    settings = ExtractionSettings(**protocol["settings"])
    packets, pricing = _read(directory / "packets.json"), _read(directory / "pricing.json")
    scope = protocol["scope"]
    inventories = {c: _read(directory / "inventories" / f"{c}.json") for c in applicable}
    gate_enabled = protocol["comparator_policy"]["enabled"] and GATE_TARGET in applicable
    decision, resolved = None, {}
    stopped, lock = Event(), Lock()
    transport = (TransportPolicy.from_dict(protocol["transport_policy"])
                 if protocol.get("transport_policy") is not None else None)
    attempt_gate = AttemptGate(transport, sleep=sleep, stopped=stopped) if transport is not None else None
    active, peak, submission = 0, 0, []
    rows = {}

    def worker(category, submitted):
        nonlocal active, peak
        entered = time.perf_counter()
        leaf = directory / "categories" / category
        leaf.mkdir(parents=True, exist_ok=False)
        row = {"category": category, "run_id": protocol["run_ids"][category], "status": "failed",
            "values": None, "raw_values": None, "raw_evidence": [], "audit": [], "findings": [],
            "raw_operational_metadata": {}, "execution_status": "attempted", "value_origin": "model",
            "content_available": False, "runtime_valid": False, "attempts": [],
            "field_availability": {key: False for key in REGISTRY[category].model_keys},
            "queue_wait_s": entered-submitted, "submitted_offset_s": submitted-began,
            "worker_started_offset_s": entered-began, "fatal_stop_reason": None}
        owned, raw = None, None
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            checked, _ = _verify(directory)
            if checked != protocol:
                raise FrozenIntegrityError("Protocol changed during execution")
            if stopped.is_set():
                row.update(status="unattempted", unattempted_reason="fatal_stop_before_request")
                return row
            request = _read(directory / "requests" / f"{category}.json")
            if digest(request) != protocol["request_sha256"][category]:
                raise FrozenIntegrityError("Frozen category request changed")
            packet, inventory = packets[category]["packet"], inventories[category]
            if category in resolved:
                item = resolved[category]
                _verify_resolved(directory, category, item)
                request, packet, inventory = item["request"], item["packet"], item["inventory"]
                row["handoff"] = item["handoff"]
                row["decision_sha256"] = item["decision_sha256"]
            atomic_json(leaf / "request.json", request)
            atomic_json(leaf / "inventory.json", inventory)
            atomic_json(leaf / "packet.json", packet)
            row["request_sha256"] = digest(request)
            client = clients.get(category)
            if live and custom:
                owned = client = extraction_route.client(protocol["profile"]["route"])
            elif live:
                from openai import OpenAI
                owned = OpenAI(max_retries=0, base_url=connection["base_url"], api_key=os.environ[connection["api_key_env"]])
                client = owned
            request_started = time.perf_counter()
            raw, row["attempts"] = _request(client, request, leaf, settings, _Log(leaf / "events.jsonl"), category, sleep, pricing,
                transport_policy=transport, attempt_gate=attempt_gate)
            row["request_and_retries_s"] = time.perf_counter()-request_started
            atomic_json(leaf / "attempts.json", row["attempts"])
            row["fatal_stop_reason"] = fatal_reason(row["attempts"], settings.reasoning_effort, model=settings.model,
                                                    dated_alias=custom)
            if row["fatal_stop_reason"]:
                stopped.set()
            validation_started = time.perf_counter()
            try:
                decoded = _validate_payload(category, raw, packet, inventory, material[2]["study_id"])
                row.update(values=decoded["values"], raw_values=decoded["raw_values"], raw_evidence=decoded["raw_evidence"],
                    raw_operational_metadata=decoded.get("raw_operational_metadata", {}),
                    audit=decoded["audit"], findings=decoded["issues"], issues=decoded["issues"],
                    field_availability=decoded["field_availability"],
                    content_available=any(decoded["field_availability"].values()),
                    runtime_valid=decoded["status"] == "extracted" and not [i for i in decoded["issues"] if i["code"] not in INFORMATIONAL_CODES],
                    output_processing_version=OUTPUT_VERSION, status=decoded["status"])
                atomic_json(leaf / "output.json", decoded)
                atomic_json(leaf / "raw_values.json", decoded["raw_values"])
                atomic_json(leaf / "review_values.json", decoded["values"])
                atomic_json(leaf / "values.json", decoded["values"])
                atomic_json(leaf / "audit.json", {"evidence": decoded["audit"], "findings": decoded["issues"]})
            except (ValueError, TypeError, KeyError) as error:
                row.update(status="failed", failure={"type": type(error).__name__, "message": str(error)[:2000]})
                row["findings"] = [_finding(category, "unusable_response", "No usable answers could be decoded. Raw response retained.")]
                atomic_json(leaf / "failure.json", row["failure"])
            row["validation_s"] = time.perf_counter()-validation_started
        except AttemptCancelled:
            row["attempts"] = _read(leaf / "attempts.json", row["attempts"])
            row.update(status="failed" if row["attempts"] else "unattempted",
                       unattempted_reason="fatal_stop_while_waiting_to_start")
        except Exception as error:
            row["attempts"] = _read(leaf / "attempts.json", row["attempts"])
            row.update(failure={"type": type(error).__name__, "message": "Request or local integrity failure; retained attempt records describe disposition.",
                                **_local_detail(error)})
            row["fatal_stop_reason"] = stop_reason_for(error, row["attempts"], reasoning=settings.reasoning_effort, model=settings.model,
                                                       dated_alias=custom)
            if any(a.get("http_status") == 413 for a in row["attempts"]):
                row["fatal_stop_reason"] = "request_limit_exceeded"
            if row["fatal_stop_reason"]:
                stopped.set()
            atomic_json(leaf / "failure.json", row["failure"])
        finally:
            if owned is not None:
                owned.close()
            row["reasoning"] = reasoning_status(row["attempts"], settings.reasoning_effort)
            row["model_requested_field_count"] = len(REGISTRY[category].model_keys) if row["attempts"] else 0
            row["model_returned_field_count"] = sum(row["field_availability"].values())
            row["conditional_field_count"] = 0
            if not row["attempts"]:
                row["execution_status"] = "unattempted"
            row["worker_elapsed_s"] = time.perf_counter()-entered
            row["output_persisted_offset_s"] = time.perf_counter()-began
            atomic_json(leaf / "result.json", row)
            with lock:
                active -= 1
            progress.note("category_finished", {"category": category, "status": row["status"],
                                                "known_cost_usd": _cost(row["attempts"])["known_cost_usd"]})
        return row

    prioritized = [c for c in GATE_PREREQUISITES if c in applicable] if gate_enabled else []
    pending = prioritized + [c for c in scope if c in applicable and c not in prioritized
        and not (gate_enabled and c == GATE_TARGET)]
    with ThreadPoolExecutor(max_workers=protocol["profile"]["workers"]) as pool:
        running = {}
        def fill():
            nonlocal decision
            if (gate_enabled and decision is None and not stopped.is_set()
                    and all(c in rows or c not in applicable for c in GATE_PREREQUISITES)):
                decision = decide_comparator_group_2(rows, inventories)
                atomic_json(directory / "comparator_decision.json", decision)
                if decision["action"] == "skip_absent":
                    rows[GATE_TARGET] = _conditional_row(protocol, decision)
                    atomic_json(directory / "categories" / GATE_TARGET / "result.json", rows[GATE_TARGET])
                else:
                    try:
                        handoff = _resolve_handoff(directory, protocol, material, packets, inventories, decision)
                        if handoff:
                            resolved[GATE_TARGET] = handoff
                        pending.insert(0, GATE_TARGET)
                    except Exception as error:
                        reason = stop_reason_for(error)
                        rows[GATE_TARGET] = {"category": GATE_TARGET, "run_id": protocol["run_ids"][GATE_TARGET], "status": "failed",
                            "execution_status": "local_error", "content_available": False,
                            "runtime_valid": False, "values": {}, "raw_values": {},
                            "raw_evidence": [], "raw_operational_metadata": {},
                            "field_availability": {k: False for k in REGISTRY[GATE_TARGET].model_keys},
                            "audit": [], "attempts": [], "findings": [],
                            "error_type": type(error).__name__, "fatal_stop_reason": reason}
                        atomic_json(directory / "categories" / GATE_TARGET / "result.json", rows[GATE_TARGET])
                        if reason:
                            stopped.set()
                            atomic_json(directory / "STOP.json", {"reason": reason,
                                "error_type": type(error).__name__, "utc": _now()})
            while not stopped.is_set() and len(running) < protocol["profile"]["workers"]:
                if not pending:
                    return
                category = pending.pop(0)
                submission.append(category)
                running[pool.submit(worker, category, time.perf_counter())] = category
        fill()
        while running:
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                category = running.pop(future)
                rows[category] = future.result()
            fill()
    for category in scope:
        if category not in rows:
            routing = protocol["unavailable_categories"].get(category)
            rows[category] = {"category": category, "run_id": protocol["run_ids"][category],
                "status": "routing_unavailable" if routing else "unattempted", "routing_failure": routing,
                "unattempted_reason": "routing_not_completed" if routing else "fatal_stop",
                "content_available": False, "runtime_valid": False, "values": None, "raw_values": None,
                "field_availability": {key: False for key in REGISTRY[category].model_keys},
                "raw_evidence": [], "audit": [], "attempts": [], "findings": []}
            atomic_json(directory / "categories" / category / "result.json", rows[category])
    rows = {c: rows[c] for c in scope}
    attempts = [{**a, "category": c} for c in scope for a in rows[c]["attempts"]]
    assembly_started = time.perf_counter()
    integrity_failure = None
    try:
        _verify_execution(directory, decision, resolved)
    except FrozenIntegrityError as error:
        integrity_failure = stop_reason_for(error)
    if decision and decision["action"] == "skip_absent":
        contradictions = final_contradictions(decision, rows, inventories)
        if contradictions:
            row = rows[GATE_TARGET]
            row.update(status="failed", execution_status="conditional_absence_withdrawn",
                conditional_values_withdrawn=deepcopy(row["values"]), values={},
                content_available=False, runtime_valid=False, conditional_field_count=0,
                field_availability={k: False for k in REGISTRY[GATE_TARGET].model_keys},
                findings=contradictions, issues=contradictions)
            atomic_json(directory / "categories" / GATE_TARGET / "result.json", row)
    content_values, runtime_values, audits = {"schema_version": "v2"}, {"schema_version": "v2"}, {}
    for category, row in rows.items():
        if unresolved_category(row):
            # Every attempt came back and none decoded: the category is unresolved, not answered.
            # Its cells stay blank (never N/R or N/A) and each carries the flag; a batch resume
            # re-runs only these categories.
            row["unresolved"] = True
            row["findings"] = list(row["findings"]) + unresolved_findings(category, row)
            row["issues"] = row["findings"]
            atomic_json(directory / "categories" / category / "result.json", row)
    findings = [f for r in rows.values() for f in r["findings"]]
    for category, row in rows.items():
        if not row["content_available"] and not row["findings"]:
            findings.append(_finding(category, "category_unavailable", "Category has no completed extraction (" + row["status"] + "); no missing-information answer or full-context fallback was substituted."))
    if integrity_failure:
        findings.append(_finding("other", "frozen_integrity_changed", "Frozen inputs changed during execution; responses retained without promotion."))
    for category, row in rows.items():
        if row["content_available"]:
            content_values[category] = deepcopy(row["values"])
            audits[category] = row["audit"]
        if row["content_available"]:
            runtime_values[category] = deepcopy(row["values"])
    cross = cross_answer_issues(content_values, audits)
    findings += cross
    attribution = extractor_attribution(protocol, live=live)
    for values in (content_values, runtime_values):
        if "other" in values:
            values["other"].update(extracted_by=attribution, verification=None)
    # Machine diagnostics are separate from the model's scientific Notes.
    findings = list({digest(f): f for f in findings}.values())
    availability = {c: r["field_availability"] for c, r in rows.items()}
    content_complete = all(all(fields.values()) for fields in availability.values())
    runtime_complete = content_complete and not integrity_failure
    status = "extracted" if runtime_complete else "partial" if any(
        any(fields.values()) for fields in availability.values()) else "failed"
    atomic_json(directory / ("extraction.json" if runtime_complete else "extraction.incomplete.json"), runtime_values)
    audit = {"categories": audits, "findings": findings,
        "workflow": {"study_id": material[2]["study_id"], "meets_inclusion_criteria": None,
                     "extracted_by": attribution if attempts else None, "verification": None}}
    atomic_json(directory / "audit.json", audit)
    atomic_json(directory / "evidence.json", {"categories": audits})
    atomic_json(directory / "validation.json", {"findings": findings, "issues": findings,
        "field_availability": availability, "output_processing_version": OUTPUT_VERSION, "status": status,
        "input_coverage_notice": SCOPE_WARNING, "complete_schema": protocol["complete_schema"],
        "content_complete": content_complete, "complete_requested_scope": runtime_complete,
        "reviewer_verification": None, "factual_accuracy": "not_assessed"})
    fatal = integrity_failure or next((r.get("fatal_stop_reason") for r in rows.values() if r.get("fatal_stop_reason")), None)
    fatal = fatal or _read(directory / "STOP.json", {}).get("reason")
    if fatal:
        atomic_json(directory / "STOP.json", {"reason": fatal, "utc": _now()})
    result = {"version": VERSION, "terminal": False, "run_id": protocol["run_id"], "profile": protocol["profile"],
        **_prompt_contract(scope),
        "mode": "live" if live else "controlled_offline_test", "schema_version": "v2", "scope": scope,
        "status": status, "output_processing_version": OUTPUT_VERSION, "field_availability": availability,
        "issues": findings,
        "complete_schema": protocol["complete_schema"], "content_complete": content_complete, "complete_requested_scope": runtime_complete,
        **_scope_counts(scope), "reviewer_verification": None,
        "model_requested_field_count": sum(r.get("model_requested_field_count", 0) for r in rows.values()),
        "model_returned_field_count": sum(r.get("model_returned_field_count", 0) for r in rows.values()),
        "conditional_field_count": sum(r.get("conditional_field_count", 0) for r in rows.values()),
        "comparator_decision": decision,
        "categories": rows, "attempts": attempts, "request_attempts": len(attempts),
        "api_calls": len(attempts) if live else 0, "current_jev_attempts": 0, "current_jev_cost_usd": 0.0,
        "extraction_cost": _cost(attempts), "reasoning_status": reasoning_status(attempts, settings.reasoning_effort),
        "peak_concurrency": peak, "submission_order": submission, "fatal_stop_reason": fatal,
        "transport_policy": protocol.get("transport_policy"),
        "transport_metrics": attempt_gate.metrics() if attempt_gate is not None else None,
        "source_loading_s": source_loading_s, "reporting_overhead_s": None,
        "timing_note": "Verified source loading through combined persisted runtime output. Category calls overlap; durations are not summed. Comparisons and content-report serialization follow runtime persistence, never occupy category workers."}
    from pipeline.reviewer_output import build_reviewer_output
    reviewer = build_reviewer_output(content_values, field_availability=availability, evidence=audits)
    atomic_json(directory / "reviewer_output.json", reviewer)
    result["reviewer_output"] = {"path": "reviewer_output.json",
        "contract_version": reviewer["contract_version"], "issues": reviewer["issues"]}
    atomic_json(directory / "run.json", result)
    result["end_to_end_s"] = result["extraction_elapsed_s"] = time.perf_counter()-began
    result["parent_validation_and_persistence_s"] = time.perf_counter()-assembly_started
    reporting = time.perf_counter()
    atomic_json(directory / "content_review.json", {"version": OUTPUT_VERSION, "complete": content_complete,
        **_prompt_contract(scope),
        "status": status, "field_availability": availability, "issues": findings,
        "values": content_values, "categories": {c: {"available": r["content_available"],
            "status": r["status"], "field_availability": r["field_availability"],
            "execution_status": r.get("execution_status", r["status"]), "value_origin": r.get("value_origin"),
            "values": content_values.get(c), "raw_values": r["raw_values"], "raw_evidence": r["raw_evidence"],
            "raw_operational_metadata": r.get("raw_operational_metadata", {}),
            "audit": r["audit"], "findings": r["findings"], "runtime_valid": r["runtime_valid"]} for c, r in rows.items()},
        "validated_runtime_output": False, "factual_accuracy": "not_assessed",
        "note": "Returned answers are retained independently of code findings. This output does not establish factual accuracy; raw values and evidence are preserved separately."})
    result["reporting_overhead_s"] = time.perf_counter()-reporting
    result["terminal"] = True
    atomic_json(directory / "run.json", result)
    return result


def report_full_run(directory):
    """Read terminal output, or account for an interrupted run without resuming."""
    directory = Path(directory).resolve()
    saved = _read(directory / "run.json")
    if saved and saved.get("terminal") is True:
        return saved
    protocol = _read(directory / "protocol.json", {})
    started = (directory / "started.json").exists()
    attempts, possible = [], []
    pricing = _read(directory / "pricing.json")
    from pipeline.response_recovery import _attempts
    categories = {}
    for category in protocol.get("scope", []):
        leaf = directory / "categories" / category
        current, rawrefs = _attempts(leaf, pricing, category=category)
        attempts.extend(current)
        row = _read(leaf / "result.json")
        categories[category] = row or {"status": "interrupted" if leaf.exists() else "unattempted",
            "content_available": False, "raw_output_references": rawrefs}
        if leaf.exists() and row is None and not (leaf / "failure.json").exists() and (not current or current[-1].get("retry")):
            possible.append(category)
    if started and protocol.get("request_sha256") and not attempts and not possible:
        possible.append("run_started_without_terminal_request_disposition")
    cost = _cost(attempts)
    if possible:
        cost.update(estimated_cost_usd=None, cost_status="partial", possible_unpriced_requests=len(possible))
    return {"version": VERSION, "status": "interrupted" if started else "prepared", "recovered": True,
        **_prompt_contract(protocol.get("scope", [])),
        "scope": protocol.get("scope", []), "content_complete": False, "complete_requested_scope": False,
        "complete_schema": protocol.get("complete_schema", False),
        **{key: protocol.get(key) for key in ("field_count", "model_field_count", "workflow_field_count")},
        "attempts": attempts, "request_attempts": len(attempts), "extraction_cost": cost,
        "categories": categories, "possible_inflight_categories": possible,
        "model_requested_field_count": sum(len(REGISTRY[c].model_keys) for c, row in categories.items()
            if any(a.get("category") == c for a in attempts)),
        "model_returned_field_count": sum(row.get("model_returned_field_count", 0) for row in categories.values()),
        "conditional_field_count": sum(row.get("conditional_field_count", 0) for row in categories.values()),
        "unknown_charges_possible": bool(possible) or bool(cost["unpriced_attempts"]),
        "extraction_elapsed_s": None, "end_to_end_s": None, "peak_concurrency": None,
        "current_jev_attempts": 0, "current_jev_cost_usd": 0.0,
        "fatal_stop_reason": next((row["fatal_stop_reason"] for row in categories.values()
            if row.get("fatal_stop_reason")), None) or
            _read(directory / "STOP.json", {}).get("reason") or
            fatal_reason(attempts, protocol.get("profile", {}).get("reasoning", "medium"),
                         model=protocol.get("settings", {}).get("model"),
                         dated_alias=protocol.get("provider") == extraction_route.PROVIDER)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run", "report"))
    parser.add_argument("directory")
    parser.add_argument("--report-dir")
    parser.add_argument("--source-pdf")
    parser.add_argument("--packets")
    parser.add_argument("--unavailable")
    parser.add_argument("--profile")
    parser.add_argument("--categories", nargs="+", choices=CATEGORIES)
    parser.add_argument("--no-comparator-gate", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "prepare":
        if not all((args.report_dir, args.source_pdf, args.packets)):
            parser.error("prepare requires --report-dir, --source-pdf and --packets")
        result = prepare_full_run(args.directory, report_dir=args.report_dir, source_pdf=args.source_pdf,
            packets=_read(args.packets), profile=_read(args.profile) if args.profile else None,
            unavailable_categories=_read(args.unavailable) if args.unavailable else None,
            categories=args.categories, comparator_gate=not args.no_comparator_gate)
    elif args.command == "run":
        result = run_full_prepared(args.directory, live=args.live)
    else:
        result = report_full_run(args.directory)
    print(json.dumps({"directory": str(Path(args.directory).resolve()), "status": result.get("status", "prepared")}))


if __name__ == "__main__":
    main()
