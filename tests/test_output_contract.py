"""Answer retention, independent checks and calculation boundaries; no calls."""
from collections import Counter
from copy import deepcopy
import json

import pytest

from pipeline.full_schema_registry import FIELD_CATALOG, FIELD_REVIEW_POLICIES
from pipeline.output_contract import cross_answer_issues, decode_answers, process_answers
from tests.test_full_schema_validation import (
    A, CAPS, difference, evidence, group_values, outcome_values, payload,
)


def response(p):
    return {"status": "completed", "output": [{"type": "message", "status": "completed",
             "content": [{"type": "output_text", "text": json.dumps(p)}]}]}


def process(category, p):
    return process_answers(category, response(p), anchors=set(CAPS),
                           anchor_capabilities=CAPS, context_scope="selected_sections")


def legacy_group():
    p = payload("meditation_group", group_values())
    for r in p["evidence"]:
        for key in ("assessed_scope", "assessment_role", "comparator_slots", "extra_source_arms", "mean_differences"):
            r.pop(key)
        r.update(group="Arm A", population="analyzed participants", timepoint="week 4")
    return p


def test_policy_map_exhaustive_and_workflow_excluded():
    assert Counter(FIELD_REVIEW_POLICIES.values()) == {"direct": 18, "interpretive": 15, "narrative": 37}
    assert set(FIELD_REVIEW_POLICIES) == {f.path for f in FIELD_CATALOG if not f.workflow}
    assert all(f.review_policy is None for f in FIELD_CATALOG if f.workflow)


@pytest.mark.parametrize("category", ["meditation_group", "comparator_group_1"])
def test_missing_metadata_and_bad_citations_never_erase_answers(category):
    p = legacy_group() if category == "meditation_group" else payload(category, group_values())
    p["evidence"][0].pop("visual_anchors")
    p["evidence"][1]["anchors"] = ["unavailable"]
    before = deepcopy(p)
    got = process(category, p)
    assert got["status"] == "extracted" and got["values"] == p["values"]
    assert all(got["field_availability"].values()) and got["issues"]
    assert p == before


@pytest.mark.parametrize("bad", [True, "20", 20.0, -1, None])
def test_bad_count_withholds_only_that_field(bad):
    p = legacy_group()
    p["values"]["participant_n"] = bad
    got = process("meditation_group", p)
    assert got["status"] == "partial"
    assert got["raw_values"]["participant_n"] == bad
    assert not got["field_availability"]["participant_n"]
    assert set(got["values"]) == set(p["values"]) - {"participant_n"}


def test_allowed_null_missing_unknown_and_marker_prose_are_distinct():
    p = payload("psychological_measures", outcome_values(None))
    del p["values"]["psychological_key_results"]
    p["values"]["psychological_outcomes"] = "N/R — assessed, findings unreported"
    p["values"]["extra"] = "do not map"
    got = process("psychological_measures", p)
    assert got["values"]["psychological_outcome_present"] is None
    assert got["field_availability"]["psychological_outcome_present"]
    assert not got["field_availability"]["psychological_key_results"]
    assert got["values"]["psychological_outcomes"] == p["values"]["psychological_outcomes"]
    assert "extra" not in got["values"] and got["raw_values"]["extra"] == "do not map"


@pytest.mark.parametrize("alter", ["incomplete", "refusal", "duplicate", "nonfinite", "two_outputs"])
def test_unusable_response_is_failed_without_json_repair(alter):
    raw = response(legacy_group())
    content = raw["output"][0]["content"]
    if alter == "incomplete":
        raw["status"] = "incomplete"
    elif alter == "refusal":
        content.append({"type": "refusal", "refusal": "No"})
    elif alter == "duplicate":
        content[0]["text"] = '{"values":{},"values":{}}'
    elif alter == "nonfinite":
        content[0]["text"] = '{"values":{"participant_n":NaN}}'
    else:
        content.append(deepcopy(content[0]))
    got = decode_answers(raw, "meditation_group")
    assert got["status"] == "failed" and not any(got["field_availability"].values())
    assert got["values"] == {} and got["issues"]


def test_sdk_nullable_message_status_keeps_completed_response_usable():
    raw = response(legacy_group())
    raw["output"][0]["status"] = None
    assert decode_answers(raw, "meditation_group")["status"] == "extracted"
    raw["output"][0]["status"] = "incomplete"
    assert decode_answers(raw, "meditation_group")["status"] == "failed"


def test_readable_text_missingness_is_a_format_issue_not_missing_answer():
    p = legacy_group()
    p["values"]["prior_meditation_experience"] = "Not reported"
    got = process("meditation_group", p)
    assert got["values"]["prior_meditation_experience"] == "Not reported"
    assert got["status"] == "extracted"
    assert any(i["code"] == "marker_format" for i in got["issues"])


def test_presence_content_conflict_survives_unrelated_bad_metadata_without_erasure():
    p = payload("psychological_measures", outcome_values("No"))
    p["values"]["psychological_outcomes"] = "Stress decreased at follow-up."
    p["evidence"][1].pop("assessed_scope")
    got = process("psychological_measures", p)
    assert got["status"] == "extracted"
    assert got["values"]["psychological_outcomes"] == "Stress decreased at follow-up."
    assert any(i["code"] == "presence_outcome_conflict" for i in got["issues"])


def test_new_text_model_keeps_readable_missingness_and_mixed_metadata_checks():
    p = payload("meditation_intervention")
    p["values"]["intervention_dose"] = "Not reported"
    assert process("meditation_intervention", p)["values"]["intervention_dose"] == "Not reported"
    p = payload("comparator_group_1", group_values())
    p["evidence"][0]["comparator_slots"][0]["source_arm"] = "Different arm"
    p["evidence"][1].pop("note")
    got = process("comparator_group_1", p)
    assert got["status"] == "extracted"
    assert any(i["code"] == "group_slot_label_conflict" for i in got["issues"])


def test_explicit_mean_input_conflict_cannot_be_calculated_away():
    p = payload("psychological_measures", outcome_values())
    p["values"]["psychological_outcomes"] = "N/R"
    row = next(r for r in p["evidence"] if r["field"] == "psychological_outcomes")
    row.update(basis="derived", missingness_reason="source_conflict", mean_differences=[difference()])
    got = process("psychological_measures", p)
    assert not got["field_availability"]["psychological_outcomes"]
    assert got["raw_values"]["psychological_outcomes"] == "N/R"
    assert got["values"]["psychological_key_results"] == p["values"]["psychological_key_results"]


def test_comparator_own_arm_conflict_blocks_only_optional_female_calculation():
    p = payload("comparator_group_1", group_values())
    row = next(r for r in p["evidence"] if r["field"] == "female_n")
    row.update(basis="derived", anchors=[A], missingness_reason=None,
        calculation={"kind": "female_percentage", "percentage": "50", "denominator": 20,
                     "group": "Source arm 1", "population": "analyzed participants", "timepoint": "baseline",
                     "rounding": "nearest_unspecified"})
    assert process("comparator_group_1", p)["values"]["female_n"] == 10
    row["comparator_slots"][0]["source_arm"] = "Wrong source arm"
    got = process("comparator_group_1", p)
    assert not got["field_availability"]["female_n"]
    assert got["raw_values"]["female_n"] == "N/R"
    assert got["values"]["participant_n"] == 20
    p["values"]["female_n"] = 10
    row.update(basis="reported", calculation=None)
    assert process("comparator_group_1", p)["values"]["female_n"] == 10


def test_comparator_order_and_duplicates_survive_partial_answers():
    p = payload("comparator_condition", {"intervention_type": ["CBT", "CBT"],
        "intervention_dose_1": "N/A", "intervention_description_1": "Group A", "intervention_dose_2": 7,
        "intervention_description_2": "Group B"})
    got = process("comparator_condition", p)
    assert got["values"]["intervention_type"] == ["CBT", "CBT"]
    assert not got["field_availability"]["intervention_dose_2"]
    assert got["values"]["intervention_description_2"] == "Group B"


def test_female_calculation_independent_of_sibling_metadata():
    p = legacy_group()
    p["evidence"][1].pop("note")
    r = p["evidence"][2]
    r.update(basis="derived", anchors=[A], missingness_reason=None,
             calculation={"kind": "female_percentage", "percentage": "50", "denominator": 20,
                          "group": "Arm A", "population": "analyzed participants", "timepoint": "week 4",
                          "rounding": "nearest_unspecified"})
    got = process("meditation_group", p)
    assert got["values"]["female_n"] == 10 and got["status"] == "extracted"
    r["calculation"]["denominator"] = 21
    got = process("meditation_group", p)
    assert "female_n" not in got["values"] and got["raw_values"]["female_n"] == "N/R"
    assert got["status"] == "partial"


def test_female_denominator_can_differ_for_known_different_population():
    p = legacy_group()
    p["evidence"][2].update(basis="derived", anchors=[A], missingness_reason=None,
        population="respondents", calculation={"kind": "female_percentage", "percentage": "50",
            "denominator": 10, "group": "Arm A", "population": "respondents", "timepoint": "week 4",
            "rounding": "nearest_unspecified"})
    got = process("meditation_group", p)
    assert got["values"]["female_n"] == 5


def baseline_payload():
    p = {"values": {"chronic_conditions": "Condition", "chronic_condition_details": "Clinical detail",
                    "total_sample_n": "N/R", "n_at_each_timepoint": "Baseline groups: 20 and 25."},
         "evidence": []}
    for key in p["values"]:
        r = evidence(key)
        for field in ("assessed_scope", "assessment_role", "comparator_slots", "extra_source_arms", "mean_differences"):
            r.pop(field)
        r.update(population="baseline cohort", timepoint="baseline")
        p["evidence"].append(r)
    p["evidence"][2].update(basis="derived", calculation={"kind": "baseline_sum", "complete_nonoverlapping": True,
        "groups": [{"group": arm, "population": "baseline cohort", "timepoint": "baseline", "count": n, "anchors": [A]}
                   for arm, n in (("Arm A", 20), ("Arm B", 25))]})
    return p


def test_baseline_sum_survives_sibling_invalid_metadata_but_not_later_context():
    p = baseline_payload()
    p["evidence"][0].pop("population")
    got = process("participant_characteristics", p)
    assert got["values"]["total_sample_n"] == 45
    p["evidence"][2]["timepoint"] = "week 4"
    got = process("participant_characteristics", p)
    assert not got["field_availability"]["total_sample_n"]
    assert got["status"] == "partial" and len(got["values"]) == 3


@pytest.mark.parametrize("defect", ["overlap", "unknown_population", "bad_anchor", "incomplete"])
def test_baseline_calculation_safeguards(defect):
    p = baseline_payload()
    calc = p["evidence"][2]["calculation"]
    if defect == "overlap":
        calc["groups"][1]["group"] = "Arm A"
    elif defect == "unknown_population":
        calc["groups"][1]["population"] = None
    elif defect == "bad_anchor":
        calc["groups"][1]["anchors"] = ["unavailable"]
    else:
        calc["complete_nonoverlapping"] = False
    got = process("participant_characteristics", p)
    assert not got["field_availability"]["total_sample_n"]


def test_failed_calculation_preserves_independent_reported_count():
    p = legacy_group()
    p["values"]["female_n"] = 12
    p["evidence"][2].update(basis="derived", calculation={"kind": "unsupported"})
    got = process("meditation_group", p)
    assert got["values"]["female_n"] == 12 and got["status"] == "extracted"


def test_mean_difference_cannot_replace_reported_base_and_does_not_erase_siblings():
    p = payload("psychological_measures", outcome_values())
    r = p["evidence"][4]
    r["mean_differences"] = [difference()]
    got = process("psychological_measures", p)
    assert got["values"] == p["values"] and got["status"] == "extracted"
    r["basis"] = "derived"
    got = process("psychological_measures", p)
    assert "0.20 points" in got["values"]["psychological_outcomes"]
    assert got["values"]["psychological_outcomes"].startswith(p["values"]["psychological_outcomes"])
    r["mean_differences"][0]["reported_difference_available"] = True
    got = process("psychological_measures", p)
    assert got["values"] == p["values"]


def test_failed_pending_mean_difference_is_not_reported_missingness():
    p = payload("psychological_measures", outcome_values())
    p["values"]["psychological_outcomes"] = "N/R"
    r = p["evidence"][4]
    r.update(basis="derived", mean_differences=[difference()])
    r["mean_differences"][0]["minuend"]["population"] = "incompatible population"
    got = process("psychological_measures", p)
    assert not got["field_availability"]["psychological_outcomes"]
    assert got["status"] == "partial"


def test_usable_semantic_paraphrase_does_not_require_golden_or_metadata():
    p = {"values": {"intervention_type": "Meditation", "intervention_dose": "N/R — no dose details",
                    "intervention_description": "Participants attended a mindfulness programme."}}
    got = process("meditation_intervention", p)
    assert got["values"] == p["values"] and got["status"] == "extracted"


def test_regular_missingness_is_available_but_pending_unknown_calculation_is_not():
    p = legacy_group()
    assert process("meditation_group", p)["field_availability"]["female_n"]
    p["evidence"][2]["calculation"] = {"kind": "unsupported"}
    assert not process("meditation_group", p)["field_availability"]["female_n"]


def test_mean_addition_cannot_resurrect_invalid_answer_type():
    p = payload("psychological_measures", outcome_values())
    p["values"]["psychological_outcomes"] = " "
    p["evidence"][4].update(basis="derived", mean_differences=[difference()])
    assert not process("psychological_measures", p)["field_availability"]["psychological_outcomes"]


def test_cross_checks_tolerate_sparse_values_without_false_absence():
    assert cross_answer_issues({"meditation_group": {}, "control_group": {"mean_age_sd": "Age 40"},
        "comparator_condition": {"intervention_description_1": "Reported detail"}}, {}) == []
    values = {"meditation_group": {"participant_n": 20}, "participant_characteristics": {"total_sample_n": 10}}
    audits = {c: [{"field": key, "group": "Arm A", "population": "same", "timepoint": "baseline"}]
              for c, key in (("meditation_group", "participant_n"), ("participant_characteristics", "total_sample_n"))}
    assert cross_answer_issues(values, audits)[0]["code"] == "compatible_groups_exceed_total"
    audits["participant_characteristics"][0]["population"] = "different"
    # The context-bound check stands down; the one-stage sum rule still reports 20 != 10.
    assert [i["code"] for i in cross_answer_issues(values, audits)] == ["group_total_mismatch"]


def test_group_counts_must_sum_to_the_total_from_one_sample_stage():
    # Mixing a randomised total with analysed group counts exposes the sample-stage mismatch.
    values = {"participant_characteristics": {"total_sample_n": 90},
              "meditation_group": {"participant_n": 43}, "control_group": {"participant_n": 44}}
    assert [i["code"] for i in cross_answer_issues(values, {})] == ["group_total_mismatch"]
    values["participant_characteristics"]["total_sample_n"] = 87
    assert cross_answer_issues(values, {}) == []
    values.update({"participant_characteristics": {"total_sample_n": 90}, "comparator_group_1": {"participant_n": "N/A"}})
    values["control_group"]["participant_n"] = "N/R"
    assert cross_answer_issues(values, {}) == []


def test_female_from_male_subtracts_only_for_the_matching_group_n():
    p = legacy_group()
    r = p["evidence"][2]
    r.update(basis="derived", anchors=[A], missingness_reason=None,
             calculation={"kind": "female_from_male", "male_count": 15, "denominator": 20,
                          "group": "Arm A", "population": "analyzed participants", "timepoint": "week 4"})
    got = process("meditation_group", p)
    assert got["values"]["female_n"] == 5 and got["status"] == "extracted"
    r["calculation"]["denominator"] = 21
    assert "female_n" not in process("meditation_group", p)["values"]
    r["calculation"].update(denominator=20, male_count=25)
    assert "female_n" not in process("meditation_group", p)["values"]


def test_comparator_female_from_male():
    p = payload("comparator_group_1", group_values())
    row = next(r for r in p["evidence"] if r["field"] == "female_n")
    row.update(basis="derived", anchors=[A], missingness_reason=None,
        calculation={"kind": "female_from_male", "male_count": 12, "denominator": 20,
                     "group": "Source arm 1", "population": "analyzed participants", "timepoint": "baseline"})
    assert process("comparator_group_1", p)["values"]["female_n"] == 8


def test_list_cells_are_comma_separated_and_presence_no_forbids_details():
    from pipeline.output_contract import _list_cell
    assert _list_cell("PSS-10; HADS; MAAS") == "PSS-10, HADS, MAAS"
    assert _list_cell("A, B, and C") == "A, B, C"
    assert _list_cell("N/R; see note") == "N/R; see note"
    p = payload("psychological_measures", outcome_values("Yes"))
    p["values"]["psychological_measure_type"] = "Hospital Anxiety and Depression Scale (HADS); Perceived Stress Scale"
    got = process("psychological_measures", p)
    assert got["values"]["psychological_measure_type"] == "Hospital Anxiety and Depression Scale (HADS), Perceived Stress Scale"
    codes = {i["code"] for i in got["issues"]}
    assert "list_cell_normalised" in codes and "list_cell_uses_and" not in codes
    p["values"]["psychological_measure_type"] = "Focus group and semi-structured interviews"
    assert "list_cell_uses_and" in {i["code"] for i in process("psychological_measures", p)["issues"]}
    # Presence No with the baseline-only instrument still listed: flagged, values retained.
    q = payload("psychological_measures", outcome_values("No"))
    got = process("psychological_measures", q)
    assert got["values"]["psychological_measure_type"] == "Stress scale"
    assert "presence_detail_conflict" in {i["code"] for i in got["issues"]}


def test_numerical_outcomes_need_a_significance_verdict():
    p = payload("psychological_measures", outcome_values("Yes"))
    p["values"]["psychological_outcomes"] = "Mindfulness (FMI) improved more in the intervention group at 8 weeks (Cohen's d = 0.61)."
    got = process("psychological_measures", p)
    assert got["values"]["psychological_outcomes"].startswith("Mindfulness")
    assert "outcome_missing_significance" in {i["code"] for i in got["issues"]}
    for verdict in ("between-group, significant", "within-group, not significant", "non-significant", "significance not reported"):
        p["values"]["psychological_outcomes"] = f"Mindfulness (FMI) improved at 8 weeks (Cohen's d = 0.61; {verdict})."
        assert "outcome_missing_significance" not in {i["code"] for i in process("psychological_measures", p)["issues"]}
    p["values"]["psychological_outcomes"] = "Stress decreased at follow-up in words only."
    assert "outcome_missing_significance" not in {i["code"] for i in process("psychological_measures", p)["issues"]}
    p["values"]["psychological_outcomes"] = "N/R (results in Smith 2020)"
    assert "outcome_missing_significance" not in {i["code"] for i in process("psychological_measures", p)["issues"]}
    # Qualitative theme counts are not statistical results.
    q = payload("phenomenological_assessment")
    q["values"]["qualitative_outcome_present"] = "Yes"
    q["values"]["qualitative_outcomes"] = "Themes (3): calmer during flares; 12 of 15 participants kept practising."
    assert "outcome_missing_significance" not in {i["code"] for i in process("phenomenological_assessment", q)["issues"]}


def test_control_and_comparator_types_use_one_canonical_term():
    from pipeline.output_contract import canonical_condition_type
    for synonym in ("usual care", "Treatment as usual (TAU)", "TAU", "routine care", "Standard medical care", "medication only", "Usual care control"):
        assert canonical_condition_type(synonym) == "TAU", synonym
    for synonym in ("waitlist", "Wait-list control", "waiting list", "Wait-listed"):
        assert canonical_condition_type(synonym) == "Wait-listed", synonym
    assert canonical_condition_type("CBT") == "CBT"
    assert canonical_condition_type("Health education") == "Health education"
    p = {"values": {"intervention_type": "Treatment as usual", "intervention_dose": "N/A",
                    "intervention_description": "Participants continued routine haemodialysis care."}}
    got = process("control_condition", p)
    assert got["values"]["intervention_type"] == "TAU"
    assert "condition_type_normalised" in {i["code"] for i in got["issues"]}
    q = payload("comparator_condition", {"intervention_type": ["CBT", "waitlist"],
        "intervention_dose_1": 8, "intervention_description_1": "Group CBT", "intervention_dose_2": "N/A",
        "intervention_description_2": "Waiting list"})
    assert process("comparator_condition", q)["values"]["intervention_type"] == ["CBT", "Wait-listed"]



LONG_A, LONG_B, LONG_PIXEL = "source-b2cc4fbb727146a8aee7", "source-816b21d293938f615093", "source-27d71ce1ba75a71a52ad"
LONG_CAPS = {LONG_A: {"text_available": True, "pixels_attached": False},
             LONG_B: {"text_available": True, "pixels_attached": False},
             LONG_PIXEL: {"text_available": False, "pixels_attached": True}}


def process_long(category, p):
    return process_answers(category, response(p), anchors=set(LONG_CAPS),
                           anchor_capabilities=LONG_CAPS, context_scope="selected_sections")


def test_visual_only_anchor_and_truncated_id_are_repaired_once_per_field():
    """A figure listed only under visual_anchors, or an anchor id missing its last character,
    is a citation slip for evidence the model did see; it is repaired and flagged once, and
    the evidence no longer counts as unavailable in every layer."""
    p = payload("comparator_group_1", group_values())
    for r in p["evidence"]:
        r["anchors"] = [LONG_A]
        for slot in r["comparator_slots"]:
            slot["anchors"] = [LONG_A]
    p["evidence"][0].update(anchors=[LONG_A], visual_anchors=[LONG_PIXEL])  # figure cited as visual only
    p["evidence"][1].update(anchors=[LONG_A[:-1], LONG_B])                  # dropped final character
    got = process_long("comparator_group_1", p)
    assert got["values"] == p["values"] and all(got["field_availability"].values())
    codes = Counter((i["field"], i["code"]) for i in got["issues"])
    f0, f1 = p["evidence"][0]["field"], p["evidence"][1]["field"]
    assert codes[(f0, "citation_repaired")] == 1 and codes[(f1, "citation_repaired")] == 1
    assert not any(code == "unavailable_source_evidence" for _, code in codes), codes
    assert got["raw_evidence"][0]["anchors"] == [LONG_A, LONG_PIXEL] and got["raw_evidence"][1]["anchors"] == [LONG_A, LONG_B]


def test_unavailable_source_evidence_is_reported_once_per_field():
    p = payload("comparator_group_1", group_values())
    for r in p["evidence"]:
        r["anchors"] = [LONG_A]
        for slot in r["comparator_slots"]:
            slot["anchors"] = [LONG_A]
    p["evidence"][0]["anchors"] = ["source-nowhere-at-all-000000"]
    got = process_long("comparator_group_1", p)
    codes = Counter((i["field"], i["code"]) for i in got["issues"])
    assert codes[(p["evidence"][0]["field"], "unavailable_source_evidence")] == 1
    assert codes[(p["evidence"][0]["field"], "citation_repaired")] == 0


def test_bare_markers_under_an_unresolved_presence_are_blank_not_missing():
    # Labus 2024 (v2.18): Presence null with five N/R dependants, read as "the paper did not report".
    values = {"qualitative_outcome_present": None, "qualitative_method_type": "N/R",
              "qualitative_method_details": "N/R", "qualitative_timepoints": "N/R",
              "qualitative_outcomes": "N/R", "qualitative_key_results": "Themes were not reported in the supplied sections"}
    got = process("phenomenological_assessment", payload("phenomenological_assessment", values))
    assert got["values"]["qualitative_outcome_present"] is None and got["field_availability"]["qualitative_outcome_present"]
    for key in ("qualitative_method_type", "qualitative_method_details", "qualitative_timepoints", "qualitative_outcomes"):
        assert key not in got["values"] and got["field_availability"][key] is False
        assert got["raw_values"][key] == "N/R"
    assert got["values"]["qualitative_key_results"] == values["qualitative_key_results"]
    flagged = [i["field"] for i in got["issues"] if i["code"] == "unresolved_outcome_presence"]
    assert sorted(flagged) == ["qualitative_method_details", "qualitative_method_type", "qualitative_outcome_present",
                               "qualitative_outcomes", "qualitative_timepoints"]
    assert got["status"] == "partial"
    # A settled Presence keeps its markers.
    settled = process("phenomenological_assessment", payload("phenomenological_assessment", {**values, "qualitative_outcome_present": "No", "qualitative_outcomes": "N/A", "qualitative_key_results": "N/A"}))
    assert settled["values"]["qualitative_outcomes"] == "N/A" and settled["field_availability"]["qualitative_method_type"]


def test_female_percentage_with_no_stated_timepoint_converts_against_the_group_n():
    # Eaton 2024 (v2.18): 44.4% of the 45 focus-group participants, no timepoint anywhere; the
    # count was parked as a pending calculation and the cell left blank.
    p = legacy_group()
    for r in p["evidence"]:
        r["timepoint"] = None
    r = p["evidence"][2]
    calc = {"kind": "female_percentage", "percentage": "44.4", "denominator": 20, "group": "Arm A",
            "population": "analyzed participants", "timepoint": None, "rounding": "nearest_unspecified"}
    r.update(basis="derived", anchors=[A], missingness_reason=None, calculation=calc)
    got = process("meditation_group", p)
    assert got["values"]["female_n"] == 9 and got["field_availability"]["female_n"]
    codes = {i["code"] for i in got["issues"] if i["field"] == "female_n"}
    assert "calculation_timepoint_unstated" in codes and "pending_calculation" not in codes
    # Not when the denominator is not the group N, or when one side does state a timepoint.
    r["calculation"] = {**calc, "denominator": 21}
    assert "female_n" not in process("meditation_group", p)["values"]
    r["calculation"] = {**calc, "timepoint": "week 4"}
    assert "female_n" not in process("meditation_group", p)["values"]
    r["calculation"] = calc
    p["evidence"][0]["timepoint"] = "baseline"
    assert "female_n" not in process("meditation_group", p)["values"]
