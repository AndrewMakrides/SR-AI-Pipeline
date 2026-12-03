"""Offline rule-presence checks for the original four categories' prompts.

These guard the Golden-aligned rules that live in the category instructions;
model adherence is measured by the paired-paper checks, not asserted here.
"""
import json

import pytest

from pipeline.extraction_models import CATEGORIES
from pipeline.full_schema_registry import REGISTRY


@pytest.mark.parametrize("category", CATEGORIES)
def test_shared_evidence_contract_and_subset_schema_note_in_each_prompt(category):
    prompt = REGISTRY[category].system_prompt()
    assert f"Prompt version: {REGISTRY[category].prompt_version}" in prompt
    for requirement in (
        "visual_anchors", "population", "interpreted", "incomplete_scope",
        "unresolved_attribution", "source_conflict", "not_found_in_supplied_evidence",
        "Unknown reported stage does not invalidate a defensible reported N",
        "A bare image link supplies no pixels",
        "Evidence schema for this category",
    ):
        assert requirement in prompt
    assert "not_reported, use an empty anchors list" not in prompt


@pytest.mark.parametrize("scope", ["full_export", "selected_sections"])
def test_input_inventory_reports_capabilities_without_workflow_or_omitted_text(scope):
    source = {
        "context_scope": scope,
        "source_pdf": "Input/private-stuff.pdf",
        "study_id": "private-review-id",
        "reference_answers": {"country": "private-answer"},
        "input_inventory": {
            "supplied_anchors": ["source-text", "source-caption", "source-pixels"],
            "omitted_anchors": ["private-omitted-anchor"],
            "attached_image_anchors": ["source-pixels"],
            "omitted_image_anchors": ["private-omitted-picture"],
            "anchor_capabilities": {
                "source-text": {"text_available": True, "pixels_attached": False},
                "source-caption": {"picture": True, "text_available": True,
                                   "pixels_attached": False},
                "source-pixels": {"picture": True, "text_available": False,
                                  "pixels_attached": True},
                "private-omitted-picture": {"picture": True, "text_available": False,
                                            "pixels_attached": False},
            },
            "private_extra_metadata": "must-not-leak",
        },
    }
    markdown = '<a id="source-text"></a>Literal $document_markdown and {braces}.\n'
    rendered = REGISTRY["study_characteristics"].user_prompt(markdown, source)
    assert rendered.endswith(markdown)
    for private in ("private-", "must-not-leak", "reference_answers", "source_pdf", "study_id"):
        assert private not in rendered
    inventory_line = next(line for line in rendered.splitlines()
                          if line.startswith("SUPPLIED INPUT INVENTORY:"))
    inventory = json.loads(inventory_line.split(": ", 1)[1])
    assert inventory == {
        "supplied_anchor_count": 3,
        "omitted_anchor_count": 1,
        "attached_image_anchors": ["source-pixels"],
        "omitted_image_count": 1,
        "text_only_picture_anchors": ["source-caption"],
    }
    if scope == "selected_sections":
        assert "selected evidence packet" in rendered
        assert "Full paper Markdown:" not in rendered
        assert "incomplete_scope" in rendered
    else:
        assert "not certified covered" in rendered
        assert "Full paper Markdown:" in rendered


def test_participants_keep_broad_reported_ns_and_narrow_calculation_permission():
    prompt = REGISTRY["participant_characteristics"].system_prompt()
    for withdrawn in ("total_sample_n is baseline only", "Baseline total only:",
                      "15–35", "A numeric total_sample_n requires baseline evidence"):
        assert withdrawn not in prompt
    for required in ("total_sample_n is the sample stage the baseline characteristics table reports", "Do not choose the largest count by default",
                     "Do not sum later analyzed samples", "complete_nonoverlapping",
                     "Do not displace another clearly identified reported sample",
                     "total field anchors must include every calculation-input anchor",
                     "put pixel-backed input anchors in the total field visual_anchors",
                     "never infer withdrawal from missing visits/specimens or analysis exclusions",
                     "never carry a count to an unsupported visit"):
        assert required.lower() in prompt.lower()


@pytest.mark.parametrize("category", ["meditation_group", "control_group"])
def test_group_rules_preserve_scope_and_calculation_limits(category):
    prompt = REGISTRY[category].system_prompt()
    assert "prefers baseline" not in prompt
    assert "preferably baseline" not in prompt
    for required in ("invariant under every supported assignment", "labeled reported alternative",
                     "study-wide restriction", "No recent regular practice or classes",
                     "percentage '100' and the group N",
                     "exact applicable positive-integer denominator", "trailing zeros",
                     "population and timepoint matching", "different\npopulations"):
        assert required in prompt


def test_study_rules_include_approved_mapping_and_oversight_precedence():
    prompt = REGISTRY["study_characteristics"].system_prompt()
    for required in ("Approved journal mapping", "Experimental, Translational and Clinical",
                     "No other journal shortening is authorized", "full reported name",
                     "explicit study location takes precedence", "study-specific ethics",
                     "multiple converging clues", "Random recruitment does not establish",
                     "conflicts with the authors' label"):
        assert required.lower() in prompt.lower()


@pytest.mark.parametrize("category", ["meditation_group", "control_group"])
def test_age_missingness_distinguishes_absent_information_from_ambiguous_attribution(category):
    prompt = REGISTRY[category].system_prompt()
    age_rule = next(line for line in prompt.splitlines() if line.startswith("- `mean_age_sd`:"))
    assert "Unattributable supplied ages use N/R" in age_rule
    assert "unresolved_attribution and the ambiguous source anchors" in age_rule
    assert "no age passage uses" in age_rule
    assert "not_found_in_supplied_evidence and empty anchors/visual_anchors" in age_rule
    assert "omitted relevant age evidence uses incomplete_scope" in age_rule
