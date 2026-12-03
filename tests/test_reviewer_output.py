"""Fictional, offline checks of presentation without factual adjudication."""
from copy import deepcopy

import pytest

from pipeline.reviewer_output import build_reviewer_output, comparator_display


@pytest.mark.parametrize("value,expected", [
    (["N/A"], "N/A"), (["CBT"], "CBT"), (["CBT", "CBT"], "CBT; CBT"),
    (["N/R", "CBT"], "N/R; CBT"), (["CBT", None], "CBT; unresolved"),
    ([None, "CBT"], "unresolved; CBT"), (["MBSR/CBT"], "MBSR/CBT"),
    (["Cognitive-behavioral therapy (CBT)"], "CBT"),
    (['A; "B"', "CBT"], 'A; "B"; CBT'), (None, None),
])
def test_ordered_comparator_projection_retains_original(value, expected):
    raw = {"comparator_condition": {"intervention_type": value}}
    result = build_reviewer_output(raw)
    assert result["values"]["comparator_condition"]["intervention_type"] == expected
    assert result["canonical_values"] == raw
    assert result["comparator_slots"]["ordered_types"] == value
    assert result["issues"] == []


@pytest.mark.parametrize("value", [[], ["CBT"] * 3, "CBT", [12], [True]])
def test_invalid_slots_retained_and_advisory(value):
    raw = {"comparator_condition": {"intervention_type": value}}
    result = build_reviewer_output(raw)
    assert result["values"] == raw and result["issues"][0]["severity"] == "advisory"
    with pytest.raises(ValueError):
        comparator_display(value)


@pytest.mark.parametrize("raw,expected", [
    ("54 ± 6.2", "54 (6.2)"), ("Mean: 54 ± 6.2 years", "54 (6.2)"),
    ("Median 54 (range 40–70)", "Median 54 (range 40–70)"),
    ("54 ± 6.2 years (analyzed sample)", "54 ± 6.2 years (analyzed sample)"),
    ("54 ± 6.2 months", "54 ± 6.2 months"), ("Mean 54; SE 6.2", "Mean 54; SE 6.2"),
])
def test_age_only_unambiguous_not_qualified(raw, expected):
    result = build_reviewer_output({"meditation_group": {"mean_age_sd": raw}})
    assert result["values"]["meditation_group"]["mean_age_sd"] == expected
    assert result["canonical_values"]["meditation_group"]["mean_age_sd"] == raw


def test_exact_alias_only_no_compound_or_adaptation_loss():
    values = {"meditation_intervention": {"intervention_type": "Mindfulness-based stress reduction"},
              "control_condition": {"intervention_type": "CBT plus relaxation, adapted"},
              "comparator_condition": {"intervention_type": ["Mindfulness-based stress reduction", "CBT"]}}
    result = build_reviewer_output(values)
    assert result["values"]["meditation_intervention"]["intervention_type"] == "MBSR"
    assert result["values"]["control_condition"] == values["control_condition"]
    assert result["comparator_slots"]["ordered_types"] == values["comparator_condition"]["intervention_type"]


def test_all_metadata_and_answer_availability_preserved_without_aliasing():
    values = {"study_characteristics": {"study_id": "0001", "doi": "N/R"},
              "comparator_condition": {"intervention_type": ["CBT", None]}}
    availability = {"comparator_condition": {"intervention_type": False}}
    evidence = {"comparator_condition": [{"comparator_slots": [{"slot": 1, "source_arm": "Arm Alpha", "anchors": ["b1"]}]}]}
    metadata = {"status": "conflicting", "slots": [1, 2]}
    originals = deepcopy((values, availability, evidence, metadata))
    result = build_reviewer_output(values, field_availability=availability, evidence=evidence, slot_metadata=metadata)
    assert result["field_availability"] == availability
    assert result["values"]["study_characteristics"] == values["study_characteristics"]
    assert result["comparator_slots"]["associations"] == [evidence["comparator_condition"][0]["comparator_slots"]]
    result["comparator_slots"]["slot_metadata"]["slots"].clear()
    result["canonical_values"]["comparator_condition"]["intervention_type"].clear()
    assert (values, availability, evidence, metadata) == originals


def test_advisory_findings_retain_answers_and_dont_grade_content():
    values = {"psychological_measures": {
        "psychological_outcomes": "Stress mean change -4, 95% CI -6 to -2; p < .05",
        "psychological_key_results": "Stress improved; 60% improved on PHQ-9 at week 8.",
        "psychological_measure_type": "PSS; Description: stress questionnaire"}}
    result = build_reviewer_output(values)
    assert result["values"] == values
    assert {i["code"] for i in result["issues"]} == {
        "outcome_inferential_statistics", "key_results_numeric_statistics", "type_contains_labeled_details"}
    assert all(i["severity"] == "advisory" for i in result["issues"])


def test_instrument_and_timepoint_digits_are_not_statistic_flags():
    result = build_reviewer_output({"psychological_measures": {
        "psychological_key_results": "Depression (PHQ-9) improved at week 8; stress (PSS-10) did not."}})
    assert not result["issues"]


def test_null_missing_and_unknown_values_not_silently_filled():
    values = {"meditation_group": {"mean_age_sd": None, "unexpected_raw": "retained"}}
    result = build_reviewer_output(values)
    assert result["values"] == values
    assert result["comparator_slots"]["key_present"] is False


def test_no_generic_trimming_or_loss_of_qualifications():
    answer = "Baseline only; a different analysis sample was used later. " * 100
    values = {"participant_characteristics": {"n_at_each_timepoint": answer},
              "other": {"notes": "Source conflict: table and methods disagree."}}
    result = build_reviewer_output(values)
    assert result["values"] == values
    assert not result["issues"]
