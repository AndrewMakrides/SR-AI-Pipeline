"""Field-preserving output processing; extraction success is not source accuracy.

Current-profile request schemas and archived readers stay unchanged. Evidence is inspected
separately; it can prevent an optional calculation, never erase a reported value.
Only explicit, successfully checked calculations change values from the response.
"""
from collections.abc import Mapping
from copy import deepcopy
import re

from pydantic import TypeAdapter, ValidationError

from pipeline.condition_vocabulary import canonical_conditions, is_listed, split_conditions, status as condition_status
from pipeline.content_review import strict_json
from pipeline.extraction_models import CATEGORIES as LEGACY_CATEGORIES, FieldEvidence
from pipeline.extraction_validation import _known_context, _same_context, female_calculation
from pipeline.full_schema_validation import group_total_mismatch
from pipeline.full_schema_models import COMPARATOR_CATEGORIES, FullFieldEvidence
from pipeline.full_schema_registry import REGISTRY
from pipeline.full_schema_validation import (
    COMPARATOR_GROUPS, GROUP_FIELDS, OUTCOME_FIELDS, PRESENCE_PREFIXES,
    calculate_mean_difference, validate_full_category,
)

VERSION = "field-output-v1.5"
# Findings that record a repair the pipeline made itself; the reviewer need not act on them,
# so the review-flag totals leave them out (they stay in the per-field audit).
INFORMATIONAL_CODES = frozenset({"citation_repaired"})
_NO_CONDITION = {"N/R", "N/A", "None", "none", "Healthy", "healthy"}
# Codes that both the evidence validator and this contract can raise for one field; reported once.
_SHARED_CODES = {"unavailable_source_evidence", "missing_source_anchor"}
_SCOPE_CODES = {"limited_scope_assessment", "limited_scope_missingness"}
_PRESENCE_DEPENDENTS = ("_measure_type", "_method_type", "_measure_details", "_method_details",
                        "_timepoints", "_outcomes", "_key_results")


def _issue(category, field, code, message):
    return {"category": category, "field": field, "code": code, "message": message}


def review_flag_counts(record):
    """Count a record's code findings by code across its categories, leaving out INFORMATIONAL_CODES.

    The one counter behind the batch report and the workbook's Run status sheet.
    """
    counts = {}
    categories = record.get("categories", []) if isinstance(record, Mapping) else []
    eligibility = record.get("eligibility") if isinstance(record, Mapping) else None
    groups = [c.get("findings") for c in categories or () if isinstance(c, Mapping)]
    groups.append(eligibility.get("findings") if isinstance(eligibility, Mapping) else None)
    conventions = record.get("conventions") if isinstance(record, Mapping) else None
    groups.append(conventions.get("findings") if isinstance(conventions, Mapping) else None)
    groups.append(record.get("source_flags") if isinstance(record, Mapping) else None)
    for findings in groups:
        for finding in findings or []:
            code = finding.get("code") if isinstance(finding, Mapping) else None
            if code and code not in INFORMATIONAL_CODES:
                counts[code] = counts.get(code, 0) + 1
    return dict(sorted(counts.items()))


def _status(availability):
    available = sum(availability.values())
    return "extracted" if available == len(availability) else "partial" if available else "failed"


def _unique(issues):
    result, seen = [], set()
    for issue in issues:
        signature = tuple(issue.get(k) for k in ("category", "field", "code", "message"))
        if signature not in seen:
            result.append(issue)
            seen.add(signature)
    return result


def _payload(raw):
    if not isinstance(raw, dict) or raw.get("status") != "completed":
        raise ValueError("Response is not completed")
    chunks = []
    for item in raw.get("output", []):
        if not isinstance(item, dict):
            raise ValueError("Invalid response output item")
        if item.get("type") != "message":
            continue
        # SDK serialization may represent an omitted message status as null.
        # The enclosing response must still explicitly report completion.
        if item.get("status") not in (None, "completed"):
            raise ValueError("Output message is not completed")
        for content in item.get("content", []):
            if not isinstance(content, dict):
                raise ValueError("Invalid response content item")
            if content.get("type") == "refusal":
                raise ValueError("Response contains a refusal")
            if content.get("type") == "output_text":
                chunks.append(content.get("text"))
    if len(chunks) != 1 or not isinstance(chunks[0], str):
        raise ValueError("Expected exactly one JSON output")
    payload = strict_json(chunks[0])
    if not isinstance(payload, dict) or not isinstance(payload.get("values"), dict):
        raise ValueError("Missing model values object")
    return payload


def _pending(record):
    return isinstance(record, dict) and (record.get("basis") == "derived"
        or record.get("calculation") is not None or bool(record.get("mean_differences")))


def decode_answers(raw_response, category):
    """Decode each mapped value independently, without coercion or repair.

Availability concerns a returned representation only. An allowed explicit null
is available, but establishes neither absence nor completed source assessment.
Calculation placeholders remain unavailable until process_answers validates them.
"""
    if category not in REGISTRY:
        raise ValueError("Unknown extraction category: " + category)
    fields = REGISTRY[category].model.model_fields
    text_fields = {f.key for f in REGISTRY[category].fields if f.type.startswith("Text")}
    result = {"version": VERSION, "category": category, "values": {},
              "field_availability": dict.fromkeys(fields, False), "issues": [],
              "status": "failed", "raw_values": None, "raw_evidence": None}
    try:
        payload = _payload(raw_response)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        result["issues"].append(_issue(category, None, "unusable_response", str(exc)))
        return result
    raw_values = payload["values"]
    result.update(raw_values=deepcopy(raw_values), raw_evidence=deepcopy(payload.get("evidence")))
    if category in COMPARATOR_CATEGORIES:
        result["raw_operational_metadata"] = {"arm_accounting": deepcopy(payload.get("arm_accounting"))}
    evidence = payload.get("evidence")
    records = evidence if isinstance(evidence, list) else []
    for key, field in fields.items():
        if key not in raw_values:
            result["issues"].append(_issue(category, key, "missing_value", "Requested answer is absent."))
            continue
        value = raw_values[key]
        try:
            # Preserve the field's Annotated constraints and primitive types.
            if not (key in text_fields and isinstance(value, str) and value.strip().lower() == "not reported"):
                value = TypeAdapter(field.rebuild_annotation()).validate_python(value, strict=True)
            if isinstance(value, str) and (not value.strip() or value.strip().lower() == "null"):
                raise ValueError("Blank or unfilled text is not a usable answer")
        except (ValidationError, ValueError, TypeError):
            result["issues"].append(_issue(category, key, "invalid_value", "Returned value does not satisfy this field's type or bounds; raw value retained."))
            continue
        if value == "N/R" and any(r.get("field") == key and _pending(r) for r in records if isinstance(r, dict)):
            result["issues"].append(_issue(category, key, "pending_calculation", "N/R is a pending calculation placeholder, not confirmed missing information."))
            continue
        result["values"][key] = deepcopy(value)
        result["field_availability"][key] = True
        if isinstance(value, str) and (value.strip().lower() == "not reported"
                or re.match(r"^N/[RA](?:\W|$)", value) and value not in {"N/R", "N/A"}):
            result["issues"].append(_issue(category, key, "marker_format",
                "Readable missingness explanation retained as supplied; marker formatting differs from the preferred cell representation."))
    for key in sorted(set(raw_values) - set(fields)):
        result["issues"].append(_issue(category, None, "unknown_value_key", f"Unmapped key {key!r} retained only in raw response."))
    result["status"] = _status(result["field_availability"])
    return result


def _usable_sources(record, anchors, capabilities, *, require=True):
    cited, visual = set(record["anchors"]), set(record["visual_anchors"])
    if (require and not cited) or cited - anchors or visual - cited:
        return False
    if capabilities is None:
        return not cited
    return all(capabilities.get(anchor, {}).get(
        "pixels_attached" if anchor in visual else "text_available", False) for anchor in cited)


def _number_calculation(category, key, record, records, raw_values, anchors, capabilities, issues=None):
    """Existing authorized count rules, scoped to the actual dependent fields."""
    calc = record["calculation"]
    if raw_values.get(key) != "N/R" or record["basis"] != "derived" or not record["note"].strip():
        raise ValueError("Count calculation needs a derived N/R placeholder and explanation")
    if record.get("missingness_reason") is not None or not _usable_sources(record, anchors, capabilities):
        raise ValueError("Count calculation requires usable cited inputs and no preassigned missingness")
    if calc["kind"] == "baseline_sum":
        if category != "participant_characteristics" or key != "total_sample_n" or _known_context(record["timepoint"]) != "baseline":
            raise ValueError("Baseline sums remain restricted to explicitly baseline total N")
        groups = calc["groups"]
        population = _known_context(record["population"])
        if len(groups) < 2 or not calc["complete_nonoverlapping"] or population is None:
            raise ValueError("Baseline sum needs complete nonoverlapping groups with known population")
        labels = [_known_context(group["group"]) for group in groups]
        if None in labels or len(set(labels)) != len(groups):
            raise ValueError("Baseline group labels must be known and distinct")
        for group in groups:
            cited = set(group["anchors"])
            input_record = {"anchors": group["anchors"], "visual_anchors": list(cited & set(record["visual_anchors"]))}
            if (_known_context(group["population"]) != population or group["timepoint"] != "baseline"
                    or cited - set(record["anchors"]) or not _usable_sources(input_record, anchors, capabilities)):
                raise ValueError("Baseline group inputs need compatible populations and usable source evidence")
        return sum(group["count"] for group in groups)
    if calc["kind"] not in {"female_percentage", "female_from_male"} or category not in {"meditation_group", "control_group", *COMPARATOR_GROUPS} or key != "female_n":
        raise ValueError("Percentage conversion is permitted only for a group's female N")
    n_record = records.get("participant_n")
    n = raw_values.get("participant_n")
    if not _same_context(calc, record):
        # A descriptive single sample often has no timepoint to state (Eaton 2024: gender
        # percentages of the 45 focus-group participants). When the percentage, the field and
        # the group N all carry the same group and population with no timepoint, and the
        # denominator is that N, the conversion is sound; it is flagged, not refused.
        unstated = all(_known_context(item.get("timepoint")) is None for item in (calc, record, n_record or {}))
        if not (unstated and n_record is not None and type(n) is int and n == calc["denominator"]
                and _same_context(calc, record, include_timepoint=False)
                and _same_context(n_record, record, include_timepoint=False)):
            raise ValueError("Percentage population, group and timepoint must be known and compatible")
        if issues is not None:
            issues.append(_issue(category, key, "calculation_timepoint_unstated",
                "Female count converted from a percentage with no stated timepoint; the denominator equals the group N recorded with the same group, population and unstated timepoint."))
    if category in COMPARATOR_GROUPS:
        own_slots = [slot for slot in record.get("comparator_slots", []) if slot["slot"] == int(category[-1])]
        if (len(own_slots) != 1 or own_slots[0]["status"] != "present"
                or _known_context(own_slots[0].get("source_arm")) != _known_context(record["group"])
                or not _usable_sources(own_slots[0], anchors, capabilities)):
            raise ValueError("Comparator percentage conversion requires one evidenced own slot matching the source arm")
    if type(n) is int:
        if n_record is None:
            raise ValueError("Group count context is unavailable for denominator checking")
        if _same_context(n_record, record) and n != calc["denominator"]:
            raise ValueError("Denominator differs from group N for the same population and timepoint")
    count = female_calculation(calc)
    if count == "N/R":
        raise ValueError("Percentage does not establish a unique integer count")
    return count


def _mean_additions(category, key, record, raw_values, anchors, capabilities):
    if (category not in PRESENCE_PREFIXES or key not in OUTCOME_FIELDS
            or raw_values.get(PRESENCE_PREFIXES[category] + "_outcome_present") != "Yes"
            or record["basis"] != "derived" or record["calculation"] is not None
            or record.get("missingness_reason") is not None
            or not record["note"].strip()):
        raise ValueError("Mean additions require an assessed outcome, derived basis and explanation")
    if not _usable_sources(record, anchors, capabilities):
        raise ValueError("Mean additions require usable source evidence")
    calculated, errors = [], []
    for difference in record["mean_differences"]:
        try:
            for item in (difference["minuend"], difference["subtrahend"]):
                if (not _usable_sources(item, anchors, capabilities)
                        or set(item["anchors"]) - set(record["anchors"])
                        or set(item["visual_anchors"]) - set(record["visual_anchors"])):
                    raise ValueError("Every mean input must have usable evidence also cited by the field")
            calculated.append(calculate_mean_difference(difference))
        except ValueError as exc:
            errors.append(str(exc))
    return calculated, errors


def _repair_anchor(anchor, anchors):
    """An id missing its last one or two characters, and a unique prefix of one supplied anchor, is that anchor.

    Anchor ids are 'source-' plus twenty hex characters; anything shorter than 18 characters
    or further than two characters from a supplied id is left alone and fails the checks as cited.
    """
    if not isinstance(anchor, str) or anchor in anchors or len(anchor) < 18:
        return anchor
    matches = [a for a in anchors if a.startswith(anchor) and len(a) - len(anchor) <= 2]
    return matches[0] if len(matches) == 1 else anchor


def normalise_citations(raw_evidence, anchors, fields=None):
    """Repair truncated anchor ids and list every visual anchor among the cited anchors, in place.

    Returns {field: [notes]} naming each original and repaired id, for the rows whose field is
    one of ``fields`` (all rows when None). Both defects are bookkeeping slips the model makes
    while citing evidence it did see; left alone they void the evidence for the field in every
    downstream check (validation, the output contract, the comparator gate). The model's
    original ids survive in the saved raw response and in these notes.
    """
    changed = {}
    if not isinstance(raw_evidence, list):
        return changed

    def note(field, text):
        if fields is None or field in fields:
            changed.setdefault(field, []).append(text)

    def fix(block, field):
        if not isinstance(block, dict):
            return
        for key in ("anchors", "visual_anchors"):
            ids = block.get(key)
            if isinstance(ids, list):
                repaired = [_repair_anchor(a, anchors) for a in ids]
                if repaired != ids:
                    block[key] = repaired
                    for before, after in zip(ids, repaired):
                        if before != after:
                            note(field, f"truncated anchor id {before} repaired to {after}")
        cited, visual = block.get("anchors"), block.get("visual_anchors")
        if isinstance(cited, list) and isinstance(visual, list) and all(isinstance(a, str) for a in cited + visual):
            missing = [a for a in visual if a not in cited]
            if missing:
                block["anchors"] = cited + missing
                note(field, "visual anchor " + ", ".join(missing) + " added to the cited anchors")

    for row in raw_evidence:
        if not isinstance(row, dict):
            continue
        field = row.get("field")
        fix(row, field)
        for slot in row.get("comparator_slots") or []:
            fix(slot, field)
        for difference in row.get("mean_differences") or []:
            if isinstance(difference, dict):
                fix(difference.get("minuend"), field)
                fix(difference.get("subtrahend"), field)
    return changed


def process_answers(category, raw_response, *, anchors, anchor_capabilities, context_scope, study_id=None):
    """Decode answers, inspect evidence and apply only permitted calculations.

Audit rows contain only actual, independently valid evidence; missing metadata
is never filled in to manufacture assessment, source scope or arm identity.
"""
    result = decode_answers(raw_response, category)
    result["audit"] = []
    if result["raw_values"] is None:
        return result
    anchors = set(anchors)
    raw_values, raw_evidence = result["raw_values"], result["raw_evidence"]
    issues = result["issues"]
    for field, notes in normalise_citations(raw_evidence, anchors, REGISTRY[category].model_keys).items():
        issues.append(_issue(category, field, "citation_repaired", "; ".join(dict.fromkeys(notes)) + "; the evidence is checked as repaired."))
    evidence_type = FieldEvidence if category in LEGACY_CATEGORIES else FullFieldEvidence
    records, by_field = {}, {}
    if not isinstance(raw_evidence, list):
        issues.append(_issue(category, None, "evidence_unavailable", "Optional evidence metadata is absent or not a list; answers remain available."))
    else:
        for row in raw_evidence:
            if not isinstance(row, dict) or row.get("field") not in REGISTRY[category].model_keys:
                issues.append(_issue(category, None, "unmapped_evidence", "An evidence row has no recognized field identity; raw metadata retained."))
                continue
            by_field.setdefault(row["field"], []).append(row)
        for key, rows in by_field.items():
            if len(rows) != 1:
                issues.append(_issue(category, key, "duplicate_evidence", "Repeated evidence rows remain unresolved; no row was selected."))
                continue
            try:
                records[key] = evidence_type.model_validate(rows[0], strict=True).model_dump(mode="json")
            except ValidationError as exc:
                properties = sorted({str(error["loc"][0]) for error in exc.errors() if error["loc"]})
                issues.append(_issue(category, key, "invalid_evidence_metadata", "Evidence metadata cannot be checked: " + ", ".join(properties) + ". Answer retained."))
        missing = set(REGISTRY[category].model_keys) - set(by_field)
        if missing:
            issues.append(_issue(category, None, "missing_evidence", "Evidence metadata missing for: " + ", ".join(sorted(missing)) + ". Answers retained."))
    # Preserve legacy diagnostics whenever the complete old contract is usable.
    # Discard its returned values: calculation application happens independently below.
    if set(records) == set(REGISTRY[category].model_keys) and all(k in raw_values for k in REGISTRY[category].model_keys):
        try:
            audit_payload = {"values": raw_values, "evidence": raw_evidence}
            if category in COMPARATOR_CATEGORIES:
                audit_payload.update(result.get("raw_operational_metadata", {}))
            typed = REGISTRY[category].response_model.model_validate(audit_payload, strict=True)
            _, _, findings = validate_full_category(category, typed, anchors, study_id,
                anchor_capabilities=anchor_capabilities, context_scope=context_scope)
            for finding in findings:
                if isinstance(finding, dict):
                    if finding["code"] not in _SCOPE_CODES:
                        issues.append(_issue(category, finding.get("field"), finding["code"], finding["message"]))
                elif "selected sections" not in finding and "supplied evidence scope" not in finding:
                    issues.append(_issue(category, None, "consistency_review", finding))
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            issues.append(_issue(category, None, "evidence_contract_review", str(exc)))
    for key, record in records.items():
        if category in COMPARATOR_GROUPS:
            for slot in record.get("comparator_slots", []):
                if (slot["slot"] == int(category[-1]) and slot["status"] == "present"
                        and _known_context(record.get("group")) != _known_context(slot.get("source_arm"))):
                    issues.append(_issue(category, key, "group_slot_label_conflict",
                        "Group evidence and comparator slot name different source arms; original values and associations are retained."))
        already = {i["code"] for i in issues if i["field"] == key and i["code"] in _SHARED_CODES}
        if record["anchors"] and not _usable_sources(record, anchors, anchor_capabilities, require=False) and "unavailable_source_evidence" not in already:
            issues.append(_issue(category, key, "unavailable_source_evidence", "Cited text/pixels are unavailable or inconsistently identified; answer retained for source review."))
        if record["basis"] in {"reported", "interpreted", "derived"} and not record["anchors"] and "missing_source_anchor" not in already:
            issues.append(_issue(category, key, "missing_source_anchor", "No supporting source anchor supplied; answer retained for source review."))
        calculated = []
        try:
            if record["calculation"] is not None:
                if record.get("mean_differences"):
                    raise ValueError("A field cannot combine count and mean-difference calculations")
                final = _number_calculation(category, key, record, records, raw_values, anchors, anchor_capabilities, issues)
                result["values"][key] = final
                result["field_availability"][key] = True
            elif record.get("mean_differences"):
                calculated, errors = _mean_additions(category, key, record, raw_values, anchors, anchor_capabilities)
                for error in errors:
                    issues.append(_issue(category, key, "calculation_rejected", error))
                if calculated:
                    base = raw_values.get(key)
                    if not isinstance(base, str) or base == "N/A" or (base != "N/R" and key not in result["values"]):
                        raise ValueError("Mean additions need a usable narrative or N/R placeholder")
                    result["values"][key] = "\n".join(([] if base == "N/R" else [base]) + [c["text"] for c in calculated])
                    result["field_availability"][key] = True
        except (ValueError, TypeError, KeyError) as exc:
            issues.append(_issue(category, key, "calculation_rejected", str(exc)))
        result["audit"].append({**deepcopy(record), "model_value": deepcopy(raw_values.get(key)),
            "final_value": deepcopy(result["values"].get(key)), "calculated_mean_differences": calculated})
    # Concise checks also run when malformed sibling metadata prevents the old
    # all-or-nothing validator from inspecting this response.
    values = result["values"]
    if category == "study_characteristics" and values.get("doi") not in (None, "N/R") and not re.fullmatch(r"10\.\d{4,9}/\S+", values["doi"]):
        issues.append(_issue(category, "doi", "doi_format", "DOI is not a bare identifier in the expected format."))
    if category in {"meditation_group", "control_group", *COMPARATOR_GROUPS}:
        n, female = values.get("participant_n"), values.get("female_n")
        if type(n) is int and type(female) is int and _same_context(records.get("participant_n", {}), records.get("female_n", {})) and female > n:
            issues.append(_issue(category, "female_n", "female_exceeds_compatible_group", "Female count exceeds group N for the same known population and timepoint."))
    for key, answer in list(values.items()):
        if key.endswith(("_measure_type", "_method_type", "characteristics_measures")) and isinstance(answer, str):
            normalised = _list_cell(answer)
            if normalised != answer:
                values[key] = normalised
                issues.append(_issue(category, key, "list_cell_normalised", "List cell separators were normalised to commas; the model value is retained in the audit."))
            if _TOP_LEVEL_AND.search(normalised):
                issues.append(_issue(category, key, "list_cell_uses_and", "A list cell joins items with 'and'; split it into comma-separated names unless 'and' is part of one instrument's name."))
    if category in ("control_condition", "comparator_condition"):
        kind = values.get("intervention_type")
        if isinstance(kind, str):
            canonical = canonical_condition_type(kind)
            if canonical != kind:
                values["intervention_type"] = canonical
                issues.append(_issue(category, "intervention_type", "condition_type_normalised", f"Control type '{kind}' recorded under the canonical term '{canonical}'; the source wording belongs in Description and the model value is retained in the audit."))
        elif isinstance(kind, list):
            canonical = [canonical_condition_type(k) if isinstance(k, str) else k for k in kind]
            if canonical != kind:
                values["intervention_type"] = canonical
                issues.append(_issue(category, "intervention_type", "condition_type_normalised", f"Comparator types {kind} recorded under the canonical terms {canonical}; the source wording belongs in Description and the model value is retained in the audit."))
    if category == "participant_characteristics" and isinstance(values.get("chronic_conditions"), str) and values["chronic_conditions"].strip() not in _NO_CONDITION:
        names = split_conditions(values["chronic_conditions"])
        canonical = canonical_conditions(values["chronic_conditions"])
        if canonical != names:
            values["chronic_conditions"] = ", ".join(canonical)
            issues.append(_issue(category, "chronic_conditions", "chronic_condition_normalised", f"Condition {names} recorded under the vocabulary label {canonical}; a subtype or stage belongs in Chronic condition details and the model value is retained in the audit."))
        unlisted = [n for n in canonical if not is_listed(n)]
        if unlisted:
            issues.append(_issue(category, "chronic_conditions", "chronic_condition_unlisted", f"Condition {unlisted} is not in the condition vocabulary; check the parent category and add it to pipeline/condition_vocabulary.py if it recurs."))
        excluded = [n for n in canonical if condition_status(n) == "excluded"]
        if excluded:
            issues.append(_issue(category, "chronic_conditions", "chronic_condition_excluded", f"Condition {excluded} is a population the review's inclusion/exclusion criteria exclude (cancer, post-acute, chronic pain or psychiatric); the value is kept and the eligibility check will flag the paper."))
    prefix = PRESENCE_PREFIXES.get(category)
    if prefix:
        presence = values.get(prefix + "_outcome_present")
        presence_record = records.get(prefix + "_outcome_present") or {}
        if (presence is None and result["field_availability"].get(prefix + "_outcome_present")
                and presence_record.get("basis") == "unresolved"):
            # The model could not settle Presence. A bare N/R or N/A in a dependent cell would then
            # read as a finding about the paper (Labus 2024: five N/R under a null Presence where the
            # answer is N/A), so those cells stay blank; a readable answer is kept with the flag.
            for suffix in _PRESENCE_DEPENDENTS:
                key = prefix + suffix
                if values.get(key) in ("N/R", "N/A"):
                    values.pop(key)
                    result["field_availability"][key] = False
                    issues.append(_issue(category, key, "unresolved_outcome_presence",
                        "Blank because Presence is unresolved; a bare missing-information marker here would misstate the paper. The model's marker is kept in the raw values and audit."))
        if presence == "No":
            for suffix in ("_measure_type", "_method_type", "_measure_details", "_method_details", "_timepoints"):
                key = prefix + suffix
                if key in values and values[key] != "N/A":
                    issues.append(_issue(category, key, "presence_detail_conflict",
                        "Presence No requires type, details and timepoints N/A; a baseline-only measure belongs under Baseline/Moderator characteristics. Both answers are retained."))
        for suffix in ("_outcomes", "_key_results"):
            key = prefix + suffix
            answer = values.get(key)
            if not isinstance(answer, str):
                continue
            marker = re.match(r"^N/([RA])(?:\W|$)", answer)
            if ((presence == "No" and (not marker or marker.group(1) != "A"))
                    or (presence == "Yes" and marker and marker.group(1) == "A")):
                issues.append(_issue(category, key, "presence_outcome_conflict",
                    "Outcome Presence and the returned result description may disagree; source review is required and both answers are retained."))
            if (suffix == "_outcomes" and category != "phenomenological_assessment" and not marker
                    and _DIGIT.search(answer) and not _SIGNIFICANCE.search(answer)):
                issues.append(_issue(category, key, "outcome_missing_significance",
                    "A numerical result carries no significance verdict; each result ends with 'significant', 'not significant' or 'significance not reported' and names the comparison."))
    rejected = {i["field"] for i in issues if i["code"] == "calculation_rejected"}
    issues = [i for i in issues if not (i["field"] in rejected and i["code"] in {
        "derived_contract_mismatch", "unsupported_mean_difference_field", "calculation_source_unavailable"})]
    result["issues"] = _unique([issue for issue in issues if not (
        issue["code"] == "pending_calculation" and result["field_availability"].get(issue["field"]))])
    result["status"] = _status(result["field_availability"])
    return result


# Reviewer rule (2026-10-24, terms updated 2026-10-30): one term per control kind; the paper's own wording goes in Description.
_USUAL_CARE = re.compile(r"^(?:(?:usual|routine|standard)(?: medical)? (?:care|treatment)|treatment[- ]as[- ]usual(?: \(tau\))?|tau|medication only|usual care \(tau\))(?: (?:control|group|condition))?\.?$", re.IGNORECASE)
_WAIT_LIST = re.compile(r"^wait(?:ing)?[- ]?list(?:ed)?(?: (?:control|group|condition))?\.?$", re.IGNORECASE)


def canonical_condition_type(value):
    """Map the usual-care and wait-list synonyms to 'TAU' / 'Wait-listed'; other names pass through.

    The reviewers' control-type list (golden_reviewed_v1, 2026-10-30) replaced 'Usual care' and
    'Wait-list' with these terms.
    """
    text = value.strip()
    if _USUAL_CARE.match(text):
        return "TAU"
    if _WAIT_LIST.match(text):
        return "Wait-listed"
    return value


_DIGIT = re.compile(r"\d")
# "significant", "not significant", "non-significant", "nonsignificant" and "significance not reported" all match.
_SIGNIFICANCE = re.compile(r"significan|not tested", re.IGNORECASE)


# "and" joining two items reads "... and semi-structured ..."; inside a name it joins capitalised words
# ("Hospital Anxiety and Depression Scale"), which is left alone.
_TOP_LEVEL_AND = re.compile(r"(?<![\w(])\band\s+(?=[a-z])(?![^(]*\))")


def _list_cell(value):
    """Comma-separate a list cell: semicolons and ', and ' become commas; names are not split."""
    if value in ("N/R", "N/A") or value.startswith(("N/R", "N/A")):
        return value
    text = re.sub(r"\s*;\s*", ", ", value.strip())
    text = re.sub(r",\s*and\s+", ", ", text)
    return re.sub(r"\s*,\s*", ", ", text).strip(", ")


def cross_answer_issues(values, audits):
    """Sparse-safe context/arm checks; findings never alter returned answers."""
    issues, groups = [], []
    records = {category: {r["field"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("field"), str)}
               for category, rows in audits.items()}
    for category in ("meditation_group", "control_group", *COMPARATOR_GROUPS):
        n, record = values.get(category, {}).get("participant_n"), records.get(category, {}).get("participant_n")
        if type(n) is int and record:
            groups.append((category, n, record))
    total = values.get("participant_characteristics", {}).get("total_sample_n")
    total_record = records.get("participant_characteristics", {}).get("total_sample_n")
    if type(total) is int and total_record:
        matching = [g for g in groups if _same_context(g[2], total_record, include_group=False)]
        labels = [_known_context(g[2].get("group")) for g in matching]
        if matching and all(labels) and len(set(labels)) == len(labels) and sum(g[1] for g in matching) > total:
            issues.append(_issue("participant_characteristics", "total_sample_n", "compatible_groups_exceed_total", "Known distinct groups exceed total N for the same population and timepoint."))
    mismatch = group_total_mismatch(values)
    if mismatch:
        issues.append(_issue("participant_characteristics", "total_sample_n", "group_total_mismatch", mismatch))
    main_labels = {_known_context(r.get("group")) for c in ("meditation_group", "control_group")
                   for r in records.get(c, {}).values() if r["field"] == "participant_n"}
    if len(groups) >= 2:
        main = [g for g in groups if g[0] in {"meditation_group", "control_group"}]
        if len(main) == 2 and _known_context(main[0][2].get("group")) is not None and _known_context(main[0][2].get("group")) == _known_context(main[1][2].get("group")):
            issues.append(_issue("meditation_group", "participant_n", "duplicate_main_arm", "Meditation and Control counts reference the same source arm."))
    slots = {1: set(), 2: set()}
    for category in (*COMPARATOR_GROUPS, "comparator_condition"):
        for row in records.get(category, {}).values():
            for slot in row.get("comparator_slots", []):
                number = slot.get("slot")
                if number not in slots:
                    continue
                identity = (slot.get("status"), _known_context(slot.get("source_arm")))
                slots[number].add(identity)
                if identity[0] == "present" and identity[1] is not None and identity[1] in main_labels:
                    issues.append(_issue(category, row["field"], "comparator_reuses_main_arm", f"Comparator slot {number} repeats a Meditation/Control source arm."))
    for number, identities in slots.items():
        if len(identities) > 1:
            issues.append(_issue("comparator_condition", "intervention_type", "comparator_slot_conflict", f"Source identity/status differs for comparator slot {number}; associations retained."))
        if len(identities) == 1:
            state, _ = next(iter(identities))
            group = values.get(f"comparator_group_{number}", {})
            if set(GROUP_FIELDS) <= set(group) and state in {"absent", "present"}:
                absent = all(group[key] == "N/A" for key in GROUP_FIELDS)
                if (state == "absent") != absent:
                    issues.append(_issue(f"comparator_group_{number}", None, "group_slot_absence_conflict", "Comparator group values and source slot absence disagree."))
    condition = values.get("comparator_condition", {})
    types = condition.get("intervention_type")
    if isinstance(types, list):
        for number in (1, 2):
            item = types[number - 1] if len(types) >= number else "N/A"
            established = next(iter(slots[number]))[0] if len(slots[number]) == 1 else None
            if item is None:
                issues.append(_issue("comparator_condition", "intervention_type", "unresolved_comparator_type", f"Comparator slot {number} remains null; its position is preserved."))
            elif item == "N/A" and established != "absent":
                issues.append(_issue("comparator_condition", "intervention_type", "unconfirmed_slot_absence", f"Comparator slot {number} lacks consistent absence evidence."))
            elif item != "N/A" and established != "present":
                issues.append(_issue("comparator_condition", "intervention_type", "unconfirmed_slot_presence", f"Comparator slot {number} lacks consistent source-arm evidence."))
            for key in (f"intervention_dose_{number}", f"intervention_description_{number}"):
                if key in condition and item == "N/A" and condition[key] != "N/A":
                    issues.append(_issue("comparator_condition", key, "absent_condition_detail", "An absent comparator slot has substantive condition detail."))
                elif key in condition and item not in ("N/A", None) and key.startswith("intervention_description_") and condition[key] == "N/A":
                    issues.append(_issue("comparator_condition", key, "present_condition_inapplicable", "A present comparator has an inapplicable description."))
    if len(slots[1]) == len(slots[2]) == 1 and slots[1] == slots[2] and next(iter(slots[1]))[0] == "present":
        issues.append(_issue("comparator_condition", "intervention_type", "same_arm_in_two_slots", "Both comparator slots identify the same source arm; duplicate type labels alone are allowed."))
    for group, condition in (("meditation_group", "meditation_intervention"), ("control_group", "control_condition")):
        g, c = values.get(group, {}), values.get(condition, {})
        if set(GROUP_FIELDS) <= set(g) and set(REGISTRY[condition].model_keys) <= set(c):
            if all(g[k] == "N/A" for k in GROUP_FIELDS) != all(c[k] == "N/A" for k in REGISTRY[condition].model_keys):
                issues.append(_issue(condition, "intervention_type", "group_condition_absence_conflict", "Group and condition disagree about confirmed absence."))
    return _unique(issues)
