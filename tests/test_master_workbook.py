"""The master workbook: each batch's extracted rows, in order, and a Batches sheet linking the sources."""
import json
from pathlib import Path

from openpyxl import load_workbook

from pipeline import master_workbook

TEMPLATE = Path(__file__).resolve().parents[1] / "schemas/v2/extraction_layout.xlsx"


def _batch(root, name, papers, available=None):
    """papers: [(paper, doc_id, status, first_author)]; a workbook shaped like excel_export's."""
    directory = root / "Output/batches" / name
    directory.mkdir(parents=True)
    book = load_workbook(TEMPLATE)
    sheet = book["Sheet1"]
    status = book.create_sheet("Run status")
    header = ["Paper", "Source PDF", "Aliases", "PDF SHA-256", "Run ID", "Run status", "Available / 70"] + [None] * 9 + ["Sheet1 row"]
    for col, value in enumerate(header, 1):
        status.cell(1, col, value)
    for index, (paper, doc_id, state, author) in enumerate(papers):
        row = 3 + index
        sheet.cell(row, 2, author)
        sheet.cell(row, 9, "Yes")
        filled = available[index] if available else (70 if state == "extracted" else 0)
        for col, value in ((1, paper), (4, doc_id), (6, state), (7, filled), (17, row)):
            status.cell(2 + index, col, value)
    status.cell(len(papers) + 3, 1, "Blank cells may be null ...")
    book.save(directory / "extracted_studies.xlsx")
    (directory / "report.md").write_text("# report\n")
    return directory


def test_extracted_batch_rows_follow_with_their_source_and_a_failed_paper_is_left_out(tmp_path):
    _batch(tmp_path, "batch-a", [("P1", "1" * 64, "extracted", "Kwok, J"), ("P2", "2" * 64, "failed", "N/R"),
                                 ("P3", "3" * 64, "partial", "Hu, Y")])
    out = tmp_path / "Output/deliveries/master/master_extracted_studies.xlsx"
    summary = master_workbook.build(out, ["batch-a"], root=tmp_path)
    sheet = load_workbook(out)["Sheet1"]
    assert [sheet.cell(r, 2).value for r in (3, 4)] == ["Kwok, J", "Hu, Y"]
    assert [sheet.cell(r, 75).value for r in (3, 4)] == ["Pipeline batch batch-a", "Pipeline batch batch-a"]
    assert sheet.cell(5, 2).value is None
    assert summary["rows"] == {"batch-a": 2} and summary["left_out"] == [
        {"batch": "batch-a", "paper": "P2", "status": "failed", "doc_id": "2" * 64, "in_master": False}]


def test_a_rerun_keeps_one_row_per_pdf_the_better_one(tmp_path):
    # 836 (interrupted, 21/70) and 335 (24/70) were rerun in a new batch (2026-11-05); the master keeps
    # one row per PDF: extracted beats partial, then more fields, then the later batch.
    _batch(tmp_path, "batch-a", [("836", "1" * 64, "partial", "Old, A"), ("335", "2" * 64, "partial", "Old, B"),
                                 ("P3", "3" * 64, "extracted", "Kept, C")], available=[21, 24, 70])
    _batch(tmp_path, "rerun", [("836", "1" * 64, "extracted", "New, A"), ("335", "2" * 64, "partial", "New, B")], available=[70, 20])
    summary = master_workbook.build(tmp_path / "master.xlsx", ["batch-a", "rerun"], root=tmp_path)
    sheet = load_workbook(tmp_path / "master.xlsx")["Sheet1"]
    assert [sheet.cell(r, 2).value for r in range(3, 6)] == ["Old, B", "Kept, C", "New, A"]
    assert all(sheet.cell(r, 76).value is None for r in range(3, 6))
    assert summary["rows"] == {"batch-a": 2, "rerun": 1}
    assert [(i["paper"], i["status"], i.get("by")) for i in summary["left_out"]] == [("836", "replaced", "rerun"), ("335", "replaced", "batch-a")]
    assert master_workbook.left_out_line(summary["left_out"]) == "2 batch rows not copied: 2 replaced by a rerun's better row."
    assert [s["replaced_by_rerun"] for s in summary["sources"]] == [1, 1]


def test_the_batches_sheet_links_each_source_workbook_and_report(tmp_path):
    _batch(tmp_path, "batch-a", [("P1", "1" * 64, "extracted", "Kwok, J")])
    out = tmp_path / "Output/deliveries/master/master_extracted_studies.xlsx"
    master_workbook.build(out, ["batch-a"], root=tmp_path)
    sheet = load_workbook(out)["Batches"]
    assert [c.value for c in sheet[1]][:4] == ["Source", "Rows in master", "Workbook", "Report"]
    assert sheet.cell(2, 1).value == "batch-a" and sheet.cell(2, 2).value == 1
    assert sheet.cell(2, 3).hyperlink.target == "../../batches/batch-a/extracted_studies.xlsx"
    assert sheet.cell(2, 4).hyperlink.target == "../../batches/batch-a/report.md"


def test_the_included_batch_list_grows_once_per_batch(tmp_path):
    listing = tmp_path / "Output/deliveries/master/included-batches.json"
    master_workbook.include("batch-a", root=tmp_path)
    master_workbook.include("batch-a", root=tmp_path)
    master_workbook.include("batch-b", root=tmp_path)
    assert json.loads(listing.read_text())["batches"] == ["batch-a", "batch-b"]
    assert master_workbook.included(root=tmp_path) == ["batch-a", "batch-b"]


def test_every_row_shares_one_format(tmp_path):
    from openpyxl.styles import Alignment
    _batch(tmp_path, "batch-a", [("P1", "1" * 64, "extracted", "Kwok, J"), ("P2", "2" * 64, "extracted", "Hu, Y"),
                                 ("P3", "3" * 64, "partial", "Lee, K")])
    path = tmp_path / "Output/batches/batch-a/extracted_studies.xlsx"
    batch_book = load_workbook(path)
    batch_sheet = batch_book["Sheet1"]
    batch_sheet.cell(3, 6, "10.1590/2175-8239-jbn-2023-0123en")
    batch_sheet.cell(4, 3).alignment = Alignment(vertical="bottom", horizontal="right")
    batch_sheet.cell(5, 6, "10.1159/000543457")
    batch_book.save(path)
    out = tmp_path / "master.xlsx"
    master_workbook.build(out, ["batch-a"], root=tmp_path)
    sheet = load_workbook(out)["Sheet1"]
    rows = range(3, 6)
    assert [sheet.cell(r, 77).value for r in rows] == ["Pipeline: not reviewed"] * 3
    for r in rows:
        assert sheet.row_dimensions[r].height == 112
        for c in range(1, 78):
            cell = sheet.cell(r, c)
            assert not cell.fill.fill_type, cell.coordinate
            assert (cell.alignment.vertical, cell.alignment.wrap_text, cell.alignment.horizontal) == ("top", True, None), cell.coordinate
    assert {sheet.cell(r, 2).font.name for r in rows} == {sheet.cell(3, 2).font.name}
    assert sheet.cell(3, 6).hyperlink.target == "https://doi.org/10.1590/2175-8239-jbn-2023-0123en"
    assert sheet.cell(5, 6).hyperlink.target == "https://doi.org/10.1159/000543457"
    assert not [m for m in sheet.merged_cells.ranges if m.min_row > 2]
    assert sheet.freeze_panes == "B3" and sheet.auto_filter.ref == "A2:BY5" and sheet.max_row == 5


def test_the_left_out_line_separates_papers_a_later_batch_ran_from_those_still_missing(tmp_path):
    # The 50-paper batch stopped after 6 papers; its 43 unstarted papers ran in later batches,
    # and "44 papers left out" read as if they were lost (2026-11-05).
    _batch(tmp_path, "batch-a", [("P1", "1" * 64, "extracted", "Kwok, J"), ("P2", "2" * 64, "unattempted", "N/R"),
                                 ("P3", "3" * 64, "failed", "N/R")])
    _batch(tmp_path, "batch-b", [("P2", "2" * 64, "extracted", "Hu, Y")])
    summary = master_workbook.build(tmp_path / "master.xlsx", ["batch-a", "batch-b"], root=tmp_path)
    assert master_workbook.left_out_line(summary["left_out"]) == (
        "2 batch rows not copied: 1 are in the master from another batch; 1 failed, not in the master.")
    assert master_workbook.left_out_line([]) == "every batch paper is in the master."
