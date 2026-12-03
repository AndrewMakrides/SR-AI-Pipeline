from pipeline import reviewer_conventions as rc
from pipeline.study_identity import apply_identity, registry_fill


def _values(**over):
    v = {"schema_version": "v2",
         "study_characteristics": {"publication_year": 2024, "journal": "AIDS and Behavior", "country": "United States, Canada",
                                   "study_design": "Randomised controlled trial, assessor-blinded, multicenter"},
         "participant_characteristics": {"chronic_conditions": "HIV"},
         "control_group": {"participant_n": 20, "mean_age": "N/R", "female_n": 10, "prior_meditation_experience": "N/R"},
         "control_condition": {"intervention_type": "Usual care", "intervention_dose": "N/A", "intervention_description": "Routine care"},
         "comparator_condition": {"intervention_type": ["CBT", "waitlist"]},
         "phenomenological_assessment": {"qualitative_method_type": "Semi-structured interviews, Focus group discussion"},
         "psychological_measures": {"psychological_outcomes": "PSS-10 M change = -0.52 (95% CI -0.77 to -0.28), significant."},
         "biological_measures": {"biological_outcomes": "N/A"}, "neural_measures": {"neuroimaging_outcomes": "N/A"}}
    for category, fields in over.items():
        v[category].update(fields)
    return v


def codes(block):
    return [f["code"] for f in block["findings"]]


def test_reviewer_terms_replace_synonyms_only():
    v = _values()
    block = rc.apply(v)
    assert v["study_characteristics"]["country"] == "USA, Canada"
    assert v["study_characteristics"]["study_design"] == "Randomized controlled trial, Single-blinded, Multicentre"
    assert v["control_condition"]["intervention_type"] == "TAU"
    assert v["comparator_condition"]["intervention_type"] == ["CBT", "Wait-listed"]
    assert v["phenomenological_assessment"]["qualitative_method_type"] == "Semi-structured interviews, Focus group"
    assert "qualitative_type_off_list" in codes(block)  # Semi-structured interviews is not on the BJ list
    assert {c["field"] for c in block["changes"]} >= {"country", "study_design", "intervention_type"}
    assert "estimate_outside_ci" not in codes(block)


def test_control_type_mapping_never_judges_content():
    for model, expected in [("Treatment as usual", "TAU"), ("Wait-list", "Wait-listed"), ("Psycho-education", "Educational control"),
                            ("Health Enhancement Program", "Health Enhancement Program (HEP)"), ("Enhanced usual care", "Enhanced TAU"),
                            ("Mind-wandering", "Mind-wandering"), ("Relaxation training", "Relaxation training")]:
        assert rc.control_type(model) == expected
    v = _values(control_condition={"intervention_type": "Relaxation training"})
    assert "control_type_off_list" in codes(rc.apply(v))


def test_design_split_keeps_parenthesised_commas_and_flags_off_list_terms():
    v = _values(study_characteristics={"study_design": "Qualitative study, Pilot randomized controlled trial, Ex post facto (author label, secondary)"})
    block = rc.apply(v)
    assert v["study_characteristics"]["study_design"] == "Qualitative, Pilot study, Randomized controlled trial, Ex post facto (author label, secondary)"
    assert "design_term_off_list" in codes(block)


def test_condition_spelling_and_excluded_comorbidity_flag():
    v = _values(participant_characteristics={"chronic_conditions": "Long COVID"})
    rc.apply(v)
    assert v["participant_characteristics"]["chronic_conditions"] == "Long Covid"
    v = _values(participant_characteristics={"chronic_conditions": "HIV, Depression"})
    block = rc.apply(v)
    assert v["participant_characteristics"]["chronic_conditions"] == "HIV, Depression"  # flagged, not removed
    assert "condition_not_included_in_type" in codes(block)


def test_uncontrolled_study_flags_filled_control_columns_but_not_within_subject():
    v = _values(study_characteristics={"study_design": "Pilot study, Uncontrolled/Single-arm"},
                control_condition={"intervention_type": "Attention control", "intervention_dose": "N/A", "intervention_description": "N/A"})
    v["control_group"] = {k: "N/A" for k in v["control_group"]}
    found = [f for f in rc.apply(v)["findings"] if f["code"] == "uncontrolled_control_not_na"]
    assert [f["field"] for f in found] == ["intervention_type"]
    v = _values(study_characteristics={"study_design": "Uncontrolled/Single-arm, within-subject comparison of two conditions"},
                control_condition={"intervention_type": "Mind-wandering"})
    assert "uncontrolled_control_not_na" not in codes(rc.apply(v))


def test_estimate_outside_its_ci_is_flagged():
    text = ("Sleep efficiency: MBCT-Brief M change = 0.04 (95% CI: -0.35 to 0.46) vs HDE 0.42 (95% CI: -0.86 to 0.02); "
            "PHQ-9 −0.15 (−0.34 to 0.02); 45 participants (40 to 50 minutes per session).")
    found = rc.estimates_outside_ci(text)
    assert [(e, lo, hi) for e, lo, hi, _ in found] == [("0.42", "-0.86", "0.02")]
    v = _values(biological_measures={"biological_outcomes": text})
    assert codes(rc.apply(v)).count("estimate_outside_ci") == 1


def test_registry_fill_only_fills_missing_year_and_journal():
    identity = {"crossref": {"doi": "10.1/x", "print_year": None, "issued_year": 2021, "volume": "10", "issue": None,
                             "container": "Brain, Behavior, &amp; Immunity - Health"}}
    study = {"publication_year": "N/R", "journal": "N/R"}
    written = registry_fill(study, identity)
    assert study == {"publication_year": 2021, "journal": "Brain, Behavior, & Immunity - Health"}
    assert [k for k, _ in written] == ["publication_year", "journal"]
    study = {"publication_year": 2018, "journal": "Mindfulness"}
    assert registry_fill(study, identity) == [] and study["publication_year"] == 2018
    study, availability = {"publication_year": "N/R", "journal": "J", "doi": "10.1/x"}, {}
    identity = {"doi": "10.1/x", "doi_source": "model", "findings": [], **identity}
    assert apply_identity(study, availability, identity) == ["publication_year"]
    assert identity["findings"][0]["code"] == "publication_year_from_crossref"


def test_replay_with_identity_fills_from_saved_crossref_block():
    v = _values(study_characteristics={"publication_year": "N/R", "journal": "N/R"})
    block = rc.apply(v, identity={"crossref": {"print_year": 2020, "container": "Indian Journal of Medical Research"}})
    assert v["study_characteristics"]["publication_year"] == 2020
    assert {"publication_year_from_crossref", "journal_from_crossref"} <= set(codes(block))


def test_adapted_common_programme_takes_the_common_name():
    for raw, expected in [("MBCT-Brief", "MBCT"), ("Brief MBCT", "MBCT"), ("Online MBSR", "MBSR"), ("e-MBCT", "MBCT"),
                          ("MBSR (adapted)", "MBSR"), ("MBSR/MBCT", "MBSR/MBCT"), ("eMBI", "eMBI"),
                          ("Group CBT with mindfulness", "Group CBT with mindfulness"), ("MBSR plus yoga", "MBSR plus yoga")]:
        assert rc.common_programme(raw) == expected
    v = _values()
    v["meditation_intervention"] = {"intervention_type": "MBCT-Brief"}
    rc.apply(v)
    assert v["meditation_intervention"]["intervention_type"] == "MBCT"


def test_comorbidity_described_in_details_leaves_type():
    v = _values(participant_characteristics={"chronic_conditions": "HIV, Chronic pain",
                                             "chronic_condition_details": "Adults with HIV; comorbid chronic pain and insomnia"})
    block = rc.apply(v)
    assert v["participant_characteristics"]["chronic_conditions"] == "HIV"
    assert "comorbidity_moved_to_details" in codes(block) and "condition_not_included_in_type" not in codes(block)
    v = _values(participant_characteristics={"chronic_conditions": "HIV, Depression", "chronic_condition_details": "Older women with HIV"})
    block = rc.apply(v)
    assert v["participant_characteristics"]["chronic_conditions"] == "HIV, Depression"  # not described: flag only
    assert "condition_not_included_in_type" in codes(block)


def test_single_arm_control_columns_become_na_and_repeated_group_is_cleared():
    v = _values(study_characteristics={"study_design": "Pilot study, Uncontrolled/Single-arm"},
                control_condition={"intervention_type": "N/R", "intervention_dose": "N/R", "intervention_description": "N/R"})
    v["control_group"] = {k: "N/R" for k in v["control_group"]}
    block = rc.apply(v)
    assert set(v["control_condition"].values()) == {"N/A"} and set(v["control_group"].values()) == {"N/A"}
    assert "uncontrolled_control_not_na" not in codes(block)
    v = _values()
    v["meditation_group"] = {"participant_n": 10, "mean_age_sd": "48.6 (range 31-62)", "female_n": 4, "prior_meditation_experience": "N/R"}
    v["control_group"] = dict(v["meditation_group"])
    block = rc.apply(v)
    assert set(v["control_group"].values()) == {"N/A"} and "control_group_repeats_meditation_group" in codes(block)
    assert v["control_condition"]["intervention_type"] == "TAU"  # the condition columns are kept


def test_prompt_vocabularies_match_the_reviewer_lists():
    from pipeline.field_catalog import FIELD_BY_PATH
    from pipeline.full_schema_registry import REGISTRY
    ag = FIELD_BY_PATH["control_condition.intervention_type"].definition
    assert all(term in ag for term in rc.CONTROL_TYPES if term not in ("N/A", "N/R"))
    assert "Preferred design labels: " + "; ".join(rc.DESIGN_TAGS) in REGISTRY["study_characteristics"].system_prompt()
