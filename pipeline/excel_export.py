"""Offline, layout-only schema-v2 Excel delivery with lossless audit records.

The template contributes its two header rows, styles and dimensions only. It
never supplies paper values. The companion manifest is authoritative for blank
cell reasons and answers Excel cannot represent; it is bound to the saved XLSX.
"""
from collections.abc import Mapping
from copy import copy
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import quote

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from pipeline.full_schema_registry import FIELD_CATALOG
from pipeline.eligibility import VALUES as ELIGIBILITY_VALUES, notes_with_inclusion
from pipeline.failure_notes import reviewer_note
from pipeline.output_contract import review_flag_counts
from pipeline.storage import file_hash
from pipeline.reviewer_output import build_reviewer_output, comparator_display, VERSION as REVIEWER_VERSION

DEFAULT_TEMPLATE = Path(__file__).resolve().parents[1] / "schemas/v2/extraction_layout.xlsx"

VERSION = "golden-layout-excel-v2.2"
FIELD_COUNT = 74
MAX_TEXT_UNITS = 32767
MAX_ROWS = 1048576
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_DOI = re.compile(r"10\.\d{4,9}/[^\s<>\x00-\x1f]+", re.IGNORECASE)
_EXPECTED_BANDS = (
    "A1:I1", "J1:M1", "N1:Q1", "R1:U1", "V1:Y1", "Z1:AC1",
    "AD1:AF1", "AG1:AI1", "AJ1:AN1", "AO1:AP1", "AQ1:AV1",
    "AW1:BB1", "BC1:BH1", "BI1:BN1", "BO1:BV1",
)


def _saved(value):
    """Preserve JSON values and explicitly label non-JSON input representations."""
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if isinstance(value, Mapping) and all(isinstance(k, str) for k in value):
        return {k: _saved(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_saved(v) for v in value]
    return {"python_type": type(value).__name__, "representation": repr(value)}


def _style(cell):
    return {name: copy(getattr(cell, name)) for name in
            ("font", "fill", "border", "alignment", "number_format", "protection")}


def _apply_style(cell, style):
    # Style IDs belong to a workbook; copying components registers them in the
    # destination instead of reusing indices from the reference workbook.
    for name, value in style.items():
        setattr(cell, name, copy(value))


def _representable(value, *, comparator=False, comparator_encoding="display"):
    """Return (cell value, issue); never infer or stringify a mapped answer."""
    if value is None:
        return None, None
    if comparator:
        if (not isinstance(value, list) or not 1 <= len(value) <= 2
                or any(v is not None and not isinstance(v, str) for v in value)):
            return None, "Comparator Type must be an ordered one- or two-slot string/null array."
        value = (json.dumps(value, ensure_ascii=False, allow_nan=False)
                 if comparator_encoding == "ordered_json" else comparator_display(value))
    if type(value) is str:
        if not value:
            return None, "Empty text cannot round-trip distinctly from a blank Excel cell."
        if _INVALID_XML.search(value):
            return None, "Text contains characters that Excel XML cannot represent."
        if len(value.encode("utf-16-le")) // 2 > MAX_TEXT_UNITS:
            return None, "Text exceeds Excel's 32,767-character cell allowance."
        if value.count("\n") > 253:
            return None, "Text exceeds Excel's 253-line-feed cell allowance."
        return value, None
    if type(value) is int:
        if len(str(abs(value))) > 15:
            return None, "Integer exceeds Excel's 15 significant-digit precision."
        return value, None
    if type(value) is float:
        if (not math.isfinite(value) or (value and abs(value) < 2.2250738585072014e-308)
                or float(format(value, ".15g")) != value):
            return None, "Number cannot retain its value within Excel's numeric limits and precision."
        return value, None
    return None, "Unsupported mapped answer type: " + type(value).__name__ + "."


def _put(cell, value):
    cell.value = value
    if isinstance(value, str):
        # Explicitly preserve =, +, -, @, error-like markers and apostrophes as
        # literal strings, without adding visible escaping to the answer.
        cell.data_type = "s"


def _doi_target(value):
    if isinstance(value, str) and _DOI.fullmatch(value):
        return "https://doi.org/" + quote(value, safe="/().;:-_")
    return None


def _layout(template):
    source = load_workbook(template, data_only=False)
    try:
        if "Sheet1" not in source:
            raise ValueError("Excel layout template has no Sheet1")
        sheet = source["Sheet1"]
        if [sheet.cell(2, f.index).value for f in FIELD_CATALOG] != [f.header for f in FIELD_CATALOG]:
            raise ValueError("Excel template A2:BV2 headers differ from the schema-v2 field map")
        bands = {str(m) for m in sheet.merged_cells.ranges if m.max_row <= 2}
        if bands != set(_EXPECTED_BANDS):
            raise ValueError("Excel template category bands differ from the 15-category layout")
        book = Workbook()
        output = book.active
        output.title = "Sheet1"
        for row in (1, 2):
            for field in FIELD_CATALOG:
                src, dst = sheet.cell(row, field.index), output.cell(row, field.index)
                _put(dst, src.value)
                _apply_style(dst, _style(src))
            target_dimension = copy(sheet.row_dimensions[row])
            target_dimension.parent = output
            target_dimension._style = None
            _apply_style(target_dimension, _style(sheet.row_dimensions[row]))
            output.row_dimensions[row] = target_dimension
        for key, dimension in sheet.column_dimensions.items():
            target_dimension = copy(dimension)
            target_dimension.parent = output
            target_dimension._style = None
            _apply_style(target_dimension, _style(dimension))
            output.column_dimensions[key] = target_dimension
        for band in _EXPECTED_BANDS:
            output.merge_cells(band)
        # Body styles are layout only; no data-row values, comments, links,
        # merges, formulae, validation rules or named ranges are ever copied.
        body_styles = [_style(sheet.cell(3, f.index)) for f in FIELD_CATALOG]
        output.sheet_format = copy(sheet.sheet_format)
        output.sheet_properties.pageSetUpPr = copy(sheet.sheet_properties.pageSetUpPr)
        output.sheet_view.showGridLines = False
        output.freeze_panes = "B3"
        output.row_dimensions[1].height = max(output.row_dimensions[1].height or 0, 24)
        output.row_dimensions[2].height = max(output.row_dimensions[2].height or 0, 58)
        for row in output.iter_rows(min_row=1, max_row=2, max_col=74):
            for cell in row:
                alignment = copy(cell.alignment)
                alignment.wrap_text = True
                alignment.vertical = "center"
                cell.alignment = alignment
        return book, body_styles
    finally:
        source.close()


def _field_record(record, field, row, *, comparator_encoding="display", reviewer=None):
    values = record.get("values", {})
    group = values.get(field.category, {}) if isinstance(values, Mapping) else {}
    group = group if isinstance(group, Mapping) else {}
    availability = record.get("field_availability", {})
    availability = availability.get(field.category, {}) if isinstance(availability, Mapping) else {}
    availability = availability if isinstance(availability, Mapping) else {}
    present, raw = field.key in group, group.get(field.key)
    declared = availability.get(field.key)
    issues = []
    conditional = field.path in record.get("conditional_fields", [])
    origin = "conditional" if conditional else "model"
    if field.workflow:
        workflow = record.get("workflow", {})
        workflow = workflow if isinstance(workflow, Mapping) else {}
        present, raw = field.key in workflow, workflow.get(field.key)
        origin, declared = "workflow", True
        if field.column == "I":
            # The inclusion check writes Yes, Yes* or No; anything else is not a decision the pipeline makes.
            if raw is None:
                raw_for_excel, state = None, "pending_null"
            elif raw in ELIGIBILITY_VALUES:
                raw_for_excel, state = raw, "available"
            else:
                issues.append("Eligibility accepts Yes, Yes* or No from the inclusion check; the supplied value is retained in the manifest only.")
                raw_for_excel, state = None, "pending_null"
        elif field.column == "BV":
            if raw is not None:
                issues.append("Reviewer Verification is forced to null; supplied value retained in the manifest.")
            raw_for_excel = None
            state = "unverified_null"
        else:
            raw_for_excel = raw
            state = "workflow_null" if raw is None else "available"
    else:
        raw_for_excel = raw
        if declared is not None and type(declared) is not bool:
            issues.append("Invalid field-availability declaration; no answer is exported for this field.")
            state = "invalid_availability"
        elif not present:
            state = "missing_key"
            if declared is True:
                issues.append("Availability is true but the mapped answer key is absent.")
        elif declared is False:
            state = "unavailable"
        else:
            state = "available_null" if raw is None else "available"
        if state not in {"available", "available_null"}:
            raw_for_excel = None
    # Availability and canonical values govern export eligibility. Presentation
    # cannot fill an unavailable field or alter the workflow ID/DOI rules.
    if reviewer and not field.workflow and field.column != "AJ" and state in {"available", "available_null"}:
        projected = reviewer["values"].get(field.category, {})
        if isinstance(projected, Mapping) and field.key in projected:
            raw_for_excel = projected[field.key]
    inclusion_note = None
    if field.path == "other.notes" and state in {"available", "available_null"}:
        # The inclusion check's reason rides at the end of the extracted Notes; the extracted text is kept as raw_value.
        inclusion_note = (record.get("eligibility") or {}).get("note") if isinstance(record.get("eligibility"), Mapping) else None
        if inclusion_note:
            raw_for_excel = notes_with_inclusion(raw_for_excel, record["eligibility"])
    value, issue = _representable(raw_for_excel, comparator=field.column == "AJ", comparator_encoding=comparator_encoding)
    if reviewer:
        issues.extend(item["message"] for item in reviewer["issues"]
                      if item["category"] == field.category and item["field"] == field.key)
    if issue:
        issues.append(issue)
    exported = "blank_unrepresentable" if issue else ("blank" if value is None else "written")
    return {
        "path": field.path, "category": field.category, "key": field.key,
        "column": field.column, "header": field.header, "cell": f"{field.column}{row}",
        "workflow": field.workflow, "key_present": present,
        "declared_available": _saved(declared), "availability": state,
        "availability_source": "workflow" if field.workflow else (
            "declared" if field.key in availability else "mapped_key_presence"),
        "origin": origin, "raw_value": _saved(raw), "excel_value": value,
        "export_status": exported, "issues": issues,
        **({"inclusion_note": inclusion_note} if inclusion_note else {}),
    }


def _review_flags(record):
    """Reviewer-facing code findings per record, as 'code xN' text; answers are untouched."""
    counts = review_flag_counts(record)
    return ", ".join(f"{code} x{n}" for code, n in counts.items()) or "None"


def _status_sheet(book, records, rows, manifest_path):
    sheet = book.create_sheet("Run status")
    header = ["Paper", "Source PDF", "Aliases", "PDF SHA-256", "Run ID", "Run status",
              "Available / 70", "Missing columns", "Conditional columns", "Known cost (USD)",
              "Estimated cost (USD)", "Unpriced attempts", "Artifacts", "Export issues", "Review flags", "Reviewer note", "Sheet1 row"]
    navy, pale = "203D50", "EDF3F7"
    for col, value in enumerate(header, 1):
        _put(sheet.cell(1, col), value)
    for index, (record, row) in enumerate(zip(records, rows), 2):
        fields = row["fields"]
        available = sum(not f["workflow"] and f["availability"] in {"available", "available_null"} for f in fields)
        missing = [f["column"] for f in fields if not f["workflow"] and f["availability"] not in {"available", "available_null"}]
        costs = record.get("cost", {})
        costs = costs if isinstance(costs, Mapping) else {}
        items = [record.get("paper"), record.get("source_pdf"), "\n".join(str(x) for x in record.get("aliases", [])) or "None",
                 record.get("doc_id"), record.get("run_id"), record.get("status"), available,
                 ", ".join(missing) or "None", ", ".join(f["column"] for f in fields if f["origin"] == "conditional") or "None",
                 costs.get("known_cost_usd"), costs.get("estimated_cost_usd"), costs.get("unpriced_attempts"),
                 record.get("artifact_directory"), sum(len(f["issues"]) for f in fields), _review_flags(record),
                 reviewer_note(record) or "None", row["excel_row"]]
        for col, raw in enumerate(items, 1):
            value, issue = _representable(raw)
            if issue:
                row["status_issues"].append({"column": header[col - 1], "reason": issue, "raw_value": _saved(raw)})
                value = "See companion manifest"
            _put(sheet.cell(index, col), value)
        sheet.row_dimensions[index].height = 62
        for col in (10, 11):
            sheet.cell(index, col).number_format = '"$"0.00000000'
    note_row = len(records) + 3
    sheet.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=17)
    _put(sheet.cell(note_row, 1), "Blank cells may be null, missing or unrepresentable. Details below; full values and provenance: " + manifest_path.name)
    sheet.row_dimensions[note_row].height = 30
    detail_row = note_row + 2
    detail_headers = ["Paper", "Column / field", "Category", "Availability", "Origin", "Sheet1 cell", "Export status", "Finding"]
    for col, value in enumerate(detail_headers, 1):
        _put(sheet.cell(detail_row, col), value)
    position = detail_row + 1
    for row in rows:
        for field in row["fields"]:
            items = [row["paper"], field["column"] + " · " + field["header"], field["category"],
                     field["availability"], field["origin"], field["cell"], field["export_status"], "; ".join(field["issues"]) or "None"]
            for col, raw in enumerate(items, 1):
                value, issue = _representable(raw)
                _put(sheet.cell(position, col), "See companion manifest" if issue else value)
            sheet.row_dimensions[position].height = 31
            position += 1
    for row in sheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.font = Font(name="Calibri", size=11)
            if cell.row in {1, detail_row}:
                cell.fill = PatternFill("solid", fgColor=navy)
                cell.font = Font(name="Calibri", size=11, color="FFFFFF", bold=True)
            elif cell.row % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=pale)
    for col, width in enumerate((22, 40, 36, 28, 28, 23, 20, 55, 22, 19, 19, 20, 55, 18, 40, 60, 15), 1):
        sheet.column_dimensions[sheet.cell(1, col).column_letter].width = width
    sheet.row_dimensions[1].height = 34
    sheet.row_dimensions[detail_row].height = 32
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:Q{max(1, len(records) + 1)}"
    sheet.sheet_view.showGridLines = False


def _verify_saved(path, rows, headers, status_expected):
    book = load_workbook(path, data_only=False)
    try:
        if book.sheetnames != ["Sheet1", "Run status"]:
            raise ValueError("Export round trip changed worksheet identities")
        sheet = book["Sheet1"]
        if sheet.max_column != FIELD_COUNT or sheet.max_row != len(rows) + 2:
            raise ValueError("Export round trip changed the 74-column/one-row-per-paper shape")
        if [sheet.cell(2, f.index).value for f in FIELD_CATALOG] != headers:
            raise ValueError("Export round trip changed field headers")
        if {str(m) for m in sheet.merged_cells.ranges} != set(_EXPECTED_BANDS) or sheet.data_validations.count:
            raise ValueError("Export round trip contains unexpected merges or validations")
        for row in rows:
            for field in row["fields"]:
                cell, expected = sheet[field["cell"]], field["excel_value"]
                if cell.value != expected or (isinstance(expected, str) and cell.data_type != "s"):
                    raise ValueError("Export round trip changed answer/type at " + field["cell"])
                if expected is not None and not isinstance(expected, str) and cell.data_type != "n":
                    raise ValueError("Export round trip changed numeric type at " + field["cell"])
                expected_link = _doi_target(expected) if field["column"] == "F" else None
                actual_link = cell.hyperlink.target if cell.hyperlink else None
                if actual_link != expected_link:
                    raise ValueError("Export round trip changed DOI hyperlink at " + field["cell"])
        status = book["Run status"]
        for coordinate, (value, kind) in status_expected.items():
            cell = status[coordinate]
            if cell.value != value or (value is not None and cell.data_type != kind):
                raise ValueError("Export round trip changed status at " + coordinate)
        if any(cell.data_type == "f" for tab in book for row in tab for cell in row):
            raise ValueError("Export unexpectedly contains a formula")
    finally:
        book.close()


def export_workbook(records, destination, *, template=DEFAULT_TEMPLATE, comparator_encoding="display"):
    """Export supplied runtime records without model calls or reference answers.

    Replaces ``destination`` atomically only after reopen verification. A
    ``.manifest.json`` companion retains every supplied record and the complete
    per-field value/availability/export ledger, including values Excel cannot
    represent. A returned manifest binds that ledger to the workbook SHA-256.
    Comparator Type uses readable ordered text by default; ``ordered_json``
    explicitly retains the historical AJ serialization. Canonical values stay
    in the manifest under either representation.
    """
    if comparator_encoding not in {"display", "ordered_json"}:
        raise ValueError("Comparator encoding must be display or ordered_json")
    records = list(records)
    if any(not isinstance(r, Mapping) for r in records):
        raise ValueError("Every export record must be a mapping")
    if len(records) * FIELD_COUNT + len(records) + 6 > MAX_ROWS:
        raise ValueError("Run status details exceed Excel's worksheet row limit")
    if (len(FIELD_CATALOG) != FIELD_COUNT or [f.index for f in FIELD_CATALOG] != list(range(1, 75))
            or len({f.path for f in FIELD_CATALOG}) != FIELD_COUNT):
        raise ValueError("Expected exactly 74 unique ordered field mappings")
    destination, template = Path(destination).resolve(), Path(template).resolve()
    manifest_path = destination.with_suffix(".manifest.json")
    if destination.suffix.lower() != ".xlsx" or destination == template:
        raise ValueError("Destination must be a separate .xlsx output, never the template")
    template_hash = file_hash(template)
    book, styles = _layout(template)
    rows = []
    try:
        sheet = book["Sheet1"]
        for index, record in enumerate(records, 3):
            source_values = record.get("values", {})
            reviewer = build_reviewer_output(source_values if isinstance(source_values, Mapping) else {},
                field_availability=record.get("field_availability"), evidence=record.get("evidence"),
                slot_metadata=record.get("comparator_slots"))
            row = {"paper": _saved(record.get("paper")), "doc_id": _saved(record.get("doc_id")),
                   "run_id": _saved(record.get("run_id")), "excel_row": index,
                   "fields": [], "status_issues": [], "record": _saved(record),
                   "reviewer_output": _saved(reviewer)}
            for field, style in zip(FIELD_CATALOG, styles):
                item = _field_record(record, field, index, comparator_encoding=comparator_encoding, reviewer=reviewer)
                cell = sheet.cell(index, field.index)
                _apply_style(cell, style)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.number_format = "0" if type(item["excel_value"]) is int else "General"
                _put(cell, item["excel_value"])
                if field.column == "F" and (target := _doi_target(item["excel_value"])):
                    cell.hyperlink = target
                    font = copy(cell.font)
                    font.color, font.underline = "0563C1", "single"
                    cell.font = font
                row["fields"].append(item)
            sheet.row_dimensions[index].height = 112
            rows.append(row)
        sheet.auto_filter.ref = f"A2:BV{len(records) + 2}"
        _status_sheet(book, records, rows, manifest_path)
        status_expected = {c.coordinate: (c.value, c.data_type) for r in book["Run status"] for c in r if c.value is not None}
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=destination.parent, prefix=".excel-writing-", suffix=".xlsx")
        os.close(fd)
        try:
            book.save(temporary)
            with open(temporary, "rb") as stream:
                os.fsync(stream.fileno())
            _verify_saved(temporary, rows, [f.header for f in FIELD_CATALOG], status_expected)
            if file_hash(template) != template_hash:
                raise ValueError("Excel template changed during export")
            manifest = {"version": VERSION, "schema_version": "v2", "destination": str(destination),
                        "manifest_path": str(manifest_path), "workbook_sha256": file_hash(Path(temporary)),
                        "template": {"path": str(template), "sha256": template_hash, "use": "layout_only"},
                        "paper_count": len(rows), "mapped_field_count": FIELD_COUNT,
                        "reviewer_output_version": REVIEWER_VERSION, "comparator_encoding": comparator_encoding,
                        "issues_count": sum(len(f["issues"]) for r in rows for f in r["fields"]) + sum(len(r["status_issues"]) for r in rows),
                        "verification": {"reopened": True, "checked_mapped_cells": len(rows) * FIELD_COUNT,
                                         "literal_strings": True, "status_cells_checked": len(status_expected)},
                        "rows": rows}
            # Stage the complete manifest before replacement too. Its hash lets
            # consumers detect interruption between these two atomic renames.
            staged_manifest = Path(temporary).with_suffix(".manifest.json")
            try:
                staged_manifest.write_text(json.dumps(manifest, ensure_ascii=True, allow_nan=False, indent=2) + "\n", encoding="utf-8")
                with staged_manifest.open("rb") as stream:
                    os.fsync(stream.fileno())
                os.replace(temporary, destination)
                os.replace(staged_manifest, manifest_path)
            finally:
                staged_manifest.unlink(missing_ok=True)
            return manifest
        finally:
            Path(temporary).unlink(missing_ok=True)
    finally:
        book.close()
