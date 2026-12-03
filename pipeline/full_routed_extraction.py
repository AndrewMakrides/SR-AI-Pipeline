"""Normal fifteen-category Jev/.20/four-worker/medium extraction.

Routing and extraction use successive, independently bounded pools. The existing full runtime
owns field retention, transport retries and the comparator dependency gate.
Preparation is offline; no reference answers enter routing or extraction.
"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from copy import deepcopy
from dataclasses import asdict
import os
from pathlib import Path
from threading import Event, Lock
import time
from uuid import uuid4

from config import EXTRACTION_PROVIDERS, NEBIUS_API_PRICING, PROJECT_ROOT
from pipeline import extraction_route as route_config
from pipeline import programme_routing as routing
from pipeline.extraction import load_source
from pipeline.extraction_images import load_images
from pipeline.full_routing_cache import acquire_cached_scores
from pipeline.full_schema_models import CATEGORIES
from pipeline.full_schema_registry import REGISTRY
from pipeline.full_schema_runtime import (GATE_PREREQUISITES, GATE_TARGET, _scope, _scope_counts,
                                          prepare_full_run, run_full_prepared, report_full_run)
from pipeline.pricing import summarize_costs
from pipeline.runtime_policy import STOP_REASONS, FATAL_HTTP, QUOTA_CODES, FrozenIntegrityError, CredentialError, stop_reason_for
from pipeline.production_profile import JEV_PRICING, PROFILE_ID, PRODUCTION, component_versions
from pipeline.runtime_policy import frozen_verification
from pipeline.storage import atomic_json, atomic_text, file_hash
from pipeline.transport import TransportPolicy

VERSION = "full-routed-extraction-v1.6"
# Values live in pipeline.production_profile; these names remain for callers and tests.
DEFAULT_WORKERS = PRODUCTION.workers
THRESHOLD = PRODUCTION.fallback_threshold  # Safeguarded fallback; lean packets use routing.LEAN_THRESHOLDS.
REASONING = PRODUCTION.reasoning
MAX_OUTPUT_TOKENS = PRODUCTION.max_output_tokens
INCOMPLETE_RETRIES = PRODUCTION.incomplete_retries



def _local_message(exc):
    """The message of a local error; provider and transport errors keep only their type."""
    module = type(exc).__module__ or ""
    if module.split(".")[0] in {"openai", "httpx", "httpcore"}:
        return None
    return f"{type(exc).__name__}: {str(exc)[:500]}"

def _read(path, default=None):
    path = Path(path)
    return routing._read(path) if path.exists() else default


def _path(path, root):
    path = Path(path)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _clients(value, label, *, complete=False, scope=CATEGORIES):
    if value is None:
        return {}
    if not isinstance(value, dict) or set(value) - set(CATEGORIES):
        raise ValueError(label + " must map known category names to clients")
    if complete and value and set(value) != set(scope):
        raise ValueError(label + " requires a client for every category in the scope")
    if any(v is None for v in value.values()) or len({id(v) for v in value.values()}) != len(value):
        raise ValueError(label + " requires an independent non-null client per category")
    return dict(value)


def _cost(attempts):
    return summarize_costs(attempts) if attempts else {"estimated_cost_usd": 0.0,
        "known_cost_usd": 0.0, "unpriced_attempts": 0, "cost_status": "not_run"}


@frozen_verification
def _verify_frozen(frozen, directory):
    if (_read(directory / "frozen.json") != frozen
            or file_hash(directory / "frozen.json") != (directory / "frozen.sha256").read_text().strip()):
        raise FrozenIntegrityError("Frozen normal-run protocol changed")
    for name, expected in frozen["files"].items():
        if file_hash(Path(name)) != expected:
            raise FrozenIntegrityError("Frozen normal-profile code, source or images changed")


def _routing_fatal(record):
    return routing.routing_stop_reason(record)


def _report(directory, summary):
    lines = ["# Full-schema routed extraction", "",
        f"Status: **{summary['status']}**. Scope: {len(summary.get('scope', CATEGORIES))} categories, "
        f"{summary.get('field_count', 74)} final fields, {summary.get('model_field_count', 70)} model fields.", "",
        f"Jev threshold .20. The extraction uses {summary['reasoning']} reasoning with the comparator 2 gate enabled. "
        f"At most {summary['routing_workers']} routing workers, then {summary['max_workers']} "
        f"extraction worker{'s' if summary['max_workers'] != 1 else ''}.", "",
        f"Current Jev attempts: {summary.get('current_jev_attempts', 0)}; "
        f"extraction attempts: {summary.get('request_attempts', 0)}; "
        f"conditional fields: {summary.get('conditional_field_count', 0)}.", "",
        f"Known estimated cost: ${summary.get('known_cost_usd', 0):.8f}; "
        f"unpriced attempts: {summary.get('unpriced_attempts', 0)}. "
        "Cached/imported classification costs are historical provenance, not current charges.", "",
        "Readable answers, code findings and source-based accuracy review remain separate; "
        "reviewer Verification remains null.", "",
        "| Category | Routing | Extraction |", "|---|---|---|"]
    for category in CATEGORIES:
        lines.append(f"| {category} | {summary.get('routing', {}).get(category, {}).get('status', 'unattempted')} "
                     f"| {summary.get('category_status', {}).get(category, 'unattempted')} |")
    if summary.get("fatal_stop_reason"):
        lines += ["", "Scheduling stopped: `" + summary["fatal_stop_reason"] + "`."]
    lines += ["", "Artifacts: `run.json`, `frozen.json`, `routing/` and `extraction/`."]
    atomic_text(directory / "report.md", "\n".join(lines) + "\n")


def run_full_routed_extraction(*, report_dir, source_pdf,
        project_root=PROJECT_ROOT, live=False, max_workers=DEFAULT_WORKERS, routing_workers=None,
        routing_sources=None, extraction_clients=None, jev_clients=None, output_dir=None,
        cache_dir=None, pricing_snapshot=None, jev_pricing=None,
        sleep=time.sleep, transport_policy=None, categories=None, model=None, provider=None, host=None, reasoning=None,
        extraction_route=None):
    """Return ``(directory, summary)``; only explicit live execution uses hosted APIs.

    Offline misses preserve Jev requests. Verified imports/cache hits also freeze
    extraction requests. Injected clients are solely for controlled offline tests.
    Every invocation uses a new directory; no started run is automatically resumed.
    ``max_workers`` bounds extraction; routing inherits it unless explicitly set
    to 1–15 workers. All routing work finishes before extraction starts.
    ``categories`` narrows a run to some categories (a batch resume pass over the
    unresolved ones); comparator group 2 then needs its two prerequisites in the scope.
    ``extraction_route`` (``provider="custom"`` only) is a validated public route from
    ``pipeline.extraction_route``: extraction goes to its endpoint with its own key variable,
    with no temperature or host pin; Jev routing stays on the Vercel gateway.
    """
    if type(max_workers) is not int or not 1 <= max_workers <= 14:
        raise ValueError("max_workers must be an integer from 1 to 14")
    scope = _scope(categories)
    if GATE_TARGET in scope and not set(GATE_PREREQUISITES) <= set(scope):
        raise ValueError("Conditional comparator group 2 requires comparator group 1 and comparator condition in the scope")
    routing_workers = max_workers if routing_workers is None else routing_workers
    if type(routing_workers) is not int or not 1 <= routing_workers <= len(CATEGORIES):
        raise ValueError("routing_workers must be an integer from 1 to 15")
    model_profile = {} if model is None else {"model": model}
    reasoning = REASONING if reasoning is None else reasoning
    if reasoning not in ("low", "medium", "high"):
        raise ValueError("reasoning must be low, medium or high")
    custom = provider == route_config.PROVIDER
    if custom:
        route_config.validate(extraction_route)
        if model != extraction_route["model"] or host is not None:
            raise ValueError("A custom extraction route fixes its model and takes no host")
        model_profile = {**model_profile, "provider": provider, "route": deepcopy(extraction_route), "temperature": None}
    elif extraction_route is not None:
        raise ValueError("extraction_route needs provider='custom'")
    elif provider is not None:
        if provider not in EXTRACTION_PROVIDERS or provider == "openai":
            raise ValueError("provider must be nebius, gateway or custom")
        model_profile = {**model_profile, "provider": provider}
    if host is not None:
        if provider != "gateway" or not isinstance(host, str) or not host.strip():
            raise ValueError("host needs the gateway provider and a non-empty host slug")
        model_profile = {**model_profile, "host": host}
    key_env = extraction_route["key_env"] if custom else EXTRACTION_PROVIDERS[provider or "nebius"]["api_key_env"]
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise ValueError("model must be a non-empty model id")
    if type(live) is not bool:
        raise ValueError("live must be Boolean")
    transport_policy = TransportPolicy() if transport_policy is None else transport_policy
    if not isinstance(transport_policy, TransportPolicy):
        raise ValueError("transport_policy must be a TransportPolicy")
    transport_policy.validate()
    extraction_clients = _clients(extraction_clients, "extraction_clients", complete=True, scope=scope)
    jev_clients = _clients(jev_clients, "jev_clients")
    if live and (extraction_clients or jev_clients):
        raise ValueError("Choose live execution or injected offline clients")
    if live and custom:
        route_config.api_key(extraction_route)
    elif live and not os.environ.get(key_env):
        raise CredentialError("Live execution requires the process-local " + key_env)
    if routing_sources is not None and (not isinstance(routing_sources, dict)
            or set(routing_sources) - set(CATEGORIES)):
        raise ValueError("routing_sources must map known categories to routing directories")
    root = Path(project_root).resolve()
    imports = {c: _path(p, root) for c, p in (routing_sources or {}).items()}
    directory = _path(output_dir, root) if output_dir is not None else root / "Output/full_routed_runs" / uuid4().hex
    cache = _path(cache_dir, root) if cache_dir is not None else root / "Output/full_routing_cache"
    prices = deepcopy((route_config.pricing(extraction_route) if custom else NEBIUS_API_PRICING)
                      if pricing_snapshot is None else pricing_snapshot)
    jev_prices = deepcopy(JEV_PRICING if jev_pricing is None else jev_pricing)
    for price in (prices, jev_prices):
        if not isinstance(price, dict) or not isinstance(price.get("version"), str) or not isinstance(price.get("models"), dict):
            raise ValueError("Pricing snapshots require version and models")
    directory.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    controlled = bool(extraction_clients or jev_clients)
    mode = "live" if live else "controlled_offline_test" if controlled else "prepare"
    summary = {"version": VERSION, "pipeline_profile": PROFILE_ID, "components": component_versions(), "run_id": uuid4().hex,
        "mode": mode, "status": "preparing", "schema_version": "v2", "framework_version": "v0",
        "scope": scope, "unrequested_categories": [c for c in CATEGORIES if c not in scope], **_scope_counts(scope),
        "complete_schema": scope == list(CATEGORIES), "complete_requested_scope": False, "content_complete": False,
        "context_mode": "jev_only", "include_images": True, "threshold": THRESHOLD,
        "packet_policy": {c: routing.lean_policy(c) for c in CATEGORIES},
        "reasoning": reasoning, "max_workers": max_workers, "routing_workers": routing_workers,
        "comparator_gate": True,
        "transport_policy": transport_policy.to_dict(),
        "settings": {**asdict(PRODUCTION.extraction_settings()), **{k: v for k, v in model_profile.items() if k != "route"},
                     "reasoning_effort": reasoning},
        "provider": provider or "nebius", "routing": {},
        "category_status": {c: "unattempted" if c in scope else "unrequested" for c in CATEGORIES}, "categories": {},
        "field_availability": {c: {k: False for k in REGISTRY[c].model_keys} for c in CATEGORIES},
        "fatal_stop_reason": None, "reviewer_verification": None,
        "factual_accuracy": "not_assessed", "cache_directory": str(cache),
        "execution_directory": str(directory / "extraction")}
    atomic_json(directory / "run.json", summary)
    atomic_json(directory / "pricing.json", {"extraction": prices, "jev": jev_prices})
    packets, unavailable, runtime = {}, {}, {}
    routing_attempts, extraction_attempts = [], []
    routing_started = None
    try:
        markdown, anchors, source = load_source(report_dir, source_pdf, root)
        images = load_images(markdown, anchors, source)
        summary["source"] = source
        summary["image_evidence"] = [image.metadata() for image in images]
        # Prepare every definition/context limit before any paid classification.
        preparations = {c: routing.prepare_routing(markdown, source, images, category=c,
            profile=dict(REGISTRY[c].jev_profile)) for c in scope}
        frozen_paths = [PROJECT_ROOT / n for n in ("config.py", "pipeline/full_routed_extraction.py",
            "pipeline/full_routing_cache.py", "pipeline/programme_routing.py", "pipeline/classification.py",
            "pipeline/full_schema_registry.py", "pipeline/full_schema_runtime.py", "pipeline/pricing.py",
            "pipeline/full_schema_models.py", "pipeline/full_schema_requests.py", "pipeline/full_schema_validation.py",
            "pipeline/extraction.py", "pipeline/extraction_models.py", "pipeline/extraction_validation.py",
            "pipeline/extraction_images.py", "pipeline/extraction_source.py", "pipeline/extraction_sections.py",
            "pipeline/output_contract.py", "pipeline/comparator_gate.py", "pipeline/content_review.py",
            "pipeline/runtime_policy.py", "pipeline/storage.py", "pipeline/transport.py", "pipeline/extraction_route.py",
            "pipeline/reviewer_schema.py", "pipeline/reviewer_output.py",
            "schemas/v2/field_catalog_reviewer_v1.json", "schemas/v2/field_catalog.json")]
        frozen_paths += list((PROJECT_ROOT / "prompts").glob("*.py"))
        frozen_paths += [Path(source["source_pdf"]), Path(source["report_dir"]) / "document.md",
                         Path(source["report_dir"]) / "document.manifest.json"]
        frozen_paths += [Path(source["report_dir"]) / image.path for image in images]
        frozen_paths += [directory / "pricing.json"]
        frozen = {"version": VERSION, "pipeline_profile": PROFILE_ID,
            "profile": {**PRODUCTION.runtime_profile(workers=max_workers, routing_workers=routing_workers),
                        "strategy": "independent", **model_profile, "reasoning": reasoning},
            "transport_policy": transport_policy.to_dict(),
            "source_identity": preparations[scope[0]]["source_identity"],
            "routing_request_sha256": {c: p["request_sha256"] for c, p in preparations.items()},
            "files": {str(p.resolve()): file_hash(p) for p in frozen_paths}}
        atomic_json(directory / "frozen.json", frozen)
        atomic_text(directory / "frozen.sha256", file_hash(directory / "frozen.json") + "\n")
        summary["source_and_preparation_s"] = time.perf_counter() - started
        stopped, lock = Event(), Lock()
        active, peak = 0, 0
        routing_started = time.perf_counter()

        def worker(category):
            nonlocal active, peak
            entered = time.perf_counter()
            row = {"category": category, "status": "unattempted", "attempts": [], "cache": None,
                   "fatal_stop_reason": None, "worker_started_offset_s": entered - routing_started}
            with lock:
                active += 1
                peak = max(peak, active)
            try:
                _verify_frozen(frozen, directory)
                if stopped.is_set():
                    return row
                record, cache_record = acquire_cached_scores(preparations[category], directory / "routing" / category,
                    cache_dir=cache, live=live, client=jev_clients.get(category), pricing=jev_prices,
                    import_directory=imports.get(category), stopped=stopped)
                row["cache"] = cache_record
                if record is None:
                    return row
                row.update(status=record["status"], attempts=record["attempts"],
                    scores_record_sha256=record["record_sha256"], provenance=record["provenance"],
                    classification_timing=record["timing"], cost=record["cost"])
                row["fatal_stop_reason"] = _routing_fatal(record)
                if row["fatal_stop_reason"]:
                    stopped.set()
                if record["status"] == "completed":
                    packet = routing.select_lean_packet(preparations[category], record)
                    atomic_json(directory / "routing" / category / "selection.json", packet)
                    atomic_text(directory / "routing" / category / "evidence_packet.md", packet["packet"]["markdown"])
                    row["packet_sha256"] = packet["packet_sha256"]
                    row["packet"] = packet
            except Exception as exc:
                # Avoid echoing provider secrets or raw exception messages.
                record = _read(directory / "routing" / category / "scores.json", {})
                row.update(status="failed", error_type=type(exc).__name__, error_message=_local_message(exc),
                    attempts=record.get("attempts", []),
                    fatal_stop_reason=stop_reason_for(exc))
                if row["fatal_stop_reason"]:
                    stopped.set()
            finally:
                row["worker_elapsed_s"] = time.perf_counter() - entered
                with lock:
                    active -= 1
                atomic_json(directory / "routing_status" / f"{category}.json", {k: v for k, v in row.items() if k != "packet"})
            return row

        pending = iter(scope)
        with ThreadPoolExecutor(max_workers=routing_workers) as pool:
            running = {}
            def submit():
                while not stopped.is_set() and len(running) < routing_workers:
                    category = next(pending, None)
                    if category is None:
                        break
                    running[pool.submit(worker, category)] = category
            submit()
            while running:
                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in done:
                    category = running.pop(future)
                    row = future.result()
                    if "packet" in row:
                        packets[category] = row.pop("packet")
                    summary["routing"][category] = row
                    routing_attempts += [{**a, "category": category} for a in row["attempts"]]
                atomic_json(directory / "run.json", summary)
                submit()
        summary["routing_elapsed_s"] = time.perf_counter() - routing_started
        summary["routing_peak_concurrency"] = peak
        summary["fatal_stop_reason"] = next((r["fatal_stop_reason"] for r in summary["routing"].values()
                                              if r.get("fatal_stop_reason")), None)
        for category in scope:
            row = summary["routing"].setdefault(category, {"status": "unattempted", "attempts": []})
            if category not in packets:
                unavailable[category] = {"reason": "routing_" + row["status"]}
        _verify_frozen(frozen, directory)
        if file_hash(directory / "frozen.json") != (directory / "frozen.sha256").read_text().strip():
            raise FrozenIntegrityError("Frozen normal-run protocol changed")
        if not summary["fatal_stop_reason"]:
            protocol = prepare_full_run(directory / "extraction", report_dir=report_dir, source_pdf=source_pdf,
                packets=packets, project_root=root, pricing_snapshot=prices, unavailable_categories=unavailable,
                categories=scope,
                profile={**model_profile, "reasoning": reasoning, "threshold": THRESHOLD, "workers": max_workers,
                         "max_output_tokens": MAX_OUTPUT_TOKENS, "incomplete_retries": INCOMPLETE_RETRIES,
                         "temperature": None if custom else PRODUCTION.temperature},
                comparator_gate=PRODUCTION.comparator_gate,
                transport_policy=transport_policy)
            summary["extraction_protocol_sha256"] = file_hash(directory / "extraction/protocol.json")
            summary["category_versions"] = protocol["category_versions"]
            if live or extraction_clients:
                runtime = run_full_prepared(directory / "extraction", live=live,
                    clients={c: extraction_clients[c] for c in packets} if extraction_clients else None, sleep=sleep)
            else:
                runtime = report_full_run(directory / "extraction")
    except Exception as exc:
        summary.update(error_type=type(exc).__name__, error_message=_local_message(exc),
                       fatal_stop_reason=stop_reason_for(exc))
        if (directory / "extraction/protocol.json").exists():
            runtime = report_full_run(directory / "extraction")
    extraction_attempts = runtime.get("attempts", [])
    for key in ("status", "content_complete", "complete_requested_scope", "field_availability", "issues",
                "categories", "model_requested_field_count", "model_returned_field_count", "conditional_field_count",
                "comparator_decision", "reasoning_status", "peak_concurrency", "submission_order"):
        if key in runtime:
            summary[key] = runtime[key]
    if summary["fatal_stop_reason"]:
        summary["status"] = "failed" if not runtime.get("content_complete") else "partial"
        summary["complete_requested_scope"] = False
        atomic_json(directory / "STOP.json", {"reason": summary["fatal_stop_reason"]})
    else:
        summary["fatal_stop_reason"] = runtime.get("fatal_stop_reason")
    summary["category_status"] = {}
    for category in CATEGORIES:
        row = runtime.get("categories", {}).get(category, {})
        if category not in scope:
            state = "unrequested"
        elif summary["status"] == "prepared":
            state = "prepared" if category in packets else "routing_prepared"
        elif row.get("execution_status") in {"skipped_not_applicable", "conditional_absence_withdrawn"}:
            state = row["execution_status"]
        else:
            state = row.get("status", "unattempted")
        summary["category_status"][category] = state
    if summary.get("fatal_stop_reason"):
        atomic_json(directory / "STOP.json", {"reason": summary["fatal_stop_reason"]})
    summary.update(request_attempts=len(extraction_attempts), current_jev_attempts=len(routing_attempts),
        api_calls=len(extraction_attempts) + len(routing_attempts) if live else 0,
        routing_cost=_cost(routing_attempts), extraction_cost=runtime.get("extraction_cost", _cost([])),
        **_cost(routing_attempts + extraction_attempts))
    if runtime.get("unknown_charges_possible"):
        summary.update(estimated_cost_usd=None, cost_status="partial", unknown_charges_possible=True)
    summary["current_jev_cost_usd"] = summary["routing_cost"]["estimated_cost_usd"]
    summary["extraction_elapsed_s"] = runtime.get("extraction_elapsed_s")
    summary["runtime_reporting_overhead_s"] = runtime.get("reporting_overhead_s", 0)
    summary["timing_note"] = ("Measured source loading through persisted output; routing and extraction pools run "
        "successively. Category durations overlap within each pool and are not summed. Runtime content serialization "
        "is included in this parent wall time; final reporting follows it.")
    for name in ("extraction.json", "extraction.incomplete.json", "evidence.json", "audit.json", "validation.json", "content_review.json"):
        path = directory / "extraction" / name
        if path.exists():
            atomic_json(directory / name, _read(path))
    atomic_json(directory / "attempts.json", {"routing": routing_attempts, "extraction": extraction_attempts})
    atomic_json(directory / "costs.json", {"routing": summary["routing_cost"], "extraction": summary["extraction_cost"],
        "total": {k: summary[k] for k in ("known_cost_usd", "estimated_cost_usd", "unpriced_attempts", "cost_status")},
        "note": "Current attempts only; historical classification is never rebilled. Estimates are not invoices."})
    atomic_json(directory / "run.json", summary)
    summary["end_to_end_s"] = time.perf_counter() - started
    report_started = time.perf_counter()
    _report(directory, summary)
    summary["reporting_overhead_s"] = time.perf_counter() - report_started
    summary["duration_s"] = time.perf_counter() - started
    atomic_json(directory / "run.json", summary)
    return directory, summary
