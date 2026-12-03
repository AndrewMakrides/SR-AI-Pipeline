"""The vocabulary of a paper's failure disposition: where it stopped and why.

The stage and cause phrases are fixed so the reviewer reads the same words for the same
situation in every batch, note, checkpoint and log line. ``CAUSE_FOR`` maps each batch stop
reason to its cause phrase; a paper-local error that stops nothing is "local processing error".
"""

VERSION = "failure-notes-v1.2"

STAGES = ("before starting", "preparing the paper", "selecting passages", "extracting answers",
          "reading the answer", "saving the record", "checking inclusion", "preparing delivery")

CAUSES = ("credentials rejected", "quota exhausted", "request limit", "frozen input changed", "timeout",
          "connection failure", "request rejected", "passages not selected", "unreadable answer",
          "some fields unreadable", "local processing error", "interrupted", "outside requested scope",
          "stopped before start", "delivery error")

CAUSE_FOR = {"authentication_or_configuration_error": "credentials rejected",
             "quota_exhausted": "quota exhausted",
             "request_limit_exceeded": "request limit",
             "frozen_integrity_error": "frozen input changed",
             "model_configuration_conflict": "frozen input changed",
             "reasoning_configuration_conflict": "frozen input changed",
             "frozen_integrity_or_local_configuration_error": "frozen input changed"}


def _display(category):
    return (category or "").replace("_", " ")


def _money(value):
    return f"${value:.2f}"


def dispositions(record, checkpoint=None):
    """What went wrong with a paper, as fixed-vocabulary entries derived from its sealed record and checkpoint.

    Each entry is ``{"stage", "cause", "category", "pass", "retained_fields"}``; a clean paper yields none.
    """
    found = []
    checkpoint = checkpoint or {}
    disposition = checkpoint.get("disposition") or {}
    if disposition.get("cause"):
        found.append({"stage": disposition.get("stage", "extracting answers"), "cause": disposition["cause"],
                      "category": None, "pass": None, "retained_fields": record.get("available_model_fields", 0)})
    stop = checkpoint.get("fatal_stop_reason") or record.get("fatal_stop_reason")
    if stop in CAUSE_FOR and CAUSE_FOR[stop] != disposition.get("cause"):
        found.append({"stage": "extracting answers", "cause": CAUSE_FOR[stop], "category": None, "pass": None,
                      "retained_fields": record.get("available_model_fields", 0)})
    attempts = (record.get("attempts") or {}).get("extraction") or []
    for row in record.get("categories") or []:
        category, available, expected = row.get("category"), row.get("available", 0), row.get("expected", 0)
        own = [a for a in attempts if a.get("category") == category]
        number = row.get("resume_pass")
        if row.get("unresolved"):
            found.append({"stage": "reading the answer", "cause": "unreadable answer", "category": category,
                          "pass": number, "retained_fields": available})
        elif own and not available and all(a.get("status") == "transport_error" for a in own):
            rejected = [a for a in own if a.get("http_status")]
            timed_out = any(a.get("timeout_phase") or "Timeout" in str(a.get("error_type") or "") for a in own)
            cause = "request rejected" if rejected else "timeout" if timed_out else "connection failure"
            found.append({"stage": "extracting answers", "cause": cause, "category": category, "pass": number,
                          "retained_fields": available, "http_status": rejected[-1].get("http_status") if rejected else None})
        elif row.get("status") == "routing_unavailable":
            found.append({"stage": "selecting passages", "cause": "passages not selected", "category": category,
                          "pass": number, "retained_fields": available})
        elif number and available:
            found.append({"stage": "reading the answer", "cause": "some fields unreadable", "category": category,
                          "pass": number, "retained_fields": available, "expected": expected,
                          "recovered": len(row.get("fields_from_pass_2") or [])})
        elif own and 0 < available < expected:
            found.append({"stage": "reading the answer", "cause": "some fields unreadable", "category": category,
                          "pass": None, "retained_fields": available, "expected": expected})
    return found


def _cost_sentence(record):
    attempts = record.get("attempts") or {}
    cost = record.get("cost") or {}
    sent = any(attempts.get(group) for group in ("extraction", "routing", "eligibility"))
    if not sent and not record.get("possible_inflight_categories") and not cost.get("unknown_charges_possible"):
        return "No request was sent."
    parts = []
    if isinstance(cost.get("known_cost_usd"), (int, float)):
        parts.append(f"Estimated cost so far {_money(cost['known_cost_usd'])}.")
    if cost.get("unknown_charges_possible") or cost.get("unpriced_attempts"):
        parts.append("An additional charge is possible.")
    return " ".join(parts)


def failure_note(record, checkpoint=None, stop=None):
    """The reviewer's note for a paper: what failed, where, what it may have cost, what to do next.

    Built only from fixed templates and the record's structured fields; never from an exception
    message or provider text. A clean paper with no resume history gets an empty note.
    """
    if record.get("execution_status") == "not_started":
        if not stop:
            return ""
        cause = CAUSE_FOR.get(stop.get("reason"), "stopped before start")
        return (f"This paper never started: the batch stopped earlier ({cause}). No request was sent. "
                "Restore access and arrange a new run for the unfinished papers."
                if cause == "credentials rejected" else
                f"This paper never started: the batch stopped earlier ({cause}). No request was sent. "
                "It will run in a new batch.")
    found = dispositions(record, checkpoint)
    if not found:
        return ""
    cost = _cost_sentence(record)
    sentences = []
    for item in found:
        name, cause, number = _display(item["category"]), item["cause"], item["pass"]
        if cause == "local processing error":
            sentences.append("The pipeline could not prepare this paper for extraction. " + cost +
                             " Check this paper's local processing error type in the batch's batch.jsonl log before this paper is run again in a new batch.")
        elif cause in ("credentials rejected", "quota exhausted", "request limit", "frozen input changed"):
            sentences.append(f"The batch stopped at this paper: {cause}. Answers received before the stop were saved. " + cost +
                             " Restore access and arrange a new run for the unfinished papers.")
        elif cause == "request rejected":
            status = f" (HTTP {item['http_status']})" if item.get("http_status") else ""
            sentences.append(f"While extracting the {name}, the service rejected the request{status} after the retries. "
                             "Other answers were saved. " + cost + f" Review the blank {name} cells against the paper.")
        elif cause in ("timeout", "connection failure"):
            what = "did not answer before the retries ended" if cause == "timeout" else "could not be reached before the retries ended"
            sentences.append(f"While extracting the {name}, the service {what}. Other answers were saved. " + cost +
                             f" Review the blank {name} cells against the paper.")
        elif cause == "passages not selected":
            sentences.append(f"The passages for the {name} could not be selected, so its cells are blank. " + cost +
                             f" Review the blank {name} cells against the paper.")
        elif cause == "unreadable answer" and number:
            sentences.append(f"Neither pass produced a readable {name} answer. Those cells remain blank. " + cost +
                             " Fill those cells from the paper; there are no further automatic attempts.")
        elif cause == "unreadable answer":
            sentences.append(f"The {name} answer could not be read. Those cells remain blank. " + cost +
                             " A batch resume re-runs this category once when the approved call allowance permits; "
                             "otherwise it needs a new batch.")
        elif cause == "some fields unreadable" and number and item["retained_fields"] >= item.get("expected", 0):
            sentences.append(f"The first {name} answer could not be read. The second pass recovered "
                             f"{item.get('recovered', item['retained_fields'])} field(s). " + cost + " No follow-up is needed for this error.")
        elif cause == "some fields unreadable" and number:
            sentences.append(f"The second pass filled {item['retained_fields']} of {item.get('expected', '?')} {name} cells. " + cost +
                             f" Review the blank {name} cells against the paper; there are no further automatic attempts.")
        elif cause == "some fields unreadable":
            sentences.append(f"Some {name} cells could not be filled ({item['retained_fields']} of {item.get('expected', '?')} filled). " + cost +
                             f" Review the blank {name} cells against the paper.")
    return " ".join(s.strip() for s in sentences if s)


def reviewer_note(record):
    """The Reviewer note column: the failure note, then any source-check note made at preparation."""
    return " ".join(part for part in (record.get("failure_note"), record.get("source_note")) if part)
