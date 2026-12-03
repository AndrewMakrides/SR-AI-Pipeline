"""Additive schema-v2 models: 15 categories, 74 final and 70 model fields.

The first four value/response classes are the unchanged subset classes. New
evidence is versioned separately; its operational properties are not worksheet
fields. Structural nulls are representable but require completion review.
"""
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, create_model, field_validator

from pipeline.extraction_models import (
    SCHEMA_VERSION,
    CATEGORY_MODELS as LEGACY_FINAL_MODELS,
    EXTRACTION_MODELS as LEGACY_MODEL_MODELS,
    RESPONSE_MODELS as LEGACY_RESPONSE_MODELS,
    FemaleFromMale, FemalePercentage, GroupCharacteristics, StrictModel, Values,
)

PROMPT_VERSION = "full-schema-v2.22"
EVIDENCE_VERSION = "full-schema-evidence-v2.0"
COMPARATOR_CATEGORIES = ("comparator_group_1", "comparator_group_2", "comparator_condition")
COMPARATOR_PROMPT_VERSION = "comparator-arm-handoff-v1.22"
COMPARATOR_EVIDENCE_VERSION = "comparator-arm-evidence-v1"
ArmAccounting = Literal["complete_explicit", "incomplete", "conflicting"]
WORKFLOW_PATHS = (
    "study_characteristics.study_id",
    "study_characteristics.meets_inclusion_criteria",
    "other.extracted_by",
    "other.verification",
)


def _substantive(value: str) -> str:
    if not value.strip() or value.strip().lower() in {"null", "not reported"}:
        raise ValueError("Use substantive text or exact missing markers")
    return value


Text = Annotated[str, Field(min_length=1), AfterValidator(_substantive)]
Presence = Literal["Yes", "No"] | None
ComparatorTypes = Annotated[list[Text | None], Field(min_length=1, max_length=2)] | None


class Condition(Values):
    intervention_type: Text
    intervention_dose: Text
    intervention_description: Text


class ComparatorCondition(Values):
    intervention_type: ComparatorTypes
    intervention_dose_1: Text
    intervention_description_1: Text
    intervention_dose_2: Text
    intervention_description_2: Text


class BaselineModeratorMeasures(Values):
    characteristics_measures: Text
    characteristics: Text


class PsychologicalMeasures(Values):
    psychological_outcome_present: Presence
    psychological_measure_type: Text
    psychological_measure_details: Text
    psychological_timepoints: Text
    psychological_outcomes: Text
    psychological_key_results: Text


class BiologicalMeasures(Values):
    biological_outcome_present: Presence
    biological_measure_type: Text
    biological_measure_details: Text
    biological_timepoints: Text
    biological_outcomes: Text
    biological_key_results: Text


class NeuralMeasures(Values):
    neuroimaging_outcome_present: Presence
    neuroimaging_measure_type: Text
    neuroimaging_measure_details: Text
    neuroimaging_timepoints: Text
    neuroimaging_outcomes: Text
    neuroimaging_key_results: Text


class PhenomenologicalAssessment(Values):
    qualitative_outcome_present: Presence
    qualitative_method_type: Text
    qualitative_method_details: Text
    qualitative_timepoints: Text
    qualitative_outcomes: Text
    qualitative_key_results: Text


class ExtractedOther(Values):
    adverse_effects: Text
    adherence: Text
    adherence_details: Text
    attrition: Text
    risk_of_bias: Text
    notes: Text


class Other(ExtractedOther):
    extracted_by: Text | None
    verification: Text | None


class ComparatorSlot(StrictModel):
    slot: Literal[1, 2]
    source_arm: Text | None
    status: Literal["present", "absent", "unresolved"]
    anchors: list[Text]
    visual_anchors: list[Text]

    @field_validator("slot", mode="before")
    @classmethod
    def exact_slot_integer(cls, value):
        if type(value) is not int:
            raise ValueError("Comparator slot must be integer 1 or 2")
        return value


class MeanInput(StrictModel):
    # Decimal text preserves the precision of the published mean. Python, not
    # the model, computes differences after contextual validation.
    mean: Text
    statistic: Literal["mean"]
    measure: Text
    scale: Text
    units: Text
    population: Text
    group: Text
    timepoint: Text
    anchors: list[Text]
    visual_anchors: list[Text]


class MeanDifference(StrictModel):
    kind: Literal["mean_difference"]
    comparison: Literal["between_groups", "within_group"]
    minuend: MeanInput
    subtrahend: MeanInput
    reported_difference_available: bool


class FullFieldEvidence(StrictModel):
    field: Text
    basis: Literal[
        "reported", "interpreted", "not_reported", "not_applicable", "derived",
        "assessed_absence", "unresolved",
    ]
    anchors: list[Text]
    visual_anchors: list[Text]
    note: str
    group: str | None
    population: str | None
    timepoint: str | None
    missingness_reason: Literal[
        "not_found_in_supplied_evidence", "unresolved_attribution",
        "source_conflict", "incomplete_scope",
    ] | None
    assessed_scope: Text | None
    assessment_role: Literal["outcome", "baseline_only", "not_assessed", "unclear"] | None
    comparator_slots: list[ComparatorSlot]
    extra_source_arms: list[Text]
    calculation: FemalePercentage | FemaleFromMale | None
    mean_differences: list[MeanDifference]


MODEL_MODELS = {
    **LEGACY_MODEL_MODELS,
    "comparator_group_1": GroupCharacteristics,
    "comparator_group_2": GroupCharacteristics,
    "meditation_intervention": Condition,
    "control_condition": Condition,
    "comparator_condition": ComparatorCondition,
    "baseline_moderator_measures": BaselineModeratorMeasures,
    "psychological_measures": PsychologicalMeasures,
    "biological_measures": BiologicalMeasures,
    "neural_measures": NeuralMeasures,
    "phenomenological_assessment": PhenomenologicalAssessment,
    "other": ExtractedOther,
}
FINAL_MODELS = {**MODEL_MODELS, **LEGACY_FINAL_MODELS, "other": Other}
RESPONSE_MODELS = {
    **LEGACY_RESPONSE_MODELS,
    **{
        category: create_model(
            "Full" + "".join(p.title() for p in category.split("_")) + "Response",
            __base__=StrictModel,
            values=(model, ...), evidence=(list[FullFieldEvidence], ...),
            **({"arm_accounting": (ArmAccounting, ...)} if category in COMPARATOR_CATEGORIES else {}),
        )
        for category, model in MODEL_MODELS.items() if category not in LEGACY_MODEL_MODELS
    },
}
CATEGORIES = tuple(MODEL_MODELS)
NEW_CATEGORIES = tuple(c for c in CATEGORIES if c not in LEGACY_MODEL_MODELS)
# Draft models preserve all keys and reject extra keys, but null pending fields
# never earn final content-completion credit.
DRAFT_MODELS = {
    category: create_model(
        "Full" + "".join(p.title() for p in category.split("_")) + "Draft",
        __base__=Values,
        **{key: (field.annotation | None, ...) for key, field in model.model_fields.items()},
    )
    for category, model in MODEL_MODELS.items()
}
FullExtraction = create_model(
    "FullExtraction", __base__=StrictModel,
    schema_version=(Literal["v2"], ...),
    **{category: (model, ...) for category, model in FINAL_MODELS.items()},
)

assert len(CATEGORIES) == 15
assert sum(len(m.model_fields) for m in MODEL_MODELS.values()) == 70
assert sum(len(m.model_fields) for m in FINAL_MODELS.values()) == 74
