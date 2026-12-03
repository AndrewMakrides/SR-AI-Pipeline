"""Controlled source contracts only; no empirical output or network calls."""
from copy import deepcopy

import pytest
from pydantic import ValidationError

from pipeline.extraction_models import RESPONSE_MODELS as OLD_RESPONSES
from pipeline.extraction_validation import validate_category
from pipeline.full_schema_models import MODEL_MODELS
from pipeline.full_schema_validation import calculate_mean_difference, validate_full_category


def findings_status(findings):
    return {
        "content_complete": not any(isinstance(f, dict) and f.get("blocks_completion") for f in findings),
        "runtime_valid": not any(isinstance(f, dict) and f.get("blocks_runtime_validation") for f in findings),
        "review_required": bool(findings),
    }

A, B, PIXEL = "source-a", "source-b", "source-pixel"
CAPS = {A: {"text_available": True, "pixels_attached": False},
        B: {"text_available": True, "pixels_attached": False},
        PIXEL: {"text_available": False, "pixels_attached": True}}


def slot(number, *, status="present", arm=None):
    return {"slot": number, "source_arm": (arm or f"Source arm {number}") if status == "present" else None,
            "status": status, "anchors": [A], "visual_anchors": []}


def evidence(field, *, basis="reported"):
    return {"field": field, "basis": basis, "anchors": [A], "visual_anchors": [],
            "note": "Controlled source statement, preserving its context.",
            "group": None, "population": None, "timepoint": None,
            "missingness_reason": None, "assessed_scope": None, "assessment_role": None,
            "comparator_slots": [], "extra_source_arms": [], "calculation": None,
            "mean_differences": []}


def payload(category, values=None, slots=None):
    values = deepcopy(values or {key: "Reported source text" for key in MODEL_MODELS[category].model_fields})
    records = []
    for field, value in values.items():
        r = evidence(field)
        if value == "N/R":
            r.update(basis="not_reported", anchors=[], missingness_reason="not_found_in_supplied_evidence")
        elif value == "N/A" or value == ["N/A"]:
            r["basis"] = "not_applicable"
        if field.endswith("_outcome_present"):
            r.update(assessed_scope="selected_sections", assessment_role="outcome")
            if value == "No":
                r.update(basis="assessed_absence", assessment_role="baseline_only")
            elif value is None:
                r.update(basis="unresolved", assessment_role="unclear", missingness_reason="unresolved_attribution")
        if category.startswith("comparator_"):
            r["comparator_slots"] = deepcopy(slots or [slot(1), slot(2)])
            if category.startswith("comparator_group"):
                own = next(s for s in r["comparator_slots"] if s["slot"] == int(category[-1]))
                r.update(group=own["source_arm"], population="analyzed participants", timepoint="baseline")
        records.append(r)
    result = {"values": values, "evidence": records}
    if category.startswith("comparator_"):
        result["arm_accounting"] = "incomplete"
    return result


def group_values(n=20):
    return {"participant_n": n, "mean_age_sd": "Reported median 45 (35–60)",
            "female_n": "N/R", "prior_meditation_experience": "No prior classes; eligibility criterion"}


def outcome_values(presence="Yes"):
    return {"psychological_outcome_present": presence, "psychological_measure_type": "Stress scale",
            "psychological_measure_details": "Reported scale 0–40; higher is worse",
            "psychological_timepoints": "baseline and week4",
            "psychological_outcomes": "No between-group difference reported" if presence != "No" else "N/A",
            "psychological_key_results": "No reported comparative benefit" if presence != "No" else "N/A"}


def validate(category, p, **kwargs):
    return validate_full_category(category, p, set(CAPS), None,
                                  anchor_capabilities=kwargs.pop("capabilities", CAPS),
                                  context_scope=kwargs.pop("scope", "selected_sections"), **kwargs)


def codes(findings):
    return {f["code"] for f in findings if isinstance(f, dict)}


def mean(mean="0.30", *, group="Arm A", time="week4"):
    return {"mean": mean, "statistic": "mean", "measure": "Stress", "scale": "PSS",
            "units": "points", "population": "analyzed participants", "group": group,
            "timepoint": time, "anchors": [A], "visual_anchors": []}


def difference():
    return {"kind": "mean_difference", "comparison": "between_groups",
            "minuend": mean(), "subtrahend": mean("0.10", group="Arm B"),
            "reported_difference_available": False}


def test_first_four_delegate_without_contract_change():
    values = {"chronic_conditions": "Reported condition", "chronic_condition_details": "Reported criteria",
              "total_sample_n": 90, "n_at_each_timepoint": "90 randomized, later counts unreported"}
    records = []
    for field in values:
        r = evidence(field)
        for key in ("assessed_scope", "assessment_role", "comparator_slots", "extra_source_arms", "mean_differences"):
            r.pop(key)
        records.append(r)
    typed = OLD_RESPONSES["participant_characteristics"].model_validate({"values": values, "evidence": records})
    kwargs = {"anchor_capabilities": CAPS, "context_scope": "selected_sections"}
    assert validate_full_category("participant_characteristics", typed, set(CAPS), None, **kwargs) == validate_category("participant_characteristics", typed, set(CAPS), None, **kwargs)


def test_unavailable_pixels_are_audit_failure_without_erasing_typed_content():
    p = payload("baseline_moderator_measures")
    p["evidence"][0].update(anchors=[PIXEL], visual_anchors=[])
    values, audit, findings = validate("baseline_moderator_measures", p)
    assert values == p["values"] and audit[0]["model_value"] == values["characteristics_measures"]
    assert findings_status(findings) == {"content_complete": True, "runtime_valid": False, "review_required": True}
    p["evidence"][0]["visual_anchors"] = [PIXEL]
    assert findings_status(validate("baseline_moderator_measures", p)[2])["runtime_valid"]


def test_text_caption_does_not_require_pixels_and_unknown_anchor_fails_audit():
    p = payload("baseline_moderator_measures")
    assert validate("baseline_moderator_measures", p)[2] == []
    p["evidence"][0]["anchors"] = ["outside-packet"]
    assert "unavailable_source_evidence" in codes(validate("baseline_moderator_measures", p)[2])


@pytest.mark.parametrize("category", ["biological_measures", "neural_measures", "phenomenological_assessment"])
def test_presence_rules_apply_to_every_domain(category):
    fields = list(MODEL_MODELS[category].model_fields)
    values = dict(zip(fields, ["No", "N/A", "N/A", "N/A", "N/A", "N/A"]))
    got, _, findings = validate(category, payload(category, values))
    assert got[fields[1]] == "N/A"
    assert findings_status(findings)["content_complete"]
    assert "limited_scope_assessment" in codes(findings)
    assert "absent_measure_has_details" not in codes(findings)
    # A baseline-only measure listed in the category is the inconsistency the reviewer flagged.
    kept = dict(zip(fields, ["No", "Baseline measurement", "Reported baseline detail", "baseline", "N/A", "N/A"]))
    assert "absent_measure_has_details" in codes(validate(category, payload(category, kept))[2])


def test_presence_no_makes_every_following_field_inapplicable():
    p = payload("psychological_measures", outcome_values("No"))
    values, _, findings = validate("psychological_measures", p)
    assert values["psychological_measure_type"] == "Stress scale"
    assert "absent_measure_has_details" in codes(findings)
    for key in ("psychological_measure_type", "psychological_measure_details", "psychological_timepoints"):
        p["values"][key] = "N/A"
        next(r for r in p["evidence"] if r["field"] == key)["basis"] = "not_applicable"
    assert "absent_measure_has_details" not in codes(validate("psychological_measures", p)[2])
    p["values"]["psychological_outcomes"] = "N/R"
    p["evidence"][4].update(basis="not_reported", missingness_reason="not_found_in_supplied_evidence")
    assert "absent_outcome_has_findings" in codes(validate("psychological_measures", p)[2])


def test_reviewed_uncertain_presence_is_complete_assessment_not_a_draft():
    p = payload("psychological_measures", outcome_values(None))
    values, _, findings = validate("psychological_measures", p)
    assert values["psychological_outcome_present"] is None
    assert findings_status(findings)["content_complete"]
    assert "unresolved_outcome_presence" in codes(findings)
    p["evidence"][0]["assessment_role"] = "not_assessed"
    assert not findings_status(validate("psychological_measures", p)[2])["content_complete"]


def test_presence_no_dependent_fields_inherit_the_presence_scope():
    p = payload("psychological_measures", {**outcome_values("No"), "psychological_measure_type": "N/A",
                "psychological_measure_details": "N/A", "psychological_timepoints": "N/A"})
    for r in p["evidence"]:
        if r["basis"] == "not_applicable":
            r.update(anchors=[], assessed_scope=None)
    found = validate("psychological_measures", p)[2]
    assert "missing_assessed_scope" not in codes(found)
    p["evidence"][0]["assessed_scope"] = None  # the presence record itself still needs the scope, once
    found = [f for f in validate("psychological_measures", p)[2] if f["code"] == "missing_assessed_scope"]
    assert [f["field"] for f in found] == ["psychological_outcome_present"]


def test_selected_scope_cannot_claim_whole_document_absence():
    p = payload("psychological_measures", outcome_values("No"))
    p["evidence"][0]["assessed_scope"] = "full_document"
    assert "scope_mismatch" in codes(validate("psychological_measures", p)[2])


def test_presence_yes_needs_only_anchored_post_baseline_evidence():
    p = payload("psychological_measures", outcome_values())
    p["evidence"][0].update(assessment_role=None, assessed_scope=None)
    found = codes(validate("psychological_measures", p)[2])
    assert "presence_role_conflict" not in found and "missing_assessed_scope" not in found
    p["evidence"][0]["assessment_role"] = "baseline_only"
    assert "presence_role_conflict" in codes(validate("psychological_measures", p)[2])
    p["evidence"][0].update(assessment_role="outcome", basis="assessed_absence")
    assert "presence_role_conflict" in codes(validate("psychological_measures", p)[2])


def test_presence_yes_allows_unreported_findings_and_actual_null_results():
    p = payload("psychological_measures", outcome_values())
    assert findings_status(validate("psychological_measures", p)[2])["content_complete"]
    p["values"]["psychological_outcomes"] = "N/R"
    p["evidence"][4].update(basis="not_reported", anchors=[], missingness_reason="not_found_in_supplied_evidence")
    assert findings_status(validate("psychological_measures", p)[2])["content_complete"]
    p["values"]["psychological_outcomes"] = "N/A"
    p["evidence"][4].update(basis="not_applicable", anchors=[A], missingness_reason=None)
    assert "assessed_outcome_inapplicable" in codes(validate("psychological_measures", p)[2])


def comparator_set(types, statuses):
    slots = [slot(i + 1, status=s) for i, s in enumerate(statuses)]
    values, audits, findings = {}, {}, []
    for i, status in enumerate(statuses, 1):
        category = f"comparator_group_{i}"
        g = {key: "N/A" for key in group_values()} if status == "absent" else group_values()
        values[category], audits[category], f = validate(category, payload(category, g, slots))
        findings.extend(f)
    cv = {"intervention_type": types}
    for i, status in enumerate(statuses, 1):
        for stem in ("intervention_dose", "intervention_description"):
            cv[f"{stem}_{i}"] = "N/A" if status == "absent" else "Reported condition detail"
    p = payload("comparator_condition", cv, slots)
    values["comparator_condition"], audits["comparator_condition"], f = validate("comparator_condition", p)
    findings.extend(f)
    return values, audits, findings


@pytest.mark.parametrize("category", ["meditation_intervention", "control_condition"])
def test_present_condition_can_have_a_genuinely_inapplicable_dose(category):
    p = payload(category, {"intervention_type": "Observation condition",
                           "intervention_dose": "N/A",
                           "intervention_description": "Observation only; no treatment was delivered."})
    p["evidence"][1]["note"] = "The source establishes observation only, so a treatment schedule is inapplicable."
    values, audit, findings = validate(category, p)
    assert values == p["values"]
    assert audit[1]["basis"] == "not_applicable"
    assert findings_status(findings)["runtime_valid"], findings
    p["values"]["intervention_description"] = "N/A"
    p["evidence"][2]["basis"] = "not_applicable"
    assert "present_condition_inapplicable" in codes(validate(category, p)[2])
    p["values"]["intervention_type"] = "N/A"
    p["evidence"][0]["basis"] = "not_applicable"
    assert findings_status(validate(category, p)[2])["runtime_valid"]
    p["values"]["intervention_description"] = "An existing condition is described"
    p["evidence"][2]["basis"] = "reported"
    assert "partially_absent_condition" in codes(validate(category, p)[2])


def test_comparator_identity_evidence_does_not_invent_missing_field_evidence():
    p = payload("comparator_group_1", group_values())
    missing = next(r for r in p["evidence"] if r["field"] == "female_n")
    assert missing["anchors"] == []
    values, audit, findings = validate("comparator_group_1", p)
    assert values["female_n"] == "N/R"
    assert findings_status(findings)["runtime_valid"], findings
    assert next(r for r in audit if r["field"] == "female_n")["comparator_slots"][0]["anchors"] == [A]
    missing["comparator_slots"][0].update(anchors=[PIXEL], visual_anchors=[PIXEL])
    assert findings_status(validate("comparator_group_1", p)[2])["runtime_valid"]
    missing["comparator_slots"][0]["visual_anchors"] = []
    assert not findings_status(validate("comparator_group_1", p)[2])["runtime_valid"]
    missing["comparator_slots"][0].update(anchors=[A], visual_anchors=[])
    missing["anchors"] = [A]
    assert "not_found_has_value_evidence" in codes(validate("comparator_group_1", p)[2])


def test_comparator_null_type_and_invalid_cardinality_remain_explicit():
    values, audits, findings = comparator_set(None, ["unresolved", "unresolved"])
    assert values["comparator_condition"]["intervention_type"] is None
    assert not findings_status(findings)["content_complete"]
    for invalid in ([], ["CBT", "CBT", "CBT"], [""]):
        with pytest.raises(ValidationError):
            comparator_set(invalid, ["present", "present"])


def female_payload(percentage="50.0", denominator=20):
    p = payload("comparator_group_1", group_values())
    r = p["evidence"][2]
    r.update(basis="derived", anchors=[A], missingness_reason=None,
             calculation={"kind": "female_percentage", "percentage": percentage,
                          "denominator": denominator, "group": "Source arm 1",
                          "population": "analyzed participants", "timepoint": "baseline",
                          "rounding": "nearest_unspecified"})
    return p


def test_female_percentage_rounds_to_the_nearest_whole_number():
    values, audit, findings = validate("comparator_group_1", female_payload())
    assert values["female_n"] == 10
    assert audit[2]["model_value"] == "N/R"
    assert findings_status(findings)["content_complete"]
    # Low precision no longer blocks the count (reviewer rule 2026-10-24): nearest whole number.
    p = female_payload("50", 1000)
    p["values"]["participant_n"] = 1000
    assert validate("comparator_group_1", p)[0]["female_n"] == 500
    p = female_payload("52", 45)
    p["values"]["participant_n"] = 45
    assert validate("comparator_group_1", p)[0]["female_n"] == 23
    # "All participants were women" is percentage 100 of the group N.
    p = female_payload("100", 45)
    p["values"]["participant_n"] = 45
    assert validate("comparator_group_1", p)[0]["female_n"] == 45


def test_female_alternative_population_denominator_is_allowed_but_same_population_conflict_is_not():
    p = female_payload("50", 30)
    assert validate("comparator_group_1", p)[0]["female_n"] == "N/R"
    p["evidence"][0]["population"] = "randomized participants"
    assert validate("comparator_group_1", p)[0]["female_n"] == 15
    p["evidence"][2]["calculation"]["timepoint"] = None
    assert validate("comparator_group_1", p)[0]["female_n"] == "N/R"


def test_female_conversion_requires_usable_inputs_and_derived_basis():
    p = female_payload()
    p["evidence"][2]["anchors"] = [PIXEL]
    assert validate("comparator_group_1", p)[0]["female_n"] == "N/R"
    p = female_payload()
    p["evidence"][2]["basis"] = "not_reported"
    assert validate("comparator_group_1", p)[0]["female_n"] == "N/R"


def test_mean_difference_decimal_precision_direction_and_narrative_preservation():
    p = payload("psychological_measures", outcome_values())
    p["evidence"][4].update(basis="derived", mean_differences=[difference()])
    values, audit, findings = validate("psychological_measures", p)
    assert findings_status(findings)["content_complete"]
    assert values["psychological_outcomes"].startswith(p["values"]["psychological_outcomes"])
    assert "0.30 minus 0.10 = 0.20 points" in values["psychological_outcomes"]
    assert "Arm A at week4 minus Arm B at week4" in values["psychological_outcomes"]
    assert audit[4]["calculated_mean_differences"][0]["value"] == "0.20"
    d = difference()
    d.update(comparison="within_group", subtrahend=mean("0.1", time="baseline"))
    assert calculate_mean_difference(d)["value"] == "0.20"


@pytest.mark.parametrize("key,value", [("statistic", "median"), ("units", "mg"), ("population", "randomized participants"),
                                       ("timepoint", "week8"), ("measure", "Anxiety"), ("scale", "other"), ("group", "unknown")])
def test_mean_difference_rejects_incompatible_context(key, value):
    d = difference()
    d["subtrahend"][key] = value
    with pytest.raises(ValueError):
        calculate_mean_difference(d)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1E10000", "5 points"])
def test_nonfinite_or_non_numeric_means_fail(value):
    d = difference()
    d["minuend"]["mean"] = value
    with pytest.raises(ValueError):
        calculate_mean_difference(d)


def test_reported_differences_are_never_replaced_and_mean_inputs_require_actual_evidence():
    p = payload("psychological_measures", outcome_values())
    d = difference()
    d["reported_difference_available"] = True
    p["evidence"][4].update(basis="derived", mean_differences=[d])
    values, _, findings = validate("psychological_measures", p)
    assert values == p["values"] and "invalid_mean_comparison" in codes(findings)
    d["reported_difference_available"] = False
    d["minuend"]["anchors"] = [B]
    assert "mean_inputs_unavailable" in codes(validate("psychological_measures", p)[2])


def test_no_new_later_sums_or_dose_calculations():
    p = payload("comparator_group_1", group_values())
    p["evidence"][0]["calculation"] = {"kind": "baseline_sum", "groups": [], "complete_nonoverlapping": True}
    with pytest.raises(ValidationError):
        validate("comparator_group_1", p)
    p = payload("meditation_intervention")
    p["evidence"][1].update(basis="derived", mean_differences=[difference()])
    assert "unsupported_mean_difference_field" in codes(validate("meditation_intervention", p)[2])


def test_evidence_cardinality_unknown_fields_and_invalid_presence_fail_schema():
    p = payload("baseline_moderator_measures")
    p["evidence"].append(deepcopy(p["evidence"][0]))
    with pytest.raises(ValueError, match="Exactly one"):
        validate("baseline_moderator_measures", p)
    p = payload("psychological_measures", outcome_values("N/A"))
    with pytest.raises(ValidationError):
        validate("psychological_measures", p)


def legacy_group_payload():
    p = payload("comparator_group_1", group_values())
    p.pop("arm_accounting")
    for r in p["evidence"]:
        for key in ("assessed_scope", "assessment_role", "comparator_slots", "extra_source_arms", "mean_differences"):
            r.pop(key)
    return OLD_RESPONSES["meditation_group"].model_validate(p)


def test_none_notes_assessed_absence_requires_no_fabricated_anchor():
    p = payload("other")
    p["values"]["notes"] = "None"
    p["evidence"][-1].update(basis="assessed_absence", anchors=[], assessed_scope="full_document")
    values, audit, findings = validate("other", p, scope="full_document")
    assert values["notes"] == "None" and audit[-1]["model_value"] == "None"
    assert findings == []


def test_female_from_male_subtracts_for_comparator_group():
    p = female_payload()
    p["evidence"][2]["calculation"] = {"kind": "female_from_male", "male_count": 14, "denominator": 20,
        "group": "Source arm 1", "population": "analyzed participants", "timepoint": "baseline"}
    assert validate("comparator_group_1", p)[0]["female_n"] == 6
    p["evidence"][2]["calculation"]["male_count"] = 21
    assert validate("comparator_group_1", p)[0]["female_n"] == "N/R"
