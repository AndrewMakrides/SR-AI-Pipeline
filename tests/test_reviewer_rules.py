"""Offline reviewer-guidance contract, including the pinned Jev inputs."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from pipeline.full_schema_registry import (
    DEFINITION_CATALOG_SHA256, FIELD_CATALOG, REGISTRY, ROUTING_FIELD_CATALOG, reviewer_catalog,
)
from prompts.reviewer_examples import WORD_LIMITS, CATEGORY_EXAMPLES, example_block


def word_count(value):
    return len(value.split()) if isinstance(value, str) else 0


def over_limit(category, values):
    return {field: (word_count(values.get(field)), limit) for field, limit in WORD_LIMITS.get(category, {}).items()
            if word_count(values.get(field)) > limit}

ROOT = Path(__file__).resolve().parents[1]

# Signatures include definitions, policy, versions and safeguards. The one definition set
# (2026-10-23, prompts.jev_prompts) generates every category from the frozen catalog plus
# its clause: the original four moved to generated definitions that day (jev-v2.1), the
# six clause categories changed earlier the same day, and the other five keep their
# original requests, so their Jev caches stay valid. 2026-10-24 (reviewer feedback): the
# four measure categories and baseline_moderator_measures gained assessment-schedule
# clauses, so those five re-score once. 2026-11-02 (second-batch reviewer notes): seven
# categories gained or changed clauses (jev-v2.2: session structure, control labels, primary
# ...; jev-v2.3 on 2026-11-02 round 2: psychological_measures adds cognitive batteries and predictor measures;
# round 3 the same day: clinician-rated scales are biological, so psychological_measures is jev-v2.4 and biological_measures jev-v2.3)
# outcomes and subscales, gender categories, non-completers), so those seven re-score once.
ROUTING_SIGNATURES = {
    "study_characteristics": "4bc3a3b81644ff0fa3b424c7c05d18c5bb74b0d80172313830b58b2781ea7c16",
    "participant_characteristics": "119ef7461a98a997070fe5d9db8bc90910d5510200eb066eaa74b5b53a2dbb2c",
    "meditation_group": "056f3e61b3da25e29cc6473ebabc2831ee8898cd45456202b3673314d7862ea6",
    "control_group": "2cdd62e96e494e4dc5ebdd1fcc230b0221f6d3a439d1cf23576880397fef6ad5",
    "comparator_group_1": "e535e8a3084d29819d9323569c76f9540468be24cb080e2b4eed4102e85e8b79",
    "comparator_group_2": "8c0a31d0dd3c571c43ddfa5f2d703b12a5563e1dfe34d979f9768fe29ea6c210",
    "meditation_intervention": "dc1b15227a9437e7c0675450d346466385ea4a7ed076b5e6c1de27173b3479a4",
    "control_condition": "b5eb89da2cd1fe427cd831f77f3e134fd3d642d4d4e6e8813d366f20916a1101",
    "comparator_condition": "04f9445e5b64cda74c19fee7668775d6786afeec86e5dda66023c183cc347539",
    "baseline_moderator_measures": "f6e230c2b6bc3ed50d326457636e8ada0171145c39290b1c4e04d9a0ce3ec6f6",
    "psychological_measures": "20eb181522a7cd390b1a31fd487f55271388773dc676f64e61e851414b86965f",
    "biological_measures": "506859badbc5e9ecfbf77c0c7935dc816ac8ad2e67c9bf78053cf871a99e18cc",
    "neural_measures": "c32d0b29812538199120f324133ad1c1d9bd1d08a7bcc0b7f812fb80c30b396d",
    "phenomenological_assessment": "88157edff561853b4d349d5349f70b35a102bb23fd9f0ec85a92c2b11e00d0a5",
    "other": "506cc784d08e88a01b4872b5e1e59e2cbcffa398c855b0cd9ad5f84752964c94",
}


def digest(value):
    return hashlib.sha256(value).hexdigest()


@pytest.mark.parametrize("category", REGISTRY)
def test_routing_definitions_and_policies_are_pinned(category):
    encoded = json.dumps(dict(REGISTRY[category].jev_profile), sort_keys=True).encode()
    assert digest(encoded) == ROUTING_SIGNATURES[category]


def test_study_prompt_keeps_its_rules_and_workflow_identity():
    rendered = REGISTRY["study_characteristics"].system_prompt()
    for required in ("Approved journal mapping", "No other journal shortening is authorized",
                     "Use this paper's publication metadata, not metadata from cited references",
                     "Preferred design labels"):
        assert required in rendered
    assert "study_id" not in REGISTRY["study_characteristics"].model_keys
    assert REGISTRY["study_characteristics"].prompt_version == "full-schema-v2.22"
    assert REGISTRY["study_characteristics"].evidence_version == "four-category-evidence-v2.0"
    # Extraction wording moved on; the frozen routing catalog keeps every other attribute.
    for now, before in zip(FIELD_CATALOG[:9], ROUTING_FIELD_CATALOG[:9]):
        now, before = asdict(now), asdict(before)
        for key in ("definition", "missingness"):
            now.pop(key), before.pop(key)
        assert now == before


def test_catalog_versions_preserve_all_workbook_identities():
    original = ROOT / "schemas/v2/field_catalog.json"
    revised = ROOT / "schemas/v2/field_catalog_reviewer_v1.json"
    assert digest(original.read_bytes()) == DEFINITION_CATALOG_SHA256
    data = json.loads(revised.read_text())
    assert data == reviewer_catalog()
    assert data["schema_version"] == "v2"
    assert data["definition_version"] == "reviewer-guidance-v1"
    assert len(FIELD_CATALOG) == 74
    assert sum(not f.workflow for f in FIELD_CATALOG) == 70
    for before, now, stored in zip(ROUTING_FIELD_CATALOG, FIELD_CATALOG, data["fields"]):
        for name in ["category", "key", "column", "index", "header", "type"]:
            assert getattr(now, name) == getattr(before, name) == stored[name]
        assert now.definition == stored["interpretation_detail"]
        assert now.missingness == stored["missingness_detail"]
        assert now.source_reference == stored["source_detail"]


@pytest.mark.parametrize("category", list(REGISTRY)[1:])
def test_prompts_carry_the_updated_field_rules(category):
    current = REGISTRY[category].system_prompt()
    for field in REGISTRY[category].fields:
        if "reviewer-guidance-v1" in field.source_reference:
            assert field.definition in current
    assert "Fictional formatting example" in current


# Every changed presentation family and its material safeguard has a contract.
RULES = [
    ("J", ["names only", "no parenthetical", "mixed sample", "under cardiac care"]),
    ("K", ["Omit age/language", "full inclusion/exclusion", "Exclusion criteria do not prove"]),
    ("M", ["compact chronological", "screening/allocation-flow", "never carry a count"]),
    ("O", ["Mean (SD)", "Mean ± SD", "those two numbers and nothing else", "labeled reported alternative", "unresolved_attribution"]),
    ("AD", ["MBSR/MBCT", "Smith's mindfulness meditation protocol", "minimally adapted version of a common programme takes the common name", "full name followed by its acronym"]),
    ("AE", ["only prescribed", "component timings", "Attendance", "unsupported totals", "Do not write that a dose component was not reported"]),
    ("AH", ["N/A when the control is not an intervention", "later offered treatment"]),
    ("AJ", ["ordered internal array", "duplicate labels", "Reviewer-facing display"]),
    ("AO", ["bare list", "Never include gender/sex", "correlate a moderator", "named by the procedure"]),
    ("AP", ["generalizability", "Do not copy whole baseline tables", "percentage beside words like mostly", "nonsignificance is not equivalence"]),
    ("AS", ["construct", "item count", "Do not invent"]),
    ("AT", ["short chronological", "never invent timing", "(ISI only)"]),
    ("AU", ["M diff.", "effect size", "p-value as the paper reports it", "together with the 95% confidence interval when the paper prints one", "minus sign exactly as printed", "never merge them into one practice measure", "omit test statistics", "within-group"]),
    ("AV", ["qualitatively", "instrument/method", "No numerical results", "timepoint labels are allowed"]),
    ("BM", ["Qualitative themes stay qualitative", "no invented numbers", "perceived benefit into efficacy"]),
    ("BP", ["requirement instead of N/R alone", "does not prove participants complied"]),
    ("BQ", ["whether it related to outcomes", "correlation does not establish causation"]),
    ("BR", ["n/N", "Do not calculate attrition", "never establish permanent withdrawal", "cannot be swapped"]),
    ("BT", ["without repeating", "generalizability in baseline Measures"]),
]


@pytest.mark.parametrize("column, phrases", RULES)
def test_reviewer_rule_and_safeguard_pairs(column, phrases):
    field = next(f for f in FIELD_CATALOG if f.column == column)
    for phrase in phrases:
        assert phrase.lower() in field.definition.lower()


@pytest.mark.parametrize("category", CATEGORY_EXAMPLES)
def test_fictional_examples_are_valid_json_and_keep_existing_value_types(category):
    fragment = CATEGORY_EXAMPLES[category]
    assert json.loads(json.dumps(fragment)) == fragment
    spec = REGISTRY[category]
    for key, value in fragment.items():
        assert key in spec.model.model_fields
        assert TypeAdapter(spec.model.model_fields[key].annotation).validate_python(value) == value
    rendered = example_block(category)
    assert "fictional source" in rendered
    assert "never copy the example's facts" in rendered
    assert json.loads(rendered[rendered.index("{\n"):]) == fragment


def test_examples_separate_content_and_preserve_comparator_slots():
    example = CATEGORY_EXAMPLES["meditation_intervention"]
    assert example["intervention_type"] == "MBSR"
    assert "chair-based" in example["intervention_description"].lower()
    assert "attendance" not in example["intervention_dose"].lower()
    assert CATEGORY_EXAMPLES["control_condition"]["intervention_dose"] == "N/A"
    assert CATEGORY_EXAMPLES["comparator_condition"]["intervention_type"] == ["CBT", "CBT"]
    assert "actual attendance distribution unreported" in CATEGORY_EXAMPLES["other"]["adherence"]
    assert "p=" not in CATEGORY_EXAMPLES["psychological_measures"]["psychological_outcomes"]
    assert "M diff." not in CATEGORY_EXAMPLES["psychological_measures"]["psychological_key_results"]
    assert example_block("study_characteristics") == ""


def test_no_old_exhaustive_or_statistical_permission_survives_extraction_prompts():
    for category in list(REGISTRY)[1:]:
        for text in [REGISTRY[category].system_prompt()]:
            assert "Preserve the full reported inclusion and exclusion criteria" not in text
            assert "P-values and confidence intervals are optional, not prohibited" not in text
            assert "Identify prescribed, delivered or completed exposure" not in text
    assert "baseline_sum" in REGISTRY["participant_characteristics"].system_prompt()
    assert "nearest whole number" in REGISTRY["meditation_group"].system_prompt()


def test_one_routing_definition_set_with_clauses_only_where_relevance_changed():
    from prompts.jev_prompts import (CLAUSES_2026_11_02, CLAUSES_2026_11_02_R2, CLAUSES_2026_11_02_R3, ROUTING_CLAUSES,
                                     ROUTING_FIELD_CATALOG)
    for category, spec in REGISTRY.items():
        profile = dict(spec.jev_profile)
        assert profile["definition"].startswith("Decide whether each target source block contributes evidence to " + category)
        for field in ROUTING_FIELD_CATALOG:
            if field.category == category and not field.workflow:
                assert field.key + ": " + field.definition in profile["definition"]
        assert profile["routing_version"] == "full-schema-routing-v2.0"
        if category in ROUTING_CLAUSES:
            assert profile["definition"].endswith(ROUTING_CLAUSES[category])
            version = (("jev-v2.4" if category in CLAUSES_2026_11_02_R2 else "jev-v2.3") if category in CLAUSES_2026_11_02_R3
                       else "jev-v2.3" if category in CLAUSES_2026_11_02_R2 else "jev-v2.2" if category in CLAUSES_2026_11_02
                       else "jev-v2.1")
            assert profile["prompt_version"] == f"full-schema-{category}-{version}"
        else:
            assert profile["prompt_version"] == f"full-schema-{category}-jev-v2.0"
        assert profile["safeguard_policy"] == (category if category in (
            "study_characteristics", "participant_characteristics", "meditation_group", "control_group")
            else "tables_methods_results")
    # Output choices stay out of routing: Jev keeps surfacing every count and date.
    for category in ("participant_characteristics", "meditation_group", "control_group"):
        definition = REGISTRY[category].jev_profile["definition"]
        assert "alternative counts" in definition and "prefer" not in definition.lower().split("missingness")[0][:0]
    assert "retain each with its label" in REGISTRY["study_characteristics"].jev_profile["definition"]


@pytest.mark.parametrize("category", WORD_LIMITS)
def test_word_limits_name_real_fields(category):
    for field in WORD_LIMITS[category]:
        assert field in REGISTRY[category].model.model_fields
    assert over_limit(category, CATEGORY_EXAMPLES.get(category, {})) == {}
    rendered = REGISTRY[category].system_prompt()
    assert "Length and shape (golden-length-v3)" in rendered
    assert "no fixed word limit" not in rendered


def test_over_limit_reports_words_and_limit():
    assert word_count("a b  c") == 3
    assert over_limit("other", {"adherence": " ".join(["x"] * 21)}) == {"adherence": (21, 20)}
