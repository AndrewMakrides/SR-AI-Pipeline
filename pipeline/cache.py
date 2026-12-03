"""Immutable, checksummed parse generations; only complete entries are reused."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pipeline.storage import atomic_json, file_hash


def cache_key(doc_id, fingerprint):
    return hashlib.sha256(json.dumps({"doc_id": doc_id, "parser": fingerprint},
                                    sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class ParseCache:
    def __init__(self, root: Path, doc_id: str, fingerprint: dict):
        self.doc_id, self.fingerprint = doc_id, fingerprint
        self.key = cache_key(doc_id, fingerprint)
        self.root = root / doc_id / self.key

    def lookup(self):
        pointer = self.root / "latest.json"
        if not pointer.exists():
            return None, "no_complete_entry"
        try:
            parse_id = json.loads(pointer.read_text())["parse_id"]
            if not isinstance(parse_id, str) or Path(parse_id).name != parse_id:
                raise ValueError("invalid generation")
            directory = self.root / parse_id
            manifest = json.loads((directory / "manifest.json").read_text())
            if (manifest["status"] != "complete" or manifest["doc_id"] != self.doc_id
                    or manifest["cache_key"] != self.key or manifest["parse_id"] != parse_id
                    or manifest["fingerprint"] != self.fingerprint):
                raise ValueError("incompatible manifest")
            artifacts = manifest["artifacts"]
            if set(artifacts) != {"document.json", "diagnostics.json"}:
                raise ValueError("incomplete artifact manifest")
            for name, checksum in artifacts.items():
                if file_hash(directory / name) != checksum:
                    raise ValueError(f"checksum mismatch: {name}")
            # Also reject syntactically invalid JSON before it reaches consumers.
            for name in artifacts:
                json.loads((directory / name).read_text())
            return (directory, manifest), "valid_completed_parse"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return None, f"invalid_entry: {exc}"

    def save(self, document: dict, diagnostics: dict, reusable=True):
        parse_id = uuid4().hex
        directory = self.root / parse_id
        directory.mkdir(parents=True)
        atomic_json(directory / "document.json", document)
        atomic_json(directory / "diagnostics.json", diagnostics)
        manifest = {
            "parse_id": parse_id, "doc_id": self.doc_id, "cache_key": self.key,
            "fingerprint": self.fingerprint,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "complete" if reusable else "incomplete",
            "quality_status": "not_reviewed",
            "artifacts": {name: file_hash(directory / name)
                          for name in ["document.json", "diagnostics.json"]},
        }
        atomic_json(directory / "manifest.json", manifest)
        if reusable:
            atomic_json(self.root / "latest.json", {"parse_id": parse_id})
        return directory, manifest
