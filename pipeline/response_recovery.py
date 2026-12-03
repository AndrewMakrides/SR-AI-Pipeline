"""Offline attempt accounting from saved responses, without model calls.

These recovery helpers retain historical validation and billing behavior while
remaining independent of experiment orchestration and source-review scoring.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
from pipeline.pricing import estimate_response_cost
from pipeline.storage import file_hash


def _read(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _artifact(path):
    return {"path": str(path.resolve()), "sha256": file_hash(path)}


def _attempts(directory, pricing, *, category=None, batch=None):
    """Join attempt metadata and atomically persisted responses without rebilling."""
    existing = _read(directory / "attempts.json", [])
    if not isinstance(existing, list):
        raise ValueError("Persisted attempts must be a list")
    indexed = {}
    for attempt in existing:
        number = attempt.get("attempt") if isinstance(attempt, dict) else None
        if type(number) is not int or number < 1 or number in indexed:
            raise ValueError("Invalid or duplicate persisted attempt number")
        indexed[number] = deepcopy(attempt)
    references = []
    request = _read(directory / "request.json", {})
    for path in sorted(directory.glob("response-*.json")):
        match = re.fullmatch(r"response-(\d+)\.json", path.name)
        if not match:
            continue
        number = int(match[1])
        raw = _read(path)
        references.append(_artifact(path))
        if not isinstance(raw, dict):
            raise ValueError("Persisted response must be an object")
        if number not in indexed:
            cost = estimate_response_cost(raw, pricing, request) if pricing else None
            indexed[number] = {"attempt": number, "status": "received", "duration_s": None,
                "response_id": raw.get("id"), "returned_model": raw.get("model"),
                "usage": raw.get("usage"), "returned_reasoning": raw.get("reasoning"),
                "cost_estimate": cost, "estimated_cost_usd": cost.get("estimated_cost_usd") if cost else None,
                "recovered_from_response": True}
        elif not (indexed[number].get("cost_estimate") or {}).get("complete") and pricing:
            # The process can stop after response persistence but before usage
            # pricing/attempt persistence. Preserve the original disposition.
            cost = estimate_response_cost(raw, pricing, request)
            indexed[number].update(cost_estimate=cost, estimated_cost_usd=cost["estimated_cost_usd"],
                                   cost_recovered_from_response=True)
        if not indexed[number].get("requested_reasoning_effort"):
            effort = (request.get("reasoning") or {}).get("effort")
            for previous in sorted(n for n in indexed if n < number):
                effort = indexed[previous].get("retry_reasoning_effort") or effort
            indexed[number]["requested_reasoning_effort"] = effort
        indexed[number]["raw_response"] = _artifact(path)
    result = []
    for number in sorted(indexed):
        item = indexed[number]
        if category is not None:
            item["category"] = category
        if batch is not None:
            item["batch"] = batch
        result.append(item)
    return result, references
