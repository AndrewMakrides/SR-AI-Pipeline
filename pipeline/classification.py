"""One-request Jev category routing with frozen, source-preserving policies.

This module never reads reference workbooks, previous model outputs, or manual
review annotations. Relevance is not extraction correctness or evidence coverage.
"""
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import ssl
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import certifi

from pipeline.extraction_images import IMAGE_LINK
from pipeline.extraction_sections import ANCHOR, assemble_packet, split_sections
from pipeline.storage import atomic_json, atomic_text, digest, file_hash
from prompts.jev_prompts import ROUTING_PROFILES as _ALL_ROUTING_PROFILES, relevance_question

from pipeline.production_profile import JEV_MODEL  # noqa: E402
JEV_ENDPOINT = "https://ai-gateway.vercel.sh/v1/evaluate"
JEV_TIMEOUT_SECONDS = 120
# The original four categories, whose regex safeguards below are their safeguard policy.
ROUTING_PROFILES = {category: dict(profile) for category, profile in _ALL_ROUTING_PROFILES.items()
                    if profile["safeguard_policy"] == category}
THRESHOLD = 0.20
REQUEST_CONTEXT_LIMIT = 64000
QUESTION_CONTEXT_LIMIT = 32000
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
HEADINGS = re.compile(r"^(#{1,6})\s+(.+)$", re.M)
BIBLIOGRAPHY = re.compile(r"^(?:references|bibliography)\s*$", re.I)
METHODS = re.compile(r"^(?:methods|materials\s+and\s+methods|study\s+design|setting|ethics)(?:\s*[:—–-].*)?$", re.I)
AFFILIATION = re.compile(r"\b(?:department|school|faculty|university|hospital|correspondence)\b", re.I)
SOURCE_LINK = re.compile(r"\]\(#(source-[^)]+)\)")
PARTICIPANT_SECTIONS = re.compile(
    r"\b(?:abstract|methods?|materials|recruitment|recruiting|eligibility|participants?|patients?|"
    r"inclusion|exclusion|baseline|demograph\w*|results?|sample|sampling|study\s+population|enrolment|enrollment|"
    r"follow[ -]?up|retention|attrition|flow|limitations?|weak(?:ness(?:es)?)?)\b", re.I)
PARTICIPANT_CONTEXT = re.compile(
    r"\b(?:baseline|follow[ -]?up|time[ -]?points?|data\s+collection|"
    r"complete(?:d)?\s+data\s*sets?|specimens?|analysis\s+samples?|analysed\s+samples?|"
    r"analyzed\s+samples?)\b", re.I)
GROUP_SECTIONS = re.compile(
    r"\b(?:abstract|methods?|materials|recruitment|recruiting|eligibility|participants?|patients?|"
    r"inclusion|exclusion|baseline|demograph\w*|characteristics|study\s+population|"
    r"enrolment|enrollment|randomi[sz]ation|allocation|flow|footnotes?|notes?)\b", re.I)
GROUP_CONTEXT = re.compile(
    r"\b(?:arms?|groups?|participants?|patients?|subjects?|sample\s+sizes?|"
    r"enroll?\w*|randomi[sz]\w*|allocat\w*|baseline|analy[sz]ed|completers?|"
    r"age[sd]?|demograph\w*|sex|gender|female|male|women|men|"
    r"prior|previous|experience|meditat\w*|mindful\w*|practice|classes|"
    r"eligibility|inclusion|exclusion|criteria)\b|\bn\s*[=:]\s*\d", re.I)
TABLE_CONTENT = re.compile(r"<table\b|<!--\s*logical_table=|^\|[^\n]*\|", re.I | re.M)


def _routing_profile(category):
    if not isinstance(category, str) or category not in ROUTING_PROFILES:
        raise ValueError("Unknown Jev routing category")
    return ROUTING_PROFILES[category]


def strict_json(text):
    """Keep duplicate answer IDs detectable instead of silently taking the last."""
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError(f"Duplicate JSON key: {key}")
            value[key] = item
        return value
    def invalid(value):
        raise ValueError(f"Nonfinite JSON number: {value}")
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid)


def _redact(text):
    key = os.environ.get("AI_GATEWAY_API_KEY")
    return text.replace(key, "[REDACTED]") if key else text


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirect refused", headers, fp)


class JevClient:
    """Native Gateway decision endpoint; exactly one HTTPS attempt, no retries."""
    def __init__(self):
        self.last_response_text = None
        self.last_http_status = None

    def evaluate(self, request, *, timeout=JEV_TIMEOUT_SECONDS):
        if request.get("model") != JEV_MODEL:
            raise ValueError("Jev model must remain pinned")
        key = os.environ.get("AI_GATEWAY_API_KEY")
        if not key:
            raise ValueError("AI_GATEWAY_API_KEY is absent from this process")
        self.last_response_text = None
        self.last_http_status = None
        opener = build_opener(_NoRedirect(), HTTPSHandler(
            context=ssl.create_default_context(cafile=certifi.where())))
        call = Request(JEV_ENDPOINT, data=_json_bytes(request), method="POST",
                       headers={"Authorization": "Bearer " + key,
                                "Content-Type": "application/json"})
        try:
            response = opener.open(call, timeout=timeout)
        except HTTPError as exc:
            self.last_http_status = exc.code
            self.last_response_text = _redact(exc.read(MAX_RESPONSE_BYTES).decode("utf-8", errors="replace"))
            raise RuntimeError(f"Jev HTTP {exc.code}; no retry performed") from None
        with response:
            self.last_http_status = response.status
            data = response.read(MAX_RESPONSE_BYTES + 1)
            self.last_response_text = _redact(data.decode("utf-8", errors="replace"))
            if len(data) > MAX_RESPONSE_BYTES:
                raise ValueError("Jev response exceeds byte limit")
            return strict_json(data.decode("utf-8"))


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _anchor(key):
    return "source-" + hashlib.sha256(key.encode()).hexdigest()[:20]


def _verified_manifest(markdown, source, images):
    report = Path(source["report_dir"])
    manifest_path = report / "document.manifest.json"
    if file_hash(manifest_path) != source["manifest_sha256"]:
        raise ValueError("Routing manifest changed after source loading")
    manifest = strict_json(manifest_path.read_text())
    if digest(manifest["identity"]) != manifest["identity_hash"] or manifest["identity_hash"] != source["export_identity"]:
        raise ValueError("Routing export identity mismatch")
    if manifest["identity"].get("doc_id") != source["doc_id"] or manifest["identity"].get("parse_id") != source["parse_id"]:
        raise ValueError("Routing PDF/parse identity mismatch")
    raw_hash = hashlib.sha256(markdown.encode()).hexdigest()
    if raw_hash != source["markdown_sha256"] or manifest["artifacts"]["document.md"] != raw_hash:
        raise ValueError("Routing Markdown does not match verified source")
    if file_hash(report / "document.md") != raw_hash or file_hash(Path(source["source_pdf"])) != source["doc_id"]:
        raise ValueError("Routing source files changed")
    seen = set()
    for image in images:
        if image.anchor in seen:
            raise ValueError("Duplicate verified figure")
        seen.add(image.anchor)
        path = (report / image.path).resolve()
        if path.parent != (report / "figures").resolve() or file_hash(path) != image.sha256:
            raise ValueError("Routing figure changed or escaped export")
    return manifest


def _units_with_provenance(markdown, manifest, images):
    units = split_sections(markdown)
    pages, pictures = {}, {}
    for item in manifest["coverage"]["items"]:
        if "source_id" not in item:
            continue
        page = item.get("page")
        if type(page) is not int or page < 1:
            raise ValueError("Invalid manifest page provenance")
        anchor = _anchor(str(page) + item["source_id"])
        pages.setdefault(anchor, set()).add(page)
        if item["source_id"].startswith("#/pictures/"):
            pictures[anchor] = page
    fragments = {_anchor(fragment) for fragment in manifest["coverage"].get("fragments", [])}
    owners, stack = {}, []
    for unit in units:
        for anchor in unit["anchors"]:
            if anchor in owners:
                raise ValueError("Duplicate source anchor")
            if anchor not in pages and anchor not in fragments:
                raise ValueError("Source anchor has no verified provenance")
            owners[anchor] = unit["id"]
        unit["pages"] = sorted({p for a in unit["anchors"] for p in pages.get(a, ())})
        if unit["anchors"] and not unit["pages"]:
            raise ValueError("Source block lacks verified page provenance")
        for match in HEADINGS.finditer(unit["text"]):
            level, title = len(match[1]), match[2].strip()
            stack = [heading for heading in stack if heading["level"] < level]
            stack.append({"id": unit["id"], "level": level, "title": title})
        unit["heading_ids"] = list(dict.fromkeys(h["id"] for h in stack))
        unit["heading_instance"] = stack[-1]["id"] if stack else "preamble"
        unit["bibliography"] = any(BIBLIOGRAPHY.fullmatch(h["title"]) for h in stack)
        unit["method_section"] = any(METHODS.fullmatch(h["title"]) for h in stack)
        unit["source_links"] = SOURCE_LINK.findall(unit["text"])
    for unit in units:
        if set(unit["source_links"]) - owners.keys():
            raise ValueError("Source link targets an unavailable anchor")
    image_by_anchor = {image.anchor: image for image in images}
    linked = []
    for unit in units:
        unit["image_anchors"] = []
        for match in IMAGE_LINK.finditer(unit["text"]):
            preceding = list(ANCHOR.finditer(unit["text"], 0, match.start()))
            anchor = preceding[-1][1] if preceding else None
            path = match[1] or match[2]
            image = image_by_anchor.get(anchor)
            if image is None or anchor not in pictures or image.path != path or image.page != pictures[anchor]:
                raise ValueError("Source image lacks matching verified pixels/provenance")
            linked.append(anchor)
            unit["image_anchors"].append(anchor)
    if len(linked) != len(set(linked)) or set(linked) != set(image_by_anchor):
        raise ValueError("Verified figures and source image links differ")
    return units


def request_preflight(request):
    """Conservative byte-based upper bounds, not billable token estimates.

    UTF-8 byte lengths bound byte-tokenized source text; framing reserves cover
    unseen provider serialization. No truncation, fan-out or long-context mode.
    """
    state_bytes = len(_json_bytes(request["state"]))
    questions = request["questions"]
    request_bound = len(_json_bytes(request)) + 4096
    question_bound = state_bytes + max((len(_json_bytes(q)) for q in questions.values()), default=0) + 1024
    result = {"method": "utf8-byte-upper-bound-plus-framing-reserve-v1",
              "request_token_upper_bound": request_bound, "request_limit": REQUEST_CONTEXT_LIMIT,
              "per_question_token_upper_bound": question_bound, "per_question_limit": QUESTION_CONTEXT_LIMIT,
              "question_count": len(questions), "request_bytes": len(_json_bytes(request)),
              "not_a_billing_estimate": True}
    if not questions or request_bound > REQUEST_CONTEXT_LIMIT or question_bound > QUESTION_CONTEXT_LIMIT:
        raise ValueError("Jev payload exceeds fixed request/per-question context bound")
    return result


def prepare_routing(markdown, source, images, *, category="study_characteristics"):
    """Verify complete source and prepare one batch offline; never call a model."""
    started = time.monotonic()
    profile = _routing_profile(category)
    manifest = _verified_manifest(markdown, source, images)
    units = _units_with_provenance(markdown, manifest, images)
    request = {"model": JEV_MODEL,
               "state": {"category_definition": profile["definition"],
                         "blocks": [{"id": u["id"], "text": u["text"]} for u in units]},
               "questions": {u["id"]: relevance_question(u["id"]) for u in units}}
    preflight = request_preflight(request)
    source_identity = {key: source[key] for key in (
        "doc_id", "parse_id", "markdown_sha256", "manifest_sha256", "export_identity")}
    source_identity["images"] = [image.metadata() for image in images]
    prepared = {"routing_version": profile["routing_version"], "prompt_version": profile["prompt_version"],
                "policy_version": profile["policy_version"], "category": category,
                "source_identity": source_identity, "source": deepcopy(source),
                "request": request, "request_sha256": digest(request), "units": units,
                "preflight": preflight, "threshold": THRESHOLD,
                "settings": {"endpoint": JEV_ENDPOINT, "timeout_seconds": JEV_TIMEOUT_SECONDS,
                             "max_attempts": 1, "semantic_retries": 0, "fallbacks": []},
                "preparation_seconds": time.monotonic() - started}
    prepared["prepared_sha256"] = digest({k: v for k, v in prepared.items() if k != "preparation_seconds"})
    return prepared


def _check_prepared(prepared):
    profile = _routing_profile(prepared.get("category"))
    if digest({k: v for k, v in prepared.items() if k not in {"prepared_sha256", "preparation_seconds"}}) != prepared["prepared_sha256"]:
        raise ValueError("Frozen routing preparation changed")
    if digest(prepared["request"]) != prepared["request_sha256"]:
        raise ValueError("Frozen Jev request changed")
    if (prepared["request"]["model"] != JEV_MODEL or prepared["threshold"] != THRESHOLD
            or prepared["policy_version"] != profile["policy_version"]
            or prepared["routing_version"] != profile["routing_version"]
            or prepared["prompt_version"] != profile["prompt_version"]
            or prepared["request"]["state"]["category_definition"] != profile["definition"]):
        raise ValueError("Routing configuration differs from frozen policy")
    request_preflight(prepared["request"])
    source = prepared["source"]
    report = Path(source["report_dir"])
    for path, expected in ((report / "document.md", source["markdown_sha256"]),
                           (report / "document.manifest.json", source["manifest_sha256"]),
                           (Path(source["source_pdf"]), source["doc_id"])):
        if file_hash(path) != expected:
            raise ValueError("Frozen routing source changed")
    for image in prepared["source_identity"]["images"]:
        if file_hash(report / image["path"]) != image["sha256"]:
            raise ValueError("Frozen routing figure changed")


def validate_scores(raw, expected_ids):
    if not isinstance(raw, dict) or raw.get("model") != JEV_MODEL:
        raise ValueError("Missing or incompatible returned Jev model")
    answers = raw.get("answers")
    if not isinstance(answers, dict) or set(answers) != set(expected_ids):
        raise ValueError("Jev answers are missing, unexpected, or incomplete")
    scores = {}
    for block_id in expected_ids:
        answer = answers[block_id]
        if not isinstance(answer, dict) or answer.get("type") != "boolean":
            raise ValueError("Invalid Jev answer type")
        value = answer.get("probability")
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError("Invalid Jev probability")
        scores[block_id] = float(value)
    return scores


def _safeguard_reasons(unit, index, category, indexed):
    """Category policy only; it never reads expected answers or review anchors."""
    reasons = []
    if index == 0:
        reasons.append("export_preamble")
    if 1 in unit["pages"]:
        reasons.append("verified_first_page")
    if category == "study_characteristics":
        if not unit["bibliography"] and AFFILIATION.search(unit["text"]):
            reasons.append("affiliation_or_correspondence")
        if not unit["bibliography"] and unit["method_section"]:
            reasons.append("methods_design_setting_ethics_section")
    elif category == "participant_characteristics":
        heading_texts = [re.sub(r"[^\w\s]", " ", match[2]) for heading_id in unit["heading_ids"]
                         for match in HEADINGS.finditer(indexed[heading_id]["text"])]
        if not unit["bibliography"] and any(PARTICIPANT_SECTIONS.search(title) for title in heading_texts):
            reasons.append("participant_source_section")
        if not unit["bibliography"] and PARTICIPANT_CONTEXT.search(unit["text"]):
            reasons.append("participant_sample_timepoint_context")
        if TABLE_CONTENT.search(unit["text"]):
            reasons.append("whole_table")
    else:
        heading_texts = [re.sub(r"[^\w\s]", " ", match[2]) for heading_id in unit["heading_ids"]
                         for match in HEADINGS.finditer(indexed[heading_id]["text"])]
        if not unit["bibliography"] and any(GROUP_SECTIONS.search(title) for title in heading_texts):
            reasons.append("group_source_section")
        if not unit["bibliography"] and GROUP_CONTEXT.search(unit["text"]):
            reasons.append("group_demographic_or_arm_context")
        if TABLE_CONTENT.search(unit["text"]):
            reasons.append("whole_table")
    if unit["image_anchors"]:
        reasons.append("verified_figure")
    return reasons


def select_routed_packet(prepared, scores):
    """Apply frozen safeguards and one-pass neighbors, then heading/link closure."""
    units = prepared["units"]
    category = prepared["category"]
    _routing_profile(category)
    if set(scores) != {u["id"] for u in units}:
        raise ValueError("Incomplete routing scores")
    owners = {a: u["id"] for u in units for a in u["anchors"]}
    indexed = {u["id"]: u for u in units}
    reasons = {u["id"]: [] for u in units}
    def add(block_id, reason):
        if block_id not in indexed:
            raise ValueError("Unknown context block")
        if reason not in reasons[block_id]:
            reasons[block_id].append(reason)
    for i, unit in enumerate(units):
        block_id = unit["id"]
        if scores[block_id] >= THRESHOLD:
            add(block_id, "jev_threshold")
        for reason in _safeguard_reasons(unit, i, category, indexed):
            add(block_id, reason)
    # Freeze seeds before expanding neighbors; no chain across an entire section.
    seeds = {block_id for block_id, values in reasons.items() if values}
    for i, unit in enumerate(units):
        if unit["id"] not in seeds:
            continue
        for neighbor in (i - 1, i + 1):
            if 0 <= neighbor < len(units) and units[neighbor]["heading_instance"] == unit["heading_instance"]:
                add(units[neighbor]["id"], "immediate_neighbor:" + unit["id"])
    # Closing headings and explicit links is recursive; neighbors remain one-pass.
    pending = [block_id for block_id, values in reasons.items() if values]
    processed = set()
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
    required = {u["id"] for i, u in enumerate(units) if _safeguard_reasons(u, i, category, indexed)}
    if not required <= set(selected):
        raise ValueError("Routing omitted a required safeguard")
    jev_ids = [u["id"] for u in units if "jev_threshold" in reasons[u["id"]]]
    added = [block_id for block_id in selected if block_id not in jev_ids]
    packet.update(routing_method="jev", context_scope="selected_sections",
                  jev_selected_ids=jev_ids, safeguard_added_ids=added,
                  jev_selected_bytes=sum(indexed[i]["bytes"] for i in jev_ids),
                  safeguard_added_bytes=sum(indexed[i]["bytes"] for i in added))
    ledger = [{"id": u["id"], "anchors": u["anchors"], "pages": u["pages"],
               "sha256": u["sha256"], "probability": scores[u["id"]],
               "status": "scored", "disposition": "retain" if reasons[u["id"]] else "exclude",
               "reasons": reasons[u["id"]]} for u in units]
    return packet, ledger


def execute_routing(prepared, directory, *, client=None, live=False, pricing=None):
    """Persist one attempt; a failure never becomes a packet or missing value."""
    from pipeline.pricing import estimate_jev_cost, summarize_costs
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "result.json").exists() or (directory / "attempt.json").exists():
        raise ValueError("Routing artifact directory already contains an execution")
    started = time.monotonic()
    result = {"status": "prepared", "routing_version": prepared["routing_version"],
              "category": prepared["category"], "source_identity": prepared["source_identity"],
              "prepared_sha256": prepared["prepared_sha256"], "request_sha256": prepared["request_sha256"],
              "packet": None, "attempts": [], "decisions": [],
              "timing": {"preparation_seconds": prepared["preparation_seconds"], "api_seconds": 0.0,
                         "packet_assembly_seconds": 0.0}}
    atomic_json(directory / "preparation.json", prepared)
    atomic_json(directory / "request.json", prepared["request"])
    if pricing is not None:
        atomic_json(directory / "pricing.json", pricing)
    try:
        _check_prepared(prepared)
        if client is None and not live:
            result["decisions"] = [{"id": u["id"], "status": "unassessed", "probability": None,
                                    "disposition": "unassessed", "reasons": []} for u in prepared["units"]]
        else:
            if client is None:
                if not os.environ.get("AI_GATEWAY_API_KEY"):
                    raise ValueError("AI_GATEWAY_API_KEY is absent from this process")
                client = JevClient()
            attempt = {"attempt": 1, "requested_model": JEV_MODEL, "status": "started",
                       "request_sha256": prepared["request_sha256"], "duration_s": None,
                       "cost_estimate": None}
            result["attempts"].append(attempt)
            atomic_json(directory / "attempt.json", attempt)
            call_start = time.monotonic()
            raw = None
            try:
                raw = client.evaluate(deepcopy(prepared["request"]), timeout=JEV_TIMEOUT_SECONDS)
            finally:
                attempt["duration_s"] = time.monotonic() - call_start
                result["timing"]["api_seconds"] = attempt["duration_s"]
                text = getattr(client, "last_response_text", None)
                if text is not None:
                    atomic_text(directory / "response.raw.txt", _redact(text))
                attempt["http_status"] = getattr(client, "last_http_status", None)
                # Even an invalid semantic response or HTTP error can contain
                # billable usage. Ambiguous/duplicate JSON is never repaired.
                accounting_raw = raw
                if accounting_raw is None and text is not None:
                    try:
                        accounting_raw = strict_json(text)
                    except (ValueError, TypeError):
                        pass
                if isinstance(accounting_raw, dict):
                    atomic_json(directory / "response.json", accounting_raw)
                    attempt["usage"] = accounting_raw.get("usage")
                    attempt["returned_model"] = accounting_raw.get("model")
                    attempt["provider_metadata"] = accounting_raw.get("providerMetadata")
                    if pricing is not None:
                        attempt["cost_estimate"] = estimate_jev_cost(accounting_raw, pricing)
            assembly_start = time.monotonic()
            scores = validate_scores(raw, [u["id"] for u in prepared["units"]])
            packet, decisions = select_routed_packet(prepared, scores)
            result["packet"], result["decisions"] = packet, decisions
            result["timing"]["packet_assembly_seconds"] = time.monotonic() - assembly_start
            atomic_text(directory / "evidence_packet.md", packet["markdown"])
            attempt["status"] = "completed"
            result["status"] = "completed"
    except Exception as exc:
        result["status"] = "failed"
        result["failure"] = {"type": type(exc).__name__, "message": _redact(str(exc))}
        if result["attempts"]:
            result["attempts"][0]["status"] = "failed"
            result["attempts"][0]["failure"] = result["failure"]
        result["decisions"] = [{"id": u["id"], "anchors": u["anchors"], "sha256": u["sha256"],
                                "status": "error", "probability": None,
                                "disposition": "unassessed", "reasons": []} for u in prepared["units"]]
        atomic_json(directory / "failure.json", result["failure"])
    result["cost"] = summarize_costs(result["attempts"])
    result["timing"]["execution_seconds"] = time.monotonic() - started
    if result["attempts"]:
        atomic_json(directory / "attempt.json", result["attempts"][0])
    atomic_json(directory / "decisions.json", result["decisions"])
    atomic_json(directory / "result.json", result)
    return result
