"""Deterministic calculations and source checks; these do not adjudicate truth."""
import re
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

from pipeline.extraction_models import BaselineSum, FemaleFromMale, FemalePercentage, StudyCharacteristics


def filename_study_id(filename):
    """Only the explicit review/study-id convention; generic numeric names abstain."""
    ids = re.findall(r"(?:^|[_\- ])(?:study|review)[_\- ]?id[_\- ]+(\d+)(?=[_\- .]|$)",
                     Path(filename).name, flags=re.I)
    return ids[0] if len(ids) == 1 else None


def female_from_male(male_count, denominator):
    """Group N minus reported males when both are known integers, else N/R."""
    if type(male_count) is not int or type(denominator) is not int or not 0 <= male_count <= denominator:
        return "N/R"
    return denominator - male_count


def female_calculation(calc):
    """The count implied by either permitted female calculation (dict form)."""
    if calc["kind"] == "female_from_male":
        return female_from_male(calc["male_count"], calc["denominator"])
    return female_count(calc["percentage"], calc["denominator"], calc["rounding"])


def female_count(percentage, denominator, rounding="nearest_unspecified"):
    """Return the female count a reported percentage implies: the sole compatible integer when precision fixes one, else the nearest whole number."""
    if type(denominator) is not int or denominator <= 0 or rounding == "unknown":
        return "N/R"
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?", percentage.strip())
    if not match:
        return "N/R"
    number = match[1]
    p = Fraction(number)
    if not 0 <= p <= 100:
        return "N/R"
    digits = len(number.split(".")[1]) if "." in number else 0
    half = Fraction(1, 2 * 10 ** digits)
    low, high = max(Fraction(0), p-half)*denominator/100, min(Fraction(100), p+half)*denominator/100
    first = -(-low.numerator // low.denominator)
    last = high.numerator // high.denominator
    # Tie-breaking can exclude only the endpoints. Avoid scanning a large N.
    def fits(n):
        if rounding == "nearest_unspecified":
            return True
        if rounding not in {"half_up", "half_even"}:
            return False
        exact = Fraction(100*n, denominator)
        if exact not in {p-half, p+half}:
            return True
        rounded = (Decimal(exact.numerator)/Decimal(exact.denominator)).quantize(
            Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP if rounding == "half_up" else ROUND_HALF_EVEN)
        return rounded == Decimal(number)
    if first <= last and not fits(first):
        first += 1
    if first <= last and not fits(last):
        last -= 1
    if first == last and fits(first):
        return first
    # Several whole numbers display as this percentage, or none does exactly (a
    # differently rounded source): the reviewer rule (2026-10-24) takes the nearest
    # whole number to percentage x N, rounding halves up.
    exact = p * denominator / 100
    return int((exact + Fraction(1, 2)).numerator // (exact + Fraction(1, 2)).denominator)


def _known_context(value):
    """Compare only explicit source labels; do not infer semantic equivalence."""
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.split()).casefold()
    if normalized in {"", "unknown", "unspecified", "unreported", "not reported", "not specified",
                      "n/r", "n/a", "null", "unclear"}:
        return None
    return normalized


def _same_context(left, right, *, include_group=True, include_timepoint=True):
    keys = ("group", "population", "timepoint") if include_group else ("population", "timepoint")
    if not include_timepoint:
        keys = tuple(k for k in keys if k != "timepoint")
    return all(_known_context(left.get(key)) is not None
               and _known_context(left.get(key)) == _known_context(right.get(key)) for key in keys)


def validate_category(category, response, anchors, study_id, *, anchor_capabilities=None, context_scope=None):
    """Check a typed response and return values, audit, and review findings.

    Invalid evidence contracts fail the category. Source inconsistencies remain
    explicit review findings and are never silently corrected.
    """
    values = response.values.model_dump()
    records = response.evidence
    if len(records) != len(values) or {r.field for r in records} != set(values):
        raise ValueError("Exactly one evidence entry is required for every field")
    findings, audit = [], []

    def check_anchors(cited, visual, field):
        if set(cited) - anchors:
            raise ValueError(f"Unknown evidence anchor for {field}")
        if set(visual) - set(cited):
            raise ValueError(f"Visual anchors must be cited evidence anchors: {field}")
        if visual and anchor_capabilities is None:
            raise ValueError(f"Visual evidence requires an attached-pixel inventory: {field}")
        if anchor_capabilities is not None:
            for anchor in cited:
                available = anchor_capabilities.get(anchor, {})
                if anchor in visual and not available.get("pixels_attached", False):
                    raise ValueError(f"Visual evidence requires attached pixels: {field}")
                if anchor not in visual and not available.get("text_available", False):
                    raise ValueError(f"Nonvisual evidence requires available text: {field}")

    for record in records:
        field, value = record.field, values[record.field]
        calculation_missingness = "unresolved_attribution"
        check_anchors(record.anchors, record.visual_anchors, field)
        if record.basis in {"reported", "interpreted", "derived", "not_applicable"} and not record.anchors:
            raise ValueError(f"Source anchors required for {field}")
        if record.basis in {"interpreted", "not_reported", "not_applicable", "derived"} and not record.note.strip():
            raise ValueError(f"Explanation required for {field}")
        if record.basis == "not_reported" and value != "N/R":
            raise ValueError(f"Not-reported evidence requires N/R: {field}")
        elif record.basis == "not_applicable" and value != "N/A":
            raise ValueError(f"Not-applicable evidence requires N/A: {field}")
        elif record.basis in {"reported", "interpreted"} and value in ("N/R", "N/A", None):
            raise ValueError(f"Reported/interpreted evidence cannot use a missing marker: {field}")
        if record.basis == "not_reported":
            if record.missingness_reason is None:
                raise ValueError(f"Missingness reason required for N/R: {field}")
            if record.missingness_reason == "not_found_in_supplied_evidence" and record.anchors:
                raise ValueError(f"Information not found must use empty anchors: {field}")
            if record.missingness_reason in {"unresolved_attribution", "source_conflict"} and not record.anchors:
                raise ValueError(f"Attribution/conflict missingness requires source anchors: {field}")
            if record.missingness_reason == "incomplete_scope":
                findings.append(f"{category}.{field}: missing answer remains limited by supplied evidence scope")
            elif context_scope == "selected_sections" and record.missingness_reason == "not_found_in_supplied_evidence":
                findings.append(f"{category}.{field}: not found in selected sections; broader source coverage remains unassessed")
        elif record.missingness_reason is not None:
            raise ValueError(f"Missingness reason is only supplied with not_reported evidence: {field}")
        calculation = record.calculation
        if (record.basis == "derived") != (calculation is not None):
            raise ValueError(f"Derived basis and calculation must occur together: {field}")
        if calculation is not None:
            if value != "N/R":
                raise ValueError("Model must leave derived values N/R for deterministic computation")
            if isinstance(calculation, BaselineSum):
                if category != "participant_characteristics" or field != "total_sample_n":
                    raise ValueError("Baseline sum is only permitted for baseline total")
                if _known_context(record.timepoint) != "baseline":
                    raise ValueError("Derived total_sample_n requires explicit baseline timepoint evidence")
                groups = calculation.groups
                if any(not g.anchors or set(g.anchors)-anchors for g in groups):
                    raise ValueError("Baseline inputs require valid source anchors")
                for group in groups:
                    if set(group.anchors) - set(record.anchors):
                        raise ValueError("Baseline input anchors must also be cited by the field")
                    check_anchors(group.anchors, set(group.anchors) & set(record.visual_anchors), field)
                unique = len({_known_context(g.group) for g in groups}) == len(groups)
                population = _known_context(record.population)
                compatible = population is not None and all(
                    _known_context(g.population) == population and _known_context(g.group) is not None for g in groups)
                if len(groups) >= 2 and unique and calculation.complete_nonoverlapping and compatible:
                    values[field] = sum(g.count for g in groups)
                else:
                    findings.append("Baseline sum is incomplete, overlapping, or has unknown/incompatible population; retained N/R")
            elif isinstance(calculation, (FemalePercentage, FemaleFromMale)):
                if category not in {"meditation_group", "control_group"} or field != "female_n":
                    raise ValueError("Percentage conversion is only permitted for group female_n")
                if _same_context(calculation.model_dump(), record.model_dump()):
                    values[field] = female_calculation(calculation.model_dump())
                else:
                    findings.append(f"{category}.female_n: percentage group/population/timepoint is unknown or incompatible; retained N/R")
                if values[field] == "N/R":
                    findings.append(f"{category}.female_n: percentage does not identify one count")
                n_record = next(r for r in records if r.field == "participant_n")
                if (type(values["participant_n"]) is int and calculation.denominator is not None
                        and _same_context(n_record.model_dump(), record.model_dump())
                        and values["participant_n"] != calculation.denominator):
                    values[field] = "N/R"
                    calculation_missingness = "source_conflict"
                    findings.append(f"{category}: percentage denominator differs from group N for the same population/timepoint; retained N/R")
        if category in {"meditation_group", "control_group"} and type(values[field]) is int:
            if _known_context(record.group) is None:
                raise ValueError(f"Attributable group required for {field}")
        if type(values[field]) is int and field in {"total_sample_n", "participant_n", "female_n"}:
            if (_known_context(record.timepoint) is None or _known_context(record.population) is None) and not record.note.strip():
                raise ValueError(f"Unknown count population/timepoint requires an explanatory note: {field}")
        final_record = {**record.model_dump(), "model_value": value, "final_value": values[field]}
        if record.basis == "derived" and values[field] == "N/R":
            final_record["missingness_reason"] = calculation_missingness
        audit.append(final_record)
    if category in {"meditation_group", "control_group"}:
        if any(v == "N/A" for v in values.values()) and not all(v == "N/A" for v in values.values()):
            raise ValueError("An absent group requires N/A for all four fields; existing-group omissions use N/R")
        by_field = {r.field: r for r in records}
        n, female = values["participant_n"], values["female_n"]
        nr, fr = by_field["participant_n"], by_field["female_n"]
        if type(n) is int and type(female) is int and _same_context(nr.model_dump(), fr.model_dump()) and female > n:
            findings.append(f"{category}: female count exceeds group N for the same population/timepoint")
    if category == "study_characteristics":
        for field in ("first_author", "paper_title"):
            if values[field] in {"N/R", "N/A"}:
                findings.append(f"Required identification missing: {field}")
        doi = values["doi"]
        if doi != "N/R" and not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
            findings.append("Malformed or non-bare DOI requires review")
        values = StudyCharacteristics.model_validate({
            **values, "study_id": study_id, "meets_inclusion_criteria": None,
        }).model_dump()
        workflow_audit = {}
        for field, note in (
            ("study_id", "Supplied by Python using the explicit filename review-ID rule."),
            ("meets_inclusion_criteria", "Eligibility assessment is paused; supplied as null by Python."),
        ):
            workflow_audit[field] = {
                "field": field, "basis": "workflow", "anchors": [], "note": note,
                "visual_anchors": [], "group": None, "population": None, "timepoint": None,
                "missingness_reason": None, "calculation": None,
                "model_value": None, "final_value": values[field],
            }
        audit = [workflow_audit["study_id"], *audit, workflow_audit["meets_inclusion_criteria"]]
    return values, audit, findings


