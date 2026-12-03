"""Atomic artifact writes and a small SQLite operational journal."""
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def digest(value) -> str:
    """Stable identity for a JSON-compatible artifact or configuration."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode()).hexdigest()


def atomic_json(path: Path, value) -> None:
    atomic_text(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".writing-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Storage:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY, doc_id TEXT, source_path TEXT,
                    status TEXT, result_json TEXT);
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, run_id TEXT, recorded_at TEXT,
                    stage TEXT, details_json TEXT);
                CREATE TABLE IF NOT EXISTS parses (
                    parse_id TEXT PRIMARY KEY, doc_id TEXT, cache_key TEXT,
                    manifest_path TEXT, status TEXT);
            """)

    def start(self, run_id, doc_id, source):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                       (run_id, doc_id, str(source), "running", "{}"))

    def finish(self, run_id, status, result):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE runs SET status=?,result_json=? WHERE run_id=?",
                       (status, json.dumps(result), run_id))


    def event(self, run_id, timestamp, stage, details):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO events(run_id,recorded_at,stage,details_json) VALUES (?,?,?,?)",
                       (run_id, timestamp, stage, json.dumps(details)))

    def parse(self, manifest, path):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO parses VALUES (?,?,?,?,?)", (
                manifest["parse_id"], manifest["doc_id"], manifest["cache_key"],
                str(path), manifest["status"]))
