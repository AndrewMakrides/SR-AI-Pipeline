"""Schema-v2 subset and source audit contracts for the four-category baseline.

Audit fields are operational metadata, never additional review-schema columns.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator

SCHEMA_VERSION = "v2"
EVIDENCE_VERSION = "four-category-evidence-v2.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Text = Annotated[str, Field(min_length=1)]
Count = Annotated[int, Field(ge=0)] | Literal["N/R", "N/A"]
Year = Annotated[int, Field(ge=1900, le=2035)] | Literal["N/R"]


class Values(StrictModel):
    @field_validator("*", mode="before")
    @classmethod
    def nonempty_text(cls, value):
        if isinstance(value, str) and (not value.strip() or value.strip().lower() in {"null", "not reported"}):
            raise ValueError("Use substantive text or exact schema markers, not blank/unfilled text")
        return value


class StudyCharacteristics(Values):
    study_id: Text | None
    first_author: Text
    publication_year: Year
    paper_title: Text
    journal: Text
    doi: Text
    country: Text
    study_design: Text
    # The v2 specification allows Yes/null; runtime screening remains paused.
    meets_inclusion_criteria: None


class ParticipantCharacteristics(Values):
    chronic_conditions: Text
    chronic_condition_details: Text
    total_sample_n: Annotated[int, Field(ge=0)] | Literal["N/R"]
    n_at_each_timepoint: Text


class GroupCharacteristics(Values):
    participant_n: Count
    mean_age_sd: Text
    female_n: Count
    prior_meditation_experience: Text


CATEGORY_MODELS = {
    "study_characteristics": StudyCharacteristics,
    "participant_characteristics": ParticipantCharacteristics,
    "meditation_group": GroupCharacteristics,
    "control_group": GroupCharacteristics,
}
CATEGORIES = tuple(CATEGORY_MODELS)
WORKFLOW_FIELDS = ("study_id", "meets_inclusion_criteria")

# The model only extracts paper evidence. Python adds administrative values to
# the mapped schema-v2 subset after validating the model response.
EXTRACTION_MODELS = {
    **CATEGORY_MODELS,
    "study_characteristics": create_model(
        "ExtractedStudyCharacteristics",
        __base__=Values,
        **{name: (field.annotation, field)
           for name, field in StudyCharacteristics.model_fields.items()
           if name not in WORKFLOW_FIELDS},
    ),
}


class BaselineGroup(StrictModel):
    group: Text
    population: Text | None
    timepoint: Literal["baseline"]
    count: Annotated[int, Field(ge=0)]
    anchors: list[str]


class BaselineSum(StrictModel):
    kind: Literal["baseline_sum"]
    groups: list[BaselineGroup]
    complete_nonoverlapping: bool


class FemalePercentage(StrictModel):
    kind: Literal["female_percentage"]
    percentage: Text
    denominator: Annotated[int, Field(gt=0)] | None
    group: Text
    population: Text | None
    timepoint: Text | None
    rounding: Literal["nearest_unspecified", "half_up", "half_even", "unknown"]


class FemaleFromMale(StrictModel):
    """Female N as group N minus a reported male count, for binary-reported sex."""
    kind: Literal["female_from_male"]
    male_count: Annotated[int, Field(ge=0)]
    denominator: Annotated[int, Field(gt=0)]
    group: Text
    population: Text | None
    timepoint: Text | None


class FieldEvidence(StrictModel):
    field: Text
    basis: Literal["reported", "interpreted", "not_reported", "not_applicable", "derived"]
    anchors: list[str]
    visual_anchors: list[str]
    note: str
    group: str | None
    population: str | None
    timepoint: str | None
    missingness_reason: Literal[
        "not_found_in_supplied_evidence", "unresolved_attribution", "source_conflict", "incomplete_scope"
    ] | None
    calculation: BaselineSum | FemalePercentage | FemaleFromMale | None


RESPONSE_MODELS = {
    category: create_model(
        "".join(part.title() for part in category.split("_")) + "Response",
        __base__=StrictModel, values=(model, ...), evidence=(list[FieldEvidence], ...),
    )
    for category, model in EXTRACTION_MODELS.items()
}


