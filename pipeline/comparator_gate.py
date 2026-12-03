"""Conservative, source-linked comparator scheduling; no model or reference calls.

The decision consumes raw declarations, including evidence rows that failed
unrelated validation. It never treats missing answers or missing metadata as
proof of arm absence. Source support remains reviewable rather than a guarantee
that a model interpreted an available passage correctly.
"""
from copy import deepcopy

from pydantic import ValidationError

from pipeline.full_schema_models import ComparatorSlot

VERSION = "comparator-gate-v1"
PREREQUISITES = ("comparator_group_1", "comparator_condition")
GROUP_FIELDS = ("participant_n", "mean_age_sd", "female_n", "prior_meditation_experience")
MAIN_ROLE_CATEGORIES = frozenset({"meditation_intervention", "control_condition", "meditation_group", "control_group"})


def _name(value):
    return " ".join(value.split()).casefold() if isinstance(value, str) else None


def _sources(slot, inventory):
    """Only actual supplied text/attached pixels can support a declaration."""
    if not isinstance(inventory, dict):
        return False
    cited, visual = set(slot["anchors"]), set(slot["visual_anchors"])
    capabilities = inventory.get("anchor_capabilities", {})
    supplied = set(inventory.get("supplied_anchors", []))
    attached = set(inventory.get("attached_image_anchors", []))
    if (not cited or cited - supplied or visual - cited or visual - attached
            or len(cited) != len(slot["anchors"]) or len(visual) != len(slot["visual_anchors"])):
        return False
    return all(isinstance(capabilities.get(anchor), dict) and capabilities[anchor].get(
        "pixels_attached" if anchor in visual else "text_available") is True for anchor in cited)


def _slot(raw, inventory):
    try:
        slot = ComparatorSlot.model_validate(raw, strict=True).model_dump(mode="json")
    except (ValidationError, TypeError, ValueError):
        return None
    if slot["status"] == "present":
        if not isinstance(slot["source_arm"], str) or _name(slot["source_arm"]) in {"n/a", "n/r", "unknown", "unresolved"}:
            return None
    elif slot["source_arm"] is not None:
        return None
    return slot if _sources(slot, inventory) else None


def _signature(slots):
    return tuple((s["slot"], s["status"], _name(s["source_arm"])) for s in slots)


def _account(category, row, inventory):
    reasons, slots, requirements = [], {}, {"category": category, "anchors": [], "visual_anchors": []}
    if not isinstance(row, dict):
        return None, [category + ": prerequisite response unavailable"], requirements
    if row.get("status") == "failed":
        reasons.append(category + ": prerequisite returned no usable answers")
    metadata = row.get("raw_operational_metadata")
    accounting = metadata.get("arm_accounting") if isinstance(metadata, dict) else None
    if accounting != "complete_explicit":
        reasons.append(category + ": complete explicit arm accounting unavailable")
    evidence = row.get("raw_evidence")
    if not isinstance(evidence, list) or not evidence:
        return None, reasons + [category + ": raw arm declarations unavailable"], requirements
    for record in evidence:
        if not isinstance(record, dict):
            reasons.append(category + ": malformed evidence may conceal arm declarations")
            continue
        extra = record.get("extra_source_arms")
        if not isinstance(extra, list) or extra:
            reasons.append(category + ": additional or malformed excess-arm declarations")
        declarations = record.get("comparator_slots")
        if not isinstance(declarations, list) or len(declarations) != 2:
            reasons.append(category + ": every arm declaration must preserve both slots")
            continue
        parsed = [_slot(raw, inventory) for raw in declarations]
        if any(slot is None for slot in parsed) or {slot["slot"] for slot in parsed} != {1, 2}:
            reasons.append(category + ": malformed or unavailable arm source evidence")
            continue
        for slot in parsed:
            previous = slots.get(slot["slot"])
            if previous and _signature([previous]) != _signature([slot]):
                reasons.append(category + ": conflicting repeated slot declarations")
            else:
                slots.setdefault(slot["slot"], deepcopy(slot))
            for key in ("anchors", "visual_anchors"):
                for anchor in slot[key]:
                    if anchor not in requirements[key]:
                        requirements[key].append(anchor)
                    if anchor not in slots[slot["slot"]][key]:
                        slots[slot["slot"]][key].append(anchor)
        if category == "comparator_group_1":
            own = next((s for s in parsed if s["slot"] == 1), None)
            group = record.get("group")
            if own and own["status"] == "present" and isinstance(group, str) and group.strip() and _name(group) != _name(own["source_arm"]):
                reasons.append(category + ": field arm attribution conflicts with slot 1")
    ordered = [slots[k] for k in (1, 2) if k in slots]
    if len(ordered) != 2 or any(s["status"] == "unresolved" for s in ordered):
        reasons.append(category + ": slot assignments are unresolved")
    elif all(s["status"] == "present" for s in ordered) and _name(ordered[0]["source_arm"]) == _name(ordered[1]["source_arm"]):
        reasons.append(category + ": distinct slots have indistinguishable source identities")
    return ordered, list(dict.fromkeys(reasons)), requirements


def _value_conflicts(rows, slots):
    """Structural contradictions disable optimization, never erase answers."""
    reasons = []
    group = rows["comparator_group_1"].get("raw_values")
    condition = rows["comparator_condition"].get("raw_values")
    if isinstance(group, dict):
        if slots[0]["status"] == "absent" and any(key in group and group[key] != "N/A" for key in GROUP_FIELDS):
            reasons.append("Comparator group 1 values contradict its declared absence")
        elif slots[0]["status"] == "present" and any(group.get(key) == "N/A" for key in GROUP_FIELDS):
            reasons.append("Comparator group 1 value declares a present slot absent")
    if not isinstance(condition, dict):
        return reasons + ["Comparator condition values unavailable for structural checking"]
    types = condition.get("intervention_type")
    if (not isinstance(types, list) or not 1 <= len(types) <= 2
            or any(value is not None and (not isinstance(value, str) or not value.strip()) for value in types)):
        return reasons + ["Comparator type positions unavailable for structural checking"]
    if types == ["N/A"]:
        if any(s["status"] != "absent" for s in slots):
            reasons.append("All-absent comparator type conflicts with a present slot")
    else:
        for i, slot in enumerate(slots):
            if i >= len(types):
                if slot["status"] != "absent":
                    reasons.append("Comparator type array omits an existing slot")
            elif slot["status"] == "absent" and types[i] != "N/A":
                reasons.append("Comparator type conflicts with declared absence")
            elif slot["status"] == "present" and types[i] == "N/A":
                reasons.append("Comparator type declares a present slot absent")
    for slot in slots:
        n = slot["slot"]
        description, dose = f"intervention_description_{n}", f"intervention_dose_{n}"
        if slot["status"] == "absent" and any(condition.get(key) != "N/A" for key in (description, dose)):
            reasons.append(f"Comparator condition slot {n} values do not establish absence")
        elif slot["status"] == "present" and condition.get(description) == "N/A":
            reasons.append(f"Comparator condition slot {n} description contradicts presence")
    return reasons


def decide_comparator_group_2(rows, inventories):
    """Return an auditable skip, source-only identity handoff, or ordinary run.

``rows`` contains field-output records. ``inventories`` contains the original
request inventory for each category. Only a strict successful structural check
can optimize scheduling; partial demographic answers do not themselves prevent it.
"""
    decision = {"version": VERSION, "action": "run_unresolved", "reasons": [],
                "slots": [], "conditional_values": None, "handoff": None,
                "source_requirements": []}
    accounts = []
    for category in PREREQUISITES:
        slots, reasons, requirement = _account(category, rows.get(category), inventories.get(category))
        decision["reasons"].extend(reasons)
        decision["source_requirements"].append(requirement)
        accounts.append(slots)
    if decision["reasons"]:
        decision["reasons"] = list(dict.fromkeys(decision["reasons"]))
        return decision
    if _signature(accounts[0]) != _signature(accounts[1]):
        decision["reasons"] = ["Prerequisites disagree on ordered source arm assignments"]
        return decision
    slots = deepcopy(accounts[0])
    decision["slots"] = slots
    decision["reasons"] = _value_conflicts(rows, slots)
    if decision["reasons"]:
        return decision
    if slots[1]["status"] == "absent":
        decision.update(action="skip_absent", conditional_values=dict.fromkeys(GROUP_FIELDS, "N/A"))
        decision["reasons"] = ["Both prerequisites explicitly account for source arms and agree comparator slot 2 is absent"]
    else:
        decision.update(action="run_with_handoff", handoff={"slot": 2,
            "source_arm": slots[1]["source_arm"],
            "source_requirements": deepcopy(decision["source_requirements"])})
        decision["reasons"] = ["Both prerequisites agree on source-supported comparator slot 2 identity; extraction must verify it"]
    return decision


def final_contradictions(decision, rows, inventories):
    """Find later source-backed conflicts requiring withdrawal of conditional N/A.

This is not a semantic judge: unavailable or malformed citations cannot establish
new facts. Existing answer/evidence diagnostics retain those separate concerns.
"""
    if decision.get("action") != "skip_absent":
        return []
    findings = []
    for category, row in rows.items():
        if not isinstance(row, dict) or row.get("execution_status") == "skipped_not_applicable":
            continue
        records = row.get("raw_evidence")
        if not isinstance(records, list):
            continue
        # The meditation and control categories describe arms that are never comparator slots.
        # Comparator metadata they emit (a control arm calling itself slot 1, or listing the
        # meditation and comparator arms as "extra" arms; Alkasir 2026-10-24) is reported by the
        # validator as unexpected metadata and never withdraws conditional absence. Only their
        # source-backed group identity (below) can.
        main_role = category in MAIN_ROLE_CATEGORIES
        for record in records:
            if not isinstance(record, dict):
                continue
            declarations = None if main_role else record.get("comparator_slots")
            if isinstance(declarations, list):
                for raw in declarations:
                    slot = _slot(raw, inventories.get(category))
                    expected = next((saved for saved in decision.get("slots", []) if saved["slot"] == slot["slot"]), None) if slot else None
                    if slot and (slot["slot"] == 2 and slot["status"] != "absent"
                                 or expected and _signature([slot]) != _signature([expected])):
                        findings.append({"category": category, "field": record.get("field"),
                            "code": "conditional_comparator_absence_contradiction",
                            "message": "Source-backed comparator slot assignment contradicts the ordered arm map supporting conditional absence.",
                            "anchors": slot["anchors"], "visual_anchors": slot["visual_anchors"]})
            if category in {"meditation_group", "control_group"} and isinstance(record.get("group"), str):
                collision = any(saved["status"] == "present" and _name(saved["source_arm"]) == _name(record["group"])
                                for saved in decision.get("slots", []))
                anchor_record = {key: record.get(key) for key in ("anchors", "visual_anchors")}
                if (collision and all(isinstance(anchor_record[key], list) and all(isinstance(a, str) for a in anchor_record[key]) for key in anchor_record)
                        and _sources(anchor_record, inventories.get(category))):
                    findings.append({"category": category, "field": record.get("field"),
                        "code": "conditional_comparator_absence_contradiction",
                        "message": "Source-backed Meditation/Control identity reuses an additional comparator identity; ordered roles require review.",
                        **anchor_record})
            extra = None if main_role else record.get("extra_source_arms")
            if isinstance(extra, list) and any(isinstance(arm, str) and arm.strip() for arm in extra):
                anchor_record = {key: record.get(key) for key in ("anchors", "visual_anchors")}
                if all(isinstance(anchor_record[key], list) and all(isinstance(a, str) for a in anchor_record[key]) for key in anchor_record) and _sources(anchor_record, inventories.get(category)):
                    findings.append({"category": category, "field": record.get("field"),
                        "code": "conditional_comparator_absence_contradiction",
                        "message": "Source-backed additional study arms require review of conditional comparator absence.",
                        **anchor_record})
    unique = []
    for finding in findings:
        if finding not in unique:
            unique.append(finding)
    return unique
