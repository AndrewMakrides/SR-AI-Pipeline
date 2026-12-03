"""Additive v2 validation for the full schema; never adjudicates paper truth.

The original four categories delegate unchanged. New-category evidence errors
are findings, so a typed answer remains available for content review while its
runtime output can be withheld. Structural drafts and source audit failures are
distinct. No model repair, arm selection, semantic matching or pooling occurs.
"""
import re
from copy import deepcopy
from decimal import Decimal, InvalidOperation, localcontext

# Bumped when a finding's conditions change (v1.1: Presence No dependents inherit the presence scope).
VERSION = "full-schema-validation-v1.1"

from pipeline.extraction_models import CATEGORIES as ORIGINAL_CATEGORIES
from pipeline.extraction_validation import (
    _known_context, _same_context, female_calculation, validate_category,
)

COMPARATOR_GROUPS = ("comparator_group_1", "comparator_group_2")
GROUP_FIELDS = ("participant_n", "mean_age_sd", "female_n", "prior_meditation_experience")
PRESENCE_PREFIXES = {
    "psychological_measures": "psychological",
    "biological_measures": "biological",
    "neural_measures": "neuroimaging",
    "phenomenological_assessment": "qualitative",
}
OUTCOME_FIELDS = {f"{prefix}_outcomes" for prefix in PRESENCE_PREFIXES.values()}
BASELINE_ONLY = re.compile(r"(?:at\s+)?(?:baseline|screening|pre-?intervention|pre-?programme|T0|enrol(?:l)?ment)(?:\s+only)?\.?", re.I)


def _dump(value):
    return value.model_dump() if hasattr(value, "model_dump") else deepcopy(value)


def _finding(category, field, code, message, kind="structural"):
    return {
        "code": code, "category": category, "field": field, "kind": kind,
        "message": message, "blocks_completion": kind == "structural",
        "blocks_runtime_validation": kind in {"structural", "citation"},
    }


def _check_anchors(cited, visual, known, capabilities, category, field, findings):
    cited, visual, known = set(cited), set(visual), set(known)
    issues = []
    if cited - known:
        issues.append("cited anchors are outside the supplied packet")
    if visual - cited:
        issues.append("visual anchors are not a subset of cited anchors")
    if capabilities is None:
        if cited:
            issues.append("actual text/pixel capabilities were not supplied")
    else:
        for anchor in sorted(cited & known):
            capability = capabilities.get(anchor, {})
            if anchor in visual and not capability.get("pixels_attached", False):
                issues.append(f"{anchor} has no attached pixels")
            elif anchor not in visual and not capability.get("text_available", False):
                issues.append(f"{anchor} has no substantive supplied text")
    if issues:
        findings.append(_finding(category, field, "unavailable_source_evidence", "; ".join(issues), "citation"))
    return not issues


def _scope(record, context_scope, category, field, findings):
    scope = record.get("assessed_scope")
    if not isinstance(scope, str) or not scope.strip():
        findings.append(_finding(category, field, "missing_assessed_scope", "Assessed absence/uncertainty requires the supplied scope label."))
    elif context_scope is not None and scope != context_scope:
        findings.append(_finding(category, field, "scope_mismatch", f"Assessed scope {scope!r} differs from actual supplied scope {context_scope!r}."))
    if context_scope == "selected_sections":
        findings.append(_finding(category, field, "limited_scope_assessment", "Assessment concerns selected supplied sections; omitted material remains unassessed.", "review"))


def _slots(record, category, field, anchors, capabilities, findings):
    slots = record.get("comparator_slots", [])
    numbers = [slot["slot"] for slot in slots]
    if len(numbers) != len(set(numbers)):
        findings.append(_finding(category, field, "duplicate_comparator_slot", "Comparator evidence repeats a slot; no entry was discarded."))
    for slot in slots:
        _check_anchors(slot["anchors"], slot["visual_anchors"], anchors, capabilities, category, field, findings)
        # Arm identity and field-value evidence are separate. A known source arm
        # can have an unreported female count with no supporting value passage.
        # Its independently checked slot anchors must not invent value evidence.
        if slot["status"] == "present":
            if _known_context(slot.get("source_arm")) is None:
                findings.append(_finding(category, field, "missing_source_arm", "A present comparator requires its original source arm label."))
            if not slot["anchors"]:
                findings.append(_finding(category, field, "missing_arm_evidence", "A present comparator requires source evidence.", "citation"))
        elif slot["status"] == "absent" and slot.get("source_arm") is not None:
            findings.append(_finding(category, field, "absent_slot_has_arm", "An absent slot cannot also identify an existing source arm."))
        elif slot["status"] == "unresolved":
            findings.append(_finding(category, field, "unresolved_comparator_slot", f"Comparator slot {slot['slot']} remains unresolved."))
    if record.get("extra_source_arms"):
        findings.append(_finding(category, field, "comparator_capacity_exceeded", "Additional source arms require review: " + "; ".join(record["extra_source_arms"])))
    return slots


def _decimal_mean(value):
    """Finite source decimals only; bound pathological exponents, not precision."""
    try:
        if not isinstance(value, str) or len(value) > 256:
            raise ValueError("mean must be a reported decimal string")
        result = Decimal(value)
        if not result.is_finite() or abs(result.adjusted()) > 1000:
            raise ValueError("nonfinite or unsupported mean magnitude")
        return result
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Mean difference requires finite reported decimal means") from exc


def calculate_mean_difference(calculation):
    """Return exact Decimal subtraction plus its label; never infer significance.

    Source availability is checked by the caller. This helper verifies the
    declared comparison contexts without guessing that two labels are synonyms.
    """
    calc = _dump(calculation)
    if calc["kind"] != "mean_difference" or calc["reported_difference_available"]:
        raise ValueError("Do not replace a supplied reported difference with a calculated difference")
    left, right = calc["minuend"], calc["subtrahend"]
    if left["statistic"] != "mean" or right["statistic"] != "mean":
        raise ValueError("Only reported means permit mean differences")
    for key in ("measure", "scale", "units", "population"):
        if _known_context(left[key]) is None or _known_context(left[key]) != _known_context(right[key]):
            raise ValueError(f"Mean difference requires known compatible {key}")
    for item in (left, right):
        if any(_known_context(item[key]) is None for key in ("group", "timepoint")):
            raise ValueError("Mean difference requires known groups and timepoints")
    if calc["comparison"] == "between_groups":
        if _known_context(left["timepoint"]) != _known_context(right["timepoint"]) or _known_context(left["group"]) == _known_context(right["group"]):
            raise ValueError("Between-group difference needs distinct groups at the same timepoint")
    elif calc["comparison"] == "within_group":
        if _known_context(left["group"]) != _known_context(right["group"]) or _known_context(left["timepoint"]) == _known_context(right["timepoint"]):
            raise ValueError("Within-group difference needs the same group at distinct identified timepoints")
    else:
        raise ValueError("Unsupported mean comparison")
    a, b = _decimal_mean(left["mean"]), _decimal_mean(right["mean"])
    exponent = min(a.as_tuple().exponent, b.as_tuple().exponent)
    with localcontext() as ctx:
        ctx.prec = max(a.adjusted(), b.adjusted(), 0) - exponent + 4
        result = a - b
    number = format(result, "f")
    direction = f"{left['group']} at {left['timepoint']} minus {right['group']} at {right['timepoint']}"
    text = (f"Calculated mean difference ({calc['comparison']}; {left['measure']}; "
            f"scale {left['scale']}; population {left['population']}; {direction}): "
            f"{left['mean']} minus {right['mean']} = {number} {left['units']}.")
    return {"value": number, "units": left["units"], "direction": direction, "text": text}


def _female(record, values, records, category, findings):
    calc = record["calculation"]
    if category not in COMPARATOR_GROUPS or record["field"] != "female_n" or values["female_n"] != "N/R":
        findings.append(_finding(category, record["field"], "unsupported_calculation", "Only a comparator female_n N/R placeholder permits female-percentage computation."))
        return
    if _same_context(calc, record):
        result = female_calculation(calc)
    else:
        result = "N/R"
        findings.append(_finding(category, "female_n", "female_context_unknown", "Percentage group/population/timepoint is unknown or incompatible; retained N/R.", "review"))
    nrecord = next(r for r in records if r["field"] == "participant_n")
    if type(values["participant_n"]) is int and calc["denominator"] is not None and _same_context(nrecord, record) and values["participant_n"] != calc["denominator"]:
        result = "N/R"
        findings.append(_finding(category, "female_n", "female_denominator_conflict", "Percentage denominator differs from group N for the same population/timepoint; retained N/R.", "review"))
    if result == "N/R":
        findings.append(_finding(category, "female_n", "female_count_not_unique", "Percentage does not establish one valid female count; source percentage retained.", "review"))
    values["female_n"] = result


def validate_full_category(category, response, anchors, study_id, *, anchor_capabilities=None, context_scope=None):
    """Validate typed values/evidence and return values, audit, findings.

    Schema errors raise ValueError/Pydantic ValidationError. Typed drafts and
    evidence defects return explicit findings without altering the source answer.
    Calculations are the only authorized numerical value additions.
    """
    if category in ORIGINAL_CATEGORIES:
        return validate_category(category, response, anchors, study_id,
                                 anchor_capabilities=anchor_capabilities, context_scope=context_scope)
    # Lazy import keeps registry/model construction independent of validation.
    from pipeline.full_schema_models import RESPONSE_MODELS
    if category not in RESPONSE_MODELS:
        raise ValueError(f"Unknown full-schema category: {category}")
    typed = RESPONSE_MODELS[category].model_validate(_dump(response))
    values = typed.values.model_dump()
    records = [_dump(record) for record in typed.evidence]
    if len(records) != len(values) or {r["field"] for r in records} != set(values):
        raise ValueError("Exactly one evidence entry is required for every model field")
    findings, audit = [], []
    prefix = PRESENCE_PREFIXES.get(category)
    presence_field = f"{prefix}_outcome_present" if prefix else None
    for record in records:
        field, basis = record["field"], record["basis"]
        original = deepcopy(values[field])
        is_presence = field == presence_field
        cited = _check_anchors(record["anchors"], record["visual_anchors"], anchors, anchor_capabilities, category, field, findings)
        if basis in {"reported", "interpreted", "derived"} and not record["anchors"]:
            findings.append(_finding(category, field, "missing_source_anchor", "Reported/interpreted/calculated content requires source evidence.", "citation"))
            cited = False
        if basis != "reported" and not record["note"].strip():
            findings.append(_finding(category, field, "missing_evidence_explanation", "Interpretation, missingness, absence or calculations require an explanation."))
        if original is None and not is_presence:
            findings.append(_finding(category, field, "unfilled_substantive_field", "Substantive field remains a null draft."))
        if isinstance(original, list) and any(item in ("N/R", "N/A", None) for item in original) and not record["note"].strip():
            findings.append(_finding(category, field, "unexplained_comparator_placeholder", "Comparator absence, missing-type and unresolved placeholders require an explanation without collapsing their positions."))
        if basis == "not_reported":
            if original != "N/R":
                findings.append(_finding(category, field, "missingness_value_mismatch", "Not-reported evidence requires N/R."))
            if not record["missingness_reason"]:
                findings.append(_finding(category, field, "missing_missingness_reason", "N/R requires its missingness reason."))
            if record["missingness_reason"] in {"source_conflict", "unresolved_attribution"} and not record["anchors"]:
                findings.append(_finding(category, field, "missing_ambiguity_evidence", "Source conflict or attribution uncertainty needs source anchors.", "citation"))
            if record["missingness_reason"] == "not_found_in_supplied_evidence" and record["anchors"]:
                findings.append(_finding(category, field, "not_found_has_value_evidence", "Information not found requires empty field-value anchors; comparator identity anchors remain separate.", "citation"))
            if record["missingness_reason"] == "incomplete_scope" or context_scope == "selected_sections":
                findings.append(_finding(category, field, "limited_scope_missingness", "N/R is limited to the supplied scope; omitted material remains unassessed.", "review"))
        elif basis == "not_applicable":
            if original not in ("N/A", ["N/A"]):
                findings.append(_finding(category, field, "inapplicable_value_mismatch", "Not-applicable evidence requires N/A or the both-absent comparator shorthand."))
            # With Presence No the dependent N/A fields inherit the presence record's scope,
            # which is checked once on that record; flagging each of them again is noise.
            if not record["anchors"] and not (presence_field and not is_presence and values.get(presence_field) == "No"):
                _scope(record, context_scope, category, field, findings)
        elif basis == "assessed_absence":
            if original not in ("No", "N/A", "None", ["N/A"]):
                findings.append(_finding(category, field, "absence_value_mismatch", "Assessed absence requires an appropriate explicit absence value."))
            if not is_presence:
                _scope(record, context_scope, category, field, findings)
        elif basis == "unresolved":
            if original is not None and not (isinstance(original, list) and None in original):
                findings.append(_finding(category, field, "unresolved_value_mismatch", "Unresolved evidence requires an unresolved null assessment/slot."))
            if not is_presence:
                _scope(record, context_scope, category, field, findings)
        elif basis in {"reported", "interpreted"} and original in ("N/R", "N/A", None):
            findings.append(_finding(category, field, "reported_missing_marker", "Reported/interpreted scalar values cannot be missing markers."))
        if record["missingness_reason"] and basis not in {"not_reported", "unresolved"}:
            findings.append(_finding(category, field, "unexpected_missingness_reason", "Missingness reason is only applicable to not-reported or unresolved evidence."))
        if is_presence:
            role = record["assessment_role"]
            if original != "Yes":
                _scope(record, context_scope, category, field, findings)
            # Yes is proven by the anchored post-baseline administration (basis reported or
            # interpreted); the optional role may only confirm it, never contradict it.
            if original == "Yes" and (basis not in {"reported", "interpreted"} or role not in {"outcome", None}):
                findings.append(_finding(category, field, "presence_role_conflict", "Presence Yes requires anchored post-baseline administration and no absence role."))
            elif original == "No" and (basis != "assessed_absence" or role not in {"baseline_only", "not_assessed"}):
                findings.append(_finding(category, field, "absence_role_conflict", "Presence No requires an assessed absence (baseline-only or not assessed)."))
            elif original is None:
                if basis != "unresolved" or role != "unclear" or not record["note"].strip() or not record["missingness_reason"]:
                    findings.append(_finding(category, field, "unassessed_presence", "Null Presence needs reviewed uncertainty, its reason and assessed scope."))
                else:
                    findings.append(_finding(category, field, "unresolved_outcome_presence", record["note"], "review"))
        slots = _slots(record, category, field, anchors, anchor_capabilities, findings)
        if category in COMPARATOR_GROUPS or category == "comparator_condition":
            if category in COMPARATOR_GROUPS:
                expected = {int(category[-1])}
            elif field == "intervention_type":
                expected = {1, 2}
            else:
                expected = {int(field[-1])}
            if not expected <= {s["slot"] for s in slots}:
                findings.append(_finding(category, field, "missing_slot_association", "Comparator evidence must retain its numbered source-slot association(s)."))
            if category in COMPARATOR_GROUPS:
                for slot in slots:
                    if slot["slot"] in expected and slot["status"] == "present" and _known_context(record["group"]) != _known_context(slot["source_arm"]):
                        findings.append(_finding(category, field, "group_slot_label_conflict", "Group evidence and comparator slot must retain the same original source arm label."))
        elif slots or record.get("extra_source_arms"):
            findings.append(_finding(category, field, "unexpected_comparator_metadata", "Comparator slot metadata belongs only to comparator categories."))
        calc, differences = record["calculation"], record["mean_differences"]
        if (basis == "derived") != bool(calc or differences):
            findings.append(_finding(category, field, "derived_contract_mismatch", "Derived basis and an authorized calculation must occur together."))
        if calc and differences:
            findings.append(_finding(category, field, "multiple_calculation_kinds", "A field cannot combine female conversion and outcome differences."))
        if calc:
            if cited and basis == "derived" and not differences:
                _female(record, values, records, category, findings)
            else:
                findings.append(_finding(category, field, "calculation_source_unavailable", "Female count was not calculated without an authorized derived contract and usable source evidence."))
        calculated = []
        if differences:
            if basis != "derived" or calc or field not in OUTCOME_FIELDS or category not in PRESENCE_PREFIXES or values[presence_field] != "Yes":
                findings.append(_finding(category, field, "unsupported_mean_difference_field", "Mean differences are permitted only for assessed outcome fields."))
            else:
                for difference in differences:
                    valid_sources = cited
                    for item in (difference["minuend"], difference["subtrahend"]):
                        valid_sources &= bool(item["anchors"])
                        valid_sources &= _check_anchors(item["anchors"], item["visual_anchors"], anchors, anchor_capabilities, category, field, findings)
                        if set(item["anchors"]) - set(record["anchors"]) or set(item["visual_anchors"]) - set(record["visual_anchors"]):
                            valid_sources = False
                    if not valid_sources:
                        findings.append(_finding(category, field, "mean_inputs_unavailable", "Every mean input must have actual source evidence also cited by the field."))
                        continue
                    try:
                        calculated.append(calculate_mean_difference(difference))
                    except ValueError as exc:
                        findings.append(_finding(category, field, "invalid_mean_comparison", str(exc)))
                if calculated:
                    base = "" if original == "N/R" else original
                    if not isinstance(base, str) or base == "N/A":
                        findings.append(_finding(category, field, "invalid_outcome_placeholder", "Calculated outcomes require N/R or a sourced narrative to preserve."))
                    else:
                        values[field] = "\n".join(([base] if base else []) + [c["text"] for c in calculated])
        if category in COMPARATOR_GROUPS and type(values[field]) is int:
            if _known_context(record["group"]) is None:
                findings.append(_finding(category, field, "unattributed_count", "A group count requires its source group label."))
            if (_known_context(record["population"]) is None or _known_context(record["timepoint"]) is None) and not record["note"].strip():
                findings.append(_finding(category, field, "unqualified_count", "Unknown count population/timepoint needs an explanatory note."))
        audit.append({**record, "model_value": original, "final_value": deepcopy(values[field]), "calculated_mean_differences": calculated})
    if category in COMPARATOR_GROUPS:
        if any(v == "N/A" for v in values.values()) and not all(v == "N/A" for v in values.values()):
            findings.append(_finding(category, None, "partially_absent_group", "Confirmed absent groups require all four fields N/A; existing-group unknowns use N/R."))
        by_field = {r["field"]: r for r in records}
        n, female = values["participant_n"], values["female_n"]
        if type(n) is int and type(female) is int and _same_context(by_field["participant_n"], by_field["female_n"]) and female > n:
            findings.append(_finding(category, "female_n", "female_exceeds_compatible_group", "Female count exceeds group N for the same known population/timepoint.", "review"))
    if prefix:
        outcome_keys = (f"{prefix}_outcomes", f"{prefix}_key_results")
        for key in outcome_keys:
            if values[presence_field] == "No" and values[key] != "N/A":
                findings.append(_finding(category, key, "absent_outcome_has_findings", "No outcome assessment, including baseline-only assessment, requires outcomes/key results N/A."))
            if values[presence_field] == "Yes" and values[key] == "N/A":
                findings.append(_finding(category, key, "assessed_outcome_inapplicable", "Assessed but unreported findings use N/R; actual null findings remain substantive text."))
        detail_keys = [key for key in values if key not in (*outcome_keys, presence_field)]
        if values[presence_field] == "No" and any(values[key] != "N/A" for key in detail_keys):
            findings.append(_finding(category, None, "absent_measure_has_details", "Presence No requires type, details and timepoints N/A; a baseline-only measure belongs under Baseline/Moderator characteristics."))
        timepoints = values.get(f"{prefix}_timepoints")
        if values[presence_field] == "Yes" and isinstance(timepoints, str) and BASELINE_ONLY.fullmatch(timepoints.strip()):
            findings.append(_finding(category, f"{prefix}_timepoints", "assessed_outcome_baseline_only", "Presence Yes needs at least one post-baseline timepoint; baseline-only measurement is Presence No.", "review"))
    if category in {"meditation_intervention", "control_condition"}:
        if values["intervention_type"] == "N/A" and not all(v == "N/A" for v in values.values()):
            findings.append(_finding(category, None, "partially_absent_condition", "An absent condition requires all fields N/A."))
        elif values["intervention_type"] != "N/A" and values["intervention_description"] == "N/A":
            findings.append(_finding(category, "intervention_description", "present_condition_inapplicable", "A present condition requires a supported description or N/R; its dose may be genuinely inapplicable."))
    # Slot consistency is checked within categories now, then across all three
    # comparator categories at final assembly. Missing other categories is not
    # itself an error while validating this independent category response.
    findings.extend(_comparator_findings({category: values}, {category: audit}, require_all=False))
    return values, audit, findings


def _comparator_findings(values, audits, *, require_all):
    findings = []
    categories = (*COMPARATOR_GROUPS, "comparator_condition")
    if require_all and any(category not in values for category in categories):
        findings.append(_finding("comparator_condition", None, "incomplete_comparator_categories", "Both comparator group categories and comparator condition are required to establish slot absence/identity."))
    if require_all and any(not audits.get(category) for category in categories):
        findings.append(_finding("comparator_condition", None, "incomplete_comparator_evidence", "Comparator values alone do not establish source slot associations; category evidence is required."))
    collected = {1: [], 2: []}
    for category in categories:
        for record in audits.get(category, []):
            for slot in record.get("comparator_slots", []):
                collected[slot["slot"]].append((category, record["field"], slot))
    established = {}
    for number, entries in collected.items():
        signatures = {(s["status"], _known_context(s.get("source_arm"))) for _, _, s in entries}
        if len(signatures) > 1:
            findings.append(_finding("comparator_condition", None, "comparator_slot_conflict", f"Slot {number} source identity/status differs across evidence; no reordering or selection performed."))
        elif signatures:
            established[number] = next(iter(signatures))
    if all(n in established for n in (1, 2)):
        a, b = established[1], established[2]
        if a[0] == b[0] == "present" and a[1] is not None and a[1] == b[1]:
            findings.append(_finding("comparator_condition", "intervention_type", "same_arm_in_two_slots", "Both comparator slots identify the same source arm; duplicate type labels are allowed, duplicate arm identities require review."))
    for number in (1, 2):
        group = values.get(f"comparator_group_{number}")
        if group is not None and number in established:
            absent = all(v == "N/A" for v in group.values())
            status = established[number][0]
            if (status == "absent") != absent and status != "unresolved":
                findings.append(_finding(f"comparator_group_{number}", None, "group_slot_absence_conflict", "Group values and established slot absence disagree."))
    condition = values.get("comparator_condition")
    if condition is not None:
        types = condition["intervention_type"]
        if types is None:
            return findings
        # The typed model checks cardinality and strings; preserve every entry.
        for number in (1, 2):
            item = types[number - 1] if len(types) >= number else "N/A"
            absent = item == "N/A"
            status = established.get(number, (None, None))[0]
            if item is None:
                findings.append(_finding("comparator_condition", "intervention_type", "unfilled_comparator_type", f"Type slot {number} remains null; do not shorten the array."))
            elif absent and status != "absent":
                findings.append(_finding("comparator_condition", "intervention_type", "unconfirmed_slot_absence", f"Absent/omitted type slot {number} requires confirmed absence."))
            elif not absent and status != "present":
                findings.append(_finding("comparator_condition", "intervention_type", "unconfirmed_slot_presence", f"Type slot {number} requires a source-identified present comparator."))
            for key in (f"intervention_dose_{number}", f"intervention_description_{number}"):
                if absent and condition[key] != "N/A":
                    findings.append(_finding("comparator_condition", key, "absent_condition_detail", "An absent slot requires dose and description N/A."))
                elif not absent and item is not None and key.startswith("intervention_description_") and condition[key] == "N/A":
                    findings.append(_finding("comparator_condition", key, "present_condition_inapplicable", "A present comparator requires a supported description or N/R; its dose may be genuinely inapplicable."))
    return findings


def group_total_mismatch(values):
    """Message when every present group has a count and the counts do not sum to total N.

    The reviewer's rule (2026-10-24): total N and the group Ns describe one sample stage,
    so they add up. Groups answered N/A are absent; any N/R or null count makes the
    check unknowable and returns None. Findings never alter the answers.
    """
    total = values.get("participant_characteristics", {}).get("total_sample_n")
    if type(total) is not int:
        return None
    counts = []
    for category in ("meditation_group", "control_group", *COMPARATOR_GROUPS):
        n = values.get(category, {}).get("participant_n")
        if category not in values or n == "N/A" or n == ["N/A"]:
            continue
        if type(n) is not int:
            return None
        counts.append(n)
    if not counts or sum(counts) == total:
        return None
    return f"Group Ns {' + '.join(map(str, counts))} = {sum(counts)} do not sum to total N {total}; total and group Ns must describe one sample stage."


