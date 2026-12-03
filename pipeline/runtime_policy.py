"""Shared profile validation and fatal-response policy for extraction runtimes.

Copied without behavioral changes from the original experiment runtime. Keeping
these rules independent avoids importing experimental orchestration in normal
extraction. Archived protocols still validate their own recorded dependencies.
"""
from functools import wraps
import re
from config import ExtractionSettings

# The one stop policy. Only these stop a batch; every other failure fails its paper
# and the next paper starts. The legacy name is what a pre-v1.2 record calls its stop.
FATAL_HTTP = {401, 403}
QUOTA_CODES = {"insufficient_quota", "credit_balance_exhausted", "billing_hard_limit_reached"}
STOP_REASONS = ("authentication_or_configuration_error", "quota_exhausted", "request_limit_exceeded",
                "frozen_integrity_error", "model_configuration_conflict", "reasoning_configuration_conflict",
                "frozen_integrity_or_local_configuration_error")


class FrozenIntegrityError(ValueError):
    """A frozen input, artifact or seal no longer matches what the batch recorded."""


class CredentialError(ValueError):
    """The project-local credential is missing, invalid or rejected."""


def validate_profile(profile):
    defaults = {"reasoning": "medium", "threshold": .20, "strategy": "independent", "workers": 4, "chunk_bytes": 6000}
    if not isinstance(profile, dict) or set(profile) - set(defaults):
        raise ValueError("Unknown experiment profile property")
    value = {**defaults, **profile}
    if value["reasoning"] not in {"medium", "high"}:
        raise ValueError("Experiments permit medium or high reasoning only")
    if type(value["threshold"]) not in (int, float) or not .20 <= value["threshold"] <= .80:
        raise ValueError("Experiment thresholds must be between .20 and .80")
    if value["strategy"] not in {"independent", "progressive"}:
        raise ValueError("Unknown extraction strategy")
    if type(value["workers"]) is not int or value["workers"] != 4:
        raise ValueError("Independent experiment configuration fixes four workers")
    if type(value["chunk_bytes"]) is not int or value["chunk_bytes"] != 6000:
        raise ValueError("Progressive batch target is fixed at 6000 UTF-8 bytes")
    if value["strategy"] == "progressive" and (value["reasoning"] != "medium" or value["threshold"] != .20):
        raise ValueError("Progressive screening fixes medium reasoning and threshold .20")
    return value


def reasoning_status(attempts, requested):
    """Compare each received attempt's returned effort with the effort that attempt was sent at.

    A runaway retry is sent at low effort (extraction._request, 2026-10-24) and records
    ``requested_reasoning_effort``; older attempt ledgers lack the key and are compared
    with the run's requested effort.
    """
    received = [item for item in attempts if item.get("status") == "received"]
    returned = [item.get("returned_reasoning") for item in received]
    pairs = [((value.get("effort") if isinstance(value, dict) else None), item.get("requested_reasoning_effort") or requested)
             for item, value in zip(received, returned)]
    return {"requested": requested, "returned": returned,
        "status": "conflict" if any(value is not None and value != sent for value, sent in pairs)
        else "acknowledged" if pairs and all(value == sent for value, sent in pairs) else "unverified"}


# A hosted alias may answer under its dated snapshot ("example-mini" answers as "example-mini-2026-03-17").
_DATED_SNAPSHOT = re.compile(r"-(?:\d{4}-\d{2}-\d{2}|\d{8})")


def model_matches(requested, returned, *, dated_alias=False):
    """Whether a returned model is the requested one. Only a custom extraction route
    (``dated_alias``) accepts the requested id followed by a date snapshot; the historical
    profiles require the exact id, as they always have."""
    if returned is None or returned == requested:
        return True
    return (dated_alias and isinstance(returned, str) and isinstance(requested, str) and returned.startswith(requested)
            and _DATED_SNAPSHOT.fullmatch(returned[len(requested):]) is not None)


def stop_reason_for(exc=None, attempts=(), *, reasoning="medium", model=None, dated_alias=False):
    """The batch stop reason an exception or an attempt ledger establishes, or None for a paper-local failure.

    Credentials, quota, the request limit and a changed frozen input stop the batch, as does a
    model or reasoning conflict in a received answer. A local error, a timeout, a connection
    failure or an ordinary 4xx answer is this paper's problem only.
    """
    if isinstance(exc, CredentialError):
        return "authentication_or_configuration_error"
    if isinstance(exc, FrozenIntegrityError):
        return "frozen_integrity_error"
    attempts = list(attempts or ())
    if any(item.get("http_status") in FATAL_HTTP for item in attempts):
        return "authentication_or_configuration_error"
    if any(item.get("http_status") == 413 for item in attempts):
        return "request_limit_exceeded"
    if any(item.get("provider_code") in QUOTA_CODES for item in attempts):
        return "quota_exhausted"
    if any(item.get("status") == "received"
           and not model_matches(model or ExtractionSettings().model, item.get("returned_model"), dated_alias=dated_alias)
           for item in attempts):
        return "model_configuration_conflict"
    if reasoning_status(attempts, reasoning)["status"] == "conflict":
        return "reasoning_configuration_conflict"
    return None


def fatal_reason(attempts, reasoning, *, local_error=False, model=None, dated_alias=False):
    """The stop reason an attempt ledger establishes; ``local_error`` no longer invents one."""
    return stop_reason_for(None, attempts, reasoning=reasoning, model=model, dated_alias=dated_alias)


def frozen_verification(function):
    """Normalize unreadable, malformed and mismatched frozen artifacts at verification only."""
    @wraps(function)
    def verify(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except FrozenIntegrityError:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise FrozenIntegrityError(str(error)) from error
    return verify
