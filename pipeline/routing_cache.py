"""Artifact-scoped Jev packet reuse for normal four-category extraction.

Cache identity covers source/figure bytes, the exact Jev request and selection
policy, rather than unrelated repository files. A hit is revalidated from the
saved response through selection before reuse. Historical charges are provenance
only; every returned ``attempts`` list describes this acquisition, never its past.
"""
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
import shutil
import tempfile
import time

from pipeline.classification import (
    execute_routing, prepare_routing, select_routed_packet, strict_json,
    validate_scores,
)
from pipeline.extraction_images import ANCHOR, load_images
from pipeline.pricing import estimate_jev_cost, summarize_costs
from pipeline.storage import atomic_json, atomic_text, digest, file_hash
from pipeline.runtime_policy import frozen_verification


CACHE_VERSION = "category-routing-cache-v1.0"
_REQUIRED = frozenset({"preparation.json", "request.json", "result.json",
    "decisions.json", "attempt.json", "response.json", "evidence_packet.md"})
_OPTIONAL = frozenset({"response.raw.txt", "pricing.json"})


def _read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or nonregular routing artifact: " + path.name)
    return strict_json(path.read_text(encoding="utf-8"))


def _preparation_identity(prepared):
    return digest({key: value for key, value in prepared.items()
                   if key not in {"preparation_seconds", "prepared_sha256"}})


def _sealed(prepared):
    if (prepared.get("prepared_sha256") != _preparation_identity(prepared)
            or prepared.get("request_sha256") != digest(prepared["request"])):
        raise ValueError("Routing preparation or request identity changed")


def _identity(prepared):
    return {"cache_version": CACHE_VERSION,
        **{key: prepared[key] for key in ("category", "routing_version", "prompt_version",
            "policy_version", "source_identity", "request_sha256", "threshold", "settings")},
        "units_sha256": digest(prepared["units"])}


def cache_key(prepared):
    """Stable routing identity, independent of extraction workers or reasoning."""
    _sealed(prepared)
    return digest(_identity(prepared))


@frozen_verification
def _verify_prepared(prepared):
    """Recreate provenance and attached-image inventory from current source bytes."""
    _sealed(prepared)
    source = prepared["source"]
    # Bytes, as load_source reads them: text mode turns a lone carriage return in the paper's own text
    # into a newline, and the check then mistakes it for a changed source (50-paper batch, 2026-11-04).
    markdown = Path(source["report_dir"], "document.md").read_bytes().decode("utf-8")
    images = load_images(markdown, set(ANCHOR.findall(markdown)), source)
    fresh = prepare_routing(markdown, source, images, category=prepared["category"])
    if _preparation_identity(fresh) != _preparation_identity(prepared):
        raise ValueError("Routing preparation differs from current source, figures, or policy")


@frozen_verification
def _validate_artifacts(prepared, directory):
    """Validate an original completed execution, without repository-wide hashes."""
    directory = Path(directory)
    names = {name for name in _REQUIRED | _OPTIONAL if (directory / name).is_file()}
    if not _REQUIRED <= names:
        raise ValueError("Routing artifacts are missing required execution files")
    if any((directory / name).is_symlink() for name in names):
        raise ValueError("Routing execution artifacts must be regular local files")
    saved = _read(directory / "preparation.json")
    _sealed(saved)
    if _identity(saved) != _identity(prepared):
        raise ValueError("Saved routing source, request or policy is incompatible")
    result = _read(directory / "result.json")
    if (result.get("status") != "completed" or result.get("category") != prepared["category"]
            or result.get("routing_version") != prepared["routing_version"]
            or result.get("source_identity") != prepared["source_identity"]
            or result.get("prepared_sha256") != saved["prepared_sha256"]
            or result.get("request_sha256") != prepared["request_sha256"]
            or _read(directory / "request.json") != prepared["request"]):
        raise ValueError("Saved routing result has inconsistent source or request identity")
    attempts = result.get("attempts")
    if (not isinstance(attempts, list) or len(attempts) != 1
            or attempts[0].get("status") != "completed"
            or attempts[0].get("request_sha256") != prepared["request_sha256"]
            or attempts[0].get("requested_model") != prepared["request"]["model"]
            or _read(directory / "attempt.json") != attempts[0]):
        raise ValueError("Routing reuse requires one completed original attempt")
    raw = _read(directory / "response.json")
    if "response.raw.txt" in names and _read(directory / "response.raw.txt") != raw:
        raise ValueError("Saved raw and parsed Jev responses differ")
    scores = validate_scores(raw, [unit["id"] for unit in prepared["units"]])
    packet, decisions = select_routed_packet(prepared, scores)
    if (packet != result.get("packet") or decisions != result.get("decisions")
            or decisions != _read(directory / "decisions.json")
            or (directory / "evidence_packet.md").read_bytes() != packet["markdown"].encode("utf-8")):
        raise ValueError("Saved scores do not reconstruct the exact selection and Markdown packet")
    attempt = attempts[0]
    if (attempt.get("usage") != raw.get("usage")
            or attempt.get("returned_model") != raw.get("model")
            or attempt.get("provider_metadata") != raw.get("providerMetadata")):
        raise ValueError("Saved routing usage differs from its response")
    if "pricing.json" in names:
        if attempt.get("cost_estimate") != estimate_jev_cost(raw, _read(directory / "pricing.json")):
            raise ValueError("Saved routing estimate differs from its response and price snapshot")
    elif attempt.get("cost_estimate") is not None:
        raise ValueError("Saved routing cost has no price snapshot")
    if result.get("cost") != summarize_costs(attempts):
        raise ValueError("Saved routing cost totals are inconsistent")
    return {"packet": packet, "decisions": decisions, "scores": scores,
            "original_result": result,
            "files": {name: file_hash(directory / name) for name in sorted(names)}}


@frozen_verification
def validate_cached_entry(prepared, entry):
    """Verify a complete cache entry; any corruption is a hard failure, not a miss."""
    _verify_prepared(prepared)
    entry = Path(entry)
    if entry.is_symlink():
        raise ValueError("Routing cache entry must be a local directory")
    manifest = _read(entry / "manifest.json")
    sealed = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if (manifest.get("manifest_sha256") != digest(sealed)
            or manifest.get("version") != CACHE_VERSION
            or manifest.get("key") != cache_key(prepared)
            or manifest.get("identity") != _identity(prepared)):
        raise ValueError("Routing cache manifest identity is invalid or incompatible")
    hashes = manifest.get("files")
    if not isinstance(hashes, dict) or not _REQUIRED <= hashes.keys() or set(hashes) - (_REQUIRED | _OPTIONAL):
        raise ValueError("Routing cache manifest has an invalid artifact inventory")
    if {path.name for path in entry.iterdir()} != set(hashes) | {"manifest.json"}:
        raise ValueError("Routing cache artifact inventory changed")
    for name, expected in hashes.items():
        path = entry / name
        if path.is_symlink() or not path.is_file() or file_hash(path) != expected:
            raise ValueError("Routing cache artifact hash changed: " + name)
    verified = _validate_artifacts(prepared, entry)
    if verified["files"] != hashes:
        raise ValueError("Routing cache artifact hashes are inconsistent")
    return {**verified, "manifest": manifest}


@contextmanager
def _cache_lock(cache, key):
    cache.mkdir(parents=True, exist_ok=True)
    lock = cache / (key + ".lock")
    try:
        descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise RuntimeError("Routing cache entry is already being prepared; no duplicate call started") from None
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()) + "\n")
        yield
    finally:
        lock.unlink(missing_ok=True)


def _publish(prepared, source, entry, verified):
    """Publish complete files atomically; existing cache entries are never replaced."""
    staging = Path(tempfile.mkdtemp(prefix=".routing-", dir=entry.parent))
    try:
        for name, expected in verified["files"].items():
            shutil.copyfile(Path(source) / name, staging / name)
            if file_hash(staging / name) != expected:
                raise ValueError("Routing artifact changed during cache publication")
        manifest = {"version": CACHE_VERSION, "key": cache_key(prepared),
            "identity": _identity(prepared), "files": verified["files"],
            "origin_routing_directory": str(Path(source).resolve())}
        manifest["manifest_sha256"] = digest(manifest)
        atomic_json(staging / "manifest.json", manifest)
        validate_cached_entry(prepared, staging)
        if entry.exists():
            raise FileExistsError("Routing cache entry already exists")
        staging.rename(entry)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def _reuse(prepared, directory, entry, verified, status, started):
    historical = verified["original_result"]
    result = {"status": "completed", "routing_version": prepared["routing_version"],
        "category": prepared["category"], "source_identity": deepcopy(prepared["source_identity"]),
        "prepared_sha256": prepared["prepared_sha256"], "request_sha256": prepared["request_sha256"],
        "packet": verified["packet"], "decisions": verified["decisions"], "attempts": [],
        "cost": summarize_costs([]), "current_classification_attempts": 0,
        "current_classification_cost_usd": 0.0,
        "cache": {"version": CACHE_VERSION, "key": cache_key(prepared), "status": status,
                  "entry_directory": str(entry.resolve())},
        "provenance": {"origin_routing_directory": verified["manifest"]["origin_routing_directory"],
            "cache_manifest_sha256": verified["manifest"]["manifest_sha256"],
            "historical_attempt_count": len(historical["attempts"]),
            "historical_cost": historical["cost"],
            "historical_api_seconds": historical["timing"]["api_seconds"],
            "historical_cost_in_current_total": False},
        "timing": {"api_seconds": 0.0, "cache_validation_seconds": time.perf_counter() - started}}
    directory.mkdir(parents=True, exist_ok=True)
    atomic_json(directory / "preparation.json", prepared)
    atomic_json(directory / "request.json", prepared["request"])
    atomic_json(directory / "cache_manifest.json", verified["manifest"])
    atomic_json(directory / "decisions.json", result["decisions"])
    atomic_text(directory / "evidence_packet.md", result["packet"]["markdown"])
    result["timing"]["execution_seconds"] = time.perf_counter() - started
    atomic_json(directory / "result.json", result)
    return result


def acquire_routing(prepared, directory, *, cache_dir, live=False, client=None,
                    pricing=None, import_directory=None):
    """Return a verified packet or prepare/execute one new single-attempt request.

    ``directory`` is an unused per-run routing directory. A compatible cache or
    explicitly supplied original routing directory can be reused offline. A cold
    offline call persists a normal ``prepared`` result with no packet or attempt.
    A live/injected cold call executes once; failed results are never cached.
    Corrupt matching entries and incompatible imports raise before model access.
    """
    started = time.perf_counter()
    directory, cache = Path(directory), Path(cache_dir)
    if directory.exists() and any(directory.iterdir()):
        raise FileExistsError("Routing output directory is already in use")
    _verify_prepared(prepared)
    key = cache_key(prepared)
    entry = cache / key
    if entry.exists():
        return _reuse(prepared, directory, entry, validate_cached_entry(prepared, entry), "hit", started)
    with _cache_lock(cache, key):
        if entry.exists():
            return _reuse(prepared, directory, entry, validate_cached_entry(prepared, entry), "hit", started)
        if import_directory is not None:
            imported = _validate_artifacts(prepared, Path(import_directory))
            _publish(prepared, import_directory, entry, imported)
            return _reuse(prepared, directory, entry, validate_cached_entry(prepared, entry), "imported", started)
        result = execute_routing(prepared, directory, live=live, client=client, pricing=pricing)
        if result["status"] == "completed":
            verified = _validate_artifacts(prepared, directory)
            _publish(prepared, directory, entry, verified)
        result["cache"] = {"version": CACHE_VERSION, "key": key,
            "status": "stored" if result["status"] == "completed" else "miss",
            "entry_directory": str(entry.resolve()) if entry.exists() else None}
        result["current_classification_attempts"] = len(result["attempts"])
        result["current_classification_cost_usd"] = (result["cost"]["estimated_cost_usd"]
            if result["attempts"] else 0.0)
        result["provenance"] = {"historical_attempt_count": 0,
            "historical_cost_in_current_total": False}
        result["timing"]["acquisition_seconds"] = time.perf_counter() - started
        atomic_json(directory / "result.json", result)
        return result
