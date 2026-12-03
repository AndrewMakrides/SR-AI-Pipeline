"""Normal routing reuse is artifact-scoped, lossless and never rebills a hit."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import threading

import pytest

from config import PROJECT_ROOT
from pipeline import classification
from pipeline import routing_cache as cache
from pipeline.extraction import load_source
from pipeline.extraction_images import load_images
from pipeline.storage import atomic_json, digest, file_hash


PRICING = {"version": "offline-fixture", "currency": "USD", "models": {
    classification.JEV_MODEL: {"input": "0.042", "output": "0"}}}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Only injected offline routing clients are permitted")
    monkeypatch.setattr(classification.JevClient, "evaluate", forbidden)
    monkeypatch.setattr("socket.create_connection", forbidden)


@pytest.fixture
def prepared(tmp_path):
    report = tmp_path / "report"
    report.mkdir()
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"PDF identity fixture")
    text, items = "Export preamble.\n\n", []
    for i, (page, body) in enumerate(((1, "# Paper"), (2, "## Methods"),
            (2, "Eligibility, recruitment and randomized groups."), (3, "## Results"),
            (3, "Measured outcomes."), (4, "## References"), (4, "Cited article."))):
        source_id = f"#/texts/{i}"
        anchor = "source-" + hashlib.sha256((str(page) + source_id).encode()).hexdigest()[:20]
        text += f'<a id="{anchor}"></a>\n\n{body}\n\n'
        items.append({"page": page, "source_id": source_id})
    (report / "document.md").write_text(text)
    identity = {"doc_id": file_hash(pdf), "parse_id": "fixture"}
    manifest = {"identity": identity, "identity_hash": digest(identity),
        "artifacts": {"document.md": file_hash(report / "document.md")},
        "coverage": {"items": items, "fragments": []}}
    atomic_json(report / "document.manifest.json", manifest)
    source = {"report_dir": str(report), "source_pdf": str(pdf), **identity,
        "manifest_sha256": file_hash(report / "document.manifest.json"),
        "markdown_sha256": file_hash(report / "document.md"), "export_identity": digest(identity)}
    return classification.prepare_routing(text, source, [])


@pytest.mark.parametrize("damage", ["missing", "malformed", "mismatched"])
def test_legacy_cache_verification_has_typed_integrity(prepared, tmp_path, damage):
    from pipeline.runtime_policy import FrozenIntegrityError
    entry = tmp_path / "broken-cache"
    entry.mkdir()
    if damage != "missing":
        (entry / "manifest.json").write_text("{" if damage == "malformed" else "{}")
    with pytest.raises(FrozenIntegrityError):
        cache.validate_cached_entry(prepared, entry)


def response(prepared):
    return {"model": classification.JEV_MODEL,
        "answers": {unit["id"]: {"type": "boolean", "probability": .19}
                    for unit in prepared["units"]},
        "usage": {"inputTokens": 1000, "outputTokens": 100},
        "providerMetadata": {"gateway": {"cost": "0.000042"}}}


class Client:
    def __init__(self, value):
        self.value, self.calls = value, []
        self.last_response_text = None

    def evaluate(self, request, *, timeout):
        self.calls.append((deepcopy(request), timeout))
        if isinstance(self.value, Exception):
            raise self.value
        self.last_response_text = json.dumps(self.value)
        return deepcopy(self.value)


def acquire(prepared, tmp_path, name, **kwargs):
    return cache.acquire_routing(prepared, tmp_path / name, cache_dir=tmp_path / "cache",
                                 pricing=PRICING, **kwargs)


def test_cold_offline_preparation_has_no_packet_no_attempt_no_charge(prepared, tmp_path):
    result = acquire(prepared, tmp_path, "prepared")
    assert result["status"] == "prepared" and result["packet"] is None
    assert result["attempts"] == [] and result["current_classification_attempts"] == 0
    assert result["current_classification_cost_usd"] == 0
    assert result["cache"]["status"] == "miss"
    assert not list((tmp_path / "cache").iterdir())


def test_fresh_request_once_then_lossless_free_hit(prepared, tmp_path):
    client = Client(response(prepared))
    fresh = acquire(prepared, tmp_path, "fresh", client=client)
    assert fresh["status"] == "completed" and fresh["cache"]["status"] == "stored"
    assert len(client.calls) == fresh["current_classification_attempts"] == 1
    assert client.calls[0] == (prepared["request"], 120)
    assert fresh["cost"]["estimated_cost_usd"] == pytest.approx(.000042)
    hit = acquire(prepared, tmp_path, "hit", live=True, client=client)
    assert len(client.calls) == 1
    assert hit["packet"] == fresh["packet"] and hit["decisions"] == fresh["decisions"]
    assert hit["attempts"] == [] and hit["cost"]["cost_status"] == "not_run"
    assert hit["current_classification_cost_usd"] == hit["current_classification_attempts"] == 0
    assert hit["provenance"]["historical_cost"] == fresh["cost"]
    assert hit["provenance"]["historical_cost_in_current_total"] is False
    assert hit["timing"]["api_seconds"] == 0
    assert (tmp_path / "hit" / "evidence_packet.md").read_bytes() == fresh["packet"]["markdown"].encode()
    assert json.loads((tmp_path / "hit" / "result.json").read_text()) == hit


def test_import_preserves_original_and_copies_independent_validated_cache(prepared, tmp_path):
    original = tmp_path / "original"
    raw_result = classification.execute_routing(prepared, original, client=Client(response(prepared)), pricing=PRICING)
    original_hashes = {p.name: file_hash(p) for p in original.iterdir()}
    imported = acquire(prepared, tmp_path, "imported", import_directory=original)
    assert imported["packet"] == raw_result["packet"]
    assert imported["cache"]["status"] == "imported" and imported["attempts"] == []
    assert {p.name: file_hash(p) for p in original.iterdir()} == original_hashes
    # Published cache owns copied evidence, not mutable links to old experiments.
    (original / "response.json").write_text("Changed after import")
    assert acquire(prepared, tmp_path, "hit")["packet"] == imported["packet"]




@pytest.mark.parametrize("name", ["manifest.json", "response.json", "response.raw.txt",
    "decisions.json", "evidence_packet.md", "preparation.json", "attempt.json", "pricing.json"])
def test_cache_tampering_is_failure_without_paid_fallback(prepared, tmp_path, name):
    client = Client(response(prepared))
    acquire(prepared, tmp_path, "fresh", client=client)
    entry = tmp_path / "cache" / cache.cache_key(prepared)
    (entry / name).write_text("tampered")
    with pytest.raises(ValueError):
        acquire(prepared, tmp_path, "hit", client=client, live=True)
    assert len(client.calls) == 1 and not (tmp_path / "hit").exists()


def test_rehashed_bad_packet_still_fails_reconstruction(prepared, tmp_path):
    client = Client(response(prepared))
    acquire(prepared, tmp_path, "fresh", client=client)
    entry = tmp_path / "cache" / cache.cache_key(prepared)
    (entry / "evidence_packet.md").write_text("tampered")
    manifest = json.loads((entry / "manifest.json").read_text())
    manifest["files"]["evidence_packet.md"] = file_hash(entry / "evidence_packet.md")
    manifest["manifest_sha256"] = digest({k: v for k, v in manifest.items() if k != "manifest_sha256"})
    atomic_json(entry / "manifest.json", manifest)
    with pytest.raises(ValueError, match="exact selection"):
        acquire(prepared, tmp_path, "hit", client=client)
    assert len(client.calls) == 1


@pytest.mark.parametrize("mutation", ["missing_manifest", "missing_response", "extra_file", "linked_manifest"])
def test_incomplete_or_changed_cache_inventory_is_fatal(prepared, tmp_path, mutation):
    client = Client(response(prepared))
    acquire(prepared, tmp_path, "fresh", client=client)
    entry = tmp_path / "cache" / cache.cache_key(prepared)
    if mutation == "missing_manifest":
        (entry / "manifest.json").unlink()
    elif mutation == "missing_response":
        (entry / "response.json").unlink()
    elif mutation == "extra_file":
        (entry / "unexpected.txt").write_text("Not an original cache artifact")
    else:
        original = entry / "manifest.json"
        saved = tmp_path / "external_manifest.json"
        original.rename(saved)
        original.symlink_to(saved)
    with pytest.raises(ValueError):
        acquire(prepared, tmp_path, "hit", client=client)
    assert len(client.calls) == 1 and not (tmp_path / "hit").exists()


def test_changed_current_source_is_not_a_cache_hit_or_network_fallback(prepared, tmp_path):
    client = Client(response(prepared))
    acquire(prepared, tmp_path, "fresh", client=client)
    Path(prepared["source"]["report_dir"], "document.md").write_text("Changed source")
    with pytest.raises(ValueError):
        acquire(prepared, tmp_path, "hit", client=client)
    assert len(client.calls) == 1


def test_each_category_has_distinct_cache_and_incompatible_import_fails(prepared, tmp_path):
    original = tmp_path / "original"
    classification.execute_routing(prepared, original, client=Client(response(prepared)), pricing=PRICING)
    source = prepared["source"]
    markdown = Path(source["report_dir"], "document.md").read_text()
    profiles = [classification.prepare_routing(markdown, source, [], category=c)
                for c in classification.ROUTING_PROFILES]
    assert len({cache.cache_key(p) for p in profiles}) == 4
    with pytest.raises(ValueError, match="incompatible"):
        acquire(profiles[1], tmp_path, "bad-import", import_directory=original,
                client=Client(response(profiles[1])))
    assert not (tmp_path / "bad-import").exists()


def test_incidental_source_warnings_do_not_invalidate_routing_identity(prepared, tmp_path):
    fresh = acquire(prepared, tmp_path, "fresh", client=Client(response(prepared)))
    source = deepcopy(prepared["source"])
    source["warnings"] = ["Runtime-only scope note"]
    another = classification.prepare_routing(Path(source["report_dir"], "document.md").read_text(), source, [])
    assert cache.cache_key(another) == cache.cache_key(prepared)
    assert another["prepared_sha256"] != prepared["prepared_sha256"]
    assert acquire(another, tmp_path, "hit")["packet"] == fresh["packet"]


@pytest.mark.parametrize("failure", [TimeoutError("timeout"), "missing-scores"])
def test_failed_single_attempt_is_persisted_and_not_cached(prepared, tmp_path, failure):
    value = response(prepared)
    if failure == "missing-scores":
        value["answers"].pop(next(iter(value["answers"])))
    else:
        value = failure
    client = Client(value)
    result = acquire(prepared, tmp_path, "failed", client=client)
    assert result["status"] == "failed" and result["packet"] is None
    assert len(client.calls) == len(result["attempts"]) == 1
    assert result["current_classification_attempts"] == 1
    assert not list((tmp_path / "cache").iterdir())
    if isinstance(failure, TimeoutError):
        assert result["current_classification_cost_usd"] is None
        assert result["cost"]["unpriced_attempts"] == 1
    else:
        assert result["cost"]["estimated_cost_usd"] == pytest.approx(.000042)


def test_output_directory_cannot_be_reexecuted(prepared, tmp_path):
    client = Client(response(prepared))
    acquire(prepared, tmp_path, "fresh", client=client)
    hashes = {p.name: file_hash(p) for p in (tmp_path / "fresh").iterdir()}
    with pytest.raises(FileExistsError):
        acquire(prepared, tmp_path, "fresh", client=client)
    assert len(client.calls) == 1
    assert {p.name: file_hash(p) for p in (tmp_path / "fresh").iterdir()} == hashes


def test_same_key_concurrent_execution_does_not_duplicate_jev(prepared, tmp_path):
    started, release = threading.Event(), threading.Event()
    client = Client(response(prepared))
    evaluate = client.evaluate
    def wait(request, *, timeout):
        started.set()
        assert release.wait(5)
        return evaluate(request, timeout=timeout)
    client.evaluate = wait
    with ThreadPoolExecutor(max_workers=2) as executor:
        future = executor.submit(acquire, prepared, tmp_path, "first", client=client)
        assert started.wait(5)
        try:
            with pytest.raises(RuntimeError, match="no duplicate"):
                acquire(prepared, tmp_path, "second", client=client)
        finally:
            release.set()
        assert future.result()["status"] == "completed"
    assert len(client.calls) == 1 and not list((tmp_path / "cache").glob("*.lock"))
