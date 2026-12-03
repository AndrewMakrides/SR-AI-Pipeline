"""Verified full-registry Jev score cache, separate from historical four-field caches.

Only completed classifications are published. Every reuse verifies the original
source, request, response, score and price artifacts before making a zero-call
import into a new run. Corrupt or stale entries fail closed, without a new call.
"""
from contextlib import contextmanager
import fcntl
from pathlib import Path
import shutil
from uuid import uuid4

from pipeline import programme_routing as routing
from pipeline.runtime_policy import frozen_verification
from pipeline.storage import atomic_json, digest, file_hash

VERSION = "full-routing-cache-v1"


def cache_key(prepared):
    return digest({"version": VERSION, "prepared_sha256": prepared["prepared_sha256"]})


@contextmanager
def _lock(directory, key):
    path = directory / ".locks" / (key + ".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


@frozen_verification
def verify_entry(prepared, entry):
    entry = Path(entry)
    if entry.is_symlink() or not entry.is_dir():
        raise ValueError("Missing or nonregular full routing cache entry")
    manifest = routing._read(entry / "cache.json")
    files = {p.name: file_hash(p) for p in entry.iterdir()
             if p.name != "cache.json" and p.is_file() and not p.is_symlink()}
    if (manifest.get("version") != VERSION or manifest.get("key") != cache_key(prepared)
            or manifest.get("files") != files or len(files) + 1 != len(list(entry.iterdir()))):
        raise ValueError("Full routing cache artifact identity changed")
    return routing.load_scores(prepared, entry)


def _publish(prepared, source, entry):
    routing.load_scores(prepared, source)
    temporary = entry.parent / (".publishing-" + uuid4().hex)
    try:
        shutil.copytree(source, temporary)
        files = {p.name: file_hash(p) for p in temporary.iterdir() if p.is_file()}
        atomic_json(temporary / "cache.json", {"version": VERSION,
            "key": cache_key(prepared), "files": files})
        verify_entry(prepared, temporary)
        temporary.rename(entry)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def acquire_cached_scores(prepared, directory, *, cache_dir, live=False, client=None,
                          pricing=None, import_directory=None, stopped=None):
    """Acquire one classification or a verified import; no failure-triggered fallback."""
    cache_dir, directory = Path(cache_dir), Path(directory)
    key = cache_key(prepared)
    cache_dir.mkdir(parents=True, exist_ok=True)
    entry = cache_dir / key
    with _lock(cache_dir, key):
        if stopped is not None and stopped.is_set():
            return None, {"version": VERSION, "key": key, "status": "unattempted"}
        # Explicit imports are validated even when a cache entry already exists.
        if entry.exists() or entry.is_symlink():
            verify_entry(prepared, entry)
        origin = Path(import_directory) if import_directory is not None else entry if entry.exists() else None
        mode = "imported" if import_directory is not None else "hit" if origin else "miss"
        record = routing.acquire_scores(prepared, directory, live=live, client=client,
            pricing=pricing, import_directory=origin)
        if record["status"] == "completed" and not entry.exists():
            _publish(prepared, directory, entry)
        return record, {"version": VERSION, "key": key, "status": mode,
                        "entry": str(entry), "historical_cost_rebilled": False}
