"""Post-extraction inclusion check: column I from the extracted fields and the review criteria.

Runs when a paper's record is first sealed, and again when a resume pass rebuilds it. Its only
inputs are the sealed record's cells (the 70 extracted values, Notes, the identity
block) and the criteria in ``eligibility_criteria``; it never reads the PDF again,
and no command runs it on its own.

Three parts. Code rules settle what the cells state outright (the condition
vocabulary's status for J, a movement or breathing practice named as the
intervention type, a mean age outside 18 to 75, a design or registry record type
the review excludes, a retraction). One small model call over the same cells
judges what code cannot: whether meditation is the core of the programme, whether
the control isolates it, whether most participants qualify. Python then writes the
cell: every check met and nothing flagged is Yes; a possible concern is Yes*; a
clear exclusion the code is certain of (the whole sample in an excluded condition
class, an excluded design, an excluded practice as the intervention itself, a
retracted article) is No (reviewer's answer, 2026-10-27). Either way one brief
"Inclusion: ..." line is appended to Notes. A fact that is simply not reported is
not a concern on its own; only a missing core fact (no condition, no intervention
described) is.
"""
import json
import os
import re
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from pipeline import eligibility_criteria as criteria
from pipeline.condition_vocabulary import canonical_conditions, status as condition_status
from pipeline.content_review import strict_json
from pipeline.full_schema_registry import FIELD_CATALOG
from pipeline.production_profile import ELIGIBILITY_MAX_OUTPUT_TOKENS as MAX_OUTPUT_TOKENS
from pipeline.storage import atomic_json, digest

VERSION = "eligibility-v1.5"
REQUEST_NAME = "eligibility_judgement"
MAX_NOTE_REASONS = 2
NOTE_PREFIX = "Inclusion: "
VALUES = ("Yes", "Yes*", "No")
FIELD = "meets_inclusion_criteria"
CATEGORY = "study_characteristics"
CORE_CATEGORIES = ("study_characteristics", "participant_characteristics", "meditation_intervention")

# The cells the model reads, by workbook column, in workbook order.
JUDGED_COLUMNS = ("B", "C", "D", "E", "H", "J", "K", "L", "N", "O", "R", "S", "V", "W", "Z", "AA", "AD", "AE", "AF",
                  "AG", "AH", "AI", "AJ", "AK", "AL", "AM", "AN", "AQ", "BI", "BT")
_BY_COLUMN = {field.column: field for field in FIELD_CATALOG}
_NOT_REPORTED = frozenset({"N/R", "N/A", "Not reported", "None", "none", ""})

_MOVEMENT = re.compile(r"\b(postural yoga|hatha yoga|yoga|tai[\s-]?chi|taiji|qi[\s-]?gong|baduanjin|pilates)\b", re.IGNORECASE)
_BREATH_OR_CHANT = re.compile(
    r"\b(pranayama|breath[\s-]?work|deep breathing|diaphragmatic breathing|paced breathing|slow breathing|"
    r"breath control|controlled breathing|chant(?:ing|ed|s)?|kirtan)\b", re.IGNORECASE)
_DESIGN_EXCLUDED = (
    (re.compile(r"\b(?:systematic|literature|scoping|narrative|umbrella)?\s*reviews?\b|\bmeta-?analys[ie]s\b", re.IGNORECASE), "review or meta-analysis"),
    (re.compile(r"\bcase (?:report|study)\b|\bsingle[\s-]case\b|\bn\s*=\s*1\b", re.IGNORECASE), "single-case report"),
    (re.compile(r"\b(?:commentary|editorial|correspondence|letter to the editor|dissertation|thesis|preprint|conference abstract)\b", re.IGNORECASE), "excluded publication type"),
    (re.compile(r"\bstudy protocol\b|\bprotocol (?:paper|publication)\b", re.IGNORECASE), "study protocol"),
    (re.compile(r"\b(?:animal|rodent|murine|mice|rats)\b", re.IGNORECASE), "animal study"),
)
_REGISTRY_TYPES = {"posted-content": "preprint", "proceedings-article": "conference paper", "dissertation": "dissertation",
                   "book": "book", "book-chapter": "book chapter", "monograph": "book", "report": "report",
                   "peer-review": "peer review"}
# CrossRef update types that mean the DOI record is a notice about another article, or that mark
# the article itself as withdrawn (the reviewer's list excludes retractions).
_NOTICE_TYPES = frozenset({"retraction", "partial_retraction", "withdrawal", "removal", "expression_of_concern"})
# A mean age is a number followed by its SD in parentheses or after ±; the first number of a
# category range ("15-25 n=1") or a count is never a mean (aghaie, 2026-10-27).
_MEAN = re.compile(r"(?<![\d.-])(\d{1,3}(?:\.\d+)?)\s*(?:\(\s*(?:SD\s*[=:]?\s*)?\d{1,3}(?:\.\d+)?\s*\)|±\s*\d)")
AGE_RANGE = (18, 75)

SYSTEM_PROMPT = (
    "You are the eligibility check of a systematic review's data-extraction pipeline. A paper has already "
    "been screened into the review and its data extracted into workbook cells. You see only those cells; the "
    "paper itself is not available, and you must not assume anything the cells do not state. For each of the "
    "four checks below answer met, possible_concern or cannot_tell. met: the cells support the check and "
    "nothing in them points to an exclusion. possible_concern: a cell points to one of the exclusion reasons "
    "in the criteria (name the cell). cannot_tell: a core fact the check depends on is absent from every cell "
    "(no condition named, no intervention described); information that is merely not reported, such as ages "
    "or prior experience, is not a concern on its own and does not make a check cannot_tell. A combined "
    "programme is met when meditation or mindfulness is its primary component, or when the control arm "
    "receives the same non-meditation components. Feasibility and acceptability studies are included designs. "
    "In fields, list the column letters you relied on (for example \"AF, AI\"). In reason, give at most "
    "twelve words, as the reviewer's note; for met it may be empty. Never change or restate the extracted "
    "values.\n\n" + criteria.criteria_text()
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Judgement(StrictModel):
    verdict: Literal["met", "possible_concern", "cannot_tell"]
    fields: str
    reason: str


class EligibilityJudgement(StrictModel):
    design: Judgement
    intervention: Judgement
    population: Judgement
    majority: Judgement


def _settings(settings=None):
    if settings is None:
        from pipeline.production_profile import PRODUCTION
        settings = PRODUCTION.extraction_settings()
    settings.validate()
    return settings


def default_client(provider="nebius"):
    """A live client for the configured extraction provider; created inside the credential context."""
    from openai import OpenAI
    from config import EXTRACTION_PROVIDERS
    connection = EXTRACTION_PROVIDERS[provider]
    if not os.environ.get(connection["api_key_env"]):
        raise ValueError(f"The eligibility call requires {connection['api_key_env']} for {provider}")
    return OpenAI(max_retries=0, base_url=connection["base_url"], api_key=os.environ[connection["api_key_env"]])


# ---------------------------------------------------------------- cells

def _cell(record, column):
    """(value, available) for one workbook column of a record; workflow fields read the workflow block."""
    field = _BY_COLUMN[column]
    if field.workflow:
        workflow = record.get("workflow") or {}
        return workflow.get(field.key), field.key in workflow
    values = (record.get("values") or {}).get(field.category) or {}
    availability = (record.get("field_availability") or {}).get(field.category) or {}
    return values.get(field.key), bool(availability.get(field.key)) and field.key in values


def _text(record, column):
    """The cell as text, or None when unavailable or a missing marker."""
    value, available = _cell(record, column)
    if not available or value is None:
        return None
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value if v is not None)
    text = str(value).strip()
    return None if text in _NOT_REPORTED else text


def cells(record):
    """The cells the model sees: one line per judged column, unavailable ones said so."""
    lines = []
    for column in JUDGED_COLUMNS:
        field = _BY_COLUMN[column]
        value, available = _cell(record, column)
        if isinstance(value, list):
            value = "; ".join(str(v) for v in value if v is not None) or None
        shown = "(not extracted)" if not available else "null" if value is None else str(value)
        lines.append(f"{column} {field.header} [{field.category}]: {shown}")
    crossref = (record.get("identity") or {}).get("crossref") or {}
    if crossref:
        lines.append("DOI registry record (CrossRef): type " + str(crossref.get("type") or "unknown")
                     + ", container " + str(crossref.get("container") or "unknown"))
    return "\n".join(lines)


# ---------------------------------------------------------------- code rules

def _mean_ages(record):
    ages = []
    for column in ("O", "S", "W", "AA"):
        text = _text(record, column)
        if not text:
            continue
        ages.extend((column, float(n)) for n in _MEAN.findall(text) if 0 < float(n) < 120)
    return ages


# Words that mean the intervention type still names a meditation practice; an excluded practice
# named beside one of these is a component, not the intervention itself. Yoga Nidra (iRest is a
# protocol of it) is a guided meditation done lying still, not a movement practice (2026-11-07).
_MEDITATION_WORDS = re.compile(r"mindful|medit|mbsr|mbct|mantra|mbi\b|vipassana|zen\b|loving-?kindness|compassion|nidra|irest\b",
                               re.IGNORECASE)


def _practice_rule(kind):
    """The excluded practice the intervention type (AD) names, firm when it is the intervention itself.

    The reviewer's answer (2026-10-27): a small breathing, relaxation or movement component beside
    meditation does not exclude; only an excluded practice as the primary practice does. The type
    cell names the programme, so a match that starts the cell, or a cell with no meditation word
    at all, is the practice itself (No); a match beside a meditation word is a component the
    model's intervention verdict must back up (provisional).
    """
    for pattern, label in ((_MOVEMENT, "movement-based practice"), (_BREATH_OR_CHANT, "breathing or chanting practice")):
        match = pattern.search(kind)
        if not match:
            continue
        before = kind[:match.start()]
        # A movement word directly followed by a meditation word names a meditation tradition ("Raja yoga
        # meditation", batch 3, 2026-11-04), not the movement practice: never a firm No, always a concern
        # (Yes*) so a reviewer checks that meditation is the primary practice (project lead, 2026-11-04).
        if label == "movement-based practice" and _MEDITATION_WORDS.match(kind[match.end():].lstrip(" -")):
            return {"check": "intervention", "fields": "AD",
                    "reason": f"{match.group(0).lower()} named with meditation; check meditation is the primary practice"}
        primary = not _MEDITATION_WORDS.search(kind) or not _MEDITATION_WORDS.search(before) and len(before.strip()) <= 12
        if primary:
            return {"check": "intervention", "reason": f"{label} as the intervention, {match.group(0)}", "fields": "AD", "firm": True}
        return {"check": "intervention", "reason": f"{match.group(0).lower()} component named in the intervention type",
                "fields": "AD", "provisional": True}
    return None


def rule_findings(record):
    """Concerns the code can settle from the cells alone, each naming its check and the cells it read."""
    found = []
    design = _text(record, "H")
    if design:
        for pattern, label in _DESIGN_EXCLUDED:
            match = pattern.search(design)
            if match and match.group(0).strip():
                found.append({"check": "design", "reason": f"{label}: {match.group(0).strip()}", "fields": "H", "firm": True})
                break
    crossref = (record.get("identity") or {}).get("crossref") or {}
    registry = _REGISTRY_TYPES.get(crossref.get("type"))
    if registry:
        found.append({"check": "design", "reason": f"registry record type is {registry}", "fields": "DOI record"})
    if crossref.get("retracted"):
        found.append({"check": "design", "reason": "registry record marks the article retracted", "fields": "DOI record", "firm": True})
    elif crossref.get("update_type") in _NOTICE_TYPES:
        found.append({"check": "design", "reason": f"registry record is a {crossref['update_type']} notice", "fields": "DOI record",
                      "firm": True})
    kind, description = _text(record, "AD"), _text(record, "AF")
    if kind is None and description is None:
        found.append({"check": "intervention", "reason": "no meditation intervention described", "fields": "AD, AF"})
    practice = _practice_rule(kind) if kind else None
    if practice:
        found.append(practice)
    conditions = _text(record, "J")
    if conditions is None:
        found.append({"check": "population", "reason": "no condition identified", "fields": "J"})
    else:
        parents = canonical_conditions(conditions)
        statuses = {parent: condition_status(parent) for parent in parents}
        excluded = [p for p, s in statuses.items() if s == "excluded"]
        included = [p for p, s in statuses.items() if s == "included"]
        unlisted = [p for p, s in statuses.items() if s == "unlisted"]
        conditional = [p for p, s in statuses.items() if s == "conditional"]
        if conditional and not included and not excluded:
            # The reviewer admits the population on a condition the label cannot carry (a past
            # heart attack: included when the sample has cardiovascular disease). The model's
            # population verdict, which asks that question, decides; the label alone is never a No.
            found.append({"check": "population", "reason": "conditional population, " + ", ".join(conditional), "fields": "J",
                          "provisional": True})
        elif excluded and not included and not unlisted:
            found.append({"check": "population", "reason": "excluded population, " + ", ".join(excluded), "fields": "J", "firm": True})
        elif excluded:
            # The cell does not say which group is the majority; the concern stands only when the
            # model's majority verdict backs it up (the criteria include a mixed sample whose
            # qualifying condition is the majority).
            found.append({"check": "majority", "reason": "mixed sample includes " + ", ".join(excluded), "fields": "J",
                          "provisional": True})
        elif not included and unlisted:
            # A condition the vocabulary does not list is not a concern by itself (hypertension,
            # osteoarthritis and the like are chronic physical conditions the list has not met yet);
            # the model's population verdict decides, and the output contract flags the label for
            # the vocabulary (chronic_condition_unlisted).
            found.append({"check": "population", "reason": "condition not on the review list, " + ", ".join(unlisted),
                          "fields": "J", "provisional": True})
    for column, age in _mean_ages(record):
        if age < AGE_RANGE[0] or age > AGE_RANGE[1]:
            found.append({"check": "majority", "reason": f"mean age {age:g} outside 18 to 75", "fields": column})
            break
    # An eligibility rule admitting participants under 18 is not a concern by itself: the reviewer
    # flags age only when most participants are outside 18 to 75 (answer of 2026-10-27), which a
    # mean age shows and the model's majority verdict judges.
    return found


def record_complete(record):
    """Whether the core categories hold any values; without them the check cannot be made."""
    values = record.get("values") or {}
    return all(isinstance(values.get(category), dict) and values[category] for category in CORE_CATEGORIES)


# ---------------------------------------------------------------- the model call

def build_request(record, settings=None):
    """A serialisable Responses request over the cells and the criteria; no network."""
    settings = _settings(settings)
    request = {
        "model": settings.model, "store": False, "max_output_tokens": MAX_OUTPUT_TOKENS,
        "input": [{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": "Extracted cells for one paper (column, header, category: value):\n"
                                              + cells(record) + "\n\nAnswer the four checks."}],
        "text": {"format": {"type": "json_schema", "name": REQUEST_NAME, "strict": True,
                            "schema": EligibilityJudgement.model_json_schema()}},
    }
    if settings.reasoning_effort is not None:
        request["reasoning"] = {"effort": settings.reasoning_effort}
    if settings.temperature is not None:
        request["temperature"] = settings.temperature
    if settings.host:
        request["extra_body"] = {"providerOptions": {"gateway": {"only": [settings.host]}}}
    return request


def decode(raw):
    """The validated judgement inside a completed response, as a plain dict."""
    if not isinstance(raw, dict) or raw.get("status") != "completed":
        raise ValueError("Response is not completed")
    chunks = []
    for item in raw.get("output", []):
        if isinstance(item, dict) and item.get("type") == "message":
            for content in item.get("content", []):
                if isinstance(content, dict) and content.get("type") == "refusal":
                    raise ValueError("Response contains a refusal")
                if isinstance(content, dict) and content.get("type") == "output_text":
                    chunks.append(content.get("text"))
    if len(chunks) != 1 or not isinstance(chunks[0], str):
        raise ValueError("Expected exactly one JSON output")
    try:
        return EligibilityJudgement.model_validate(strict_json(chunks[0])).model_dump()
    except ValidationError as error:
        raise ValueError("Judgement does not match the schema: " + str(error)[:500]) from None


class _Log:
    track_dispatch = True

    def __init__(self, path):
        self.path = path

    def emit(self, event, **details):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": event, **details}) + "\n")


def judge(record, *, client, directory, pricing, settings=None, sleep=time.sleep):
    """One model call over the cells; the response, attempts and decoded judgement are kept under ``directory``."""
    from pipeline.extraction import _request
    settings = _settings(settings)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    request = build_request(record, settings)
    atomic_json(directory / "request.json", request)
    result = {"status": "failed", "request_sha256": digest(request), "checks": None, "attempts": []}
    try:
        raw, result["attempts"] = _request(client, request, directory, settings, _Log(directory / "events.jsonl"),
                                           "eligibility", sleep, pricing)
    except Exception as error:  # the attempts file names the disposition; no provider text is kept
        result["failure"] = type(error).__name__
        result["attempts"] = _read_attempts(directory)
        atomic_json(directory / "judgement.json", result)
        return result
    atomic_json(directory / "attempts.json", result["attempts"])
    try:
        result["checks"] = decode(raw)
        result["status"] = "received"
    except (ValueError, TypeError, KeyError) as error:
        result.update(status="unusable", failure={"type": type(error).__name__, "message": str(error)[:500]})
    atomic_json(directory / "judgement.json", result)
    return result


def _read_attempts(directory):
    path = Path(directory) / "attempts.json"
    return strict_json(path.read_text()) if path.exists() else []


# ---------------------------------------------------------------- the decision

def _note(concerns):
    if not concerns:
        return None
    parts = []
    for item in concerns[:MAX_NOTE_REASONS]:
        reason = (item.get("reason") or item["check"]).strip().rstrip(".")
        parts.append(f"{reason} ({item['fields']})" if item.get("fields") else reason)
    if len(concerns) > MAX_NOTE_REASONS:
        parts.append(f"+{len(concerns) - MAX_NOTE_REASONS} more")
    return NOTE_PREFIX + "; ".join(parts) + "."


def decide(rules, judgement, *, complete=True):
    """Yes, Yes* or No, the Notes line and the review findings, from the code rules and the judgement."""
    concerns = [{**item, "source": "rule"} for item in rules]
    status = (judgement or {}).get("status", "not_performed")
    if status == "received":
        for code in criteria.CHECK_CODES:
            answer = judgement["checks"][code]
            if answer["verdict"] != "met":
                concerns.append({"check": code, "reason": answer["reason"] or criteria.check(code)["name"].lower() + " " + answer["verdict"].replace("_", " "),
                                 "fields": answer["fields"], "source": "model", "verdict": answer["verdict"]})
    # A provisional rule stands only beside a firm concern on the same check.
    backed = {item["check"] for item in concerns if not item.get("provisional")}
    concerns = [item for item in concerns if not item.get("provisional") or item["check"] in backed]
    if not complete:
        concerns.insert(0, {"check": "record", "reason": "record incomplete", "fields": "", "source": "rule"})
    # The note names each check once, by its firmest reason (a firm rule over a concern over a
    # provisional rule), so a rule and the model saying the same thing do not say it twice.
    def weight(item):
        return 2 if item.get("firm") else 0 if item.get("provisional") else 1
    noted = {}
    for item in concerns:
        if item["check"] not in noted or weight(item) > weight(noted[item["check"]]):
            noted[item["check"]] = item
    ordered = sorted(noted.values(), key=lambda item: -weight(item))
    findings, seen = [], set()
    for item in concerns:
        code = "inclusion_" + item["check"]
        if code in seen:
            continue
        seen.add(code)
        findings.append({"category": CATEGORY, "field": FIELD, "code": code,
                         "message": item["reason"] + (f" ({item['fields']})" if item.get("fields") else "") + "."})
    if status != "received":
        findings.append({"category": CATEGORY, "field": FIELD, "code": "inclusion_judgement_" + status,
                         "message": "The model judgement of the four checks was " + status.replace("_", " ")
                                    + "; column I rests on the code rules alone."})
    firm = [item for item in concerns if item.get("firm")]
    value = "No" if firm else "Yes*" if concerns else "Yes"
    if firm:
        findings.append({"category": CATEGORY, "field": FIELD, "code": "inclusion_no",
                         "message": "Clear exclusion: " + "; ".join(item["reason"] for item in firm) + "."})
    return {"value": value, "note": _note(ordered), "concerns": concerns, "findings": findings}


def resolve(record, *, client=None, directory=None, pricing=None, settings=None, sleep=time.sleep):
    """The record's eligibility block: rules, judgement and decision, with the attempts to price."""
    complete = record_complete(record)
    rules = rule_findings(record) if complete else []
    if client is not None and complete:
        if directory is None or pricing is None:
            raise ValueError("A live judgement needs a directory for its artifacts and a pricing snapshot")
        judgement = judge(record, client=client, directory=directory, pricing=pricing, settings=settings, sleep=sleep)
    else:
        judgement = {"status": "not_performed", "checks": None, "attempts": [],
                     "reason": "record_incomplete" if not complete else "no_client"}
    decision = decide(rules, judgement, complete=complete)
    return {"version": VERSION, "criteria_version": criteria.VERSION, "criteria_source": criteria.SOURCE,
            "value": decision["value"], "note": decision["note"], "rules": rules, "judgement": judgement,
            "concerns": decision["concerns"], "findings": decision["findings"]}


def notes_with_inclusion(notes, block):
    """The Notes cell as delivered: the extracted text, then the Inclusion line when there is one."""
    note = (block or {}).get("note") if isinstance(block, dict) else None
    if not note:
        return notes
    text = notes.strip() if isinstance(notes, str) else ""
    if text in _NOT_REPORTED:
        return note
    return text + ("" if text.endswith((".", "!", "?")) else ".") + " " + note


def current(block):
    """Whether a record's eligibility block was written by this code and criteria."""
    return isinstance(block, dict) and block.get("version") == VERSION and block.get("criteria_version") == criteria.VERSION


def recover_judgement(directory, expected_request, pricing, *, dated_alias=False):
    """Rebuild the projection from this generation's request and provider evidence.

    None means acquisition was never entered. A request without sufficient attempt
    evidence is uncertain and must never trigger a repair call.
    """
    from pipeline.response_recovery import _attempts
    from pipeline.pricing import estimate_response_cost
    from pipeline.runtime_policy import FrozenIntegrityError, model_matches
    directory = Path(directory)
    request_path = directory / 'request.json'
    evidence = list(directory.glob('response-*.json'))
    if not request_path.exists():
        if evidence or any((directory / name).exists() for name in ('attempts.json', 'judgement.json', 'events.jsonl')):
            raise FrozenIntegrityError('Eligibility evidence lost its request')
        return None
    try:
        request = json.loads(request_path.read_text())
        if digest(request) != digest(expected_request):
            raise FrozenIntegrityError('Eligibility request changed')
        attempts, _ = _attempts(directory, pricing, category='eligibility')
        # Events retain transport failures even if the summary ledger was lost.
        # An intent or planned retry is not a terminal acquisition outcome.
        indexed = {a['attempt']: a for a in attempts}
        intents = set()
        events = directory / 'events.jsonl'
        for line in events.read_text().splitlines() if events.exists() else ():
            event = json.loads(line)
            kind, number = event.get('event'), event.get('attempt')
            if kind not in {'extraction_request_intent', 'extraction_request_error'}:
                continue
            if event.get('category') != 'eligibility' or type(number) is not int or number < 1:
                raise FrozenIntegrityError('Invalid eligibility event')
            if kind == 'extraction_request_intent':
                if number in intents:
                    raise FrozenIntegrityError('Duplicate eligibility dispatch')
                intents.add(number)
            else:
                item = {k: v for k, v in event.items() if k != 'event'}
                if number in indexed and any(indexed[number].get(k) != v for k, v in item.items()):
                    raise FrozenIntegrityError('Eligibility error event contradicts ledger')
                indexed.setdefault(number, item)
        attempts = [indexed[n] for n in sorted(indexed)]
        interrupted = not (directory / 'judgement.json').exists()
        if sorted(indexed) != list(range(1, len(attempts) + 1)):
            raise FrozenIntegrityError('Eligibility attempt sequence is gapped')
        pending_intents = intents - indexed.keys()
        if pending_intents and (not interrupted or pending_intents != {len(attempts) + 1}):
            raise FrozenIntegrityError('Eligibility dispatch contradicts attempt sequence')
        if not attempts and not pending_intents:
            raise FrozenIntegrityError('Eligibility acquisition lacks dispatch evidence')
        if attempts and not interrupted and (attempts[-1].get('retry') or attempts[-1].get('incomplete_retry')):
            raise FrozenIntegrityError('Eligibility judgement lacks a terminal attempt')
        effort = (request.get("reasoning") or {}).get("effort")
        incomplete_left = _settings().incomplete_retries
        for attempt in attempts:
            if attempt.get('status') not in {'received', 'transport_error'}:
                raise FrozenIntegrityError('Eligibility attempt outcome is uncertain')
            if attempt.get("recovered_from_response"):
                attempt["requested_reasoning_effort"] = effort
            if attempt.get("requested_reasoning_effort") not in (None, effort):
                raise FrozenIntegrityError("Eligibility attempt request changed")
            path = directory / ('response-' + str(attempt['attempt']) + '.json')
            if attempt.get('status') != 'received':
                if path.exists():
                    raise FrozenIntegrityError('Eligibility attempt contradicts response')
                continue
            if not path.exists():
                raise FrozenIntegrityError('Eligibility response missing')
            raw = json.loads(path.read_text())
            for field, key in (('response_id', 'id'), ('returned_model', 'model'), ('usage', 'usage'),
                               ('returned_reasoning', 'reasoning')):
                if attempt.get(field) != raw.get(key):
                    raise FrozenIntegrityError('Eligibility attempt contradicts response')
            if not raw.get('id') or raw.get('model') is None or not model_matches(
                    request['model'], raw.get('model'), dated_alias=dated_alias):
                raise FrozenIntegrityError('Eligibility response identity changed')
            returned_effort = (raw.get("reasoning") or {}).get("effort")
            if returned_effort is not None and returned_effort != effort:
                raise FrozenIntegrityError("Eligibility response reasoning changed")
            cost = estimate_response_cost(raw, pricing, request)
            if raw.get("status") == "incomplete" and (raw.get("incomplete_details") or {}).get("reason") == "max_output_tokens":
                if incomplete_left:
                    incomplete_left -= 1
                    attempt['incomplete_retry'] = True
                    if attempt is attempts[-1] and not interrupted:
                        raise FrozenIntegrityError('Eligibility incomplete retry outcome is uncertain')
                effort = "low"
            attempt.update(cost_estimate=cost, estimated_cost_usd=cost['estimated_cost_usd'])
        if pending_intents and attempts and not (attempts[-1].get('retry') or attempts[-1].get('incomplete_retry')):
            raise FrozenIntegrityError('Eligibility dispatch follows a terminal attempt')
        judgement = {'status': 'failed', 'checks': None, 'attempts': attempts,
                     'request_sha256': digest(request)}
        if interrupted:
            judgement['status'] = 'interrupted'
            return judgement
        last = attempts[-1]
        if last['status'] == 'received':
            raw = json.loads((directory / ('response-' + str(last['attempt']) + '.json')).read_text())
            try:
                judgement.update(status='received', checks=decode(raw))
            except (ValueError, TypeError, KeyError):
                judgement['status'] = 'unusable'
        return judgement
    except (ValueError, TypeError, KeyError, OSError) as exc:
        if isinstance(exc, FrozenIntegrityError):
            raise
        raise FrozenIntegrityError('Eligibility evidence cannot be verified') from None
