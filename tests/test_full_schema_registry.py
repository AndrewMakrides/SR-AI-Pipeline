"""Source-only full-schema contracts; no provider calls or reference answers."""
from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json

import pytest
from pydantic import ValidationError

from config import ExtractionSettings, PROJECT_ROOT
from pipeline.extraction_images import ImageEvidence


def prompt_text(content):
    return content if isinstance(content, str) else "".join(
        part["text"] for part in content if part["type"] == "input_text")
from pipeline.extraction_models import (
    CATEGORIES as LEGACY_CATEGORIES,
    CATEGORY_MODELS as LEGACY_FINAL_MODELS,
    EXTRACTION_MODELS as LEGACY_MODEL_MODELS,
    RESPONSE_MODELS as LEGACY_RESPONSE_MODELS,
)
from pipeline.full_schema_models import (
    ComparatorSlot, FullExtraction, FullFieldEvidence, MeanDifference, MeanInput,
    MODEL_MODELS, RESPONSE_MODELS, FINAL_MODELS, DRAFT_MODELS, NEW_CATEGORIES,
    WORKFLOW_PATHS,
)
from pipeline.full_schema_registry import (
    DEFINITION_CATALOG_SHA256, FIELD_BY_PATH, FIELD_CATALOG, REGISTRY, reviewer_catalog,
    validate_registry,
)
from pipeline.full_schema_requests import build_full_request
from pipeline.programme_routing import _profile
from prompts.full_schema_common import COMPARATOR_RULES


def values(category):
    result = {key: "N/R" for key in MODEL_MODELS[category].model_fields}
    for key in result:
        if key.endswith("_outcome_present"):
            result[key] = None
    if category == "comparator_condition":
        result["intervention_type"] = ["N/A"]
    if category == "other":
        result["notes"] = "None"
    return result


def evidence(field):
    return {
        "field": field, "basis": "not_reported", "anchors": [],
        "visual_anchors": [], "note": "Not found in supplied evidence.",
        "group": None, "population": None, "timepoint": None,
        "missingness_reason": "not_found_in_supplied_evidence",
        "assessed_scope": None, "assessment_role": None,
        "comparator_slots": [], "extra_source_arms": [], "calculation": None,
        "mean_differences": [],
    }


def source(scope="selected_sections"):
    return {"context_scope": scope,
        "input_inventory": {"supplied_anchors": ["source-a", "source-image"],
            "omitted_anchors": ["source-omitted"], "attached_image_anchors": ["source-image"],
            "omitted_image_anchors": [], "anchor_capabilities": {
                "source-a": {"text_available": True, "pixels_attached": False},
                "source-image": {"text_available": True, "picture": True, "pixels_attached": True},
            }}}


def test_dictionary_mapping_and_workflow_exclusions_are_exact():
    legacy = PROJECT_ROOT / "schemas/v2/field_catalog.json"
    assert hashlib.sha256(legacy.read_bytes()).hexdigest() == DEFINITION_CATALOG_SHA256
    path = PROJECT_ROOT / "schemas/v2/field_catalog_reviewer_v1.json"
    assert json.loads(path.read_text()) == reviewer_catalog()
    catalog = json.loads(path.read_text())["fields"]
    assert len(REGISTRY) == 15 and len(FIELD_CATALOG) == 74 and len(FIELD_BY_PATH) == 74
    assert sum(len(spec.model_keys) for spec in REGISTRY.values()) == 70
    assert sum(len(spec.final_keys) for spec in REGISTRY.values()) == 74
    assert [f.column for f in FIELD_CATALOG if f.workflow] == ["A", "I", "BU", "BV"]
    assert tuple(FIELD_BY_PATH) == tuple(f["path"] for f in catalog)
    for actual, expected in zip(FIELD_CATALOG, catalog):
        assert (actual.category, actual.key, actual.column, actual.index, actual.header) == (
            expected["category"], expected["key"], expected["column"], expected["index"], expected["header"])
        assert actual.definition == expected["interpretation_detail"]
        assert actual.missingness == expected["missingness_detail"]
        assert actual.source_reference == expected["source_detail"]
        assert "example" not in asdict(actual)
    validate_registry()
    with pytest.raises(TypeError):
        REGISTRY["extra"] = REGISTRY["other"]


@pytest.mark.parametrize("category", LEGACY_CATEGORIES)
@pytest.mark.parametrize("scope", ["selected_sections", "full_export"])
@pytest.mark.parametrize("effort", ["medium", "high"])
def test_first_four_keep_their_models_and_render_through_the_shared_template(category, scope, effort):
    markdown = ('<a id="source-a"></a>\nReported source $content.\n'
                '<a id="source-image"></a>\n![Figure](figures/figure.png)\n')
    image = ImageEvidence("source-image", 1, "figures/figure.png", "hash", 4, 1, 1,
                          "data:image/png;base64,eA==")
    settings = replace(ExtractionSettings(), reasoning_effort=effort)
    assert MODEL_MODELS[category] is LEGACY_MODEL_MODELS[category]
    assert RESPONSE_MODELS[category] is LEGACY_RESPONSE_MODELS[category]
    assert FINAL_MODELS[category] is LEGACY_FINAL_MODELS[category]
    request = build_full_request(category, markdown, source(scope), settings, images=[image])
    system = request["input"][0]["content"]
    assert system.startswith("Rule presentation:") and f"# {category} — system prompt" in system
    assert "Evidence schema for this category" in system and "comparator_slots" in system
    for key in REGISTRY[category].model_keys:
        assert f"- `{key}`: ***RULE***" in system
    assert request["text"]["format"]["schema"] == RESPONSE_MODELS[category].model_json_schema()
    user = prompt_text(request["input"][1]["content"])
    assert user.endswith(markdown) and "ASSESSED_SCOPE_LABEL" in user
    assert request["reasoning"] == {"effort": effort}
    assert dict(REGISTRY[category].jev_profile) == _profile(category)


@pytest.mark.parametrize("category", NEW_CATEGORIES)
def test_new_prompt_field_coverage_schema_and_reference_isolation(category):
    spec = REGISTRY[category]
    markdown = '<a id="source-a"></a>\nUnmodified source block.\n'
    supplied = source()
    supplied.update({"golden": "ANSWER_SENTINEL_17", "review_notes": "REVIEW_SENTINEL_91",
                     "prior_output": {"answer": "PRIOR_SENTINEL_44"}})
    request = build_full_request(category, markdown, supplied, ExtractionSettings())
    rendered = json.dumps(request)
    assert all(token not in rendered for token in ("ANSWER_SENTINEL_17", "REVIEW_SENTINEL_91", "PRIOR_SENTINEL_44"))
    assert request["input"][1]["content"].endswith(markdown)
    assert "ASSESSED_SCOPE_LABEL: selected_sections" in rendered
    assert "Selected paper evidence:" in rendered
    assert request["reasoning"] == {"effort": "medium"}
    assert request["max_output_tokens"] == 16000 and request["store"] is False
    schema = request["text"]["format"]["schema"]
    for item in [schema, *schema.get("$defs", {}).values()]:
        if item.get("type") == "object":
            assert item["additionalProperties"] is False
            assert set(item["required"]) == set(item["properties"])
    for field in spec.fields:
        if not field.workflow:
            assert f"`{field.key}`:" in spec.system_prompt()
            assert field.definition in spec.system_prompt()
            assert field.missingness in spec.system_prompt()
            assert field.key in spec.jev_profile["definition"]
    assert _profile(category, profile=dict(spec.jev_profile)) == dict(spec.jev_profile)
    assert spec.jev_profile["safeguard_policy"] == "tables_methods_results"
    response = {"values": values(category), "evidence": [evidence(k) for k in spec.model_keys]}
    if category.startswith("comparator_"):
        response["arm_accounting"] = "incomplete"
    assert RESPONSE_MODELS[category].model_validate_json(json.dumps(response)).values.model_dump() == values(category)


@pytest.mark.parametrize("category", ["comparator_group_1", "comparator_group_2", "comparator_condition"])
def test_comparator_association_instructions_identical(category):
    assert COMPARATOR_RULES in REGISTRY[category].system_prompt()


@pytest.mark.parametrize("types", [["N/A"], ["CBT"], ["CBT", "CBT"], ["N/R", "CBT"],
                                  ["CBT", None], ["N/A", "CBT"], [None, "CBT"], None,
                                  ['Programme "A", breathing; education', "Other"]])
def test_comparator_type_order_placeholders_duplicates_and_round_trip(types):
    data = values("comparator_condition")
    data["intervention_type"] = types
    model = MODEL_MODELS["comparator_condition"].model_validate(data)
    assert model.intervention_type == types
    restored = MODEL_MODELS["comparator_condition"].model_validate_json(model.model_dump_json())
    assert restored.intervention_type == types


@pytest.mark.parametrize("types", [[], ["CBT", "CBT", "CBT"], [""], ["  "], ["null"], [2], "CBT"])
def test_invalid_comparator_type_shapes_fail(types):
    data = values("comparator_condition")
    data["intervention_type"] = types
    with pytest.raises(ValidationError):
        MODEL_MODELS["comparator_condition"].model_validate(data)


@pytest.mark.parametrize("presence", ["Yes", "No", None])
def test_presence_closed_type(presence):
    data = values("biological_measures")
    data["biological_outcome_present"] = presence
    assert MODEL_MODELS["biological_measures"].model_validate(data).biological_outcome_present == presence


@pytest.mark.parametrize("presence", ["N/R", "N/A", "yes", "", True, 1])
def test_presence_rejects_missing_markers_and_coercion(presence):
    data = values("biological_measures")
    data["biological_outcome_present"] = presence
    with pytest.raises(ValidationError):
        MODEL_MODELS["biological_measures"].model_validate(data)


@pytest.mark.parametrize("category", NEW_CATEGORIES)
def test_strict_values_reject_extra_and_missing_fields(category):
    data = values(category)
    with pytest.raises(ValidationError):
        MODEL_MODELS[category].model_validate({**data, "unexpected": "discard me"})
    data.pop(next(iter(data)))
    with pytest.raises(ValidationError):
        MODEL_MODELS[category].model_validate(data)


@pytest.mark.parametrize("value", [-1, 3.0, True, "3", None])
def test_new_group_counts_strict(value):
    data = values("comparator_group_1")
    data["participant_n"] = value
    with pytest.raises(ValidationError):
        MODEL_MODELS["comparator_group_1"].model_validate(data)


@pytest.mark.parametrize("slot", [True, 1.0, "1", 0, 3])
def test_comparator_slot_requires_exact_integer(slot):
    with pytest.raises(ValidationError):
        ComparatorSlot(slot=slot, source_arm=None, status="absent", anchors=[], visual_anchors=[])


def test_completed_values_differ_from_pending_drafts_and_workflow_fields():
    draft = {key: None for key in MODEL_MODELS["other"].model_fields}
    assert DRAFT_MODELS["other"].model_validate(draft).notes is None
    with pytest.raises(ValidationError):
        MODEL_MODELS["other"].model_validate(draft)
    all_values = {category: values(category) for category in REGISTRY}
    all_values["study_characteristics"].update(study_id=None, meets_inclusion_criteria=None)
    all_values["other"].update(extracted_by="Actual test extractor", verification=None)
    full = FullExtraction.model_validate({"schema_version": "v2", **all_values})
    assert sum(len(full.model_dump()[c]) for c in REGISTRY) == 74
    assert full.other.verification is None and full.study_characteristics.meets_inclusion_criteria is None
    for path in WORKFLOW_PATHS:
        category, key = path.split(".")
        assert key not in MODEL_MODELS[category].model_fields


def test_evidence_calculations_keep_inputs_and_order_without_precomputation():
    left = {"mean": "8.50", "statistic": "mean", "measure": "Measure A", "scale": "0–10",
            "units": "points", "population": "analyzed", "group": "Arm A", "timepoint": "week 4",
            "anchors": ["source-a"], "visual_anchors": []}
    right = {**left, "group": "Arm B", "mean": "6.00"}
    calculation = {"kind": "mean_difference", "comparison": "between_groups", "minuend": left,
                   "subtrahend": right, "reported_difference_available": False}
    record = evidence("psychological_outcomes")
    record.update(basis="derived", anchors=["source-a"], missingness_reason=None,
                  mean_differences=[calculation, {**calculation, "minuend": right, "subtrahend": left}])
    result = FullFieldEvidence.model_validate(record)
    assert [x.minuend.mean for x in result.mean_differences] == ["8.50", "6.00"]
    assert "result" not in result.mean_differences[0].model_dump()
    with pytest.raises(ValidationError):
        MeanInput.model_validate({**left, "mean": 8.5})
    with pytest.raises(ValidationError):
        MeanDifference.model_validate({**calculation, "result": 2.5})


def test_unknown_category_rejected_before_request():
    with pytest.raises(ValueError, match="Unknown full-schema category"):
        build_full_request("unknown", "source", {}, ExtractionSettings())


def test_new_requests_preserve_source_and_attached_image_without_metadata_leak():
    markdown = ('<a id="source-a"></a>\nOriginal $text and literal {braces}.\n'
                '<a id="source-image"></a>\n![Figure](figures/figure.png)\n')
    image = ImageEvidence("source-image", 1, "figures/figure.png", "hash", 4, 1, 1,
                          "data:image/png;base64,eA==")
    supplied = source("full_export")
    before = deepcopy(supplied)
    request = build_full_request("biological_measures", markdown, supplied,
                                 ExtractionSettings(), images=[image])
    content = request["input"][1]["content"]
    assert content[0]["type"] == "input_text" and prompt_text(content).endswith(markdown)
    assert "ASSESSED_SCOPE_LABEL: full_document" in content[0]["text"]
    pixels = [x for x in content if x["type"] == "input_image"]
    assert len(pixels) == 1 and pixels[0]["image_url"] == image.data_url
    assert supplied == before
    assert "Other.notes='None'" in REGISTRY["other"].system_prompt()


def test_the_request_image_limit_counts_only_the_figures_a_request_links():
    """A paper may hold more figures than one request carries (Ilan 2024 has 22); each request is bounded."""
    from pipeline.extraction_images import DOCUMENT_MAX_IMAGES, MAX_IMAGES, attach_images
    assert DOCUMENT_MAX_IMAGES > MAX_IMAGES
    images = [ImageEvidence(f"source-{i}", 1, f"figures/f{i}.png", "hash", 4, 1, 1, "data:image/png;base64,eA==")
              for i in range(MAX_IMAGES + 2)]
    def text(n):
        return "".join(f'<a id="source-{i}"></a>\n![Figure](figures/f{i}.png)\n' for i in range(n))
    parts = attach_images(text(MAX_IMAGES), images)
    assert sum(p["type"] == "input_image" for p in parts) == MAX_IMAGES
    with pytest.raises(ValueError, match="one extraction request"):
        attach_images(text(MAX_IMAGES + 1), images)


def test_a_packet_linking_more_figures_than_the_limit_attaches_the_first_and_names_the_rest():
    from pipeline.extraction_images import MAX_IMAGES, request_images
    images = [ImageEvidence(f"source-{i}", 1, f"figures/f{i}.png", "hash", 4, 1, 1, "data:image/png;base64,eA==")
              for i in range(MAX_IMAGES + 2)]
    markdown = "".join(f'<a id="source-{i}"></a>\n![Figure {i}](figures/f{i}.png)\n' for i in range(MAX_IMAGES + 2))
    selected, omitted = request_images(markdown, images)
    assert len(selected) == MAX_IMAGES and [im.anchor for im in omitted] == [f"source-{MAX_IMAGES}", f"source-{MAX_IMAGES + 1}"]
    request = build_full_request("biological_measures", markdown, source("full_export"), ExtractionSettings(),
                                 images=selected, omitted_images=omitted)
    content = request["input"][1]["content"]
    assert sum(part["type"] == "input_image" for part in content) == MAX_IMAGES
    # The omitted figures keep their link and caption in the text.
    assert prompt_text(content).endswith(markdown)


def test_a_local_error_keeps_its_message_and_location_but_a_provider_error_does_not():
    from pipeline.full_schema_runtime import _local_detail
    try:
        None.responses  # noqa: B018 - the shape of a missing client attribute
    except AttributeError as error:
        detail = _local_detail(error)
    assert "responses" in detail["detail"] and detail["location"][-1].startswith("test_full_schema_registry.py:")
    provider = type("APIStatusError", (Exception,), {"__module__": "openai._exceptions"})("secret-bearing text")
    assert _local_detail(provider) == {}
