"""Experimental routing: classify once, select immutable packets at .20–.80.

The established four category requests/safeguards are retained. New preparation
adds verified fragment pages and selects long context *before* any request. This
module never reads a Golden workbook or extraction/reviewer answers.
"""
from copy import deepcopy
import math
import os
from pathlib import Path
import re
import time

from pipeline.runtime_policy import CredentialError, QUOTA_CODES, stop_reason_for
from pipeline import classification as legacy
from prompts.jev_prompts import ROUTING_PROFILES, TABLES_METHODS_RESULTS, relevance_question
from pipeline.extraction_images import IMAGE_LINK, load_images
from pipeline.extraction_sections import ANCHOR, assemble_packet, split_sections
from pipeline.pricing import estimate_jev_cost, summarize_costs
from pipeline.production_profile import JEV_PRICING, PRODUCTION  # noqa: F401 (JEV_PRICING re-exported)
from pipeline.runtime_policy import frozen_verification
from pipeline.storage import atomic_json, atomic_text, digest, file_hash

VERSION = "programme-routing-v1.0"
SCORES_VERSION = "programme-jev-scores-v1.0"
LONG_CONTEXT_LIMIT = 262000
MIN_THRESHOLD = .20
MAX_THRESHOLD = .80
# Lean packets (2026-10-23 evals): Jev-selected blocks only, closed over their headings and
# linked tables, without the safeguard sections. Jev's score scale differs by category, so
# the group categories cut lower and the front-matter-heavy ones higher; study keeps page 1
# because journal names often sit only in header images Jev cannot score. A category where
# nothing clears its threshold falls back to the safeguarded selection at FALLBACK_THRESHOLD.
# The values live in pipeline.production_profile; these names remain for callers and tests.
PACKET_POLICY_VERSION = PRODUCTION.packet_policy
LEAN_DEFAULT_THRESHOLD = PRODUCTION.lean_default_threshold
LEAN_THRESHOLDS = dict(PRODUCTION.lean_thresholds)
LEAN_FIRST_PAGE = PRODUCTION.lean_first_page
LEAN_FIGURES = PRODUCTION.lean_figures
FALLBACK_THRESHOLD = PRODUCTION.fallback_threshold
LEAN_MINIMUM_BYTES = PRODUCTION.lean_minimum_bytes


def _read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or nonregular routing artifact: " + path.name)
    return legacy.strict_json(path.read_text(encoding="utf-8"))


def _profile(category, definition=None, profile=None):
    if category in ROUTING_PROFILES:
        expected = dict(ROUTING_PROFILES[category])
        if definition is not None and definition != expected["definition"]:
            raise ValueError("Known category definitions come from prompts.jev_prompts and cannot be replaced")
        if profile is not None and profile != expected:
            raise ValueError("Known category routing policies come from prompts.jev_prompts and cannot be replaced")
        return expected
    if not isinstance(category, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", category):
        raise ValueError("Invalid routing category")
    value = deepcopy(profile or {})
    if definition is not None:
        if "definition" in value and value["definition"] != definition:
            raise ValueError("Conflicting category definitions")
        value["definition"] = definition
    required = {"definition", "prompt_version", "routing_version", "policy_version", "safeguard_policy"}
    if set(value) != required or any(not isinstance(v, str) or not v.strip() for v in value.values()):
        raise ValueError("New categories require an explicit versioned definition and safeguard policy")
    if value["safeguard_policy"] not in {*legacy.ROUTING_PROFILES, TABLES_METHODS_RESULTS}:
        raise ValueError("Unsupported explicit safeguard policy")
    return value


def request_preflight(request):
    """Inspect a frozen request; conservative byte bounds are not billed tokens."""
    if request.get("model") != legacy.JEV_MODEL:
        raise ValueError("Jev model must remain pinned")
    options = request.get("providerOptions")
    if options not in (None, {"typesafe": {"longContext": True}}):
        raise ValueError("Unsupported Jev provider options")
    long_context = options is not None
    questions = request.get("questions")
    if not isinstance(questions, dict) or not questions:
        raise ValueError("Jev requires at least one question")
    request_bound = len(legacy._json_bytes(request)) + 4096
    question_bound = len(legacy._json_bytes(request["state"])) + max(
        len(legacy._json_bytes(q)) for q in questions.values()) + 1024
    request_limit = LONG_CONTEXT_LIMIT if long_context else legacy.REQUEST_CONTEXT_LIMIT
    question_limit = LONG_CONTEXT_LIMIT if long_context else legacy.QUESTION_CONTEXT_LIMIT
    result = {"method": "utf8-byte-upper-bound-plus-framing-reserve-v1",
        "context_mode": "long" if long_context else "standard",
        "request_token_upper_bound": request_bound, "request_limit": request_limit,
        "per_question_token_upper_bound": question_bound, "per_question_limit": question_limit,
        "question_count": len(questions), "request_bytes": len(legacy._json_bytes(request)),
        "not_a_billing_estimate": True, "mode_selected_before_call": True}
    if request_bound > request_limit or question_bound > question_limit:
        raise ValueError("Jev payload exceeds frozen request/per-question context bound")
    return result


def _fragment_pages(manifest, source):
    """Bind table-anchor pages to export-hashed bundles and manifest coverage."""
    expected = set(manifest["coverage"].get("fragments", []))
    if not expected:
        return {}, None
    path = Path(source["report_dir"]) / "review_data.json"
    data = _read(path)
    if data.get("doc_id") != source["doc_id"] or data.get("parse_id") != source["parse_id"]:
        raise ValueError("Table provenance PDF/parse identity mismatch")
    bundles = data.get("evidence_bundles", [])
    if digest(bundles) != manifest["identity"].get("bundle_hash"):
        raise ValueError("Table bundle content differs from verified export")
    coverage = {}
    for item in manifest["coverage"]["items"]:
        if item.get("fragment_id") in expected:
            fid = item["fragment_id"]
            if fid in coverage:
                raise ValueError("Duplicate table-fragment coverage")
            coverage[fid] = item
    pages, records = {}, []
    for bundle in bundles:
        if bundle.get("doc_id") != source["doc_id"] or bundle.get("parse_id") != source["parse_id"]:
            raise ValueError("Table bundle PDF/parse identity mismatch")
        for fragment in bundle.get("fragments", []):
            fid, locations = fragment["fragment_id"], fragment["pages"]
            item = coverage.get(fid)
            if (fid not in expected or legacy._anchor(fid) in pages or not locations
                    or any(type(p) is not int or p < 1 for p in locations)
                    or not item or item.get("page") not in locations
                    or item.get("bundle_id") != bundle.get("bundle_id")
                    or item.get("source_id") != "#/tables/" + fid.removeprefix("tables-")):
                raise ValueError("Invalid table-fragment page/content mapping")
            # The original printed body has the page recorded by selected_table;
            # other appearances remain explicit continuation source references.
            pages[legacy._anchor(fid)] = {item["page"]}
            records.append({"fragment_id": fid, "pages": [item["page"]],
                "bundle_id": bundle["bundle_id"], "source_id": item["source_id"],
                "fragment_sha256": digest(fragment)})
    if set(coverage) != expected or len(records) != len(expected):
        raise ValueError("Incomplete verified table-fragment provenance")
    return pages, {"path": str(path.resolve()), "sha256": file_hash(path),
                   "bundle_hash": digest(bundles), "fragments": records}


def _units(markdown, manifest, images, fragment_pages):
    units, pages, pictures = split_sections(markdown), deepcopy(fragment_pages), {}
    for item in manifest["coverage"]["items"]:
        if "source_id" not in item:
            continue
        page = item.get("page")
        if type(page) is not int or page < 1:
            raise ValueError("Invalid manifest page provenance")
        anchor = legacy._anchor(str(page) + item["source_id"])
        pages.setdefault(anchor, set()).add(page)
        if item["source_id"].startswith("#/pictures/"):
            pictures[anchor] = page
    owners, stack = {}, []
    for unit in units:
        for anchor in unit["anchors"]:
            if anchor in owners or anchor not in pages:
                raise ValueError("Source anchor has duplicate or missing verified provenance")
            owners[anchor] = unit["id"]
        unit["pages"] = sorted({p for a in unit["anchors"] for p in pages[a]})
        for match in legacy.HEADINGS.finditer(unit["text"]):
            level, title = len(match[1]), match[2].strip()
            stack = [h for h in stack if h["level"] < level]
            stack.append({"id": unit["id"], "level": level, "title": title})
        unit["heading_ids"] = list(dict.fromkeys(h["id"] for h in stack))
        unit["heading_instance"] = stack[-1]["id"] if stack else "preamble"
        unit["bibliography"] = any(legacy.BIBLIOGRAPHY.fullmatch(h["title"]) for h in stack)
        unit["method_section"] = any(legacy.METHODS.fullmatch(h["title"]) for h in stack)
        unit["source_links"] = legacy.SOURCE_LINK.findall(unit["text"])
    if any(set(u["source_links"]) - owners.keys() for u in units):
        raise ValueError("Source link targets an unavailable anchor")
    image_by_anchor, linked = {i.anchor: i for i in images}, []
    for unit in units:
        unit["image_anchors"] = []
        for match in IMAGE_LINK.finditer(unit["text"]):
            preceding = list(ANCHOR.finditer(unit["text"], 0, match.start()))
            anchor = preceding[-1][1] if preceding else None
            image = image_by_anchor.get(anchor)
            if (image is None or anchor not in pictures or image.path != (match[1] or match[2])
                    or image.page != pictures[anchor]):
                raise ValueError("Source image lacks matching verified pixels/provenance")
            linked.append(anchor)
            unit["image_anchors"].append(anchor)
    if len(linked) != len(set(linked)) or set(linked) != set(image_by_anchor):
        raise ValueError("Verified figures and source image links differ")
    return units


def prepare_routing(markdown, source, images, *, category="study_characteristics", definition=None, profile=None):
    """Freeze source and one all-block request; threshold is deliberately absent."""
    started = time.perf_counter()
    profile = _profile(category, definition, profile)
    manifest = legacy._verified_manifest(markdown, source, images)
    fragment_pages, fragment_provenance = _fragment_pages(manifest, source)
    units = _units(markdown, manifest, images, fragment_pages)
    request = {"model": legacy.JEV_MODEL,
        "state": {"category_definition": profile["definition"],
                  "blocks": [{"id": u["id"], "text": u["text"]} for u in units]},
        "questions": {u["id"]: relevance_question(u["id"]) for u in units}}
    # Standard bounds select the mode once, offline; failures never trigger a retry.
    try:
        preflight = request_preflight(request)
    except ValueError:
        request["providerOptions"] = {"typesafe": {"longContext": True}}
        preflight = request_preflight(request)
    source_identity = {key: source[key] for key in (
        "doc_id", "parse_id", "markdown_sha256", "manifest_sha256", "export_identity")}
    source_identity["images"] = [image.metadata() for image in images]
    prepared = {"programme_routing_version": VERSION, "category": category, "profile": profile,
        **{k: profile[k] for k in ("routing_version", "prompt_version", "policy_version")},
        "source_identity": source_identity, "source": deepcopy(source), "units": units,
        "fragment_provenance": fragment_provenance, "request": request,
        "request_sha256": digest(request), "preflight": preflight,
        "settings": {"endpoint": legacy.JEV_ENDPOINT, "timeout_seconds": 120,
                     "max_attempts": 1, "semantic_retries": 0, "fallbacks": []},
        "preparation_seconds": time.perf_counter() - started}
    prepared["prepared_sha256"] = _preparation_hash(prepared)
    return prepared


def _preparation_hash(prepared):
    return digest({k: v for k, v in prepared.items() if k not in {"prepared_sha256", "preparation_seconds"}})


@frozen_verification
def verify_prepared(prepared):
    if (prepared.get("programme_routing_version") != VERSION
            or prepared.get("prepared_sha256") != _preparation_hash(prepared)
            or prepared.get("request_sha256") != digest(prepared["request"])):
        raise ValueError("Frozen routing preparation/request changed")
    source = prepared["source"]
    # Bytes, as load_source reads them: text mode turns a lone carriage return in the paper's own text
    # into a newline, and the check then mistakes it for a changed source (50-paper batch, 2026-11-04).
    markdown = Path(source["report_dir"], "document.md").read_bytes().decode("utf-8")
    images = load_images(markdown, set(ANCHOR.findall(markdown)), source)
    fresh = prepare_routing(markdown, source, images, category=prepared["category"], profile=prepared["profile"])
    if fresh["prepared_sha256"] != prepared["prepared_sha256"]:
        raise ValueError("Frozen routing source/provenance/policy changed")


def _seal(record):
    record["record_sha256"] = digest({k: v for k, v in record.items() if k != "record_sha256"})
    return record


@frozen_verification
def _verify_record(prepared, record):
    if (record.get("version") != SCORES_VERSION or record.get("status") != "completed"
            or record.get("record_sha256") != digest({k: v for k, v in record.items() if k != "record_sha256"})
            or record.get("prepared_sha256") != prepared["prepared_sha256"]
            or record.get("request_sha256") != prepared["request_sha256"]
            or record.get("source_identity") != prepared["source_identity"]
            or record.get("response_sha256") != digest(record.get("response"))):
        raise ValueError("Invalid, stale or incomplete frozen Jev score record")
    scores = legacy.validate_scores(record["response"], [u["id"] for u in prepared["units"]])
    if scores != record.get("scores"):
        raise ValueError("Saved probabilities differ from original Jev response")
    return scores


@frozen_verification
def load_scores(prepared, directory):
    """Read a prior acquisition with its original costs; callers count it once."""
    verify_prepared(prepared)
    directory = Path(directory)
    record = _read(directory / "scores.json")
    _verify_record(prepared, record)
    saved_preparation = _read(directory / "preparation.json")
    if (_preparation_hash(saved_preparation) != prepared["prepared_sha256"]
            or saved_preparation.get("prepared_sha256") != prepared["prepared_sha256"]):
        raise ValueError("Saved routing preparation differs from frozen source")
    if _read(directory / "request.json") != prepared["request"]:
        raise ValueError("Saved Jev request differs from preparation")
    if _read(directory / "response.json") != record["response"]:
        raise ValueError("Saved Jev response differs from score record")
    if (directory / "response.raw.txt").exists() and _read(directory / "response.raw.txt") != record["response"]:
        raise ValueError("Saved raw Jev response differs from parsed response")
    attempts = record.get("attempts")
    if not isinstance(attempts, list) or len(attempts) > 1 or record.get("cost") != summarize_costs(attempts):
        raise ValueError("Saved classification attempt/cost totals differ")
    if attempts:
        attempt = attempts[0]
        raw = record["response"]
        if (attempt != _read(directory / "attempt.json") or attempt.get("status") != "completed"
                or attempt.get("requested_model") != prepared["request"]["model"]
                or attempt.get("request_sha256") != prepared["request_sha256"]
                or attempt.get("usage") != raw.get("usage")
                or attempt.get("returned_model") != raw.get("model")
                or attempt.get("provider_metadata") != raw.get("providerMetadata")):
            raise ValueError("Saved classification attempt differs from received response")
        pricing = _read(directory / "pricing.json") if (directory / "pricing.json").exists() else None
        expected_cost = estimate_jev_cost(raw, pricing) if pricing is not None else None
        if attempt.get("cost_estimate") != expected_cost:
            raise ValueError("Saved classification cost differs from frozen price snapshot")
    return record


@frozen_verification
def _import(prepared, directory):
    directory = Path(directory)
    if (directory / "scores.json").exists():
        prior = load_scores(prepared, directory)
        files = {p.name: file_hash(p) for p in directory.iterdir() if p.is_file()}
        return prior["response"], {"origin_directory": str(directory.resolve()), "files": files,
            "historical_cost": prior["cost"], "historical_attempts": len(prior["attempts"]),
            "historical_api_seconds": prior["timing"]["api_seconds"]}
    # Validate every legacy execution artifact and reproduce its original packet
    # with the original policy before accepting its threshold-independent scores.
    from pipeline.routing_cache import _validate_artifacts
    saved = _read(directory / "preparation.json")
    if (saved.get("request") != prepared["request"] or saved.get("source_identity") != prepared["source_identity"]
            or saved.get("category") != prepared["category"]
            or saved.get("units") != prepared["units"]):
        raise ValueError("Historical classification is incompatible with current verified source/request")
    verified = _validate_artifacts(saved, directory)
    prior = verified["original_result"]
    return _read(directory / "response.json"), {"origin_directory": str(directory.resolve()),
        "files": verified["files"], "historical_cost": prior["cost"],
        "historical_attempts": len(prior["attempts"]), "historical_api_seconds": prior["timing"]["api_seconds"]}


def response_quota_code(raw):
    error = raw.get("error") if isinstance(raw, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, str) and code in QUOTA_CODES else None


def acquire_scores(prepared, directory, *, live=False, client=None, pricing=None, import_directory=None):
    """Acquire scores once, independently of threshold. No retries or fallback."""
    directory = Path(directory)
    if directory.exists() and any(directory.iterdir()):
        raise FileExistsError("Score acquisition already started; do not automatically repeat")
    verify_prepared(prepared)
    imported = _import(prepared, import_directory) if import_directory is not None else None
    # mkdir without exist_ok closes the concurrent acquisition race.
    directory.mkdir(parents=True, exist_ok=False)
    atomic_json(directory / "preparation.json", prepared)
    atomic_json(directory / "request.json", prepared["request"])
    if pricing is not None:
        atomic_json(directory / "pricing.json", pricing)
    started = time.perf_counter()
    record = {"version": SCORES_VERSION, "status": "prepared", "category": prepared["category"],
        "prepared_sha256": prepared["prepared_sha256"], "request_sha256": prepared["request_sha256"],
        "source_identity": deepcopy(prepared["source_identity"]), "scores": None,
        "response": None, "response_sha256": None, "attempts": [],
        "provenance": {"historical_cost_in_current_total": False}, "timing": {"api_seconds": 0.0}}
    raw = None
    try:
        if imported:
            raw, provenance = imported
            record["provenance"].update(provenance)
            record["provenance"]["mode"] = "imported"
        elif client is not None or live:
            if client is None:
                if not os.environ.get("AI_GATEWAY_API_KEY"):
                    raise CredentialError("AI_GATEWAY_API_KEY is absent from this process")
                client = legacy.JevClient()
            attempt = {"attempt": 1, "requested_model": legacy.JEV_MODEL, "status": "started",
                "request_sha256": prepared["request_sha256"], "duration_s": None, "cost_estimate": None}
            record["attempts"].append(attempt)
            atomic_json(directory / "attempt.json", attempt)
            api_start = time.perf_counter()
            try:
                raw = client.evaluate(deepcopy(prepared["request"]), timeout=120)
            finally:
                record["timing"]["api_seconds"] = attempt["duration_s"] = time.perf_counter() - api_start
                text = getattr(client, "last_response_text", None)
                attempt["http_status"] = getattr(client, "last_http_status", None)
                if text is not None:
                    try:
                        parsed = legacy.strict_json(text)
                    except ValueError:
                        if attempt.get("http_status") not in (None, 200):
                            parsed = None
                        else:
                            atomic_text(directory / "response.raw.txt", legacy._redact(text))
                            raise
                    if attempt["http_status"] not in (None, 200) or response_quota_code(parsed):
                        attempt["provider_code"] = response_quota_code(parsed)
                        atomic_json(directory / "attempt.json", attempt)
                    atomic_text(directory / "response.raw.txt", legacy._redact(text))
                    if raw is not None and parsed != raw:
                        raise ValueError("Raw and parsed Jev response differ")
                    if raw is None:
                        raw = parsed
                if isinstance(raw, dict):
                    attempt["provider_code"] = response_quota_code(raw)
                    atomic_json(directory / "response.json", raw)
                    attempt.update(usage=raw.get("usage"), returned_model=raw.get("model"),
                                   provider_metadata=raw.get("providerMetadata"))
                    if pricing is not None:
                        attempt["cost_estimate"] = estimate_jev_cost(raw, pricing)
            record["provenance"]["mode"] = "fresh"
        if raw is not None:
            atomic_json(directory / "response.json", raw)
            record["scores"] = legacy.validate_scores(raw, [u["id"] for u in prepared["units"]])
            record["status"] = "completed"
            if record["attempts"]:
                record["attempts"][0]["status"] = "completed"
    except Exception as exc:
        record["status"] = "failed"
        record["failure"] = {"type": type(exc).__name__}
        record["fatal_stop_reason"] = stop_reason_for(exc)
        if record["attempts"]:
            code = getattr(exc, "code", None)
            record["attempts"][0].update(provider_code=code if code in QUOTA_CODES else record["attempts"][0].get("provider_code"),
                http_status=getattr(exc, "status_code", None) or record["attempts"][0].get("http_status"))
        if record["attempts"]:
            record["attempts"][0].update(status="failed", failure=record["failure"])
        record["fatal_stop_reason"] = routing_stop_reason(record)
        atomic_json(directory / "failure.json", record["failure"])
    record["response"] = raw
    record["response_sha256"] = digest(raw) if raw is not None else None
    record["cost"] = summarize_costs(record["attempts"])
    record["current_classification_attempts"] = len(record["attempts"])
    record["current_classification_cost_usd"] = record["cost"]["estimated_cost_usd"] if record["attempts"] else 0.0
    record["timing"]["acquisition_seconds"] = time.perf_counter() - started
    if record["attempts"]:
        atomic_json(directory / "attempt.json", record["attempts"][0])
    _seal(record)
    atomic_json(directory / "scores.json", record)
    return record


def routing_stop_reason(record):
    """Classify saved Jev evidence against Jev's model, independently of extraction."""
    from pipeline.runtime_policy import STOP_REASONS
    if record.get("fatal_stop_reason") in STOP_REASONS:
        return record["fatal_stop_reason"]
    attempts = record.get("attempts", [])
    if any(a.get("returned_model") not in (None, legacy.JEV_MODEL) for a in attempts):
        return "model_configuration_conflict"
    reason = stop_reason_for(attempts=attempts, model=legacy.JEV_MODEL)
    if reason:
        return reason
    failure_type = (record.get("failure") or {}).get("type") or record.get("error_type")
    return {"CredentialError": "authentication_or_configuration_error",
            "FrozenIntegrityError": "frozen_integrity_error"}.get(failure_type)


def _safeguards(unit, index, prepared, indexed):
    policy = prepared["profile"]["safeguard_policy"]
    if policy != "tables_methods_results":
        return legacy._safeguard_reasons(unit, index, policy, indexed)
    reasons = []
    if index == 0:
        reasons.append("export_preamble")
    if 1 in unit["pages"]:
        reasons.append("verified_first_page")
    if not unit["bibliography"] and (unit["method_section"] or any(
            re.search(r"\b(?:methods?|results?|outcomes?|interventions?|procedures?)\b", indexed[h]["section"], re.I)
            for h in unit["heading_ids"])):
        reasons.append("methods_results_source_section")
    if legacy.TABLE_CONTENT.search(unit["text"]):
        reasons.append("whole_table")
    if unit["image_anchors"]:
        reasons.append("verified_figure")
    return reasons


def lean_selection(prepared, scores, threshold, *, first_page=False, figures=False):
    """Blocks scored at or above threshold (plus pinned page-1 or figure blocks), closed over headings and source links."""
    units = prepared["units"]
    indexed = {u["id"]: u for u in units}
    owners = {a: u["id"] for u in units for a in u["anchors"]}
    reasons = {}
    for i, unit in enumerate(units):
        if scores[unit["id"]] >= threshold:
            reasons[unit["id"]] = ["jev_threshold"]
        elif first_page and (i == 0 or 1 in unit["pages"]):
            reasons[unit["id"]] = ["first_page"]
        elif figures and unit["image_anchors"]:
            reasons[unit["id"]] = ["verified_figure"]
    pending = list(reasons)
    while pending:
        block_id = pending.pop()
        unit = indexed[block_id]
        for heading in unit["heading_ids"]:
            if heading != block_id and heading not in reasons:
                reasons[heading] = ["containing_heading:" + block_id]
                pending.append(heading)
        for anchor in unit["source_links"]:
            target = owners.get(anchor)
            if target is None:
                raise ValueError("Unresolved explicit source link")
            if target not in reasons:
                reasons[target] = ["source_link:" + block_id]
                pending.append(target)
    return {u["id"]: reasons[u["id"]] for u in units if u["id"] in reasons}


def lean_policy(category):
    return {"version": PACKET_POLICY_VERSION, "mode": "jev_only",
            "threshold": LEAN_THRESHOLDS.get(category, LEAN_DEFAULT_THRESHOLD),
            "first_page": category in LEAN_FIRST_PAGE, "figures": category in LEAN_FIGURES,
            "fallback_threshold": FALLBACK_THRESHOLD, "minimum_bytes": LEAN_MINIMUM_BYTES}


def select_lean_packet(prepared, scores_record, policy=None):
    """Production lean selection; falls back to the safeguarded packet when nothing substantial clears the threshold.

    A packet whose Jev-selected blocks total fewer than ``minimum_bytes`` (a heading or two) cannot
    establish a measure's absence, so it takes the safeguarded selection like an empty one; a
    pinned first page or figure keeps the lean packet as before.
    """
    policy = lean_policy(prepared["category"]) if policy is None else policy
    verify_prepared(prepared)
    scores = _verify_record(prepared, scores_record)
    started = time.perf_counter()
    units = prepared["units"]
    indexed = {u["id"]: u for u in units}
    reasons = lean_selection(prepared, scores, policy["threshold"], first_page=policy["first_page"],
                             figures=policy.get("figures", False))
    jev_bytes = sum(indexed[i]["bytes"] for i, why in reasons.items() if "jev_threshold" in why)
    pinned = any(r in ("first_page", "verified_figure") for why in reasons.values() for r in why)
    if not reasons or (not pinned and jev_bytes < policy.get("minimum_bytes", 0)):
        result = select_packet(prepared, scores_record, policy["fallback_threshold"])
        result["packet_policy"] = {**policy, "mode": "fallback_safeguards"}
        return result
    selected = list(reasons)
    packet = assemble_packet(units, selected)
    jev_ids = [i for i in selected if "jev_threshold" in reasons[i]]
    added = [i for i in selected if i not in jev_ids]
    packet.update(routing_method="jev_only", context_scope="selected_sections", jev_selected_ids=jev_ids,
        safeguard_added_ids=added, jev_selected_bytes=sum(indexed[i]["bytes"] for i in jev_ids),
        safeguard_added_bytes=sum(indexed[i]["bytes"] for i in added))
    decisions = [{"id": u["id"], "anchors": u["anchors"], "pages": u["pages"], "sha256": u["sha256"],
        "probability": scores[u["id"]], "status": "scored",
        "disposition": "retain" if u["id"] in reasons else "exclude", "reasons": reasons.get(u["id"], [])} for u in units]
    return {"status": "completed", "programme_routing_version": VERSION,
        "routing_version": prepared["routing_version"], "policy_version": prepared["policy_version"],
        "category": prepared["category"], "threshold": policy["threshold"], "packet_policy": policy,
        "source_identity": deepcopy(prepared["source_identity"]), "prepared_sha256": prepared["prepared_sha256"],
        "request_sha256": prepared["request_sha256"], "scores_record_sha256": scores_record["record_sha256"],
        "packet": packet, "packet_sha256": digest(packet), "decisions": decisions,
        "attempts": [], "cost": summarize_costs([]), "current_classification_attempts": 0,
        "current_classification_cost_usd": 0.0,
        "provenance": {"classification_cost_accounted_separately": True, "historical_cost_in_current_total": False},
        "timing": {"api_seconds": 0.0, "packet_assembly_seconds": time.perf_counter() - started}}


def select_packet(prepared, scores_record, threshold=.20):
    """Pure selection; all returned attempts/costs describe zero new Jev work."""
    if type(threshold) not in (int, float) or not math.isfinite(threshold) or not MIN_THRESHOLD <= threshold <= MAX_THRESHOLD:
        raise ValueError("Programme threshold must be between .20 and .80 inclusive")
    verify_prepared(prepared)
    scores = _verify_record(prepared, scores_record)
    started = time.perf_counter()
    units = prepared["units"]
    owners = {a: u["id"] for u in units for a in u["anchors"]}
    indexed = {u["id"]: u for u in units}
    reasons = {u["id"]: [] for u in units}
    def add(block_id, reason):
        if block_id not in indexed:
            raise ValueError("Unknown context block")
        if reason not in reasons[block_id]:
            reasons[block_id].append(reason)
    for i, unit in enumerate(units):
        if scores[unit["id"]] >= threshold:
            add(unit["id"], "jev_threshold")
        for reason in _safeguards(unit, i, prepared, indexed):
            add(unit["id"], reason)
    seeds = {block_id for block_id, values in reasons.items() if values}
    for i, unit in enumerate(units):
        if unit["id"] in seeds:
            for neighbor in (i - 1, i + 1):
                if 0 <= neighbor < len(units) and units[neighbor]["heading_instance"] == unit["heading_instance"]:
                    add(units[neighbor]["id"], "immediate_neighbor:" + unit["id"])
    pending, processed = [k for k, v in reasons.items() if v], set()
    while pending:
        block_id = pending.pop()
        if block_id in processed:
            continue
        processed.add(block_id)
        unit = indexed[block_id]
        for heading in unit["heading_ids"]:
            if heading != block_id:
                add(heading, "containing_heading:" + block_id)
                pending.append(heading)
        for anchor in unit["source_links"]:
            target = owners.get(anchor)
            if target is None:
                raise ValueError("Unresolved explicit source link")
            add(target, "source_link:" + block_id)
            pending.append(target)
    selected = [u["id"] for u in units if reasons[u["id"]]]
    packet = assemble_packet(units, selected)
    required = {u["id"] for i, u in enumerate(units) if _safeguards(u, i, prepared, indexed)}
    if not required <= set(selected):
        raise ValueError("Routing omitted a required safeguard")
    jev_ids = [u["id"] for u in units if "jev_threshold" in reasons[u["id"]]]
    added = [i for i in selected if i not in jev_ids]
    packet.update(routing_method="jev", context_scope="selected_sections", jev_selected_ids=jev_ids,
        safeguard_added_ids=added, jev_selected_bytes=sum(indexed[i]["bytes"] for i in jev_ids),
        safeguard_added_bytes=sum(indexed[i]["bytes"] for i in added))
    decisions = [{"id": u["id"], "anchors": u["anchors"], "pages": u["pages"], "sha256": u["sha256"],
        "probability": scores[u["id"]], "status": "scored",
        "disposition": "retain" if reasons[u["id"]] else "exclude", "reasons": reasons[u["id"]]} for u in units]
    return {"status": "completed", "programme_routing_version": VERSION,
        "routing_version": prepared["routing_version"], "policy_version": prepared["policy_version"],
        "category": prepared["category"], "threshold": threshold,
        "source_identity": deepcopy(prepared["source_identity"]), "prepared_sha256": prepared["prepared_sha256"],
        "request_sha256": prepared["request_sha256"], "scores_record_sha256": scores_record["record_sha256"],
        "packet": packet, "packet_sha256": digest(packet), "decisions": decisions,
        "attempts": [], "cost": summarize_costs([]), "current_classification_attempts": 0,
        "current_classification_cost_usd": 0.0,
        "provenance": {"classification_cost_accounted_separately": True, "historical_cost_in_current_total": False},
        "timing": {"api_seconds": 0.0, "packet_assembly_seconds": time.perf_counter() - started}}
