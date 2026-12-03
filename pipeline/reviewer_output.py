"""Lossless reviewer presentation over canonical extracted values.

This projection is not factual validation. It never changes availability,
removes answers, infers a comparator slot or shortens substantive prose.
Canonical answers and supplied association evidence remain available alongside
readable values; consumers must not feed display strings back into the gate.
"""
from collections.abc import Mapping
from copy import deepcopy
import re

VERSION = "reviewer-output-v1"
_COMPARATOR_CATEGORY = "comparator_condition"
_AGE = re.compile(r"(?P<label>[Mm]ean\s*[:=]?\s*)?(?P<mean>\d+(?:\.\d+)?)\s*±\s*(?P<sd>\d+(?:\.\d+)?)(?P<unit>\s+years?)?")
_ALIASES = {
    "mindfulness-based stress reduction": "MBSR",
    "mindfulness based stress reduction": "MBSR",
    "mindfulness-based cognitive therapy": "MBCT",
    "mindfulness based cognitive therapy": "MBCT",
    "cognitive behavioral therapy": "CBT",
    "cognitive behavioural therapy": "CBT",
    "cognitive-behavioral therapy": "CBT",
    "cognitive-behavioural therapy": "CBT",
    "cognitive-behavioral therapy (cbt)": "CBT",
    "cognitive-behavioural therapy (cbt)": "CBT",
    "cognitive behavioral therapy (cbt)": "CBT",
    "cognitive behavioural therapy (cbt)": "CBT",
    "mindfulness-based stress reduction (mbsr)": "MBSR",
    "mindfulness-based cognitive therapy (mbct)": "MBCT",
}
_INFERENCE = re.compile(r"\bp\s*[<=>]\s*\.?\d|\b(?:\d+(?:\.\d+)?\s*%\s*)?(?:CI|confidence interval)\b|\b(?:t|F|χ²|chi-square)\s*\([^)]*\)\s*=", re.I)
_STATISTIC = re.compile(r"\b(?:mean|SD|median|effect size|Cohen['’]?s?\s+d|r|β)\s*[:=]\s*[−-]?\d|\d+(?:\.\d+)?\s*%", re.I)
_TYPE_DETAILS = re.compile(r"(?:^|[;\n])\s*(?:dose|description|adaptations?|sessions?|duration|home practice)\s*:", re.I)


def comparator_display(value):
    """Render valid ordered slots without interpreting compound type labels.

    This display alone is deliberately not reversible (labels may contain
    semicolons). The exact canonical array is required for round trips.
    """
    if value is None:
        return None
    if (not isinstance(value, list) or not 1 <= len(value) <= 2
            or any(item is not None and not isinstance(item, str) for item in value)):
        raise ValueError("Comparator Type must be an ordered one- or two-slot string/null array.")
    return "; ".join("unresolved" if item is None else _type_name(item) for item in value)


def _type_name(value):
    # Only whole-name aliases: no substring replacements, splitting, inferred
    # standard protocols, adaptation removal or compound-label reclassification.
    return _ALIASES.get(value.casefold(), value)


def _associations(evidence):
    declarations = []
    def collect(value):
        if isinstance(value, Mapping):
            if "comparator_slots" in value:
                declarations.append(deepcopy(value["comparator_slots"]))
            for key, child in value.items():
                if key != "comparator_slots":
                    collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
    collect(evidence)
    return declarations


def build_reviewer_output(values, *, field_availability=None, evidence=None, slot_metadata=None):
    """Return a versioned, advisory projection; leave all supplied inputs intact.

    ``values`` is the canonical category -> field -> value mapping. Optional
    evidence may contain multiple or contradictory comparator declarations;
    they are retained verbatim, never resolved by presentation code.
    """
    if not isinstance(values, Mapping):
        raise TypeError("Reviewer values must be a category mapping")
    canonical, display = deepcopy(dict(values)), deepcopy(dict(values))
    issues = []
    comparator = {"ordered_types": None, "key_present": False,
                  "associations": _associations(evidence),
                  "slot_metadata": deepcopy(slot_metadata)}
    for category, fields in canonical.items():
        if not isinstance(fields, Mapping):
            continue
        for key, value in fields.items():
            def flag(code, message):
                issues.append({"category": category, "field": key, "code": code,
                               "severity": "advisory", "message": message})
            if category == _COMPARATOR_CATEGORY and key == "intervention_type":
                comparator["ordered_types"] = deepcopy(value)
                comparator["key_present"] = True
                try:
                    display[category][key] = comparator_display(value)
                except ValueError as exc:
                    flag("comparator_display_unavailable", str(exc))
                continue
            if not isinstance(value, str):
                continue
            if key == "mean_age_sd" and (match := _AGE.fullmatch(value)):
                display[category][key] = f"{match['mean']} ({match['sd']})"
            if key == "intervention_type":
                display[category][key] = _type_name(value)
            if key.endswith("_outcomes") and _INFERENCE.search(value):
                flag("outcome_inferential_statistics", "Move p-values, confidence intervals and test statistics out of the concise outcome answer; review against the source. Answer retained.")
            if key.endswith("_key_results") and (_INFERENCE.search(value) or _STATISTIC.search(value)):
                flag("key_results_numeric_statistics", "Key results should describe constructs qualitatively; review numerical statistics for placement. Answer retained.")
            if (key == "intervention_type" or key.endswith("_measure_type")) and _TYPE_DETAILS.search(value):
                flag("type_contains_labeled_details", "Type contains explicitly labeled programme/measure details; review placement in Dose or Description/Details. Answer retained.")
    return {"contract_version": VERSION, "values": display, "canonical_values": canonical,
            "field_availability": deepcopy(field_availability), "comparator_slots": comparator,
            "issues": issues}
