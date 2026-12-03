"""Offline Excel export checks with fictional answers and a layout-only template."""
from datetime import datetime
import json
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
import pytest

from pipeline import excel_export
from pipeline.excel_export import export_workbook
from pipeline.full_schema_registry import FIELD_CATALOG
from pipeline.storage import file_hash


@pytest.fixture
def template(tmp_path):
    path = tmp_path / "reference.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.title = "Sheet1"
    for field in FIELD_CATALOG:
        sheet.cell(2, field.index, field.header)
        sheet.cell(2, field.index).font = Font(name="Arial", bold=True, color="334455")
        sheet.cell(3, field.index, "GOLDEN_ANSWER_SHOULD_NEVER_BE_COPIED")
        sheet.cell(3, field.index).font = Font(name="Arial", color="112233")
    for band in excel_export._EXPECTED_BANDS:
        sheet.merge_cells(band)
        start = band.split(":")[0]
        sheet[start] = "Category " + start
        sheet[start].fill = PatternFill("solid", fgColor="DDEEFF")
    sheet.merge_cells("E7:F7")
    sheet["A8"] = "=BAD_REFERENCE_FORMULA()"
    sheet.column_dimensions["C"].min = 3
    sheet.column_dimensions["C"].max = 7
    sheet.column_dimensions["C"].width = 25
    sheet.column_dimensions["C"].font = Font(name="Arial", size=12)
    invalid = DataValidation(type="list", formula1='"CBT""N/A"')
    sheet.add_data_validation(invalid)
    invalid.add("AJ3:AJ1002")
    book.save(path)
    book.close()
    return path


def record():
    values, availability = {}, {}
    for field in FIELD_CATALOG:
        if field.workflow:
            continue
        value = 2024 if field.type == "Year" else 17 if field.type == "Count" else "Fictional " + field.column
        if field.column == "AJ":
            value = ["CBT", "CBT"]
        values.setdefault(field.category, {})[field.key] = value
        availability.setdefault(field.category, {})[field.key] = True
    values["study_characteristics"]["doi"] = "10.1234/fictional.v2"
    return {"paper": "Fictional Paper", "source_pdf": "Input/fictional.pdf", "aliases": ["Input/copy.pdf"],
            "doc_id": "a" * 64, "run_id": "fictional-run", "status": "extracted",
            "values": values, "field_availability": availability,
            "workflow": {"study_id": "0017", "meets_inclusion_criteria": None,
                         "extracted_by": "Nebius DeepSeek fixture", "verification": None},
            "conditional_fields": [], "cost": {"known_cost_usd": 0.01234, "estimated_cost_usd": 0.01234,
                                                  "unpriced_attempts": 0},
            "artifact_directory": "Output/fictional"}


def field_manifest(manifest, column):
    return next(f for f in manifest["rows"][0]["fields"] if f["column"] == column)


def test_all_74_fields_round_trip_exact_values_types_and_original_layout(tmp_path, template):
    source_hash = file_hash(template)
    data = record()
    destination = tmp_path / "output.xlsx"
    manifest = export_workbook([data], destination, template=template)
    book = load_workbook(destination)
    sheet = book["Sheet1"]
    assert book.sheetnames == ["Sheet1", "Run status"]
    assert sheet.max_row == 3 and sheet.max_column == 74
    assert [sheet.cell(2, f.index).value for f in FIELD_CATALOG] == [f.header for f in FIELD_CATALOG]
    assert {str(m) for m in sheet.merged_cells.ranges} == set(excel_export._EXPECTED_BANDS)
    assert sheet.data_validations.count == 0 and not sheet.tables
    assert sheet.freeze_panes == "B3" and sheet.auto_filter.ref == "A2:BV3"
    assert sheet.column_dimensions["C"].width == 25
    assert sheet.column_dimensions["C"].max == 7
    assert sheet["A1"].fill.fgColor.rgb == "00DDEEFF"
    assert sheet["B2"].font.bold and sheet["B3"].font.name == "Arial"
    assert sheet["A3"].value == "0017" and sheet["A3"].data_type == "s"
    assert sheet["I3"].value is None and sheet["BV3"].value is None
    assert sheet["BU3"].value == "Nebius DeepSeek fixture"
    assert sheet["C3"].value == 2024 and sheet["C3"].data_type == "n"
    assert sheet["L3"].value == 17 and sheet["L3"].data_type == "n"
    assert sheet["AJ3"].value == "CBT; CBT"
    assert sheet["F3"].hyperlink.target == "https://doi.org/10.1234/fictional.v2"
    for field in FIELD_CATALOG:
        value = sheet.cell(3, field.index).value
        expected = data["workflow"].get(field.key) if field.workflow else data["values"][field.category][field.key]
        assert value == ("CBT; CBT" if field.column == "AJ" else expected)
    assert not any(cell.data_type == "f" or (isinstance(cell.value, str) and "GOLDEN_ANSWER" in cell.value)
                   for tab in book for row in tab for cell in row)
    book.close()
    assert file_hash(template) == source_hash
    assert manifest["verification"]["checked_mapped_cells"] == 74
    assert manifest["issues_count"] == 0
    assert manifest["workbook_sha256"] == file_hash(destination)
    assert json.loads(destination.with_suffix(".manifest.json").read_text()) == manifest


@pytest.mark.parametrize("value", ["=HYPERLINK(\"file:///no\",\"bad\")", "+123", "-123", "@SUM(A1)", "#REF!", "'0012", "N/R with scope qualification", "N/A (confirmed absent)"])
def test_all_text_is_literal_without_added_prefixes(tmp_path, template, value):
    data = record()
    data["values"]["study_characteristics"]["paper_title"] = value
    export_workbook([data], tmp_path / "literal.xlsx", template=template)
    book = load_workbook(tmp_path / "literal.xlsx")
    assert book["Sheet1"]["D3"].value == value
    assert book["Sheet1"]["D3"].data_type == "s"
    book.close()


@pytest.mark.parametrize("value", [["N/A"], ["CBT", "CBT"], ["N/R", "CBT"], ["CBT", None], [None, "A \"quoted\" arm\\name"], None])
def test_comparator_order_placeholders_and_escaping_round_trip(tmp_path, template, value):
    data = record()
    data["values"]["comparator_condition"]["intervention_type"] = value
    manifest = export_workbook([data], tmp_path / "slots.xlsx", template=template)
    book = load_workbook(tmp_path / "slots.xlsx")
    actual = book["Sheet1"]["AJ3"].value
    assert actual == ("; ".join("unresolved" if item is None else item for item in value) if value is not None else None)
    assert field_manifest(manifest, "AJ")["raw_value"] == value
    book.close()


def test_partial_null_absent_and_conditional_origins_are_distinct(tmp_path, template):
    data = record()
    data["status"] = "partial"
    values = data["values"]["study_characteristics"]
    values["first_author"] = None
    del values["paper_title"]
    data["field_availability"]["study_characteristics"]["journal"] = False
    for field in FIELD_CATALOG:
        if field.category == "comparator_group_2":
            data["conditional_fields"].append(field.path)
            data["values"][field.category][field.key] = "N/A"
    data["gate_decision"] = {"decision": "skipped_not_applicable", "source_anchors": ["source-1"]}
    manifest = export_workbook([data], tmp_path / "partial.xlsx", template=template)
    assert field_manifest(manifest, "B")["availability"] == "available_null"
    assert field_manifest(manifest, "D")["availability"] == "missing_key"
    assert field_manifest(manifest, "E")["availability"] == "unavailable"
    assert field_manifest(manifest, "Z")["origin"] == "conditional"
    assert manifest["rows"][0]["record"]["gate_decision"] == data["gate_decision"]
    book = load_workbook(tmp_path / "partial.xlsx")
    for col in ("B", "D", "E"):
        assert book["Sheet1"][col + "3"].value is None
    assert book["Sheet1"]["C3"].value == 2024
    assert book["Sheet1"]["Z3"].value == "N/A"
    assert book["Run status"]["G2"].value == 68
    assert book["Run status"]["H2"].value == "D, E"
    assert book["Run status"]["I2"].value == "Z, AA, AB, AC"
    book.close()


@pytest.mark.parametrize("value", ["x" * 32768, "😀" * 16384, "line\n" * 254, "bad\x00value", "bad\ud800value", {"unsupported": "structure"}, True, 1234567890123456, float("nan"), 1.234567890123456, datetime(2026, 1, 1), ""])
def test_unrepresentable_answer_is_blank_without_losing_saved_value_or_siblings(tmp_path, template, value):
    data = record()
    data["values"]["study_characteristics"]["paper_title"] = value
    manifest = export_workbook([data], tmp_path / "limits.xlsx", template=template)
    field = field_manifest(manifest, "D")
    assert field["export_status"] == "blank_unrepresentable" and field["issues"]
    assert field["raw_value"] == excel_export._saved(value)
    saved = json.loads((tmp_path / "limits.manifest.json").read_text())
    assert field_manifest(saved, "D")["raw_value"] == excel_export._saved(value)
    book = load_workbook(tmp_path / "limits.xlsx")
    assert book["Sheet1"]["D3"].value is None
    assert book["Sheet1"]["C3"].value == 2024
    book.close()


def test_longest_supported_text_is_not_truncated(tmp_path, template):
    data = record()
    text = "a" * 32767
    data["values"]["other"]["notes"] = text
    manifest = export_workbook([data], tmp_path / "long.xlsx", template=template)
    assert manifest["issues_count"] == 0
    book = load_workbook(tmp_path / "long.xlsx")
    column = next(f.column for f in FIELD_CATALOG if f.path == "other.notes")
    assert book["Sheet1"][column + "3"].value == text
    book.close()


def test_workflow_has_no_golden_or_model_fallback_and_forces_verification_null(tmp_path, template):
    data = record()
    data["workflow"] = {"study_id": None, "meets_inclusion_criteria": "Unclear", "verification": "Verified"}
    data["values"]["study_characteristics"]["study_id"] = "SHOULD_NOT_FILL"
    data["values"]["other"]["extracted_by"] = "SHOULD_NOT_FILL"
    manifest = export_workbook([data], tmp_path / "workflow.xlsx", template=template)
    book = load_workbook(tmp_path / "workflow.xlsx")
    # Only the inclusion check's own values (Yes, Yes*, No) are written; Verification stays the reviewer's.
    assert all(book["Sheet1"][col + "3"].value is None for col in ("A", "I", "BU", "BV"))
    book.close()
    assert field_manifest(manifest, "I")["raw_value"] == "Unclear"
    assert field_manifest(manifest, "I")["availability"] == "pending_null"
    assert field_manifest(manifest, "BV")["raw_value"] == "Verified"
    assert manifest["issues_count"] == 2


def test_inclusion_check_writes_column_i_and_appends_its_reason_to_notes(tmp_path, template):
    data = record()
    data["values"]["other"]["notes"] = "Pilot, not powered for efficacy"
    data["workflow"]["meets_inclusion_criteria"] = "Yes*"
    data["eligibility"] = {"version": "eligibility-v1", "value": "Yes*",
                           "note": "Inclusion: possible minors, age 16 and over eligible (K).",
                           "findings": [{"category": "study_characteristics", "field": "meets_inclusion_criteria",
                                         "code": "inclusion_majority", "message": "possible minors (K)."}]}
    manifest = export_workbook([data], tmp_path / "inclusion.xlsx", template=template)
    book = load_workbook(tmp_path / "inclusion.xlsx")
    notes_column = next(f.column for f in FIELD_CATALOG if f.path == "other.notes")
    assert book["Sheet1"]["I3"].value == "Yes*"
    assert book["Sheet1"][notes_column + "3"].value == "Pilot, not powered for efficacy. Inclusion: possible minors, age 16 and over eligible (K)."
    assert "inclusion_majority x1" in book["Run status"]["O2"].value
    book.close()
    assert field_manifest(manifest, "I")["availability"] == "available"
    notes = field_manifest(manifest, notes_column)
    assert notes["raw_value"] == "Pilot, not powered for efficacy" and notes["inclusion_note"].startswith("Inclusion:")
    excluded = record()
    excluded["workflow"]["meets_inclusion_criteria"] = "No"
    excluded["eligibility"] = {"version": "eligibility-v1.2", "value": "No", "note": "Inclusion: excluded population, Cancer (J).",
                               "findings": [{"category": "study_characteristics", "field": "meets_inclusion_criteria",
                                             "code": "inclusion_no", "message": "Clear exclusion: excluded population, Cancer."}]}
    manifest = export_workbook([excluded], tmp_path / "excluded.xlsx", template=template)
    book = load_workbook(tmp_path / "excluded.xlsx")
    assert book["Sheet1"]["I3"].value == "No" and book["Sheet1"][notes_column + "3"].value.endswith("Inclusion: excluded population, Cancer (J).")
    book.close()
    assert field_manifest(manifest, "I")["availability"] == "available"
    clean = record()
    clean["workflow"]["meets_inclusion_criteria"] = "Yes"
    clean["eligibility"] = {"version": "eligibility-v1", "value": "Yes", "note": None, "findings": []}
    export_workbook([clean], tmp_path / "clean.xlsx", template=template)
    book = load_workbook(tmp_path / "clean.xlsx")
    assert book["Sheet1"]["I3"].value == "Yes" and book["Sheet1"][notes_column + "3"].value == "Fictional BT"
    book.close()


def test_export_is_offline_and_repeatable_with_one_row_per_record(tmp_path, template):
    a, b = record(), record()
    b.update(paper="Second paper", doc_id="b" * 64, run_id="second")
    destination = tmp_path / "repeat.xlsx"
    with patch("socket.socket", side_effect=AssertionError("Network not permitted")):
        first = export_workbook([a], destination, template=template)
        second = export_workbook([a, b], destination, template=template)
    assert first["paper_count"] == 1 and second["paper_count"] == 2
    book = load_workbook(destination)
    assert book["Sheet1"].max_row == 4
    assert book["Run status"]["A3"].value == "Second paper"
    book.close()


def test_failed_verification_never_replaces_existing_workbook_or_manifest(tmp_path, template, monkeypatch):
    destination = tmp_path / "safe.xlsx"
    export_workbook([record()], destination, template=template)
    original = destination.read_bytes()
    manifest = destination.with_suffix(".manifest.json").read_bytes()
    def fail(*args):
        raise ValueError("deliberate round-trip failure")
    monkeypatch.setattr(excel_export, "_verify_saved", fail)
    with pytest.raises(ValueError, match="round-trip"):
        export_workbook([], destination, template=template)
    assert destination.read_bytes() == original
    assert destination.with_suffix(".manifest.json").read_bytes() == manifest
    assert not list(tmp_path.glob(".excel-writing-*"))


def test_template_identity_failures_happen_before_output_replacement(tmp_path, template):
    book = load_workbook(template)
    book["Sheet1"]["D2"] = "Shifted header"
    book.save(template)
    book.close()
    with pytest.raises(ValueError, match="headers"):
        export_workbook([record()], tmp_path / "bad.xlsx", template=template)
    assert not (tmp_path / "bad.xlsx").exists()
    with pytest.raises(ValueError, match="never the template"):
        export_workbook([record()], template, template=template)


@pytest.mark.parametrize("value", ["N/A", ["one", "two", "three"], [17], []])
def test_comparator_invalid_representation_is_not_silently_converted(tmp_path, template, value):
    data = record()
    data["values"]["comparator_condition"]["intervention_type"] = value
    manifest = export_workbook([data], tmp_path / "invalid-slots.xlsx", template=template)
    assert field_manifest(manifest, "AJ")["export_status"] == "blank_unrepresentable"
    assert field_manifest(manifest, "AJ")["raw_value"] == value


@pytest.mark.parametrize("doi", ["https://evil.example/10.1234/x", "=HYPERLINK(\"https://evil\")", "10.1234/not a doi", "N/R"])
def test_only_bare_supported_dois_receive_https_links(tmp_path, template, doi):
    data = record()
    data["values"]["study_characteristics"]["doi"] = doi
    export_workbook([data], tmp_path / "doi.xlsx", template=template)
    book = load_workbook(tmp_path / "doi.xlsx")
    assert book["Sheet1"]["F3"].value == doi
    assert book["Sheet1"]["F3"].hyperlink is None
    book.close()


def test_empty_export_still_has_complete_schema_and_status(tmp_path, template):
    result = export_workbook([], tmp_path / "empty.xlsx", template=template)
    assert result["paper_count"] == 0 and result["verification"]["checked_mapped_cells"] == 0
    book = load_workbook(tmp_path / "empty.xlsx")
    assert book["Sheet1"].max_row == 2 and book["Sheet1"].max_column == 74
    book.close()


def test_explicit_legacy_comparator_encoding_preserves_array(tmp_path, template):
    data = record()
    data["values"]["comparator_condition"]["intervention_type"] = ["CBT", None]
    manifest = export_workbook([data], tmp_path / "legacy.xlsx", template=template, comparator_encoding="ordered_json")
    assert field_manifest(manifest, "AJ")["excel_value"] == '["CBT", null]'
    assert manifest["comparator_encoding"] == "ordered_json"
    assert manifest["version"] == "golden-layout-excel-v2.2"


def test_projection_preserves_canonical_and_flags_without_blank_cells(tmp_path, template):
    data = record()
    data["values"]["meditation_group"]["mean_age_sd"] = "52 ± 6 years"
    data["values"]["psychological_measures"]["psychological_outcomes"] = "Stress mean change -3; p = 0.02"
    manifest = export_workbook([data], tmp_path / "display.xlsx", template=template)
    assert field_manifest(manifest, "O")["excel_value"] == "52 (6)"
    assert field_manifest(manifest, "O")["raw_value"] == "52 ± 6 years"
    outcome = field_manifest(manifest, "AU")
    assert outcome["excel_value"] == "Stress mean change -3; p = 0.02"
    assert outcome["export_status"] == "written" and outcome["issues"]
    assert manifest["rows"][0]["reviewer_output"]["comparator_slots"]["ordered_types"] == ["CBT", "CBT"]
    assert field_manifest(manifest, "A")["excel_value"] == data["workflow"]["study_id"]
    assert field_manifest(manifest, "F")["excel_value"] == data["values"]["study_characteristics"]["doi"]


def test_unknown_comparator_encoding_fails_before_export(tmp_path, template):
    with pytest.raises(ValueError, match="Comparator encoding"):
        export_workbook([record()], tmp_path / "bad.xlsx", template=template, comparator_encoding="guess")


def test_malformed_optional_values_and_evidence_do_not_break_workflow_export(tmp_path, template):
    data = record()
    data["values"] = None
    data["evidence"] = "malformed optional metadata"
    manifest = export_workbook([data], tmp_path / "missing.xlsx", template=template)
    assert field_manifest(manifest, "A")["excel_value"] == "0017"
    assert field_manifest(manifest, "N")["availability"] == "missing_key"
    assert manifest["rows"][0]["record"]["values"] is None


def test_json_and_excel_comparator_alias_display_share_exact_projection(tmp_path, template):
    data = record()
    raw = ["Cognitive-behavioral therapy (CBT)", None]
    data["values"]["comparator_condition"]["intervention_type"] = raw
    data["evidence"] = {"comparator_condition": [{"comparator_slots": [{"slot": 1, "source_arm": "Programme A"}]}]}
    manifest = export_workbook([data], tmp_path / "aliases.xlsx", template=template)
    projected = manifest["rows"][0]["reviewer_output"]
    assert field_manifest(manifest, "AJ")["excel_value"] == projected["values"]["comparator_condition"]["intervention_type"] == "CBT; unresolved"
    assert projected["comparator_slots"]["ordered_types"] == raw
    assert projected["comparator_slots"]["associations"] == [[{"slot": 1, "source_arm": "Programme A"}]]


def test_review_flags_reach_the_run_status_sheet_and_the_batch_summary(tmp_path):
    from pipeline.batch_pipeline import flags_text, review_flags
    data = record()
    data["categories"] = [
        {"category": "participant_characteristics", "findings": [
            {"code": "group_total_mismatch", "category": "participant_characteristics", "field": "total_sample_n"}]},
        {"category": "biological_measures", "findings": [
            {"code": "list_cell_uses_and"}, {"code": "list_cell_uses_and"}]},
        {"category": "other", "findings": [{"code": "citation_repaired"}]},  # a repair, not a flag
    ]
    counts = review_flags(data)
    assert counts == {"group_total_mismatch": 1, "list_cell_uses_and": 2}
    assert flags_text(counts) == "group_total_mismatch x1, list_cell_uses_and x2"
    assert flags_text({}) == "None"
    export_workbook([data], tmp_path / "flags.xlsx")
    book = load_workbook(tmp_path / "flags.xlsx")
    status = book["Run status"]
    assert status["O1"].value == "Review flags" and status["P1"].value == "Reviewer note" and status["Q1"].value == "Sheet1 row"
    assert status["O2"].value == "group_total_mismatch x1, list_cell_uses_and x2"
    assert status["Q2"].value == 3
    book.close()
    export_workbook([record()], tmp_path / "clean.xlsx")
    book = load_workbook(tmp_path / "clean.xlsx")
    assert book["Run status"]["O2"].value == "None"
    book.close()
