"""Reviewer wording conventions and cross-column checks applied to a sealed record's cells.

Source: the reviewed second-batch workbook (golden_reviewed_v1) and one reviewer's
"Notes for model changes" (2026-10-30 to 2026-11-02): "CONSISTENCY across entries for
terms in columns with drop downs!". The reviewers retyped 18 control types and 9
countries by hand; this step does the same mapping in code so every paper agrees
without a prompt change, and flags what it cannot map so a reviewer sees it.

Two kinds of output, both recorded per record under ``conventions``:

* changes: a cell rewritten to the reviewer's term (a synonym, never a judgement:
  "Usual care" becomes "TAU", but an enhanced or educational control that the model
  called usual care is left for review);
* findings: review flags that never change an answer (an off-list term, a control
  column filled in an uncontrolled study, an estimate outside its own CI).

The vocabularies are data below; a new reviewer term is a one-line change.
"""
from copy import deepcopy
import re

from pipeline.condition_vocabulary import status as condition_status
from pipeline.output_contract import canonical_condition_type
from pipeline.reviewer_vocabulary import CONTROL_TYPES, DESIGN_TAGS, QUALITATIVE_TYPES  # noqa: F401 (re-exported)

VERSION = "reviewer-conventions-v2"

_DESIGN_SYNONYMS = {
    "randomised controlled trial": "Randomized controlled trial", "randomized clinical trial": "Randomized controlled trial",
    "randomised clinical trial": "Randomized controlled trial", "rct": "Randomized controlled trial",
    "randomized trial": "Randomized controlled trial", "randomised trial": "Randomized controlled trial",
    "pilot randomized controlled trial": ("Pilot study", "Randomized controlled trial"),
    "pilot randomised controlled trial": ("Pilot study", "Randomized controlled trial"),
    "pilot rct": ("Pilot study", "Randomized controlled trial"),
    "qualitative study": "Qualitative", "qualitative research": "Qualitative",
    "pilot": "Pilot study", "pilot trial": "Pilot study",
    "feasibility study": "Acceptability and feasibility study", "feasibility": "Acceptability and feasibility study",
    "feasibility and acceptability study": "Acceptability and feasibility study",
    "acceptability and feasibility": "Acceptability and feasibility study",
    "single-arm": "Uncontrolled/Single-arm", "single arm": "Uncontrolled/Single-arm", "uncontrolled": "Uncontrolled/Single-arm",
    "quasi-experimental": "Non-randomized controlled trial (quasi-experimental)",
    "non-randomized controlled trial": "Non-randomized controlled trial (quasi-experimental)",
    "non-randomised controlled trial": "Non-randomized controlled trial (quasi-experimental)",
    "single-blind": "Single-blinded", "single blind": "Single-blinded", "single-blinded": "Single-blinded",
    "assessor-blinded": "Single-blinded", "assessor blinded": "Single-blinded", "analyst-blinded": "Single-blinded",
    "rater-blinded": "Single-blinded", "outcome assessor-blinded": "Single-blinded", "evaluator-blinded": "Single-blinded",
    "physician-blinded": "Single-blinded", "investigator-blinded": "Single-blinded",
    "double-blind": "Double-blinded", "double blind": "Double-blinded",
    "open-label": "Unblinded", "open label": "Unblinded", "non-blinded": "Unblinded", "not blinded": "Unblinded",
    "multicenter": "Multicentre", "multi-centre": "Multicentre", "multi-center": "Multicentre", "multicentric": "Multicentre",
}

# Column BJ dropdown.
_QUALITATIVE_SYNONYMS = {
    "focus groups": "Focus group", "focus group discussion": "Focus group", "focus group discussions": "Focus group",
    "focus-group": "Focus group", "focus-groups": "Focus group",
    "semi-structured telephone interviews": "Semi-structured phone interviews",
    "semi-structured telephone interview": "Semi-structured phone interviews",
}

# Column J spellings the reviewers use where the condition vocabulary spells it differently (J35).
_CONDITION_SPELLINGS = {"long covid": "Long Covid"}

# Country short forms the reviewers used (G14, G20-G34).
_COUNTRIES = {"united states": "USA", "united states of america": "USA", "us": "USA", "u.s.": "USA", "u.s.a.": "USA",
              "united kingdom": "UK", "u.k.": "UK", "great britain": "UK", "england": "UK", "scotland": "UK",
              "wales": "UK", "northern ireland": "UK"}

# Control-type synonyms that need no judgement about the control's content.
_CONTROL_SYNONYMS = {
    "enhanced usual care": "Enhanced TAU", "enhanced treatment as usual": "Enhanced TAU",
    "enhanced treatment-as-usual": "Enhanced TAU", "enhanced tau": "Enhanced TAU",
    "psycho-education": "Educational control", "psychoeducation": "Educational control",
    "health education": "Educational control", "education": "Educational control",
    "education control": "Educational control", "educational control": "Educational control",
    "health enhancement program": "Health Enhancement Program (HEP)",
    "health enhancement programme": "Health Enhancement Program (HEP)", "hep": "Health Enhancement Program (HEP)",
    "active control": "Active/attention control", "attention control": "Active/attention control",
    "active/attention control": "Active/attention control",
}

OUTCOME_FIELDS = (("psychological_measures", "psychological_outcomes"), ("biological_measures", "biological_outcomes"),
                  ("neural_measures", "neuroimaging_outcomes"))


# A minimally adapted common programme takes the common name (reviewer notes, 2026-10-30: "MBCT-brief" is MBCT).
_ADAPTATION = r"(?:brief|adapted|modified|abbreviated|shortened|short|lite|online|virtual|remote|telehealth|tele|digital|web-based|internet-delivered|app-based|e)"
_ADAPTED_COMMON = re.compile(r"^(?:" + _ADAPTATION + r"[\s-]+)*(MBSR|MBCT)(?:[\s-]+" + _ADAPTATION + r"|\s*\(" + _ADAPTATION + r"\))*$",
                             re.IGNORECASE)
GROUP_FIELDS = ("participant_n", "mean_age_sd", "female_n", "prior_meditation_experience")


def common_programme(value):
    """'MBCT-Brief', 'Online MBSR' and the like become MBCT / MBSR; anything else is returned unchanged."""
    m = _ADAPTED_COMMON.match(value.strip()) if isinstance(value, str) else None
    return m.group(1).upper() if m else value


def _finding(category, field, code, message):
    return {"category": category, "field": field, "code": code, "message": message}


def _key(text):
    return " ".join(text.strip().strip(".").split()).lower()


def control_type(value):
    """The AG term for a control or non-meditation comparator name; unknown names pass through."""
    if not isinstance(value, str):
        return value
    canonical = canonical_condition_type(value)
    if canonical != value:
        return canonical
    exact = {t.lower(): t for t in CONTROL_TYPES}
    key = _key(value)
    return exact.get(key) or _CONTROL_SYNONYMS.get(key) or value


def _split(value):
    depth, part, parts = 0, "", []
    for ch in value:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(part.strip())
            part = ""
        else:
            part += ch
    parts.append(part.strip())
    return [p for p in parts if p]


def _map_list(value, allowed, synonyms):
    """Map each comma-separated item onto ``allowed``; returns (new value, items left off-list)."""
    exact = {a.lower(): a for a in allowed}
    out, off = [], []
    for item in _split(value):
        key = _key(item)
        mapped = exact.get(key) or synonyms.get(key)
        if mapped is None:
            mapped = item
            off.append(item)
        for term in (mapped if isinstance(mapped, tuple) else (mapped,)):
            if term not in out:
                out.append(term)
    return ", ".join(out), off


def _is_marker(value):
    return isinstance(value, str) and re.match(r"^N/[AR]\b", value.strip()) is not None


def apply(values, *, identity=None):
    """Rewrite the record's cells to the reviewer terms in place; returns the conventions block."""
    changes, findings = [], []

    def change(category, field, old, new):
        if new != old:
            values[category][field] = new
            changes.append({"category": category, "field": field, "from": old, "to": new})

    study = values.get("study_characteristics") or {}
    if identity:
        from pipeline.study_identity import registry_fill
        before = dict(study)
        for key, finding in registry_fill(study, identity):
            changes.append({"category": "study_characteristics", "field": key, "from": before.get(key), "to": study[key]})
            findings.append({"category": "study_characteristics", **finding})
    country = study.get("country")
    if isinstance(country, str) and not _is_marker(country):
        change("study_characteristics", "country", country,
               ", ".join(_COUNTRIES.get(_key(c), c) for c in _split(country)))
    design = study.get("study_design")
    if isinstance(design, str) and not _is_marker(design):
        new, off = _map_list(design, DESIGN_TAGS, _DESIGN_SYNONYMS)
        change("study_characteristics", "study_design", design, new)
        if off:
            findings.append(_finding("study_characteristics", "study_design", "design_term_off_list",
                "Study design uses terms outside the reviewer's dropdown list: " + "; ".join(off) + "."))

    participants = values.get("participant_characteristics") or {}
    conditions = participants.get("chronic_conditions")
    if isinstance(conditions, str) and not _is_marker(conditions):
        change("participant_characteristics", "chronic_conditions", conditions,
               ", ".join(_CONDITION_SPELLINGS.get(_key(c), c) for c in _split(conditions)))
        items = _split(participants["chronic_conditions"])
        statuses = {c: condition_status(c) for c in items}
        if len(items) > 1 and any(s == "included" for s in statuses.values()):
            excluded = [c for c, s in statuses.items() if s == "excluded"]
            details = participants.get("chronic_condition_details")
            details = details.lower() if isinstance(details, str) else ""
            # A comorbidity already described in Details leaves Type (reviewer notes: "HIV comorbid with
            # depression or chronic pain": depression and chronic pain go in the second column).
            moved = [c for c in excluded if c.lower() in details]
            if moved:
                change("participant_characteristics", "chronic_conditions", participants["chronic_conditions"],
                       ", ".join(c for c in items if c not in moved))
                findings.append(_finding("participant_characteristics", "chronic_conditions", "comorbidity_moved_to_details",
                    "Removed " + ", ".join(moved) + " from Chronic condition (type): a comorbidity the review does not include "
                    "as a population, already described in Chronic condition details."))
            excluded = [c for c in excluded if c not in moved]
            if excluded:
                findings.append(_finding("participant_characteristics", "chronic_conditions", "condition_not_included_in_type",
                    "Chronic condition (type) lists " + ", ".join(excluded) + ", which the review does not include as a population; "
                    "the reviewer keeps only included conditions here and puts comorbidities in Chronic condition details."))

    intervention = values.get("meditation_intervention") or {}
    programme = intervention.get("intervention_type")
    if isinstance(programme, str) and not _is_marker(programme):
        change("meditation_intervention", "intervention_type", programme, common_programme(programme))

    _single_control_set(values, change, findings)

    control = values.get("control_condition") or {}
    kind = control.get("intervention_type")
    if isinstance(kind, str):
        change("control_condition", "intervention_type", kind, control_type(kind))
        if control["intervention_type"] not in CONTROL_TYPES:
            findings.append(_finding("control_condition", "intervention_type", "control_type_off_list",
                f"Control type '{control['intervention_type']}' is not on the reviewer's list ({', '.join(CONTROL_TYPES)})."))
    comparator = values.get("comparator_condition") or {}
    kinds = comparator.get("intervention_type")
    if isinstance(kinds, list):
        mapped = [control_type(k) for k in kinds]
        if mapped != kinds:
            change("comparator_condition", "intervention_type", deepcopy(kinds), mapped)

    qualitative = values.get("phenomenological_assessment") or {}
    method = qualitative.get("qualitative_method_type")
    if isinstance(method, str) and not _is_marker(method):
        new, off = _map_list(method, QUALITATIVE_TYPES, _QUALITATIVE_SYNONYMS)
        change("phenomenological_assessment", "qualitative_method_type", method, new)
        if off:
            findings.append(_finding("phenomenological_assessment", "qualitative_method_type", "qualitative_type_off_list",
                "Qualitative method uses terms outside the reviewer's list: " + "; ".join(off) + "."))

    findings.extend(uncontrolled_control_findings(values))
    for category, field in OUTCOME_FIELDS:
        text = (values.get(category) or {}).get(field)
        if isinstance(text, str):
            for estimate, low, high, quoted in estimates_outside_ci(text):
                findings.append(_finding(category, field, "estimate_outside_ci",
                    f"The estimate {estimate} lies outside its own interval ({low} to {high}) in \"{quoted}\"; "
                    "a sign or a number is probably wrong. Check against the source table."))
    return {"version": VERSION, "changes": changes, "findings": findings}


def _uncontrolled(values):
    design = (values.get("study_characteristics") or {}).get("study_design")
    # A within-subject comparison has a control condition in the same people (Cummins: mind-wandering).
    return isinstance(design, str) and "Uncontrolled/Single-arm" in design and "within-subject" not in design.lower()


def _single_control_set(values, change, findings):
    """Control columns hold N/A, not N/R, in a single-arm study, and a control group that repeats the
    meditation group is reported once (reviewer notes: one set of columns; uncontrolled means N/A)."""
    if _uncontrolled(values):
        for category in ("control_group", "control_condition"):
            for field, value in list((values.get(category) or {}).items()):
                if value is None or (isinstance(value, str) and value.strip() == "N/R"):
                    change(category, field, value, "N/A")
    meditation, control = values.get("meditation_group") or {}, values.get("control_group") or {}
    shared = [meditation.get(f) for f in GROUP_FIELDS[:3]]
    if (all(not _is_marker(v) and v is not None for v in shared)
            and shared == [control.get(f) for f in GROUP_FIELDS[:3]]):
        for field in GROUP_FIELDS:
            if field in control:
                change("control_group", field, control[field], "N/A")
        findings.append(_finding("control_group", "participant_n", "control_group_repeats_meditation_group",
            "The control group repeated the meditation group's N, age and female N (meditation used as the active control); "
            "it is reported once, under Meditation group, and the Control group columns are N/A."))


def uncontrolled_control_findings(values):
    """An uncontrolled (single-arm) study should have N/A in every control column (reviewer feedback, 2026-10-30, Deo AG)."""
    if not _uncontrolled(values):
        return []
    out = []
    for category in ("control_group", "control_condition"):
        for field, value in (values.get(category) or {}).items():
            if not (isinstance(value, str) and value.strip().startswith("N/A")):
                out.append(_finding(category, field, "uncontrolled_control_not_na",
                    f"The study design is uncontrolled/single-arm, but this control column holds {value!r}; the reviewer expects N/A "
                    "(or the arm belongs in another set of columns)."))
    return out


_NUM = r"[−–-]?\d+(?:\.\d+)?"
# "0.42 (95% CI: -0.86 to 0.02)", "-0.15 (-0.34 to 0.02)", "M change = 0.04; 95% CI: -0.35 to 0.46"
_CI = re.compile(
    r"(?P<est>" + _NUM + r")\s*(?:\(|\[|;|,)\s*(?:95\s*%\s*CI\s*[:=,]?\s*)?"
    r"(?P<lo>" + _NUM + r")\s*(?:to|–|—|,)\s*(?P<hi>" + _NUM + r")\s*(?=[)\];,]|$)", re.IGNORECASE)


def _float(text):
    return float(text.replace("−", "-").replace("–", "-"))


def estimates_outside_ci(text):
    """(estimate, low, high, quoted text) for each estimate that lies outside the interval printed right after it."""
    found = []
    for m in _CI.finditer(text):
        before = text[max(0, m.start() - 12):m.start()]
        if re.search(r"(?:\bn|N|=)\s*$", before) and "=" not in before[-3:]:
            continue
        if not re.search(r"CI", m.group(0)) and not re.search(r"\(|\[", m.group(0)):
            continue
        try:
            est, lo, hi = _float(m.group("est")), _float(m.group("lo")), _float(m.group("hi"))
        except ValueError:
            continue
        if lo > hi or "%" in text[m.end(): m.end() + 1]:
            continue
        # A range like "(40 to 50 minutes)" or "(2019 to 2021)" is not an interval around this estimate.
        if est.is_integer() and lo.is_integer() and hi.is_integer() and "CI" not in m.group(0):
            continue
        if not lo <= est <= hi:
            found.append((m.group("est"), m.group("lo"), m.group("hi"), m.group(0).strip()))
    return found
