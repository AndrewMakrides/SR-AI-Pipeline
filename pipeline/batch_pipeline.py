"""Durable, one-pass PDF batch extraction and offline Excel delivery.

The batch owns scheduling and checkpoints. Existing routing/extraction modules
own the model requests, four-worker pools, retries and conditional comparator.
An interrupted paper is recovered offline and never automatically resubmitted.
"""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import argparse
import csv
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import time
from uuid import uuid4

from config import ExtractionSettings, GATEWAY_API_PRICING, PROJECT_ROOT, NEBIUS_API_PRICING
from pipeline import full_schema_runtime as runtime
from pipeline import programme_routing as routing
from pipeline.content_review import strict_json
from pipeline.full_routed_extraction import run_full_routed_extraction
from pipeline.full_routing_cache import cache_key, verify_entry
from pipeline.full_schema_registry import CATEGORIES, FIELD_CATALOG, REGISTRY
from pipeline.pricing import summarize_costs
from pipeline.credentials import _project_credential
from pipeline.production_profile import (
    JEV_PRICING, NEW_BATCHES_USE, PRODUCTION, PROFILE_ID, QWEN_BACKUP, component_versions)
from pipeline.runtime_policy import STOP_REASONS, FrozenIntegrityError, frozen_verification, stop_reason_for
from pipeline import failure_notes
from pipeline import progress, source_checks
from pipeline.failure_notes import CAUSE_FOR
from pipeline import eligibility, reviewer_conventions, study_identity
from pipeline import extraction_route as route_config
from pipeline.storage import atomic_json, atomic_text, digest, file_hash
from pipeline.transport import TransportPolicy

VERSION = "batch-extraction-v1.3"
READABLE_VERSIONS = ("batch-extraction-v1.1", "batch-extraction-v1.2", VERSION)   # offline export and report of an older batch
RESUME_POLICY = ("Recover attempted papers offline; never resubmit an uncertain request. Resume schedules "
                 "papers that never started and, for a finished paper, one further pass over the categories "
                 "that returned no usable answer (unresolved), from the warm caches. No replacement or semantic retries.")
SOURCE_REVIEW_VERSION = "batch-source-readiness-v1"
SYNTHETIC_HASHES = frozenset({"cd6fea93ec4aee7d6a3cf2ac71d02f72c3b45263700e765cc48cff9c6beb0c15"})
HISTORICAL_STAGE = PROJECT_ROOT / "Output/experiments/jev-optimization-programme-20261022/full-schema-authorized-20261022"
MODEL_FIELDS = tuple(f for f in FIELD_CATALOG if not f.workflow)


def _read(path, default=None):
    path = Path(path)
    return strict_json(path.read_text()) if path.exists() else default


def _now():
    return datetime.now(timezone.utc).isoformat()


class _BatchLog:
    """One JSON line per batch event, appended to ``batch.jsonl`` and printed as it happens."""

    def __init__(self, path):
        self.path = Path(path)

    def emit(self, event, **details):
        line = json.dumps({"utc": _now(), "event": event, **details}, ensure_ascii=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        if progress.active():
            progress.note(event, details)   # run_batch prints readable lines instead of the JSON
        else:
            print(line, flush=True)


def _seal(path, value):
    """One atomic file carrying its own digest; the sidecar stays for readers that check it."""
    body = {k: v for k, v in value.items() if k != "record_sha256"}
    atomic_json(path, {**body, "record_sha256": digest(body)})
    atomic_text(path.with_suffix(".sha256"), file_hash(path) + "\n")


@frozen_verification
def _sealed(path):
    """The record without its digest key; an embedded digest or, for older files, the sidecar must match.

    One byte snapshot is both parsed and hashed, so a file replaced mid-read cannot be returned
    as verified by another file's sidecar.
    """
    path = Path(path)
    raw = path.read_bytes()
    record = strict_json(raw.decode("utf-8"))
    if isinstance(record, dict) and "record_sha256" in record:
        body = {k: v for k, v in record.items() if k != "record_sha256"}
        if record["record_sha256"] != digest(body):
            raise FrozenIntegrityError("Batch artifact seal changed: " + path.name)
        return body
    sidecar = path.with_suffix(".sha256")
    if not sidecar.exists() or hashlib.sha256(raw).hexdigest() != sidecar.read_text().strip():
        raise FrozenIntegrityError("Batch artifact seal changed: " + path.name)
    return record


@contextmanager
def batch_lock(directory):
    """One writer, including export/report; the OS releases a crashed lock."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".batch.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This batch is already in use") from None
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def inventory_pdfs(input_dir):
    """Deduplicate by bytes: the first filename by path is canonical, the others are aliases."""
    root = Path(input_dir).resolve()
    groups, excluded = {}, []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() != ".pdf" or not path.is_file():
            continue
        if path.is_symlink():
            raise ValueError("PDF inventory requires regular source files")
        doc_id = file_hash(path)
        if doc_id in SYNTHETIC_HASHES:
            excluded.append({"path": str(path), "sha256": doc_id, "reason": "synthetic_test_fixture"})
        else:
            groups.setdefault(doc_id, []).append(path)
    papers = []
    for doc_id, paths in groups.items():
        canonical = paths[0]
        papers.append({"paper": canonical.stem, "id": doc_id[:16], "doc_id": doc_id,
            "source_pdf": str(canonical), "aliases": [str(p) for p in paths[1:]],
            "all_filenames": [str(p) for p in paths]})
    papers.sort(key=lambda p: (p["paper"].casefold(), p["doc_id"]))
    if not papers:
        raise ValueError("No real PDF inputs found")
    return {"papers": papers, "excluded": excluded, "unique_papers": len(papers),
        "duplicate_files": sum(len(p["aliases"]) for p in papers),
        "pdf_files": sum(len(p["all_filenames"]) for p in papers) + len(excluded)}


def historical_sources(stage=HISTORICAL_STAGE):
    """Read source identity only; old code hashes are not replayed as current."""
    stage = Path(stage)
    if not stage.exists():
        return {}
    index = _sealed(stage / "extraction-protocol.json")
    sources = {}
    for job in index["jobs"]:
        path = stage / "jobs" / job["id"] / "protocol.json"
        if file_hash(path) != job["protocol_sha256"]:
            raise ValueError("Historical source registration changed")
        protocol = _sealed(path)
        doc_id = protocol["source_identity"]["doc_id"]
        sources[doc_id] = {"report_dir": protocol["report_dir"],
            "source_identity": protocol["source_identity"],
            "provenance": {str(path): file_hash(path),
                           str(stage / "extraction-protocol.json"): file_hash(stage / "extraction-protocol.json")}}
    return sources


def _source(paper, root, registered, parser):
    saved = registered.get(paper["doc_id"])
    if saved:
        report = Path(saved["report_dir"])
    else:
        # Never regenerate an existing export just because this is a new batch.
        candidates = list((root / "Output/reports").glob("*-" + paper["doc_id"][:10] + "/*/document.manifest.json"))
        if len(candidates) > 1:
            raise ValueError("Multiple cached source exports; select one explicitly in the sources map")
        if candidates:
            report = candidates[0].parent
        else:
            from main import process_pdf
            result = process_pdf(paper["source_pdf"], project_root=root, parser=parser)
            report = result.report_path.parent
    md, anchors, source, images = runtime._source(report, paper["source_pdf"], root)
    identity = runtime._identity(source, images)
    if source["doc_id"] != paper["doc_id"] or saved and saved.get("source_identity") not in (None, identity):
        raise ValueError("Cached source identity differs from registered paper")
    return md, anchors, source, images, identity


def _page_count(path):
    from pypdf import PdfReader
    return len(PdfReader(path).pages)


def _not_prepared(paper, stage, *, error=None, match=None):
    """A paper preparation set aside, with the reviewer note; the raw error stays in the protocol only."""
    entry = {"paper": paper["paper"], "doc_id": paper["doc_id"], "source_pdf": paper["source_pdf"],
             "all_filenames": paper.get("all_filenames", []), "stage": stage,
             "note": source_checks.not_prepared_note(stage, match[0] if match else None)}
    if error is not None:
        entry.update(error_type=type(error).__name__, error_detail=str(error)[:500])
    if match:
        entry["duplicate_of"] = {"paper": match[0], "doc_id": match[1], "overlap": match[2]}
    return entry


def prepare_batch(directory, *, input_dir=None, project_root=PROJECT_ROOT, sources=None,
                  transport_policy=None, parser=None, readiness=None, backup=None, extraction_route=None):
    """Parse locally as needed and freeze every source/routing request offline.

    A source-readiness review is completed before hosted execution. Preparation
    makes no classification or extraction requests and never overwrites exports.

    ``extraction_route`` (a route from ``pipeline.extraction_route.load``) sends this batch's
    extraction and inclusion calls to the researcher's Responses endpoint instead of the
    default profile; the route's public settings are frozen in the protocol (``backup``
    "custom"), never a key. Jev routing is unchanged.
    """
    root, directory = Path(project_root).resolve(), Path(directory).resolve()
    if backup not in (None, "qwen"):
        raise ValueError("Unknown batch backup")
    if extraction_route is not None:
        route_config.validate(extraction_route)
        backup = route_config.PROVIDER
        settings = route_config.extraction_settings(extraction_route)
        selected = {"backup": backup, "extraction_route": deepcopy(extraction_route),
                    "eligibility_settings": asdict(route_config.eligibility_settings(extraction_route))}
    else:
        selected = {"backup": backup, "eligibility_settings": asdict(QWEN_BACKUP.eligibility_settings())} if backup else {}
        settings = QWEN_BACKUP.extraction_settings() if backup else PRODUCTION.extraction_settings()
    profile_values = PRODUCTION.runtime_profile()
    if extraction_route is not None:
        profile_values.update(route_config.runtime_profile(extraction_route))
    elif backup:
        profile_values.update(provider=QWEN_BACKUP.provider, model=settings.model,
                              host=settings.host, reasoning=settings.reasoning_effort)
    policy = transport_policy or TransportPolicy()
    policy.validate()
    if policy.read_timeout_s != 240 or policy.min_start_interval_s not in (0, 2):
        raise ValueError("Batch requires the approved 240-second policy and tested spacing")
    if any(getattr(policy, k) != 120 for k in ("connect_timeout_s", "write_timeout_s", "pool_timeout_s")):
        raise ValueError("Connect, write and pool allowances must remain 120 seconds")
    with batch_lock(directory):
        if (directory / "protocol.json").exists() or (directory / "preparation-started.json").exists():
            raise FileExistsError("Batch preparation already started; use a new directory")
        atomic_json(directory / "preparation-started.json", {"utc": _now()})
        inventory = inventory_pdfs(input_dir or root / "Input")
        atomic_json(directory / "inventory.json", inventory)
        registered = historical_sources() if sources is None else deepcopy(sources)
        paths, jobs, review_rows = {}, [], []
        cache = root / "Output/full_routing_cache"
        if parser is None:
            from pipeline.parsing import PdfParser
            from config import Settings
            parser = PdfParser(Settings(), root / "Output")
        processed, not_prepared = source_checks.processed_index(root), []
        for paper in inventory["papers"]:
            try:
                md, _, source, images, identity = _source(paper, root, registered, parser)
            except Exception as exc:  # One unparseable PDF costs that paper; the rest are prepared.
                not_prepared.append(_not_prepared(paper, "parse", error=exc))
                atomic_json(directory / "preparation-progress.json", {"completed_papers": jobs, "not_prepared": not_prepared})
                print(json.dumps({"not_prepared": paper["paper"], "stage": "parse", "error_type": type(exc).__name__}), flush=True)
                continue
            match = source_checks.duplicate_of(source_checks.signature(md),
                                               [entry for entry in processed if entry[1] != paper["doc_id"]])
            if match:
                not_prepared.append(_not_prepared(paper, "duplicate", match=match))
                atomic_json(directory / "preparation-progress.json", {"completed_papers": jobs, "not_prepared": not_prepared})
                print(json.dumps({"not_prepared": paper["paper"], "stage": "duplicate", "duplicate_of": match[0]}), flush=True)
                continue
            flags = source_checks.source_flags(paper["paper"], md, _page_count(paper["source_pdf"]),
                                               pdf_text=source_checks.pdf_text(paper["source_pdf"]))
            report = Path(source["report_dir"])
            try:
                prepared = {c: routing.prepare_routing(md, source, images, category=c,
                    profile=dict(REGISTRY[c].jev_profile)) for c in CATEGORIES}
            except ValueError as exc:  # e.g. a text too long for the Jev request bound (a 37-page report, 2026-11-05)
                not_prepared.append(_not_prepared(paper, "routing", error=exc))
                atomic_json(directory / "preparation-progress.json", {"completed_papers": jobs, "not_prepared": not_prepared})
                print(json.dumps({"not_prepared": paper["paper"], "stage": "routing", "error_type": type(exc).__name__}), flush=True)
                continue
            cache_records = {}
            for category, p in prepared.items():
                entry = cache / cache_key(p)
                if entry.exists() or entry.is_symlink():
                    record = verify_entry(p, entry)
                    routing.select_packet(p, record, .20)  # Check safe reconstruction before any calls.
                    cache_records[category] = {"status": "verified", "path": str(entry),
                        "scores_record_sha256": record["record_sha256"]}
                    paths.update({str(q): file_hash(q) for q in entry.iterdir() if q.is_file()})
                else:
                    cache_records[category] = {"status": "missing", "path": str(entry)}
                atomic_json(directory / "prepared" / paper["id"] / (category + ".json"), p["request"])
            files = [p for p in report.rglob("*") if p.is_file() and p.name != ".DS_Store"]
            files += [Path(p) for p in paper["all_filenames"]]
            paths.update({str(p.resolve()): file_hash(p) for p in files})
            paths.update(registered.get(paper["doc_id"], {}).get("provenance", {}))
            job = {**paper, **{k: v for k, v in selected.items() if k != "extraction_route"},
                "report_dir": str(report), "source_identity": identity,
                "routing_request_sha256": {c: p["request_sha256"] for c, p in prepared.items()},
                "prepared_sha256": {c: p["prepared_sha256"] for c, p in prepared.items()},
                "routing_cache": cache_records,
                "new_jev_calls_maximum": sum(v["status"] == "missing" for v in cache_records.values()),
                "directory": str(directory / "papers" / paper["id"]),
                "readiness_identity": digest(identity), "source_flags": flags}
            jobs.append(job)
            review_rows.append({"doc_id": paper["doc_id"], "source_identity_sha256": digest(identity),
                "status": "pending", "table_pages_checked": False, "images_checked": False,
                "reviewer": None, "notes": [source_checks.source_note([flag]) for flag in flags]})
            atomic_json(directory / "preparation-progress.json", {"completed_papers": jobs, "not_prepared": not_prepared})
            print(json.dumps({"prepared": paper["paper"], "new_jev_maximum": job["new_jev_calls_maximum"]}), flush=True)
        from pipeline.runtime_files import runtime_files
        code = runtime_files(root)
        code_hashes = {str(p.resolve()): file_hash(p) for p in code if p.exists()}
        frozen_prepared = {str(p.resolve()): file_hash(p) for p in (directory / "prepared").rglob("*.json")}
        protocol = {**selected, "version": VERSION, "batch_id": uuid4().hex, "created_utc": _now(),
            "project_root": str(root), "inventory": inventory, "jobs": jobs,
            "pipeline_profile": PROFILE_ID, "components": component_versions(),
            "profile": profile_values, "production_profile": PRODUCTION.to_dict(),
            "schema_version": "v2", "framework_version": "v0", "categories": list(CATEGORIES),
            "fields_per_paper": 74, "model_fields_per_paper": 70,
            "transport_policy": policy.to_dict(),
            "settings": asdict(settings),
            "pricing": {"extraction": route_config.pricing(extraction_route) if extraction_route is not None
                        else deepcopy(GATEWAY_API_PRICING if backup else NEBIUS_API_PRICING), "jev": deepcopy(JEV_PRICING)},
            "source_files": paths, "code_files": code_hashes,
            "prepared_files": frozen_prepared, "inventory_sha256": file_hash(directory / "inventory.json"),
            "nominal_llm_calls_maximum": len(jobs) * 15, "transport_attempts_maximum": len(jobs) * 45,
            "new_jev_calls_maximum": sum(j["new_jev_calls_maximum"] for j in jobs),
            "not_prepared": not_prepared, "resume_policy": RESUME_POLICY}
        _seal(directory / "protocol.json", protocol)
        atomic_json(directory / "source-readiness-template.json", {"version": SOURCE_REVIEW_VERSION,
            "protocol_sha256": file_hash(directory / "protocol.json"), "papers": review_rows})
        if readiness is not None:
            atomic_json(directory / "source-readiness.json", readiness)
        return protocol


def _verify_route(protocol):
    """A custom route is frozen whole and consistently, or the batch has none (no default fallback)."""
    route = protocol.get("extraction_route")
    if protocol.get("backup") != route_config.PROVIDER:
        if route is not None or (protocol.get("profile") or {}).get("provider") == route_config.PROVIDER:
            raise FrozenIntegrityError("Extraction route without its frozen selection")
        return None
    try:
        route_config.validate(route)
    except ValueError:
        raise FrozenIntegrityError("Frozen extraction route is invalid") from None
    profile, settings = protocol.get("profile") or {}, protocol.get("settings") or {}
    eligibility_settings = protocol.get("eligibility_settings") or {}
    pricing = (protocol.get("pricing") or {}).get("extraction") or {}
    if (profile.get("provider") != route_config.PROVIDER or profile.get("route") != route
            or profile.get("model") != route["model"] or profile.get("host") is not None
            or profile.get("temperature", 0) is not None
            or any(s.get("model") != route["model"] or s.get("host") is not None or s.get("temperature") is not None
                   for s in (settings, eligibility_settings))
            or pricing.get("models") != {} or pricing.get("gateway_reported_cost") is not route["gateway_reported_cost"]):
        raise FrozenIntegrityError("Inconsistent frozen extraction route")
    return route


@frozen_verification
def verify_batch(directory, *, execution=False, require_current=False):
    """Check the batch's frozen inputs; execution also checks the code and the readiness review.

    A batch prepared by version 1.2 or earlier also froze a reference workbook (``reference_status``
    in its protocol). That file is not an input of export or report, so it is not checked offline
    and need not exist.
    """
    directory = Path(directory).resolve()
    protocol = _sealed(directory / "protocol.json")
    if protocol.get("version") not in ((VERSION,) if execution or require_current else READABLE_VERSIONS):
        raise ValueError("Unsupported batch protocol")
    backup = protocol.get("backup")
    if backup not in (None, "qwen", route_config.PROVIDER) or any(
        job.get("backup") != backup or job.get("eligibility_settings") != protocol.get("eligibility_settings")
        for job in protocol["jobs"]
    ):
        raise FrozenIntegrityError("Inconsistent frozen backup selection")
    _verify_route(protocol)
    if file_hash(directory / "inventory.json") != protocol["inventory_sha256"]:
        raise FrozenIntegrityError("Frozen input inventory changed")
    legacy_reference = (protocol.get("reference_status") or {}).get("path")
    for name, expected in {**protocol["source_files"], **protocol["prepared_files"],
                           **(protocol["code_files"] if execution else {})}.items():
        if name == legacy_reference and not execution:
            continue
        if file_hash(Path(name)) != expected:
            raise FrozenIntegrityError("Frozen batch input changed: " + name)
    if execution:
        review = _read(directory / "source-readiness.json", {})
        entries = review.get("papers", [])
        if (review.get("version") != SOURCE_REVIEW_VERSION or
                review.get("protocol_sha256") != file_hash(directory / "protocol.json") or
                len(entries) != len(protocol["jobs"]) or
                {r.get("doc_id") for r in entries} != {j["doc_id"] for j in protocol["jobs"]}):
            raise ValueError("Complete hash-bound source readiness review required")
        indexed = {r["doc_id"]: r for r in entries}
        for job in protocol["jobs"]:
            row = indexed[job["doc_id"]]
            if (row.get("source_identity_sha256") != job["readiness_identity"] or
                    row.get("status") not in {"ready", "ready_with_limitations"} or
                    row.get("table_pages_checked") is not True or row.get("images_checked") is not True or
                    not isinstance(row.get("reviewer"), str) or not row["reviewer"].strip()):
                raise ValueError("Source readiness is incomplete for " + job["paper"])
        started = _read(directory / "started.json")
        if started and started["source_readiness_sha256"] != file_hash(directory / "source-readiness.json"):
            raise FrozenIntegrityError("Source review changed after execution started")
    return protocol


def _paper_input_index(directory, protocol):
    """Index frozen lexical names once; a later symlink cannot change membership."""
    roots, filenames = {}, {}
    indexed = {job["id"]: {} for job in protocol["jobs"]}
    for job in protocol["jobs"]:
        for root in (Path(job["report_dir"]), directory / "prepared" / job["id"]):
            roots.setdefault(root, set()).add(job["id"])
        for entry in (job.get("routing_cache") or {}).values():      # a verified Jev cache hit is a frozen input too
            if entry.get("path"):
                roots.setdefault(Path(entry["path"]), set()).add(job["id"])
        for name in job["all_filenames"]:
            filenames.setdefault(Path(name), set()).add(job["id"])
    for name, expected in {**protocol["source_files"], **protocol["prepared_files"]}.items():
        path = Path(name)
        owners = set(filenames.get(path, ()))
        for parent in (path, *path.parents):
            owners.update(roots.get(parent, ()))
        for owner in owners:
            indexed[owner][name] = expected
    return indexed


def _verify_paper_inputs(directory, protocol, job, *, index=None):
    """Hash the frozen names, following their current targets only when reading bytes."""
    scoped = (index if index is not None else _paper_input_index(directory, protocol))[job["id"]]
    for name, expected in scoped.items():
        try:
            matches = file_hash(Path(name)) == expected
        except OSError as exc:
            raise FrozenIntegrityError("Frozen paper input unavailable") from exc
        if not matches:
            raise FrozenIntegrityError("Frozen paper input changed")


_USAGE_KEYS = ("nominal_llm_calls", "transport_attempts", "new_jev_calls")


class _InvocationUsage:
    """Disposable keyed accounting, rebuilt from records/attempts on each invocation."""
    def __init__(self):
        self.papers = {}
        self.totals = dict.fromkeys(_USAGE_KEYS, 0)

    def replace(self, row):
        previous = self.papers.get(row["doc_id"], {})
        for key in _USAGE_KEYS:
            self.totals[key] += row[key] - previous.get(key, 0)
        self.papers[row["doc_id"]] = {key: row[key] for key in _USAGE_KEYS}


def _nominal_calls(attempts):
    return len({(a.get("resume_pass") or 1, a["category"]) for a in attempts})


def _ledger_result(leaf):
    """Terminal summaries are projections; category ledgers own acquired attempts."""
    result = runtime.report_full_run(leaf)
    if not result.get("terminal"):
        return result
    protocol = _read(leaf / "protocol.json", {})
    from pipeline.response_recovery import _attempts
    attempts = []
    for category in protocol.get("scope", []):
        current, _ = _attempts(leaf / "categories" / category,
                               _read(leaf / "pricing.json"), category=category)
        attempts.extend(current)
    # Join by pass-local category/attempt identity. Missing summary entries must
    # never discard category evidence, and missing old ledgers must not erase history.
    joined = {(a["category"], a["attempt"]): a for a in result.get("attempts", [])}
    joined.update({(a["category"], a["attempt"]): a for a in attempts})
    return {**result, "attempts": list(joined.values())}


def _refresh_record_counts(record, run_dir):
    attempts = []
    for root in [run_dir] + resume_passes(run_dir):
        leaf = root / "extraction"
        if (leaf / "protocol.json").exists():
            number = 1 if root == run_dir else int(root.name.split("-", 1)[1])
            attempts.extend({**a, "resume_pass": number} for a in _ledger_result(leaf).get("attempts", []))
    saved = (record.get("attempts") or {}).get("extraction", [])
    joined = {(a.get("resume_pass") or 1, a["category"], a["attempt"]): a for a in saved}
    joined.update({(a.get("resume_pass") or 1, a["category"], a["attempt"]): a for a in attempts})
    attempts = list(joined.values())
    if attempts:
        record["attempts"]["extraction"] = attempts
        record["nominal_llm_calls"] = _nominal_calls(attempts)
        record["transport_attempts"] = len(attempts)
        for category in record.get("categories", []):
            current = [a for a in attempts if a.get("category") == category["category"]]
            category.update(attempts=len(current), cost=_cost(current), usage=[a.get("usage") for a in current])
        cost = _cost(attempts + record["attempts"].get("routing", []) + record["attempts"].get("eligibility", []))
        if record["cost"].get("unknown_charges_possible"):
            cost.update(estimated_cost_usd=None, unknown_charges_possible=True, cost_status="partial")
        record["cost"] = cost


def _check_call_bounds(protocol, rows):
    for actual, bound in (("nominal_llm_calls", "nominal_llm_calls_maximum"),
                          ("transport_attempts", "transport_attempts_maximum"),
                          ("new_jev_calls", "new_jev_calls_maximum")):
        if sum(row[actual] for row in rows) > protocol[bound]:
            raise FrozenIntegrityError("Approved batch call bound exceeded")


def _finalize_paper(directory, protocol, job, identity_client=None, eligibility_client=None, *, usage=None):
    if (directory / "STOP.json").exists():
        identity_client = eligibility_client = None
    live = identity_client is not None or eligibility_client is not None
    pricing = protocol["pricing"]["extraction"]
    # A fresh build defers identity and the inclusion check to one enrichment below; a paper
    # recovered from its pending descriptor completes its authorized acquisition on this call.
    row = _record_job(directory, job, identity_client, eligibility_client, pricing, persist=False, enrich=not live)
    if row.get("fatal_stop_reason"):
        _stop_batch(directory, row["fatal_stop_reason"], job["paper"])
        if live:
            identity_client = eligibility_client = None
    if usage is None:
        usage = _InvocationUsage()
    usage.replace(row)
    # Safety accounting must precede clients and fallible local sealing.
    _check_call_bounds(protocol, [usage.totals])
    if live and "identity" in row and row["identity"] is None:
        _enrich_record(directory, row, job, identity_client, eligibility_client, pricing)
        usage.replace(row)
        if row.get("fatal_stop_reason"):
            _stop_batch(directory, row["fatal_stop_reason"], job["paper"])
        _check_call_bounds(protocol, [usage.totals])
    target = directory / "records" / (job["id"] + ".json")
    _publish_record(target, row, job)
    return row


def _paper_event(log, event, job, row, checkpoint, pass_number):
    cost = row.get("cost") or {}
    log.emit(event, paper=job["paper"], status=row["status"], **{"pass": pass_number},
             elapsed_s=(checkpoint or {}).get("coordinator_elapsed_s"),
             known_cost_usd=cost.get("known_cost_usd"), unpriced_attempts=cost.get("unpriced_attempts"),
             unknown_charges_possible=bool(cost.get("unknown_charges_possible")),
             unresolved_categories=row.get("unresolved_categories"),
             inclusion=(row.get("eligibility") or {}).get("value"), review_flags=review_flags(row))


def _exclusive_marker(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())


def _cost(attempts):
    return summarize_costs(attempts) if attempts else {"known_cost_usd": 0.0,
        "estimated_cost_usd": 0.0, "unpriced_attempts": 0, "cost_status": "not_run"}


def _recovered_fatal(run_dir, parent, result, rows, extraction_attempts, routing_attempts):
    """Fatal evidence survives a crash before the parent summary is finalized.

    Only a reason in ``STOP_REASONS`` binds; the legacy integrity-or-local reason of a
    pre-v1.2 record is among them, so an old batch's stop still holds.
    """
    reasons = [parent.get("fatal_stop_reason"), result.get("fatal_stop_reason")]
    reasons += [_read(run_dir / "STOP.json", {}).get("reason"),
                _read(run_dir / "extraction/STOP.json", {}).get("reason")]
    reasons += [row.get("fatal_stop_reason") for row in rows.values()]
    reasons += [_read(p, {}).get("fatal_stop_reason") for p in (run_dir / "routing").glob("*/scores.json")]
    reasons += [row.get("fatal_stop_reason") for row in parent.get("routing", {}).values()]
    reasons += [_read(p, {}).get("fatal_stop_reason") for p in (run_dir / "routing_status").glob("*.json")]
    extraction_protocol = _read(run_dir / "extraction/protocol.json", {})
    settings = extraction_protocol.get("settings", {})
    reasons.extend((stop_reason_for(attempts=extraction_attempts, model=settings.get("model"),
                                    reasoning=settings.get("reasoning_effort", PRODUCTION.reasoning),
                                    dated_alias=extraction_protocol.get("provider") == route_config.PROVIDER),
                    routing.routing_stop_reason({"attempts": routing_attempts})))
    return next((r for r in reasons if r in STOP_REASONS), None)


@frozen_verification
def _verify_child_artifacts(leaf, job):
    """Verify frozen artifacts at recovery, without requiring old code versions."""
    protocol = _sealed(leaf / "protocol.json")
    if (protocol.get("source_identity") != job["source_identity"] or
            Path(protocol["source_pdf"]).resolve() != Path(job["source_pdf"]).resolve() or
            Path(protocol["report_dir"]).resolve() != Path(job["report_dir"]).resolve()):
        raise FrozenIntegrityError("Recovered extraction source differs from frozen batch source")
    for name, expected in protocol["frozen_files"].items():
        path = Path(name).resolve()
        if path.is_relative_to(leaf) and file_hash(path) != expected:
            raise FrozenIntegrityError("Frozen extraction artifact changed before recovery")
    for category in protocol["scope"]:
        path = leaf / "categories" / category
        actual = _read(path / "request.json")
        if actual is None:
            row = _read(path / "result.json", {})
            conditional = row.get("execution_status") in {"skipped_not_applicable", "conditional_absence_withdrawn"}
            if (list(path.glob("response-*.json")) or _read(path / "attempts.json", []) or
                    row.get("request_sha256") or (row.get("values") and not conditional)):
                raise FrozenIntegrityError("A saved model result/attempt has lost its actual request")
            continue
        expected = protocol["request_sha256"].get(category)
        packet = _read(leaf / "packets.json")[category]["packet"]
        inventory = _read(leaf / "inventories" / (category + ".json"))
        resolved_path = leaf / "resolved" / category / "resolved.json"
        if resolved_path.exists():
            resolved = _sealed(resolved_path)
            expected, packet, inventory = resolved["request_sha256"], resolved["packet"], resolved["inventory"]
            if digest(resolved["request"]) != expected:
                raise FrozenIntegrityError("Recovered comparator request identity changed")
        if digest(actual) != expected:
            raise FrozenIntegrityError("Actual saved request differs from frozen extraction request")
        for filename, value in (("packet.json", packet), ("inventory.json", inventory)):
            if (path / filename).exists() and _read(path / filename) != value:
                raise FrozenIntegrityError("Actual saved evidence differs from frozen extraction scope")
        row = _read(path / "result.json", {})
        if row.get("request_sha256") not in (None, expected):
            raise FrozenIntegrityError("Saved category result references a different request")
        attempts = _read(path / "attempts.json", [])
        for attempt in attempts:
            response = path / ("response-" + str(attempt["attempt"]) + ".json")
            if response.exists() and attempt.get("response_id") not in (None, _read(response).get("id")):
                raise FrozenIntegrityError("Saved response and attempt identity differ")
    return protocol


@frozen_verification
def _recover_routing(route, job, category):
    """Count a persisted Jev start once, even before scores were finalized."""
    if not route.exists():
        return [], False
    request = _read(route / "request.json")
    if request is not None and digest(request) != job["routing_request_sha256"][category]:
        raise FrozenIntegrityError("Saved Jev request differs from frozen batch request")
    scores = _read(route / "scores.json")
    if scores is not None:
        prepared = _read(route / "preparation.json")
        if prepared is None or prepared.get("source_identity") != job["source_identity"]:
            raise FrozenIntegrityError("Saved routing source identity differs")
        if scores.get("status") == "completed":
            routing.load_scores(prepared, route)
        elif (scores.get("record_sha256") != digest({k: v for k, v in scores.items() if k != "record_sha256"}) or
              scores.get("request_sha256") != job["routing_request_sha256"][category] or
              scores.get("source_identity") != job["source_identity"]):
            raise FrozenIntegrityError("Incomplete routing record identity changed")
        return [{**a, "category": category} for a in scores.get("attempts", [])], False
    attempt = _read(route / "attempt.json")
    if attempt is None:
        # A verified import cannot launch an API call; an interrupted cold
        # acquisition without a terminal ledger remains explicitly uncertain.
        return [], job["routing_cache"][category]["status"] != "verified"
    if (attempt.get("attempt") != 1 or request is None or
            attempt.get("request_sha256") != job["routing_request_sha256"][category]):
        raise FrozenIntegrityError("Interrupted Jev attempt identity differs")
    raw = _read(route / "response.json")
    if raw is None and (route / "response.raw.txt").exists():
        try:
            raw = strict_json((route / "response.raw.txt").read_text())
        except (ValueError, TypeError):
            pass  # Unreadable raw response is preserved, never repaired.
    recovered = {**attempt, "category": category, "recovered_from_attempt": True}
    if isinstance(raw, dict):
        from pipeline.pricing import estimate_jev_cost
        pricing = _read(route / "pricing.json")
        recovered.update(usage=raw.get("usage"), returned_model=raw.get("model"),
            provider_code=routing.response_quota_code(raw) or attempt.get("provider_code"),
            provider_metadata=raw.get("providerMetadata"), status="received_unvalidated",
            cost_estimate=estimate_jev_cost(raw, pricing) if pricing else None)
    return [recovered], raw is None and attempt.get("status") == "started"


def _recover_values(leaf, protocol, runtime_result):
    """Use persisted values, or re-decode a saved response offline with its scope."""
    values, available, rows, artifacts = {"schema_version": "v2"}, {}, {}, {}
    packets = _read(leaf / "packets.json", {})
    from pipeline.extraction_validation import filename_study_id
    study_id = filename_study_id(Path(protocol.get("source_pdf", "unknown.pdf")).name)
    for category in CATEGORIES:
        row = deepcopy(runtime_result.get("categories", {}).get(category, {}))
        path = leaf / "categories" / category
        if not row.get("field_availability") and (path / "request.json").exists():
            from pipeline.response_recovery import _attempts
            attempts, _ = _attempts(path, _read(leaf / "pricing.json"), category=category)
            received = [a for a in attempts if a.get("status") == "received"]
            if len(received) == 1 and received[0] is attempts[-1]:
                request = _read(path / "request.json")
                expected = protocol["request_sha256"].get(category)
                resolved = _read(leaf / "resolved" / category / "resolved.json")
                if resolved:
                    expected = resolved.get("request_sha256", expected)
                if digest(request) != expected:
                    raise FrozenIntegrityError("Recovered request differs from its frozen request")
                raw_path = path / ("response-" + str(received[0]["attempt"]) + ".json")
                raw = _read(raw_path)
                if raw.get("id") != received[0].get("response_id"):
                    raise FrozenIntegrityError("Recovered response ID differs from attempt ledger")
                inventory = _read(leaf / "inventories" / (category + ".json"))
                packet = packets[category]["packet"]
                if resolved:
                    if file_hash(leaf / "resolved" / category / "resolved.json") != (leaf / "resolved" / category / "resolved.sha256").read_text().strip():
                        raise FrozenIntegrityError("Recovered handoff seal changed")
                    inventory, packet = resolved["inventory"], resolved["packet"]
                try:
                    decoded = runtime._validate_payload(category, raw, packet, inventory, study_id)
                    row.update(decoded, recovered_from_saved_response=True)
                except (ValueError, TypeError, KeyError):
                    row.update(status="failed", values={}, recovered_from_saved_response=True,
                        field_availability=dict.fromkeys(REGISTRY[category].model_keys, False),
                        issues=[{"code": "unusable_saved_response", "category": category,
                                 "message": "Saved response could not be decoded; raw response retained without repair."}])
        field_availability = {k: row.get("field_availability", {}).get(k) is True for k in REGISTRY[category].model_keys}
        available[category] = field_availability
        if any(field_availability.values()):
            values[category] = {k: v for k, v in (row.get("values") or {}).items() if field_availability.get(k)}
        rows[category] = row
        for p in path.glob("*.json"):
            artifacts[str(p)] = file_hash(p)
    return values, available, rows, artifacts, study_id


def resume_passes(run_dir):
    """The resume passes of a paper, oldest first: ``<paper>/resume/pass-<n>`` directories."""
    root = Path(run_dir) / "resume"
    if not root.is_dir():
        return []
    return sorted((p for p in root.iterdir() if p.is_dir() and p.name.startswith("pass-")),
                  key=lambda p: int(p.name.split("-", 1)[1]))


def unresolved_categories(record):
    """Categories a resume pass re-runs: attempted, every attempt answered, nothing decoded."""
    return [c["category"] for c in record.get("categories", []) if c.get("unresolved")]


def resume_scope(unresolved):
    """The categories of a resume pass: the unresolved ones, plus comparator group 2's prerequisites."""
    scope = set(unresolved)
    if runtime.GATE_TARGET in scope:
        scope |= set(runtime.GATE_PREREQUISITES)
    return runtime._scope(scope)


def only_targets(protocol, only):
    """Resolve ``--only`` selectors to ``{job id: scope or None}``; a targeted check of a few papers or categories.

    ``only`` maps a selector (a case-insensitive fragment of the paper name, or a doc_id prefix) to
    a list of categories, or None for the whole paper. Each selector must name exactly one job;
    each category must exist. A category scope carries comparator group 2's prerequisites, as a
    resume pass does. Papers not named are not scheduled at all.
    """
    targets = {}
    for selector, categories in only.items():
        key = selector.casefold()
        matches = [j for j in protocol["jobs"] if key in j["paper"].casefold() or j["doc_id"].startswith(selector)]
        if len(matches) != 1:
            raise ValueError(f"--only selector {selector!r} matches {len(matches)} papers; name exactly one")
        job = matches[0]
        if categories is not None:
            unknown = [c for c in categories if c not in CATEGORIES]
            if unknown:
                raise ValueError(f"--only names unknown categories {unknown}")
            categories = resume_scope(categories)
        targets[job["id"]] = categories
    return targets


def parse_only(items):
    """``paper`` or ``paper=category,category`` arguments into the ``only`` mapping."""
    only = {}
    for item in items or []:
        selector, _, categories = item.partition("=")
        only[selector.strip()] = [c.strip() for c in categories.split(",") if c.strip()] if categories else None
    return only


def _recover_run(run_dir, job):
    """Protocol, runtime result and recovered rows of one extraction run (the first pass or a resume pass)."""
    leaf = Path(run_dir) / "extraction"
    if not (leaf / "protocol.json").exists() and any((leaf / "categories").glob("*/*.json")):
        raise FrozenIntegrityError("Saved category artifacts have lost their extraction protocol")
    protocol = _verify_child_artifacts(leaf, job) if (leaf / "protocol.json").exists() else {}
    result = _ledger_result(leaf) if protocol else {}
    values, available, rows, artifacts, study_id = _recover_values(leaf, {"source_pdf": job["source_pdf"], **protocol}, result)
    return protocol, result, values, available, rows, artifacts, study_id


def _recover_pass_routing(run_dir, job, artifacts):
    routing_attempts, routing_unknown = [], []
    for category in CATEGORIES:
        route = Path(run_dir) / "routing" / category
        route_attempts, unknown = _recover_routing(route, job, category)
        routing_attempts.extend(route_attempts)
        if unknown:
            routing_unknown.append(category)
        for p in route.iterdir() if route.exists() else ():
            if p.is_file():
                artifacts[str(p)] = file_hash(p)
    return routing_attempts, routing_unknown


@frozen_verification
def _verify_record_artifacts(record):
    for name, expected in record.get("response_artifacts", {}).items():
        if file_hash(Path(name)) != expected:
            raise FrozenIntegrityError("Saved batch response changed")


def _checkpoint_fatal(directory, job):
    for checkpoint in (directory / "checkpoints").glob(job["id"] + ".*finished.json"):
        reason = _read(checkpoint, {}).get("fatal_stop_reason")
        if reason in STOP_REASONS:
            return reason
    return None


def _eligibility_stop(job, attempts):
    settings = job.get("eligibility_settings")
    if settings:
        return stop_reason_for(attempts=attempts, model=settings["model"], reasoning=settings["reasoning_effort"],
                               dated_alias=job.get("backup") == route_config.PROVIDER)
    return stop_reason_for(attempts=attempts)


def _fatal_eligibility_ledger(job):
    _verify_eligibility_paths(job)
    leaf = Path(job["directory"]) / "eligibility"
    for ledger in [leaf / "attempts.json", *leaf.glob("replay-*/attempts.json")]:
        attempts = _read(ledger, [])
        reason = _eligibility_stop(job, attempts)
        if reason:
            return reason, ledger.parent, attempts
    return None, None, []


def _started_fatal(directory, job):
    """Reconcile all started generations before dispatch, even if an earlier pass was sealed."""
    run_dir = Path(job["directory"])
    reason = _checkpoint_fatal(directory, job) or _fatal_eligibility_ledger(job)[0]
    if reason:
        return reason
    target = directory / "records" / (job["id"] + ".json")
    if target.exists():
        record = _sealed(target)
        _validate_record_job(record, job)
        _verify_record_artifacts(record)
        reason = record.get("fatal_stop_reason")
        if reason in STOP_REASONS:
            return reason
        reason = _eligibility_stop(job, (record.get("attempts") or {}).get("eligibility", []))
        if reason:
            return reason
    for root in [run_dir] + resume_passes(run_dir):
        _, result, _, _, rows, artifacts, _ = _recover_run(root, job)
        attempts = list(result.get("attempts", [])) + [a for row in rows.values() for a in row.get("attempts", [])]
        routing_attempts, _ = _recover_pass_routing(root, job, artifacts)
        reason = _recovered_fatal(root, _read(root / "run.json", {}), result, rows,
                                  attempts, routing_attempts)
        if reason:
            return reason
    return None


def _stop_batch(directory, reason, paper, error_type=None):
    if (directory / "STOP.json").exists():
        return
    atomic_json(directory / "STOP.json", {"reason": reason, "error_type": error_type, "paper": paper, "utc": _now()})
    _BatchLog(directory / "batch.jsonl").emit("batch_stopped", reason=reason, paper=paper)


def _recover_batch_stop(directory, jobs):
    for job in jobs:
        if not (directory / "checkpoints" / (job["id"] + ".started.json")).exists():
            continue
        try:
            reason = _started_fatal(directory, job)
        except FrozenIntegrityError as exc:
            _stop_batch(directory, stop_reason_for(exc), job["paper"], type(exc).__name__)
            raise
        if reason:
            _stop_batch(directory, reason, job["paper"])
            return True
    return False


def _validate_record_job(record, job):
    """A seal proves bytes; the independently selected job proves ownership."""
    for key, expected in (("doc_id", job["doc_id"]), ("paper", job["paper"]),
                          ("source_pdf", job["source_pdf"]), ("source_identity", job["source_identity"]),
                          ("artifact_directory", job["directory"])):
        if (key in record or key not in {"source_identity", "artifact_directory"}) and record.get(key) != expected:
            raise FrozenIntegrityError("Saved record belongs to another job")
    root = Path(job["directory"])
    protocol_path = root / "extraction/protocol.json"
    if protocol_path.exists() and record.get("run_id") != _sealed(protocol_path).get("run_id"):
        raise FrozenIntegrityError("Saved record belongs to another extraction run")
    for name in record.get("response_artifacts", {}):
        if not Path(name).resolve().is_relative_to(root.resolve()):
            raise FrozenIntegrityError("Saved evidence belongs to another job")


def _verify_eligibility_paths(job):
    """Check lexical ownership before reading or hashing recovery evidence."""
    root = Path(job["directory"])
    leaf = root / "eligibility"
    paths = [root, leaf, root / "finalization.json", root / "finalization.sha256"]
    paths.extend(leaf.rglob('*') if leaf.exists() else ())
    for path in paths:
        if path.is_symlink() or path.resolve() != path.absolute():
            raise FrozenIntegrityError("Eligibility evidence leaves its expected job/generation")


def _eligibility_directory(job, directory):
    root = Path(job["directory"]) / "eligibility"
    leaf = Path(directory)
    if leaf != root and not (leaf.parent == root and leaf.name.startswith("replay-")):
        raise FrozenIntegrityError("Eligibility generation belongs to another job")
    return leaf


@frozen_verification
def _published_eligibility(record, job, descriptor=None):
    """Whether the final record already carries the inclusion-check generation ``descriptor`` names.

    With no descriptor (a damaged pending file), the record's own generation is the evidence.
    """
    staged = _eligibility_directory(job, descriptor.get("directory", "")) if descriptor is not None else None
    generation = (record or {}).get("eligibility_generation") or staged
    if not record or not generation:
        return False
    leaf = _eligibility_directory(job, generation)
    published = str(leaf / "request.json") in record.get("response_artifacts", {})
    if descriptor is None:
        return published
    binding = descriptor.get("binding") or {}
    if binding.get("doc_id") != job["doc_id"] or binding.get("run_id") != record.get("run_id"):
        raise FrozenIntegrityError("Eligibility checkpoint belongs to another job")
    judgement = (record.get("eligibility") or {}).get("judgement") or {}
    return (published and staged == leaf
            and binding.get("request_sha256") == judgement.get("request_sha256") == digest(_read(leaf / "request.json")))


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _retire_finalization(job):
    path = Path(job["directory"]) / "finalization.json"
    path.unlink(missing_ok=True)
    path.with_suffix(".sha256").unlink(missing_ok=True)
    if path.parent.exists():
        _sync_directory(path.parent)


def _publish_record(target, record, job, *, new=False):
    if record.pop("_eligibility_unstarted", False):
        return
    pending = Path(job["directory"]) / "finalization.json"
    if not new and not pending.exists() and target.exists():
        if _sealed(target).get("resume_passes", []) == record.get("resume_passes", []):
            return
    _seal(target, record)
    _sync_directory(target.parent)
    _retire_finalization(job)


def _record_job(directory, job, identity_client=None, eligibility_client=None, pricing=None, *, persist=True, enrich=True):
    """The paper's record from its saved runs: built once, then enriched (identity, inclusion check, note).

    ``enrich=False`` returns the bare build so a live finalization can check its call usage first and
    enrich once with the clients (``_enrich_record``), instead of building the record twice.
    """
    _verify_eligibility_paths(job)
    target = directory / "records" / (job["id"] + ".json")
    run_dir = Path(job["directory"])
    passes = [str(p) for p in resume_passes(run_dir)]
    pending = Path(job["directory"]) / "finalization.json"
    existing = _sealed(target) if target.exists() else None
    if existing is not None:
        _validate_record_job(existing, job)
    if pending.exists():
        try:
            saved = _sealed(pending)
        except FrozenIntegrityError:
            # A damaged obsolete staging file cannot invalidate that completed record.
            if not _published_eligibility(existing, job):
                raise
            _verify_record_artifacts(existing)
            if not persist or identity_client is not None or eligibility_client is not None:
                raise FrozenIntegrityError("Unverifiable pending generation")
            return existing
        _validate_record_job(saved["record"], job)
        if saved["base_sha256"] == (file_hash(target) if target.exists() else None):
            record = saved["record"]
            if record.get("resume_passes", []) != passes:
                raise FrozenIntegrityError("Eligibility checkpoint pass generation changed")
            _verify_record_artifacts(record)
            _apply_eligibility(record, job, eligibility_client, pricing, recovery=saved.get("eligibility"))
            if "conventions" not in record:
                record["conventions"] = reviewer_conventions.apply(record["values"])
            _refresh_record_counts(record, run_dir)
            if persist and not record.get("_eligibility_unstarted"):
                _publish_record(target, record, job, new=True)
            return record
        if existing and _published_eligibility(existing, job, saved.get("eligibility")):
            # Published, then interrupted before the pending descriptor was retired.
            _verify_record_artifacts(existing)
            _sync_directory(target.parent)
            _retire_finalization(job)
        else:
            raise FrozenIntegrityError("Eligibility checkpoint base is unverifiable")
    if existing is not None:
        record = existing
        if record.get("resume_passes", []) == passes:
            _verify_record_artifacts(record)
            record["fatal_stop_reason"] = record.get("fatal_stop_reason") or _checkpoint_fatal(directory, job)
            _recover_eligibility_failure(record, job)
            _refresh_record_counts(record, run_dir)
            return record
        # A resume pass finished after this record was sealed: rebuild it from every pass.
    parent = _read(run_dir / "run.json", {})
    leaf = run_dir / "extraction"
    protocol, result, values, available, rows, artifacts, study_id = _recover_run(run_dir, job)
    attempts = list(result.get("attempts", []))
    pass_results = []
    for pass_dir in passes:
        number = int(Path(pass_dir).name.split("-", 1)[1])
        pass_protocol, pass_result, pass_values, pass_available, pass_rows, pass_artifacts, _ = _recover_run(pass_dir, job)
        for category in pass_protocol.get("scope", []):
            if any(pass_available[category].values()):
                # Field by field: a pass-two answer replaces a field only where it is available,
                # so a partial second pass cannot erase first-pass answers (comparator prerequisites
                # come back along with group 2 and may decode only in part).
                merged = {**(values.get(category) or {})}
                merged_available = dict(available.get(category) or {})
                from_pass = [key for key, ok in pass_available[category].items() if ok]
                for key in from_pass:
                    merged[key] = pass_values[category][key]
                    merged_available[key] = True
                values[category] = merged
                available[category] = merged_available
                rows[category] = {**pass_rows[category], "resume_pass": number, "fields_from_pass_2": from_pass,
                                  "audit": list(rows[category].get("audit") or []) + list(pass_rows[category].get("audit") or [])}
            elif rows[category].get("unresolved") and pass_rows[category].get("attempts"):
                rows[category] = {**rows[category], "resume_pass": number, "resume_attempts": pass_rows[category]["attempts"]}
        attempts += [{**a, "resume_pass": number} for a in pass_result.get("attempts", [])]
        artifacts.update(pass_artifacts)
        pass_results.append((pass_dir, pass_result, pass_rows))
    workflow = _read(leaf / "audit.json", {}).get("workflow", {})
    workflow = {"study_id": study_id, "meets_inclusion_criteria": None,
        "extracted_by": workflow.get("extracted_by") or (runtime.extractor_attribution(protocol, live=True) if attempts else None),
        "verification": None}
    routing_attempts, routing_unknown = _recover_pass_routing(run_dir, job, artifacts)
    pass_stop = None
    for pass_dir, pass_result, pass_rows in pass_results:
        pass_routing, pass_unknown = _recover_pass_routing(pass_dir, job, artifacts)
        routing_attempts += pass_routing
        routing_unknown += pass_unknown
        pass_stop = pass_stop or _recovered_fatal(Path(pass_dir), _read(Path(pass_dir) / "run.json", {}),
            pass_result, pass_rows, pass_result.get("attempts", []), pass_routing)
    for root in [run_dir] + [Path(p) for p in passes]:
        for p in (root / "extraction/protocol.json", root / "extraction/protocol.sha256", root / "STOP.json", root / "extraction/STOP.json"):
            if p.exists():
                artifacts[str(p)] = file_hash(p)
    known_cost = _cost(attempts + routing_attempts)
    uncertain = result.get("unknown_charges_possible", False) or bool(routing_unknown)
    if not (directory / "checkpoints" / (job["id"] + ".finished.json")).exists() and not result.get("terminal"):
        uncertain = True
    for pass_dir, pass_result, _ in pass_results:
        number = int(Path(pass_dir).name.split("-", 1)[1])
        if pass_result.get("unknown_charges_possible"):
            uncertain = True
        if not (directory / "checkpoints" / f"{job['id']}.pass-{number}.finished.json").exists() and not pass_result.get("terminal"):
            uncertain = True
    if uncertain:
        known_cost.update(estimated_cost_usd=None, unknown_charges_possible=True, cost_status="partial")
    count = sum(sum(v.values()) for v in available.values())
    conditional = [f.path for f in MODEL_FIELDS if rows[f.category].get("execution_status") == "skipped_not_applicable"
                   and available[f.category][f.key]]
    category_records = []
    for category in CATEGORIES:
        row = rows[category]
        cat_attempts = [a for a in attempts if a.get("category") == category]
        category_records.append({"category": category, "status": row.get("execution_status", row.get("status", "unattempted")),
            "available": sum(available[category].values()), "expected": len(REGISTRY[category].model_keys),
            "unresolved": runtime.unresolved_category(row) and not any(available[category].values()),
            "resume_pass": row.get("resume_pass"), "fields_from_pass_2": row.get("fields_from_pass_2", []),
            "attempts": len(cat_attempts), "cost": _cost(cat_attempts),
            "worker_elapsed_s": row.get("worker_elapsed_s"), "queue_wait_s": row.get("queue_wait_s"),
            "requested_reasoning": (protocol.get("settings") or {}).get("reasoning_effort", PRODUCTION.reasoning),
            "returned_reasoning": [a.get("returned_reasoning") for a in cat_attempts],
            "usage": [a.get("usage") for a in cat_attempts], "findings": row.get("issues", row.get("findings", []))})
    record = {"version": VERSION, "paper": job["paper"], "doc_id": job["doc_id"], "source_pdf": job["source_pdf"],
        "aliases": job["aliases"], "run_id": protocol.get("run_id", parent.get("run_id")),
        "artifact_directory": str(run_dir), "status": "extracted" if count == 70 else "partial" if count else "failed",
        "execution_status": result.get("status", parent.get("status", "interrupted")),
        "resume_passes": passes, "unresolved_categories": [c["category"] for c in category_records if c["unresolved"]],
        "values": values, "field_availability": available, "workflow": workflow,
        "evidence": {category: row.get("audit", []) for category, row in rows.items()},
        "available_model_fields": count, "expected_model_fields": 70, "conditional_fields": conditional,
        "missing_fields": [f.path for f in MODEL_FIELDS if not available[f.category][f.key]],
        "categories": category_records, "attempts": {"extraction": attempts, "routing": routing_attempts},
        "nominal_llm_calls": _nominal_calls(attempts), "transport_attempts": len(attempts),
        "new_jev_calls": len(routing_attempts), "cost": known_cost,
        "possible_inflight_categories": result.get("possible_inflight_categories", []) + routing_unknown,
        "timing": {k: parent.get(k) for k in ("source_and_preparation_s", "routing_elapsed_s", "extraction_elapsed_s",
                                            "end_to_end_s", "reporting_overhead_s", "duration_s")},
        "transport_policy": protocol.get("transport_policy"),
        "fatal_stop_reason": pass_stop or _recovered_fatal(run_dir, parent, result, rows, attempts, routing_attempts),
        "response_artifacts": artifacts, "source_identity": job["source_identity"], "identity": None,
        "factual_accuracy": "not_assessed", "verification": None}
    record["fatal_stop_reason"] = record.get("fatal_stop_reason") or _checkpoint_fatal(directory, job) or _fatal_eligibility_ledger(job)[0]
    if enrich:
        _enrich_record(directory, record, job, identity_client, eligibility_client, pricing)
    if persist:
        _publish_record(target, record, job, new=True)
    return record


def _enrich_record(directory, record, job, identity_client, eligibility_client, pricing):
    """Study identity, the inclusion check, the conventions audit and the reviewer note, on a built record."""
    rows = {c["category"]: c for c in record["categories"]}
    record["identity"] = _resolve_identity(job, record["values"], record["field_availability"], rows, identity_client)
    available = record["field_availability"]
    count = sum(sum(v.values()) for v in available.values())
    record.update(available_model_fields=count, status="extracted" if count == 70 else "partial" if count else "failed",
                  missing_fields=[f.path for f in MODEL_FIELDS if not available[f.category][f.key]])
    for c in record["categories"]:
        c["available"] = sum(available[c["category"]].values())
    if not record.get("fatal_stop_reason"):
        _apply_eligibility(record, job, eligibility_client, pricing, target=directory / "records" / (job["id"] + ".json"))
    else:
        _recover_eligibility_failure(record, job)
    # After eligibility, which reads the model's own condition and control names.
    record["conventions"] = reviewer_conventions.apply(record["values"])
    record["failure_note"] = failure_notes.failure_note(
        record, checkpoint=_read(directory / "checkpoints" / (job["id"] + ".finished.json"), {}),
        stop=_read(directory / "STOP.json"))
    return record


def _apply_eligibility(record, job, client, pricing, *, target=None, recovery=None):
    """Write column I from the record's own cells and the review criteria (see pipeline.eligibility).

    Runs when the record is first sealed, or again through ``eligibility_batch`` on an
    already sealed record. The one model call it may make is priced and hashed into the
    record like the extraction calls, but outside the batch's approved call bounds.
    """
    _verify_eligibility_paths(job)
    root = Path(job["directory"])
    leaf = root / "eligibility"
    settings = ExtractionSettings(**job["eligibility_settings"]) if job.get("backup") else None
    if pricing is None and job.get("backup") == route_config.PROVIDER:
        raise ValueError("A custom extraction route prices its inclusion call from the frozen protocol only")
    prices = pricing if pricing is not None else (GATEWAY_API_PRICING if job.get("backup") else NEBIUS_API_PRICING)
    request = eligibility.build_request(record, settings)
    binding = {"request_sha256": digest(request),
               "version": eligibility.VERSION, "criteria": eligibility.criteria.VERSION,
               "run_id": record.get("run_id"), "doc_id": record.get("doc_id"),
               "passes": record.get("resume_passes", [])}
    prior = record.get("eligibility")
    if (client is None and recovery is None and not (root / "finalization.json").exists()
            and eligibility.current(prior) and eligibility.record_complete(record)
            and prior["judgement"].get("request_sha256") == binding["request_sha256"]
            and _published_eligibility(record, job)):
        return prior
    if recovery is not None:
        if recovery["binding"] != binding:
            raise FrozenIntegrityError("Eligibility checkpoint binding changed")
        leaf = _eligibility_directory(job, recovery["directory"])
        judgement = eligibility.recover_judgement(leaf, request, prices, dated_alias=job.get("backup") == route_config.PROVIDER)
        if judgement is None:
            if client is None:
                record["_eligibility_unstarted"] = True
                record["eligibility"] = eligibility.resolve(record)
                record["workflow"]["meets_inclusion_criteria"] = record["eligibility"]["value"]
                return record["eligibility"]
            # No request exists: acquisition was never entered. Complete this
            # authorized generation, rather than allocating a second generation.
            block = eligibility.resolve(record, client=client, directory=leaf, pricing=prices, settings=settings)
        else:
            block = eligibility.resolve(record)
            decision = eligibility.decide(block["rules"], judgement, complete=eligibility.record_complete(record))
            block.update(judgement=judgement, **{k: decision[k] for k in ("value", "note", "concerns", "findings")})
        return _retain_eligibility(record, leaf, block, job)
    if client is not None and eligibility.record_complete(record):
        if (leaf / "request.json").exists():
            leaf = leaf / ("replay-" + uuid4().hex)
        _seal(root / "finalization.json", {"base_sha256": file_hash(target) if target and target.exists() else None,
                                           "record": record,
                                           "eligibility": {"binding": binding, "directory": str(leaf)}})
    block = eligibility.resolve(record, client=client, directory=leaf, pricing=prices, settings=settings)
    return _retain_eligibility(record, leaf, block, job)


def _recover_eligibility_failure(record, job):
    """Retain fatal attempts that landed before the record seal, without another call."""
    reason, leaf, attempts = _fatal_eligibility_ledger(job)
    if not reason:
        return
    judgement = _read(leaf / "judgement.json", {"status": "failed", "checks": None})
    judgement["attempts"] = attempts
    block = eligibility.resolve(record)
    decision = eligibility.decide(block["rules"], judgement, complete=eligibility.record_complete(record))
    block.update(judgement=judgement, **{k: decision[k] for k in ("value", "note", "concerns", "findings")})
    _retain_eligibility(record, leaf, block, job)


def _retain_eligibility(record, leaf, block, job):
    record["eligibility"] = block
    record["workflow"]["meets_inclusion_criteria"] = block["value"]
    attempts = list(block["judgement"].get("attempts") or [])
    previous = record["attempts"].get("eligibility", [])
    original = str(leaf.parent if leaf.name.startswith("replay-") else leaf)
    joined = {}
    for attempt in previous:
        generation = attempt.get("eligibility_directory", original)
        joined[generation, attempt["attempt"]] = {**attempt, "eligibility_directory": generation}
    joined.update({(str(leaf), a["attempt"]): {**a, "eligibility_directory": str(leaf)} for a in attempts})
    attempts = list(joined.values())
    request_path = leaf / "request.json"
    if request_path.exists() and block["judgement"].get("request_sha256") == digest(_read(request_path)):
        record["eligibility_generation"] = str(leaf)
    else:
        record.pop("eligibility_generation", None)
    record["attempts"]["eligibility"] = attempts
    record["fatal_stop_reason"] = record.get("fatal_stop_reason") or _eligibility_stop(job, attempts)
    cost = _cost(record["attempts"]["extraction"] + record["attempts"]["routing"] + attempts)
    if record["cost"].get("unknown_charges_possible") or block["judgement"]["status"] == "interrupted":
        cost.update(estimated_cost_usd=None, unknown_charges_possible=True, cost_status="partial")
    record["cost"] = cost
    for p in sorted(leaf.glob("*.json")) if leaf.exists() else ():
        record["response_artifacts"][str(p)] = file_hash(p)
    return block


def _resolve_identity(job, values, available, rows, identity_client):
    """Fill a missing DOI from the PDF or CrossRef and check the year against the registry, as findings the reviewer sees.

    Runs once, when the record is first sealed; the PDF scan is offline and the CrossRef
    lookup happens only when a client is supplied (live runs). The model's answers are
    never overwritten on a conflict.
    """
    study = values.get("study_characteristics")
    if not isinstance(study, dict):
        return {"version": study_identity.VERSION, "lookup": "not_performed", "findings": [], "reason": "study_characteristics_unavailable"}
    try:
        pdf_identity = study_identity.read_pdf_identity(job["source_pdf"])
    except Exception as exc:  # a PDF the reader cannot open still yields a record
        pdf_identity = None
        pdf_error = type(exc).__name__
    else:
        pdf_error = None
    identity = study_identity.resolve_identity(study, pdf_identity=pdf_identity, client=identity_client)
    if pdf_error:
        identity["pdf_error"] = pdf_error
    changed = study_identity.apply_identity(study, available["study_characteristics"], identity)
    identity["changed"] = changed
    row = rows["study_characteristics"]
    key = "issues" if "issues" in row or "findings" not in row else "findings"
    row[key] = list(row.get(key) or []) + [{"category": "study_characteristics", "field": f.get("field", "doi"), **f}
                                           for f in identity["findings"]]
    return identity


def _pending_record(job, reason):
    return {"version": VERSION, "paper": job["paper"], "doc_id": job["doc_id"], "source_pdf": job["source_pdf"],
        "aliases": job["aliases"], "run_id": None, "status": "unattempted", "execution_status": reason,
        "values": {}, "field_availability": {c: dict.fromkeys(REGISTRY[c].model_keys, False) for c in CATEGORIES},
        "workflow": {"study_id": None, "meets_inclusion_criteria": None, "extracted_by": None, "verification": None},
        "conditional_fields": [], "available_model_fields": 0, "expected_model_fields": 70,
        "missing_fields": [f.path for f in MODEL_FIELDS], "cost": _cost([]), "categories": [],
        "artifact_directory": job["directory"], "new_jev_calls": 0, "transport_attempts": 0,
        "nominal_llm_calls": 0, "attempts": {"extraction": [], "routing": []}, "timing": {}, "factual_accuracy": "not_assessed"}


def review_flags(record):
    """Reviewer-facing code findings per record, by code (see output_contract.review_flag_counts).

    They never change an answer, so the log and workbook must show them or nobody sees them;
    repairs the pipeline made itself stay in the audit but out of the count.
    """
    from pipeline.output_contract import review_flag_counts
    return review_flag_counts(record)


def flags_text(counts):
    return ", ".join(f"{code} x{n}" for code, n in counts.items()) or "None"


def _records(directory, protocol):
    rows = []
    pricing = (protocol.get("pricing") or {}).get("extraction")
    for job in protocol["jobs"]:
        started = directory / "checkpoints" / (job["id"] + ".started.json")
        row = (_record_job(directory, job, pricing=pricing) if started.exists()
               else _pending_record(job, "not_started"))
        row.pop("_eligibility_unstarted", None)
        if "failure_note" not in row:
            row["failure_note"] = failure_notes.failure_note(
                row, checkpoint=_read(directory / "checkpoints" / (job["id"] + ".finished.json"), {}),
                stop=_read(directory / "STOP.json"))
        # Source checks belong to preparation; delivery shows them beside the record, never inside it.
        row["source_flags"] = job.get("source_flags", [])
        row["source_note"] = source_checks.source_note(row["source_flags"])
        rows.append(row)
    return rows


def _report_usage(usage):
    if isinstance(usage, list):
        return [_report_usage(item) for item in usage]
    if usage is None:
        return None
    if not isinstance(usage, dict):
        return {}
    counts = {"input_tokens", "output_tokens", "total_tokens", "cached_tokens", "cache_write_tokens",
              "reasoning_tokens", "ttl_30m_tokens", "ttl_12h_tokens", "inputTokens", "outputTokens", "totalTokens"}
    details = {"input_tokens_details", "output_tokens_details", "cache_write_tokens_details"}
    return {k: (_report_usage(v) if k in details else v) for k, v in usage.items()
            if k in details or (k in counts and type(v) is int)}


def _safe_report(value, *, operational=False):
    """Copy reviewed data and project operational metadata, including legacy sealed records."""
    if isinstance(value, list):
        return [_safe_report(item, operational=operational) for item in value]
    if not isinstance(value, dict):
        return value
    if operational:
        allowed = {"attempt", "category", "batch", "resume_pass", "status", "error_type", "served_by",
            "http_status", "provider_code", "retry", "deferred", "retry_delay_s", "duration_s",
            "failure", "response_id", "raw_response", "returned_temperature", "spacing_wait_s", "attempt_started_offset_s",
            "request_duration_s", "requested_model", "returned_model", "requested_reasoning_effort",
            "returned_reasoning", "timeout_phase", "usage", "cost_estimate", "estimated_cost_usd",
            "incomplete_retry", "retry_reasoning_effort", "recovered_from_response",
            "recovered_from_attempt", "cost_recovered_from_response", "request_sha256"}
        return _safe_report({k: v for k, v in value.items() if k in allowed})
    result = {}
    for key, item in value.items():
        if key in {"error_message", "rate_limits", "provider_metadata", "providerMetadata", "headers", "response_headers"}:
            continue
        if key == "usage":
            result[key] = _report_usage(item)
        elif key == "cost_estimate" and isinstance(item, dict):
            # Pricing diagnostics and cache retention labels can contain arbitrary provider text.
            estimate = {k: v for k, v in item.items() if k in {
                "pricing_version", "currency", "estimated_cost_usd", "known_cost_usd", "complete",
                "billing_mode", "long_context", "gateway_reported"}}
            estimate["components"] = {name: bucket for name, bucket in item.get("components", {}).items()
                if name in {"input", "ordinary_input", "cached_input", "output", "cache_write_30m", "cache_write_12h"}}
            estimate["issues"] = ["Cost estimate incomplete"] if item.get("issues") else []
            result[key] = _safe_report(estimate)
        elif key == "failure" and isinstance(item, dict):
            result[key] = {k: item[k] for k in ("type", "error_type") if k in item}
        elif key == "gateway_reported" and isinstance(item, dict):
            result[key] = {k: v for k, v in item.items() if k in {"cost", "marketCost", "surchargeCost", "gatewayCost"}}
        elif key == "returned_reasoning" and isinstance(item, list):
            result[key] = [_safe_report({key: reasoning})[key] for reasoning in item]
        elif key == "returned_reasoning" and isinstance(item, dict):
            result[key] = {"effort": item["effort"]} if item.get("effort") in {"low", "medium", "high", "minimal", "none", "xhigh"} else {}
        elif key == "attempts" and isinstance(item, dict):
            result[key] = {group: _safe_report(attempts, operational=True) for group, attempts in item.items()}
        elif key == "attempts" and isinstance(item, list):
            result[key] = _safe_report(item, operational=True)
        elif key in {"values", "workflow", "evidence"}:
            result[key] = deepcopy(item)
        else:
            result[key] = _safe_report(item)
    return result


def _deliver(directory, protocol, **kwargs):
    try:
        return _build_delivery(directory, protocol, **kwargs)
    except Exception as exc:
        _BatchLog(directory / "batch.jsonl").emit("delivery_failed", error_type=type(exc).__name__)
        raise


def _build_delivery(directory, protocol, *, export=True, check_call_bounds=True):
    rows = _records(directory, protocol)
    from pipeline.reviewer_output import build_reviewer_output
    atomic_json(directory / "reviewer_outputs.json", {"version": "reviewer-batch-output-v1",
        "papers": [{"paper": row["paper"], "doc_id": row["doc_id"], "run_id": row.get("run_id"),
            "output": build_reviewer_output(row["values"],
                field_availability=row["field_availability"], evidence=row.get("evidence"))}
            for row in rows]})
    if export:
        from pipeline.excel_export import export_workbook
        export_workbook(rows, directory / "extracted_studies.xlsx")
    attempts = [a for r in rows for group in r["attempts"].values() for a in group]
    cost = _cost(attempts)
    if any(r["cost"].get("unknown_charges_possible") for r in rows):
        cost.update(estimated_cost_usd=None, cost_status="partial", unknown_charges_possible=True)
    totals = {"papers": len(rows), "attempted_papers": sum(r["status"] != "unattempted" for r in rows),
        "extracted_papers": sum(r["status"] == "extracted" for r in rows),
        "partial_papers": sum(r["status"] == "partial" for r in rows),
        "failed_papers": sum(r["status"] == "failed" for r in rows),
        "available_model_fields": sum(r["available_model_fields"] for r in rows), "expected_model_fields": len(rows) * 70,
        "conditional_fields": sum(len(r["conditional_fields"]) for r in rows),
        "nominal_llm_calls": sum(r["nominal_llm_calls"] for r in rows),
        "transport_attempts": sum(r["transport_attempts"] for r in rows),
        "new_jev_calls": sum(r["new_jev_calls"] for r in rows), "cost": cost,
        "not_prepared": len(protocol.get("not_prepared") or [])}
    flags = {}
    for r in rows:
        r["review_flags"] = review_flags(r)
        for code, n in r["review_flags"].items():
            flags[code] = flags.get(code, 0) + n
    totals["review_flags"] = dict(sorted(flags.items()))
    inclusion = {"Yes": 0, "Yes*": 0, "No": 0, "pending": 0}
    for r in rows:
        value = (r.get("eligibility") or {}).get("value")
        inclusion[value if value in inclusion else "pending"] += 1
    totals["inclusion"] = inclusion
    if check_call_bounds and not (directory / "STOP.json").exists():
        _check_call_bounds(protocol, rows)
    report = {"version": VERSION, "batch_id": protocol["batch_id"], "protocol_sha256": file_hash(directory / "protocol.json"),
        "totals": totals, "papers": rows, "stop": _read(directory / "STOP.json"),
        "source_review": _read(directory / "content-source-review.json"),
        "limitations": "Availability does not verify content. Column I is the pipeline's inclusion check over the extracted cells (Yes; Yes* for a possible concern or No for a clear exclusion, each with the reason in Notes); reviewer Verification stays null. Nonstreaming request time cannot separate provider queueing from generation. Cached Jev costs are not rebilled."}
    if protocol.get("backup"):
        report["backup"] = protocol["backup"]
    if protocol.get("extraction_route"):
        report["extraction_route"] = {k: protocol["extraction_route"][k] for k in ("responses_url", "model", "key_env")}
    report["not_prepared"] = [{k: v for k, v in entry.items() if k != "error_detail"}
                              for entry in protocol.get("not_prepared") or []]
    report = _safe_report(report)
    atomic_json(directory / "report.json", report)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["paper", "category", "status", "available", "expected", "attempts", "known_cost_usd", "unknown_attempts", "worker_elapsed_s", "queue_wait_s", "usage", "artifact_directory"])
    for row in rows:
        for cat in row["categories"]:
            writer.writerow([row["paper"], cat["category"], cat["status"], cat["available"], cat["expected"], cat["attempts"],
                cat["cost"]["known_cost_usd"], cat["cost"]["unpriced_attempts"], cat["worker_elapsed_s"], cat["queue_wait_s"],
                json.dumps(cat["usage"], ensure_ascii=False), row["artifact_directory"]])
    atomic_text(directory / "categories.csv", stream.getvalue())
    components = protocol.get("components", {})
    lines = ["# Batch extraction and Excel delivery", "",
        f"Pipeline profile: **{protocol.get('pipeline_profile', 'unrecorded')}**; prompt **{components.get('prompt', '?')}**, comparator prompt **{components.get('comparator_prompt', '?')}**, "
        f"output contract **{components.get('output_processing', '?')}**, recording rules **{components.get('recording_rules', '?')}**, runtime **{components.get('runtime', '?')}**. Every component version is in protocol.json.",
        "", report["limitations"], "",
        *([f"Extraction route: **{route_config.describe(protocol['extraction_route'])}** (custom config); no rates are configured, "
           "so its extraction and inclusion calls count as unpriced unless the host reported a charge. Jev routing used the Vercel gateway.", ""]
          if protocol.get("extraction_route") else []),
        f"Review flags across the batch: **{flags_text(totals['review_flags'])}**. A flag marks a cell for the reviewer; it never changes an answer.", "",
        f"Inclusion check (column I): **{inclusion['Yes']} Yes, {inclusion['Yes*']} Yes\\*, {inclusion['No']} No, {inclusion['pending']} pending**.", "",
        f"Available model identities: **{totals['available_model_fields']}/{totals['expected_model_fields']}**, including **{totals['conditional_fields']} conditional comparator answers**.",
        f"LLM nominal calls/transport attempts: **{totals['nominal_llm_calls']}/{totals['transport_attempts']}**. New Jev calls: **{totals['new_jev_calls']}**.",
        f"Known estimated cost: **${cost['known_cost_usd']:.8f}**, plus **{cost['unpriced_attempts']} unpriced attempts**; possible interrupted charges: **{bool(cost.get('unknown_charges_possible'))}**.", "",
        "| Paper | Status | Available /70 | Conditional | LLM attempts | Jev | Known USD | Inclusion | Review flags | Reviewer note |", "|---|---|---:|---:|---:|---:|---:|---|---|---|"]
    for r in rows:
        inclusion_cell = str((r.get("eligibility") or {}).get("value") or "pending").replace("*", "\\*")
        lines.append(f"| {r['paper']} | {r['status']} | {r['available_model_fields']} | {len(r['conditional_fields'])} | {r['transport_attempts']} | {r['new_jev_calls']} | {r['cost']['known_cost_usd']:.8f} | {inclusion_cell} | {flags_text(r['review_flags'])} | {failure_notes.reviewer_note(r)} |")
    lines += ["", "Workbook: [extracted_studies.xlsx](extracted_studies.xlsx). Offline `export` regenerates it without calls.",
        "", "The Run status sheet distinguishes available nulls, unavailable answers and conditional values. Full values and provenance remain in the records and workbook manifest.",
        "", "An interrupted paper is not resubmitted by resume. Saved responses are recovered offline; any unstarted categories in that attempted paper remain visible. Resume schedules papers that never started and, for a finished paper, one further pass over its unresolved categories (`unresolved_category` flags; cells left blank, never N/R); a category still unresolved after that pass stays blank for the reviewer."]
    if report["not_prepared"]:
        lines += ["", "## Papers not prepared", "",
                  "These PDFs were in the input folder but were set aside at preparation; no request was sent for them.", "",
                  "| Paper | Reason | Reviewer note |", "|---|---|---|"]
        lines += [f"| {e['paper']} | {'repeat download of ' + e['duplicate_of']['paper'] if e.get('duplicate_of') else {'routing': 'too long for passage selection'}.get(e['stage'], 'parse failed')} | {e['note']} |"
                  for e in report["not_prepared"]]
    if report["stop"]:
        lines += ["", "Scheduling stop: " + str(report["stop"]["reason"])]
    atomic_text(directory / "report.md", "\n".join(lines) + "\n")
    _BatchLog(directory / "batch.jsonl").emit("delivered", papers=totals["papers"], extracted=totals["extracted_papers"],
        partial=totals["partial_papers"], failed=totals["failed_papers"], known_cost_usd=cost["known_cost_usd"])
    return report


@contextmanager
def _batch_eligibility_client(protocol, live):
    if not live:
        yield None
    elif protocol.get("backup") == route_config.PROVIDER:
        yield route_config.client(_verify_route(protocol))
    elif protocol.get("backup"):
        yield eligibility.default_client(protocol["profile"]["provider"])
    else:
        with _project_credential(protocol["project_root"]):
            yield eligibility.default_client()


def run_batch(directory, *, live=False, resume=False, runner=None, only=None, workers=None, model=None, provider=None, host=None, reasoning=None):
    """Execute the batch (see ``_run_batch``) while printing readable progress lines to the terminal."""
    protocol = _read(Path(directory) / "protocol.json", {})
    with progress.reporting(progress.BatchProgress(protocol if isinstance(protocol, dict) else {})):
        return _run_batch(directory, live=live, resume=resume, runner=runner, only=only, workers=workers,
                          model=model, provider=provider, host=host, reasoning=reasoning)


def _run_batch(directory, *, live=False, resume=False, runner=None, only=None, workers=None, model=None, provider=None, host=None, reasoning=None):
    """Execute each paper once; explicit live is mandatory for hosted execution.

    ``only`` (``--only``) narrows a run to named papers, and within a paper to named categories:
    a targeted check of the calls a rule change was meant to fix, at a few cents instead of the
    whole set. The other papers are not scheduled; the other categories of a targeted paper stay
    unattempted in its record.

    ``workers`` (``--workers``) sets the extraction workers per paper for a rate test; the
    production profile's count applies when omitted, and routing keeps its own pool size.
    """
    directory = Path(directory).resolve()
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise ValueError("model must be a non-empty model id")
    if provider is not None and provider not in ("nebius", "gateway"):
        raise ValueError("provider must be nebius or gateway")
    if host is not None and (provider != "gateway" or not isinstance(host, str) or not host.strip()):
        raise ValueError("host needs the gateway provider and a non-empty host slug")
    if reasoning is not None and reasoning not in ("low", "medium", "high"):
        raise ValueError("reasoning must be low, medium or high")
    workers = PRODUCTION.workers if workers is None else workers
    if type(workers) is not int or not 1 <= workers <= 14:
        raise ValueError("workers must be an integer from 1 to 14")
    if not live and runner is None:
        raise ValueError("Execution requires --live; export/report are offline")
    if live and runner is not None:
        raise ValueError("Injected test runners cannot be combined with live execution")
    if only is not None and resume:
        raise ValueError("--only is for run; resume schedules unstarted papers and unresolved categories")
    with batch_lock(directory):
        protocol = verify_batch(directory, execution=True)
        if protocol.get("backup"):
            profile = protocol["profile"]
            selected = (profile["model"], profile["provider"], profile["host"], profile["reasoning"])
            if any(value is not None and value != frozen
                   for value, frozen in zip((model, provider, host, reasoning), selected)):
                raise ValueError("Extraction overrides conflict with the backup frozen at preparation")
            model, provider, host, reasoning = selected
        targets = only_targets(protocol, only) if only is not None else None
        if (directory / "STOP.json").exists():
            raise RuntimeError("Batch has a fatal stop; no further scheduling authorized")
        started = directory / "started.json"
        if resume and not started.exists():
            raise ValueError("Use run for a batch that has never started")
        if not resume and started.exists():
            raise FileExistsError("Batch already started; use resume for unstarted papers and unresolved categories")
        if resume:
            started_model = _read(started).get("model", PRODUCTION.model)
            if model is not None and model != started_model:
                raise ValueError("Resume requires the original extraction model")
            model = started_model
            started_provider = _read(started).get("provider", "nebius")
            if provider is not None and provider != started_provider:
                raise ValueError("Resume requires the original extraction provider")
            provider = started_provider
            started_host = _read(started).get("host")
            if host is not None and host != started_host:
                raise ValueError("Resume requires the original gateway host")
            host = started_host
            started_reasoning = _read(started).get("reasoning", PRODUCTION.reasoning)
            if reasoning is not None and reasoning != started_reasoning:
                raise ValueError("Resume requires the original reasoning effort")
            reasoning = started_reasoning
        usage = _InvocationUsage()
        input_index = _paper_input_index(directory, protocol)
        if resume:
            try:
                recovered_stop = _recover_batch_stop(directory, protocol["jobs"])
            except Exception as exc:
                _stop_batch(directory, stop_reason_for(exc) or "frozen_integrity_error", None, type(exc).__name__)
                return _deliver(directory, protocol)
            if recovered_stop:
                return _deliver(directory, protocol)
            # Inspect every started paper offline before clients or new dispatch. Do not
            # seal provisional records: safe live recovery still gets its identity and
            # eligibility checks when that paper is finalized below.
            for job in protocol["jobs"]:
                if not (directory / "checkpoints" / (job["id"] + ".started.json")).exists():
                    continue
                try:
                    _verify_paper_inputs(directory, protocol, job, index=input_index)
                    usage.replace(_record_job(directory, job, pricing=protocol["pricing"]["extraction"], persist=False))
                    _check_call_bounds(protocol, [usage.totals])
                except Exception as exc:
                    _stop_batch(directory, stop_reason_for(exc) or "frozen_integrity_error", job["paper"], type(exc).__name__)
                    return _deliver(directory, protocol)
        identity_client = study_identity.default_client() if live else None
        log = _BatchLog(directory / "batch.jsonl")
        scheduled = sum(not (directory / "checkpoints" / (j["id"] + ".started.json")).exists()
                        and (targets is None or j["id"] in targets) for j in protocol["jobs"])
        log.emit("batch_started", resume=resume, papers=len(protocol["jobs"]), scheduled=scheduled, workers=workers, model=model or PRODUCTION.model,
                 provider=provider or "nebius", host=host, reasoning=reasoning or PRODUCTION.reasoning,
                 targeted=sorted(targets) if targets is not None else None)

        with _batch_eligibility_client(protocol, live) as eligibility_client:
            if not started.exists():
                _exclusive_marker(started, {"utc": _now(), "model": model or PRODUCTION.model, "provider": provider or "nebius", "host": host,
                                            "reasoning": reasoning or PRODUCTION.reasoning,
                                            "source_readiness_sha256": file_hash(directory / "source-readiness.json")})
            call = runner or run_full_routed_extraction

            def execute(job, output_dir, finished, *, categories=None):
                _verify_paper_inputs(directory, protocol, job, index=input_index)
                began = time.perf_counter()
                _, summary = call(report_dir=job["report_dir"], source_pdf=job["source_pdf"],
                    project_root=Path(protocol["project_root"]), output_dir=output_dir, live=live,
                    # A custom route always names its model, even one that equals the production id:
                    # the routed runner checks it against the frozen route. Other batches keep the
                    # historical omission of the default model.
                    **({"model": model} if model and (model != PRODUCTION.model or provider == route_config.PROVIDER) else {}),
                    **({"provider": provider} if provider and provider != "nebius" else {}),
                    **({"host": host} if host else {}),
                    **({"reasoning": reasoning} if reasoning and reasoning != PRODUCTION.reasoning else {}),
                    **({"extraction_route": _verify_route(protocol)} if provider == route_config.PROVIDER else {}),
                    max_workers=workers, routing_workers=PRODUCTION.routing_workers,
                    pricing_snapshot=GATEWAY_API_PRICING if provider == "gateway" and not protocol.get("backup")
                                     else protocol["pricing"]["extraction"],
                    jev_pricing=protocol["pricing"]["jev"],
                    transport_policy=TransportPolicy.from_dict(protocol["transport_policy"]),
                    **({"categories": categories} if categories is not None else {}))
                reason = summary.get("fatal_stop_reason")
                reason = reason if reason in STOP_REASONS else None
                atomic_json(finished, {"utc": _now(), "status": summary.get("status"), "categories": categories,
                                       "fatal_stop_reason": reason,
                                       "coordinator_elapsed_s": time.perf_counter() - began})
                if reason:
                    _stop_batch(directory, reason, job["paper"])

            def guarded(job, marker, output_dir, finished, categories=None, pass_number=1):
                """One paper's pass. A stop cause ends scheduling; any other error fails this paper only.

                The disposition carries the error's type, never its message: a provider or transport
                message can hold headers or secrets, and the reviewer reads the type anyway.
                """
                log.emit("paper_started", paper=job["paper"], **{"pass": pass_number}, categories=categories)
                failed = False
                try:
                    _exclusive_marker(marker, {"utc": _now(), "doc_id": job["doc_id"], "categories": categories})
                    execute(job, output_dir, finished, categories=categories)
                except Exception as exc:
                    failed = True
                    reason = stop_reason_for(exc)
                    disposition = {"stage": "extracting answers",
                                   "cause": "local processing error" if reason is None else CAUSE_FOR[reason],
                                   "error_type": type(exc).__name__, "requests_sent": None}
                    atomic_json(finished, {"utc": _now(), "status": "failed", "categories": categories, "disposition": disposition, "fatal_stop_reason": reason, "run_directory": str(Path(output_dir))})
                    log.emit("paper_failed", paper=job["paper"], **disposition)
                    if reason:
                        _stop_batch(directory, reason, job["paper"], type(exc).__name__)
                # Finalize failures as well as successful passes, before any later dispatch.
                row = finalize(job)
                if row is not None and not failed:
                    _paper_event(log, "paper_finished", job, row, _read(finished, {}), pass_number)

            def finalize(job, *, recovered=False):
                try:
                    if recovered:
                        _verify_paper_inputs(directory, protocol, job, index=input_index)
                    row = _finalize_paper(directory, protocol, job, identity_client, eligibility_client, usage=usage)
                    if recovered:
                        _paper_event(log, "paper_recovered", job, row,
                                     _read(checkpoints / (job["id"] + ".finished.json"), {}), len(row.get("resume_passes") or []) + 1)
                    return row
                except Exception as exc:
                    reason = stop_reason_for(exc)
                    if reason:
                        _stop_batch(directory, reason, job["paper"], type(exc).__name__)
                        return None
                    log.emit("paper_failed", paper=job["paper"], stage="extracting answers",
                             cause="local processing error", error_type=type(exc).__name__)
                    # Never repeat provider work after a local finalization fault. Rebuild
                    # offline from durable attempts and verify usage before continuing.
                    try:
                        row = _record_job(directory, job, pricing=protocol["pricing"]["extraction"], persist=False)
                        usage.replace(row)
                        if row.get("fatal_stop_reason"):
                            _stop_batch(directory, row["fatal_stop_reason"], job["paper"])
                        _check_call_bounds(protocol, [usage.totals])
                        _publish_record(directory / "records" / (job["id"] + ".json"), row, job)
                        return row
                    except Exception as accounting_error:
                        # Unavailable authoritative accounting forbids further dispatch.
                        _stop_batch(directory, stop_reason_for(accounting_error) or "frozen_integrity_error",
                                    job["paper"], type(accounting_error).__name__)
                        return None

            checkpoints = directory / "checkpoints"
            for job in protocol["jobs"]:
                marker = checkpoints / (job["id"] + ".started.json")
                if marker.exists():
                    record = finalize(job, recovered=True)
                    if record is None or (directory / "STOP.json").exists():
                        break
                    if record.get("fatal_stop_reason"):
                        _stop_batch(directory, record["fatal_stop_reason"], job["paper"])
                        break
                    unresolved = unresolved_categories(record)
                    number = len(record.get("resume_passes", [])) + 2
                    pass_marker = checkpoints / f"{job['id']}.pass-{number}.started.json"
                    if (resume and unresolved and (checkpoints / (job["id"] + ".finished.json")).exists()
                            and not record.get("possible_inflight_categories") and not record["cost"].get("unknown_charges_possible")
                            and number == 2 and not pass_marker.exists()):
                        scope = resume_scope(unresolved)
                        remaining = protocol["nominal_llm_calls_maximum"] - usage.totals["nominal_llm_calls"]
                        if len(scope) > remaining:
                            # The pass would exceed the approved allowance: leave the cells blank and say so,
                            # rather than spend first and stop the batch afterwards.
                            log.emit("pass_skipped", paper=job["paper"], **{"pass": number}, categories=scope,
                                     reason="approved call allowance exhausted", needed=len(scope), remaining=max(remaining, 0))
                            continue
                        # One pass over the unresolved categories; a category still unresolved after it stays blank.
                        guarded(job, pass_marker, str(Path(job["directory"]) / "resume" / f"pass-{number}"),
                                checkpoints / f"{job['id']}.pass-{number}.finished.json", scope, pass_number=number)
                        if (directory / "STOP.json").exists():
                            break
                    continue
                if targets is not None and job["id"] not in targets:
                    continue
                guarded(job, marker, job["directory"], checkpoints / (job["id"] + ".finished.json"),
                        targets[job["id"]] if targets is not None else None)
                if (directory / "STOP.json").exists():
                    break
            return _deliver(directory, protocol)


def eligibility_batch(directory, *, live=False, client=None, force=False):
    """Run the inclusion check again over the batch's sealed records, without re-extracting.

    Each sealed record gets a fresh eligibility block from its own cells and the current
    criteria, is sealed again, and the batch is delivered again. Records already checked by
    this code and criteria, with a received judgement, are left alone unless ``force``.
    ``live`` makes the one small model call per paper through the project credential; an
    injected ``client`` is for controlled tests; neither means the rules run alone.

    No command calls this. On a batch prepared for the retired model it would replace saved judgements
    with the code rules alone (2026-12-01: 8 of 460 rows would lose a concern the model raised). It stays
    because the tests drive the inclusion-call recovery it shares with ``run`` through it.
    """
    directory = Path(directory).resolve()
    if live and client is not None:
        raise ValueError("Choose live execution or a controlled injected client")
    with batch_lock(directory):
        protocol = verify_batch(directory, require_current=live or client is not None)
        if (live or client is not None) and (directory / "STOP.json").exists():
            raise RuntimeError("Batch has a fatal stop; no further scheduling authorized")
        if (live or client is not None) and _recover_batch_stop(directory, protocol["jobs"]):
            report = _deliver(directory, protocol)
            report["eligibility_replay"] = {"checked": [], "skipped": []}
            return report
        if live or client is not None:
            # Resolve every started generation before selection, credentials or
            # clients. Offline delivery may use a validated final when staging is
            # damaged; that fallback must never authorize provider work.
            for job in protocol["jobs"]:
                if (directory / "checkpoints" / (job["id"] + ".started.json")).exists():
                    _record_job(directory, job, pricing=protocol["pricing"]["extraction"], persist=False)
        with _batch_eligibility_client(protocol, live) as live_client:
            if live:
                client = live_client
            checked, skipped = [], []
            for job in protocol["jobs"]:
                target = directory / "records" / (job["id"] + ".json")
                if not target.exists():
                    continue
                record = _record_job(directory, job, pricing=protocol["pricing"]["extraction"])
                unstarted = record.pop("_eligibility_unstarted", False)
                block = record.get("eligibility")
                status = ((block or {}).get("judgement") or {}).get("status")
                if eligibility.current(block) and status in {"received", "interrupted"} and not force and not unstarted:
                    skipped.append(job["paper"])
                    continue
                _verify_record_artifacts(record)
                record.setdefault("attempts", {"extraction": [], "routing": []})
                record.setdefault("response_artifacts", {})
                recovery = _sealed(Path(job["directory"]) / "finalization.json")["eligibility"] if unstarted else None
                _apply_eligibility(record, job, client, protocol["pricing"]["extraction"], target=target, recovery=recovery)
                _publish_record(target, record, job, new=True)
                checked.append({"paper": job["paper"], "inclusion": record["eligibility"]["value"],
                                "note": record["eligibility"]["note"],
                                "judgement": record["eligibility"]["judgement"].get("status")})
                if client is not None and record.get("fatal_stop_reason"):
                    _stop_batch(directory, record["fatal_stop_reason"], job["paper"])
                    break
            report = _deliver(directory, protocol)
            report["eligibility_replay"] = {"checked": checked, "skipped": skipped}
            return report


def export_batch(directory, *, report_only=False):
    """Repeatable offline reporting/export; no clients, routing or model requests."""
    directory = Path(directory).resolve()
    with batch_lock(directory):
        protocol = verify_batch(directory)
        # Historical records may exceed the original limit under corrected pass counting.
        return _deliver(directory, protocol, export=not report_only, check_call_bounds=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run", "resume", "export", "report"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--input-dir", type=Path)
    parser.add_argument("--sources", type=Path, help="Optional PDF-hash to verified report-directory map")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--gap", type=float, choices=(0, 2), default=0)
    parser.add_argument("--extraction-config", type=Path, metavar="PATH",
                        help="prepare: a TOML file naming your own Responses API endpoint, model and key variable for "
                             "extraction and inclusion ([provider] endpoint, model, key_env); frozen into the batch. "
                             "Jev routing stays on the Vercel gateway")
    parser.add_argument("--workers", type=int, metavar="N",
                        help="run/resume: extraction workers per paper (1 to 14; default the production profile's 4), for a rate test")
    parser.add_argument("--only", action="append", metavar="PAPER[=CATEGORY,...]",
                        help="run: schedule only this paper (a fragment of its name or a doc_id prefix), and only these categories of it; repeatable")
    args = parser.parse_args(argv)
    if args.only and args.command != "run":
        parser.error("Only run accepts --only")
    if args.live and args.command not in {"run", "resume"}:
        parser.error("Only run/resume accept --live")
    if args.extraction_config and args.command != "prepare":
        parser.error("Only prepare accepts --extraction-config; run and resume use the route frozen in the batch")
    if args.command == "prepare":
        try:
            route = route_config.load(args.extraction_config) if args.extraction_config else None
        except route_config.ExtractionRouteError as exc:
            parser.error(str(exc))
        if route is not None:
            print("Extraction and inclusion: " + route_config.describe(route) + "; Jev routing: Vercel gateway (AI_GATEWAY_API_KEY)")
        result = prepare_batch(args.directory, input_dir=args.input_dir, sources=_read(args.sources) if args.sources else None,
                               transport_policy=TransportPolicy(min_start_interval_s=args.gap), backup=NEW_BATCHES_USE,
                               extraction_route=route)
        print(json.dumps({k: result[k] for k in ("batch_id", "nominal_llm_calls_maximum", "transport_attempts_maximum", "new_jev_calls_maximum")}, indent=2))
    else:
        result = (run_batch(args.directory, live=args.live, resume=args.command == "resume", only=parse_only(args.only) if args.only else None,
                            workers=args.workers)
                  if args.command in {"run", "resume"} else export_batch(args.directory, report_only=args.command == "report"))
        print(json.dumps(result["totals"], indent=2))


if __name__ == "__main__":
    main()
