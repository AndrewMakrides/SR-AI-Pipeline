"""One master workbook: every included batch's extracted rows, in the order the batches were added.

    .venv/bin/python -m pipeline.master_workbook [--add BATCH_NAME ...]

Starts from the empty extraction layout (schemas/v2/extraction_layout.xlsx: two header rows, data
from row 3) and appends each batch's rows, with "Row source" (column BW) naming the batch,
"Duplicate of" (column BX) pointing at the first row of the same PDF and "Review status" (column BY)
for the reviewers. A PDF run by more than one batch
(a rerun) keeps one row: extracted beats partial, then more fields, then the later batch. Only papers a batch extracted
fully or partly are copied; failed and never-started papers are listed as left out. A "Batches"
sheet links every source workbook and report. The included batches are listed in
Output/deliveries/master/included-batches.json; scripts/run_new_papers.py adds each finished batch
and rebuilds the master. Offline; no model calls.
"""
import argparse
from copy import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from openpyxl import load_workbook
from openpyxl.styles import Alignment

from pipeline.excel_export import DEFAULT_TEMPLATE
from pipeline.storage import atomic_json, file_hash

VERSION = "master-workbook-v2"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
MASTER_DIR = Path("Output/deliveries/master")
MASTER_NAME = "master_extracted_studies.xlsx"
FIELD_COLUMNS = 74
SOURCE_COLUMN, DUPLICATE_COLUMN, STATUS_COLUMN = 75, 76, 77
ROW_HEIGHT = 112   # as excel_export writes a batch's Sheet1
HEADERS = {SOURCE_COLUMN: "Row source", DUPLICATE_COLUMN: "Duplicate of", STATUS_COLUMN: "Review status"}
NOT_REVIEWED = "Pipeline: not reviewed"
FIRST_DATA_ROW = 3
COPIED = ("font", "fill", "border", "alignment", "number_format", "protection")


def _listing(root):
    return Path(root) / MASTER_DIR / "included-batches.json"


def included(*, root=PROJECT_ROOT):
    path = _listing(root)
    return json.loads(path.read_text())["batches"] if path.exists() else []


def include(name, *, root=PROJECT_ROOT):
    """Add a batch to the master's list once; the order of addition is the order of rows."""
    batches = included(root=root)
    if name not in batches:
        atomic_json(_listing(root), {"batches": batches + [name]})
    return included(root=root)


def _copy_cell(source, target):
    target.value = source.value
    if source.has_style:
        for name in COPIED:
            setattr(target, name, copy(getattr(source, name)))


def _status_rows(book):
    """(paper, doc_id, status, Sheet1 row, fields available) from a batch workbook's Run status sheet."""
    sheet = book["Run status"]
    header = [c.value for c in sheet[1]]
    paper, doc, state, row = (header.index(name) + 1 for name in ("Paper", "PDF SHA-256", "Run status", "Sheet1 row"))
    available = header.index("Available / 70") + 1 if "Available / 70" in header else None
    for r in range(2, sheet.max_row + 1):
        if sheet.cell(r, paper).value is None or not isinstance(sheet.cell(r, row).value, int):
            break
        filled = sheet.cell(r, available).value if available else None
        yield (sheet.cell(r, paper).value, sheet.cell(r, doc).value, sheet.cell(r, state).value, sheet.cell(r, row).value,
               filled if isinstance(filled, int) else 0)


def _best_runs(entries):
    """For each PDF run by more than one batch (a rerun), the batch whose row the master keeps: an
    extracted row beats a partial one, then more fields filled, then the later batch."""
    best = {}
    for order, (name, _, doc_id, status, _, filled) in enumerate(entries):
        if status in ("extracted", "partial") and doc_id:
            key = (status == "extracted", filled, order)
            if doc_id not in best or key > best[doc_id][0]:
                best[doc_id] = (key, name)
    return {doc_id: name for doc_id, (_, name) in best.items()}


def _link(cell, target, start):
    cell.value = Path(target).name
    cell.hyperlink = os.path.relpath(target, start)
    cell.style = "Hyperlink"


def _tidy(sheet, last):
    """Give every data row the batch workbook's format (excel_export): the template's column style,
    top-aligned wrapped text, height 112, DOI links; and write the three headers after the fields."""
    from pipeline.excel_export import _apply_style, _doi_target, _style
    template = load_workbook(DEFAULT_TEMPLATE)["Sheet1"]
    styles = {col: _style(template.cell(FIRST_DATA_ROW, col)) for col in range(1, FIELD_COLUMNS + 1)}
    for col, header in HEADERS.items():
        _apply_style(sheet.cell(2, col), _style(sheet.cell(2, FIELD_COLUMNS)))
        sheet.cell(2, col, header)
    for letter in ("BW", "BX", "BY"):
        sheet.column_dimensions[letter].width = 24
    for row in range(FIRST_DATA_ROW, last + 1):
        for col in range(1, STATUS_COLUMN + 1):
            cell = sheet.cell(row, col)
            _apply_style(cell, styles.get(col, styles[FIELD_COLUMNS]))
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.number_format = "0" if type(cell.value) is int else "General"
            cell.hyperlink = None
        sheet.cell(row, STATUS_COLUMN).value = NOT_REVIEWED
        doi = sheet.cell(row, 6)
        if target := _doi_target(doi.value):
            doi.hyperlink = target
            font = copy(doi.font)
            font.color, font.underline = "0563C1", "single"
            doi.font = font
        sheet.row_dimensions[row].height = ROW_HEIGHT
    if sheet.max_row > last:
        sheet.delete_rows(last + 1, sheet.max_row - last)
    sheet.freeze_panes = "B3"
    sheet.auto_filter.ref = f"A2:BY{last}"


def build(out=None, batches=None, *, root=PROJECT_ROOT):
    """Write the master workbook and its manifest; return the summary."""
    root = Path(root)
    out = Path(out) if out else root / MASTER_DIR / MASTER_NAME
    batches = included(root=root) if batches is None else list(batches)
    book = load_workbook(DEFAULT_TEMPLATE)
    sheet = book["Sheet1"]
    seen, counts, left_out, sources = {}, {}, [], []
    next_row = FIRST_DATA_ROW
    books, entries = {}, []
    for name in batches:
        books[name] = load_workbook(root / "Output/batches" / name / "extracted_studies.xlsx")
        entries += [(name, *row) for row in _status_rows(books[name])]
    keep = _best_runs(entries)
    replaced = {name: 0 for name in batches}
    for name in batches:
        directory = root / "Output/batches" / name
        workbook = directory / "extracted_studies.xlsx"
        rows = books[name]["Sheet1"]
        counts[name] = 0
        for batch, paper, doc_id, status, source_row, _ in entries:
            if batch != name:
                continue
            if status not in ("extracted", "partial"):
                left_out.append({"batch": name, "paper": paper, "status": status, "doc_id": doc_id})
                continue
            if keep.get(doc_id, name) != name:   # a rerun in another batch gave this PDF a better row
                left_out.append({"batch": name, "paper": paper, "status": "replaced", "doc_id": doc_id, "by": keep[doc_id]})
                replaced[name] += 1
                continue
            for col in range(1, FIELD_COLUMNS + 1):
                _copy_cell(rows.cell(source_row, col), sheet.cell(next_row, col))
            if rows.row_dimensions[source_row].height:
                sheet.row_dimensions[next_row].height = rows.row_dimensions[source_row].height
            label = f"Pipeline batch {name}"
            sheet.cell(next_row, SOURCE_COLUMN).value = label
            sheet.cell(next_row, DUPLICATE_COLUMN).value = seen.get(doc_id)
            seen.setdefault(doc_id, f"Row {next_row} ({label})")
            counts[name] += 1
            next_row += 1
        sources.append({"batch": name, "workbook": str(workbook), "workbook_sha256": file_hash(workbook),
                        "report": str(directory / "report.md"), "rows": counts[name], "replaced_by_rerun": replaced[name]})
    for item in left_out:
        item["in_master"] = bool(item["doc_id"]) and item["doc_id"] in seen
    _tidy(sheet, next_row - 1)
    listing = book.create_sheet("Batches")
    for col, value in enumerate(("Source", "Rows in master", "Workbook", "Report", "Rows replaced by a rerun"), 1):
        listing.cell(1, col, value)
    out.parent.mkdir(parents=True, exist_ok=True)
    for row, item in enumerate(sources, 2):
        listing.cell(row, 1, item["batch"])
        listing.cell(row, 2, item["rows"])
        _link(listing.cell(row, 3), item["workbook"], out.parent)
        if Path(item["report"]).exists():
            _link(listing.cell(row, 4), item["report"], out.parent)
        listing.cell(row, 5, item["replaced_by_rerun"] or None)
    for col, width in zip("ABCDE", (34, 15, 30, 14, 24)):
        listing.column_dimensions[col].width = width
    handle, temporary = tempfile.mkstemp(suffix=".xlsx", dir=out.parent)
    os.close(handle)
    try:
        book.save(temporary)
        os.replace(temporary, out)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    summary = {"version": VERSION, "built_utc": datetime.now(timezone.utc).isoformat(), "path": str(out),
               "rows": counts, "total_rows": sum(counts.values()), "sources": sources, "left_out": left_out}
    atomic_json(out.with_suffix(".json"), summary)
    return summary


LEFT_OUT_TEXT = {"unattempted": "never run (their batch stopped before reaching them)", "failed": "failed",
                 "replaced": "replaced by a rerun"}


def left_out_line(left_out):
    """One plain line on the batch rows not copied: those now in the master from another batch
    apart from those still missing, by status."""
    if not left_out:
        return "every batch paper is in the master."
    rerun = sum(1 for item in left_out if item["status"] == "replaced")
    later = sum(1 for item in left_out if item.get("in_master") and item["status"] != "replaced")
    missing = {}
    for item in left_out:
        if not item.get("in_master") and item["status"] != "replaced":
            missing[item["status"]] = missing.get(item["status"], 0) + 1
    parts = [f"{later} are in the master from another batch"] if later else []
    parts += [f"{rerun} replaced by a rerun's better row"] if rerun else []
    parts += [f"{count} {LEFT_OUT_TEXT.get(status, status)}, not in the master" for status, count in sorted(missing.items())]
    return f"{len(left_out)} batch rows not copied: " + "; ".join(parts) + "."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--add", action="append", default=[], metavar="BATCH_NAME", help="add a batch under Output/batches to the master's list")
    args = parser.parse_args(argv)
    for name in args.add:
        if not (PROJECT_ROOT / "Output/batches" / name / "extracted_studies.xlsx").exists():
            parser.error(f"No delivered workbook for batch {name}")
        include(name)
    summary = build()
    print(f"Master workbook: {Path(summary['path']).relative_to(PROJECT_ROOT)} · {summary['total_rows']} rows "
          f"({', '.join(f'{k} {v}' for k, v in summary['rows'].items())}); {left_out_line(summary['left_out'])}")


if __name__ == "__main__":
    main()
