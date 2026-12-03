"""Source loading and the hosted transport shared by the extraction runtimes."""
import hashlib
import json
import math
import random
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path

from pipeline.extraction_validation import filename_study_id
from pipeline.storage import atomic_json, digest, file_hash
from pipeline.pricing import estimate_response_cost
from pipeline.runtime_policy import QUOTA_CODES
from pipeline.validation import validate_input


def _path(value, root):
    value = Path(value)
    return value.resolve() if value.is_absolute() else (root / value).resolve()


def load_source(report_dir, source_pdf, project_root):
    """Read an existing, integrity-checked export; never invoke the parser."""
    report_dir = _path(report_dir, project_root)
    source = validate_input(source_pdf, project_root)
    manifest_path = report_dir / "document.manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    latest = json.loads((report_dir / "latest_run.json").read_text(encoding="utf-8"))
    identity = manifest["identity"]
    if digest(identity) != manifest["identity_hash"]:
        raise ValueError("Document manifest identity hash mismatch")
    doc_id = file_hash(source)
    if identity["doc_id"] != doc_id or latest["doc_id"] != doc_id:
        raise ValueError("Selected PDF and Markdown document identities differ")
    if latest["parse_id"] != identity["parse_id"] or latest["full_document"]["identity"] != manifest["identity_hash"]:
        raise ValueError("Selected report and Markdown parse/export identities differ")
    if latest["parse_status"] != "complete":
        raise ValueError("Extraction requires a complete parse; source quality warnings remain reviewable")
    data = (report_dir / "document.md").read_bytes()
    markdown_hash = hashlib.sha256(data).hexdigest()
    if markdown_hash != manifest["artifacts"]["document.md"]:
        raise ValueError("Full Markdown checksum mismatch")
    markdown = data.decode("utf-8")
    if not markdown.strip():
        raise ValueError("Full Markdown is empty")
    # Validate source anchors against both the text and manifest provenance.
    def anchor(key):
        return "source-" + hashlib.sha256(key.encode()).hexdigest()[:20]
    expected = {anchor(str(item.get("page")) + item["source_id"])
                for item in manifest["coverage"]["items"] if "source_id" in item}
    expected.update(anchor(fragment) for fragment in manifest["coverage"]["fragments"])
    anchors = set(re.findall(r'<a id="([^"]+)"></a>', markdown)) & expected
    if not anchors:
        raise ValueError("No manifest-backed evidence anchors in Markdown")
    metadata = {"doc_id": doc_id, "parse_id": identity["parse_id"], "source_pdf": str(source),
                "report_dir": str(report_dir), "markdown_sha256": markdown_hash,
                "markdown_bytes": len(data), "manifest_sha256": file_hash(manifest_path),
                "export_identity": manifest["identity_hash"], "study_id": filename_study_id(source.name),
                "context_scope": "full_export",
                "warnings": latest.get("warnings", []) + manifest["coverage"].get("warnings", []),
                "preliminary_quality_blockers": latest.get("preliminary_quality_blockers", False)}
    return markdown, anchors, metadata


def _transient(exc):
    from openai import APIConnectionError, APIStatusError
    if getattr(exc, "code", None) in {"insufficient_quota", "credit_balance_exhausted", "billing_hard_limit_reached"}:
        return False
    return isinstance(exc, (APIConnectionError, TimeoutError)) or (
        isinstance(exc, APIStatusError) and (exc.status_code in {408, 409, 429} or exc.status_code >= 500))


def _retry_delay(exc, number, settings):
    headers = getattr(getattr(exc, "response", None), "headers", {})
    hint = headers.get("retry-after")
    delay = None
    if hint is not None:
        try:
            delay = float(hint)
        except ValueError:
            try:
                delay = parsedate_to_datetime(hint).timestamp() - time.time()
            except (ValueError, TypeError, OverflowError):
                pass
    if delay is None or not math.isfinite(delay) or delay < 0:
        delay = min(settings.retry_initial_delay_s * 2 ** number, settings.retry_max_delay_s)
    # Never retry sooner than the server requested. Leave longer waits to a later run.
    if delay > settings.retry_max_delay_s:
        return None
    return min(delay + random.uniform(0, 1), settings.retry_max_delay_s)


_RATE_LIMIT_HEADERS = ("retry-after", "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens",
                       "x-ratelimit-reset-tokens", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
                       "x-ratelimit-reset-requests", "x-ratelimit-limit-project-tokens",
                       "x-ratelimit-remaining-project-tokens", "x-ratelimit-reset-project-tokens")


def _numeric_headers(headers):
    """Rate-limit headers as numbers only; a header value is provider text and never persisted as a string."""
    kept = {}
    for key in _RATE_LIMIT_HEADERS:
        value = headers.get(key) if hasattr(headers, "get") else None
        try:
            kept[key] = float(value) if value is not None and "." in str(value) else int(value)
        except (TypeError, ValueError):
            continue
    return kept


def _served_by(raw):
    """The upstream host that answered a gateway call, as a short name; nothing else from the routing metadata."""
    metadata = raw.get("provider_metadata") or raw.get("providerMetadata") or {}
    routing = (metadata.get("gateway") or {}).get("routing") or {}
    host = routing.get("finalProvider")
    return host if isinstance(host, str) and len(host) <= 64 else None


def _request(client, request, category_dir, settings, log, category, sleep, pricing,
             *, transport_policy=None, attempt_gate=None):
    from pipeline.transport import timeout_phase
    if transport_policy is not None:
        transport_policy.validate()
        if attempt_gate is None or attempt_gate.policy != transport_policy:
            raise ValueError("An explicit transport policy requires its shared attempt gate")
    elif attempt_gate is not None:
        raise ValueError("An attempt gate requires an explicit transport policy")
    timeout = transport_policy.timeout() if transport_policy is not None else settings.timeout_s
    attempts = []
    incomplete_left = getattr(settings, "incomplete_retries", 0)
    number = -1
    while True:
        number += 1
        if attempt_gate is not None or getattr(log, "track_dispatch", False):
            # Persist intent before waiting. Disk I/O after the start permit can
            # reorder calls and defeat spacing. Intent alone is not proof of a call.
            log.emit("extraction_request_intent", category=category, attempt=number + 1,
                     transport_policy=transport_policy.to_dict() if transport_policy else None)
        timing = attempt_gate.begin() if attempt_gate is not None else {}
        started = time.perf_counter()
        try:
            response = client.responses.create(**request, timeout=timeout)
            request_duration = time.perf_counter() - started
            raw = response if isinstance(response, dict) else response.model_dump(mode="json")
            atomic_json(category_dir / f"response-{number + 1}.json", raw)
            cost = estimate_response_cost(raw, pricing, request)
            attempts.append({"attempt": number + 1, "duration_s": time.perf_counter()-started,
                             **timing, "request_duration_s": request_duration,
                             "status": "received", "response_id": raw.get("id"),
                             "served_by": _served_by(raw),
                             "returned_model": raw.get("model"), "usage": raw.get("usage"),
                             "returned_temperature": raw.get("temperature"),
                             "requested_reasoning_effort": (request.get("reasoning") or {}).get("effort"),
                             "returned_reasoning": raw.get("reasoning"),
                             "estimated_cost_usd": cost["estimated_cost_usd"],
                             "cost_estimate": cost})
            if (incomplete_left and raw.get("status") == "incomplete"
                    and (raw.get("incomplete_details") or {}).get("reason") == "max_output_tokens"):
                # A runaway is not a transport fault: spend a separate, bounded retry on a fresh attempt.
                # At temperature 0 the same request loops the same way (Alhawatmeh 2024, 2026-10-24:
                # two attempts of 15,998 output tokens, nearly all reasoning), so the retry asks for
                # low reasoning effort; the visible answer is a few hundred tokens either way.
                incomplete_left -= 1
                attempts[-1]["incomplete_retry"] = True
                if isinstance(request.get("reasoning"), dict) and request["reasoning"].get("effort") != "low":
                    request = {**request, "reasoning": {**request["reasoning"], "effort": "low"}}
                    attempts[-1]["retry_reasoning_effort"] = "low"
                atomic_json(category_dir / "attempts.json", attempts)
                log.emit("extraction_incomplete_retry", category=category, attempt=number + 1)
                delay = 0
                continue
            return raw, attempts
        except Exception as exc:
            transport_failures = sum(a["status"] == "transport_error" for a in attempts)
            retry = _transient(exc) and transport_failures < settings.max_retries
            delay = _retry_delay(exc, number, settings) if retry else None
            deferred = retry and delay is None
            retry = retry and not deferred
            headers = getattr(getattr(exc, "response", None), "headers", {})
            code = getattr(exc, "code", None)
            # Do not persist provider exception strings: they may include headers/secrets.
            attempt = {"attempt": number + 1, "duration_s": time.perf_counter()-started,
                       **timing, "request_duration_s": time.perf_counter()-started,
                       "status": "transport_error", "error_type": type(exc).__name__,
                       "timeout_phase": timeout_phase(exc),
                       "http_status": getattr(exc, "status_code", None),
                       "provider_code": code if code in QUOTA_CODES else None, "retry": retry,
                       "retry_delay_s": delay, "deferred": deferred,
                       "rate_limits": _numeric_headers(headers),
                       "usage": None, "estimated_cost_usd": None}
            attempts.append(attempt)
            atomic_json(category_dir / "attempts.json", attempts)
            log.emit("extraction_request_error", category=category, **attempt)
            if not retry:
                raise RuntimeError(f"{type(exc).__name__}: request failed; see attempts.json") from None
        finally:
            if attempt_gate is not None:
                attempt_gate.end()
        sleep(delay)
