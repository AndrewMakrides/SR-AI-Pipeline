"""Comparator scheduling uses raw source-linked declarations, never reference data."""
from copy import deepcopy
import json

import pytest

from pipeline.comparator_gate import decide_comparator_group_2, final_contradictions, GROUP_FIELDS
from pipeline.full_schema_models import COMPARATOR_CATEGORIES, RESPONSE_MODELS
from pipeline.output_contract import decode_answers, process_answers
from pipeline.full_schema_registry import REGISTRY

ANCHOR = "methods-arms"
IMAGE = "picture-flow"
INVENTORY = {"supplied_anchors": [ANCHOR, IMAGE], "attached_image_anchors": [IMAGE],
             "anchor_capabilities": {ANCHOR: {"text_available": True, "pixels_attached": False},
                                     IMAGE: {"text_available": False, "pixels_attached": True}}}


def slots(first="absent", second="absent"):
    return [{"slot": n, "status": status,
             "source_arm": f"Source arm {n}" if status == "present" else None,
             "anchors": [ANCHOR], "visual_anchors": []}
            for n, status in enumerate((first, second), 1)]


def case(first="absent", second="absent"):
    declarations = slots(first, second)
    group_values = dict.fromkeys(GROUP_FIELDS, "N/A" if first == "absent" else "N/R")
    condition = {"intervention_type": ["N/A"] if first == second == "absent" else
                 ["CBT" if state == "present" else "N/A" if state == "absent" else None for state in (first, second)]}
    for n, state in enumerate((first, second), 1):
        condition[f"intervention_dose_{n}"] = "N/A" if state == "absent" else "N/R"
        condition[f"intervention_description_{n}"] = "N/A" if state == "absent" else "Reported condition"
    rows = {}
    for category, values in (("comparator_group_1", group_values), ("comparator_condition", condition)):
        rows[category] = {"status": "extracted", "raw_values": values,
            "raw_operational_metadata": {"arm_accounting": "complete_explicit"},
            "raw_evidence": [{"field": key, "comparator_slots": deepcopy(declarations),
                              "extra_source_arms": [], "group": None} for key in values]}
    return rows, {category: deepcopy(INVENTORY) for category in rows}


def decision(rows=None, inventories=None):
    default_rows, default_inventories = case()
    return decide_comparator_group_2(rows or default_rows, inventories or default_inventories)


def test_both_absent_skip_creates_only_conditional_values():
    rows, inventories = case()
    before = deepcopy(rows)
    got = decision(rows, inventories)
    assert got["action"] == "skip_absent"
    assert got["conditional_values"] == dict.fromkeys(GROUP_FIELDS, "N/A")
    assert got["handoff"] is None and got["source_requirements"]
    assert rows == before


def test_present_first_absent_second_can_skip_and_keep_missing_demographics():
    rows, inventories = case("present", "absent")
    rows["comparator_group_1"]["status"] = "partial"
    del rows["comparator_group_1"]["raw_values"]["female_n"]
    rows["comparator_group_1"]["raw_evidence"][0]["unrelated_malformed_metadata"] = {"bad": True}
    rows["comparator_condition"]["raw_values"]["intervention_type"] = ["CBT"]
    assert decision(rows, inventories)["action"] == "skip_absent"


@pytest.mark.parametrize("first", ["present", "absent"])
def test_present_second_handoff_preserves_slot_gap_and_duplicate_type_labels(first):
    rows, inventories = case(first, "present")
    got = decision(rows, inventories)
    assert got["action"] == "run_with_handoff"
    assert got["handoff"] == {"slot": 2, "source_arm": "Source arm 2", "source_requirements": got["source_requirements"]}
    assert got["conditional_values"] is None
    assert "raw_values" not in json.dumps(got["handoff"])
    assert "CBT" not in json.dumps(got["handoff"])


@pytest.mark.parametrize("state", [None, "incomplete", "conflicting", {"state": "complete_explicit"}, True])
def test_unusable_accounting_disables_skip(state):
    rows, inventories = case()
    rows["comparator_group_1"]["raw_operational_metadata"]["arm_accounting"] = state
    assert decision(rows, inventories)["action"] == "run_unresolved"


@pytest.mark.parametrize("mutation", ["not_list", "bad_row", "missing_slots", "duplicate_slot", "missing_extra", "extra_arm", "bad_slot", "unresolved", "repeated_conflict"])
def test_every_raw_declaration_is_scrutinized(mutation):
    rows, inventories = case()
    evidence = rows["comparator_group_1"]["raw_evidence"]
    if mutation == "not_list":
        rows["comparator_group_1"]["raw_evidence"] = None
    elif mutation == "bad_row":
        evidence.append("malformed")
    elif mutation == "missing_slots":
        evidence[-1]["comparator_slots"] = []
    elif mutation == "duplicate_slot":
        evidence[-1]["comparator_slots"][1]["slot"] = 1
    elif mutation == "missing_extra":
        del evidence[-1]["extra_source_arms"]
    elif mutation == "extra_arm":
        evidence[-1]["extra_source_arms"] = ["Third additional arm"]
    elif mutation == "bad_slot":
        evidence[-1]["comparator_slots"][1]["slot"] = True
    elif mutation == "unresolved":
        evidence[-1]["comparator_slots"][1]["status"] = "unresolved"
    else:
        evidence[-1]["comparator_slots"] = slots("present", "present")
    assert decision(rows, inventories)["action"] == "run_unresolved"


def test_disagreement_between_prerequisites_prevents_settled_handoff():
    rows, inventories = case("present", "present")
    for record in rows["comparator_condition"]["raw_evidence"]:
        record["comparator_slots"][1]["source_arm"] = "Different source arm"
    assert decision(rows, inventories)["action"] == "run_unresolved"


@pytest.mark.parametrize("failure", ["unknown_anchor", "bare_image", "visual_not_cited", "missing_pixels", "no_supplied_anchor", "empty_anchor"])
def test_sources_must_be_available_in_actual_request(failure):
    rows, inventories = case()
    slot = rows["comparator_group_1"]["raw_evidence"][-1]["comparator_slots"][1]
    if failure == "unknown_anchor":
        slot["anchors"] = ["unknown"]
    elif failure == "bare_image":
        slot["anchors"] = [IMAGE]
    elif failure == "visual_not_cited":
        slot["visual_anchors"] = [IMAGE]
    elif failure == "missing_pixels":
        slot.update(anchors=[IMAGE], visual_anchors=[IMAGE])
        inventories["comparator_group_1"]["attached_image_anchors"] = []
    elif failure == "no_supplied_anchor":
        inventories["comparator_group_1"]["supplied_anchors"] = []
    else:
        slot["anchors"] = []
    assert decision(rows, inventories)["action"] == "run_unresolved"


def test_actual_attached_pixels_and_text_only_caption_are_distinct_usable_sources():
    rows, inventories = case()
    for row in rows.values():
        for record in row["raw_evidence"]:
            for slot in record["comparator_slots"]:
                slot.update(anchors=[IMAGE], visual_anchors=[IMAGE])
    assert decision(rows, inventories)["action"] == "skip_absent"
    for inventory in inventories.values():
        inventory["attached_image_anchors"] = []
        inventory["anchor_capabilities"][IMAGE] = {"text_available": True, "pixels_attached": False}
    for row in rows.values():
        for record in row["raw_evidence"]:
            for slot in record["comparator_slots"]:
                slot["visual_anchors"] = []
    assert decision(rows, inventories)["action"] == "skip_absent"


@pytest.mark.parametrize("field,value", [("intervention_type", ["CBT"]), ("intervention_type", ["N/A", None]),
    ("intervention_description_2", "A second treatment"), ("intervention_dose_2", "N/R"), ("intervention_dose_2", None)])
def test_absent_condition_must_not_contradict_structure(field, value):
    rows, inventories = case()
    rows["comparator_condition"]["raw_values"][field] = value
    assert decision(rows, inventories)["action"] == "run_unresolved"


def test_group_one_substantive_value_conflicts_with_absent_slot():
    rows, inventories = case()
    rows["comparator_group_1"]["raw_values"]["participant_n"] = 20
    assert decision(rows, inventories)["action"] == "run_unresolved"


def test_later_sourced_presence_withdraws_skip_but_bad_citation_does_not_create_fact():
    rows, inventories = case()
    got = decision(rows, inventories)
    later = {"other": {"raw_evidence": [{"field": "notes", "comparator_slots": slots("absent", "present")} ]}}
    assert final_contradictions(got, later, {"other": INVENTORY})
    assert not final_contradictions(got, later, {"other": {}})
    assert not final_contradictions({"action": "run_unresolved"}, later, {"other": INVENTORY})


def test_control_arm_mislabelled_as_slot_one_does_not_withdraw_skip():
    rows, inventories = case()
    got = decision(rows, inventories)
    declaration = [{"slot": 1, "status": "present", "source_arm": "Control group (medication only)",
                    "anchors": [ANCHOR], "visual_anchors": []}]
    later = {"control_condition": {"raw_evidence": [{"field": "intervention_type", "comparator_slots": declaration}]}}
    assert not final_contradictions(got, later, {"control_condition": INVENTORY})
    # The same mismatched slot-1 identity from any other category still conflicts.
    later = {"other": {"raw_evidence": [{"field": "notes", "comparator_slots": declaration}]}}
    assert final_contradictions(got, later, {"other": INVENTORY})
    # No comparator metadata from a main-role category withdraws the skip: not a declared slot 2,
    # not the meditation and comparator arms listed as extra arms (Alkasir, second attempt).
    later = {"control_condition": {"raw_evidence": [
        {"field": "intervention_type", "comparator_slots": slots("absent", "present")},
        {"field": "intervention_dose", "comparator_slots": [], "extra_source_arms": ["MBSR", "CBT"],
         "anchors": [ANCHOR], "visual_anchors": []}]}}
    assert not final_contradictions(got, later, {"control_condition": INVENTORY})
    # Its source-backed group identity still can (test_later_main_role_identity_collision_...).


def test_later_sourced_excess_arms_withdraw_skip():
    rows, inventories = case()
    later = {"other": {"raw_evidence": [{"field": "notes", "extra_source_arms": ["Third comparator"],
             "anchors": [ANCHOR], "visual_anchors": []}]}}
    assert final_contradictions(decision(rows, inventories), later, {"other": INVENTORY})


def raw_response(payload):
    return {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(payload)}]}]}


@pytest.mark.parametrize("accounting", ["complete_explicit", None, {"bad": True}])
def test_raw_operational_metadata_never_removes_readable_values(accounting):
    payload = {"values": dict.fromkeys(GROUP_FIELDS, "N/A"), "arm_accounting": accounting, "evidence": "bad metadata"}
    got = process_answers("comparator_group_1", raw_response(payload), anchors={ANCHOR},
                          anchor_capabilities=INVENTORY["anchor_capabilities"], context_scope="selected_sections")
    assert got["raw_operational_metadata"] == {"arm_accounting": accounting}
    assert got["values"] == payload["values"] and got["status"] == "extracted"


def test_operational_schema_and_prompt_changes_are_comparator_only():
    for category, model in RESPONSE_MODELS.items():
        schema = model.model_json_schema()
        if category in COMPARATOR_CATEGORIES:
            assert "arm_accounting" in schema["required"]
            assert schema["properties"]["arm_accounting"]["enum"] == ["complete_explicit", "incomplete", "conflicting"]
            assert "arm_accounting" in REGISTRY[category].system_prompt()
        else:
            assert "arm_accounting" not in schema["properties"]
    got = decode_answers(raw_response({"values": dict.fromkeys(GROUP_FIELDS, "N/A")}), "comparator_group_1")
    assert got["raw_operational_metadata"]["arm_accounting"] is None
    assert "verify" in REGISTRY["comparator_group_2"].system_prompt().lower() or "check against" in REGISTRY["comparator_group_2"].system_prompt().lower()


def test_failed_prerequisite_does_not_skip_even_with_plausible_structural_metadata():
    rows, inventories = case()
    rows["comparator_group_1"]["status"] = "failed"
    rows["comparator_group_1"]["raw_values"] = {}
    assert decision(rows, inventories)["action"] == "run_unresolved"


def test_later_slot_one_change_withdraws_shared_ordered_map():
    rows, inventories = case("present", "absent")
    got = decision(rows, inventories)
    changed = slots("present", "absent")
    changed[0]["source_arm"] = "Different additional arm"
    later = {"other": {"raw_evidence": [{"field": "notes", "comparator_slots": changed}]}}
    assert final_contradictions(got, later, {"other": INVENTORY})


def test_later_main_role_identity_collision_withdraws_skip_only_with_source_support():
    rows, inventories = case("present", "absent")
    got = decision(rows, inventories)
    later = {"control_group": {"raw_evidence": [{"field": "participant_n", "group": "Source arm 1",
             "anchors": [ANCHOR], "visual_anchors": []}]}}
    assert final_contradictions(got, later, {"control_group": INVENTORY})
    assert not final_contradictions(got, later, {"control_group": {}})


@pytest.mark.parametrize("field", GROUP_FIELDS)
def test_present_group_one_absence_marker_disables_skip_without_erasing_answer(field):
    rows, inventories = case("present", "absent")
    rows["comparator_group_1"]["raw_values"][field] = "N/A"
    before = deepcopy(rows)
    got = decision(rows, inventories)
    assert got["action"] == "run_unresolved"
    assert got["conditional_values"] is None
    assert rows == before


@pytest.mark.parametrize("value", ["N/R", None, "malformed demographic", {"bad": True}])
def test_present_group_one_missing_or_bad_demographic_is_not_structural_absence(value):
    rows, inventories = case("present", "absent")
    rows["comparator_group_1"]["raw_values"]["participant_n"] = value
    assert decision(rows, inventories)["action"] == "skip_absent"


def test_visual_only_flowchart_citation_is_repaired_before_the_gate_reads_it():
    """hemomindful: every slot declaration cited the Figure 1 flowchart under visual_anchors only,
    so the gate saw 'malformed or unavailable arm source evidence' and paid for three calls on a
    two-arm paper. process_answers now lists the visual anchor among the cited anchors first."""
    rows, inventories = case()
    for category, row in rows.items():
        evidence = []
        for record in row["raw_evidence"]:
            for slot in record["comparator_slots"]:
                slot.update(anchors=[ANCHOR], visual_anchors=[IMAGE])
            evidence.append({**record, "basis": "not_applicable", "anchors": [ANCHOR], "visual_anchors": [IMAGE],
                             "note": "Two arms only.", "population": None, "timepoint": None, "missingness_reason": None,
                             "assessed_scope": None, "assessment_role": None, "calculation": None, "mean_differences": []})
        payload = {"values": row["raw_values"], "arm_accounting": "complete_explicit", "evidence": evidence}
        rows[category] = process_answers(category, raw_response(payload), anchors={ANCHOR, IMAGE},
                                         anchor_capabilities=INVENTORY["anchor_capabilities"], context_scope="selected_sections")
        assert all(slot["anchors"] == [ANCHOR, IMAGE] for r in rows[category]["raw_evidence"] for slot in r["comparator_slots"])
    got = decide_comparator_group_2(rows, inventories)
    assert got["action"] == "skip_absent", got.get("reasons")
