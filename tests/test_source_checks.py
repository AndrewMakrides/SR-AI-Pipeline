"""Source checks at preparation: page-break text, blank pages, odd files and repeat downloads."""
from types import SimpleNamespace

from pypdf import PdfReader, PdfWriter

from pipeline import source_checks
from pipeline.evidence import page_text
from pipeline.output_contract import review_flag_counts
from pipeline.validation import inspect_document


def _prov(page, start, end):
    return SimpleNamespace(page_no=page, charspan=[start, end])


def test_a_paragraph_whose_page_spans_still_line_up_is_split_by_page():
    text = "First page part. Second page part."
    item = SimpleNamespace(text=text, prov=[_prov(3, 0, 16), _prov(4, 17, 34)])
    assert page_text(item, 3) == "First page part."
    assert page_text(item, 4) == "Second page part."


def test_a_dehyphenated_paragraph_across_a_page_break_stays_whole_on_its_first_page():
    # Docling joins "self-" + "directed" and drops the hyphen, but its charspans still count it.
    text = "Patients improved, selfdirected self-management followed."
    item = SimpleNamespace(text=text, prov=[_prov(3, 0, 24), _prov(4, 25, 58)])
    pieces = [page_text(item, 3), page_text(item, 4)]
    assert pieces == [text, ""]


def _pdf(tmp_path, pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=300, height=400)
    path = tmp_path / "paper.pdf"
    writer.write(path)
    return PdfReader(path)


def test_a_page_with_an_empty_content_stream_counts_as_blank(tmp_path):
    assert source_checks.blank_pages(_pdf(tmp_path, 3)) == {1, 2, 3}


def test_a_page_with_drawn_content_is_not_blank(tmp_path):
    reader = _pdf(tmp_path, 2)
    writer = PdfWriter(clone_from=reader)
    from pypdf.generic import ContentStream
    stream = ContentStream(None, writer)
    stream.set_data(b"0 0 m 100 100 l S")
    writer.pages[0].replace_contents(stream)
    path = tmp_path / "drawn.pdf"
    writer.write(path)
    assert source_checks.blank_pages(PdfReader(path)) == {2}


def _document(populated, total):
    items = [(SimpleNamespace(self_ref=f"#/texts/{n}", prov=[SimpleNamespace(page_no=n)]), 0) for n in populated]
    return SimpleNamespace(pages={n: None for n in range(1, total + 1)}, iterate_items=lambda: iter(items))


def test_a_blank_page_without_parsed_content_is_not_an_integrity_failure():
    assert inspect_document(_document([1, 3], 3), 3, blank_pages={2}) == []


def test_a_non_blank_page_without_parsed_content_still_fails_integrity():
    assert inspect_document(_document([1, 3], 3), 3, blank_pages=set()) == [
        "No extracted content on PDF page 2; inspect source"]


ARTICLE = "Mindfulness training results. " * 600 + " https://doi.org/10.1007/s00415-024-12327-y "


def test_a_filename_doi_found_in_the_paper_raises_no_flag():
    assert source_checks.source_flags("10.1007_s00415-024-12327-y", ARTICLE, 12) == []
    assert source_checks.source_flags("10.1177_1352458515576261_Distress_improves_after",
                                      ARTICLE.replace("10.1007/s00415-024-12327-y", "10.1177/1352458515576261"), 12) == []


def test_a_filename_doi_absent_from_the_paper_is_flagged():
    flags = source_checks.source_flags("10.1016_j.pec.2016.08.018", ARTICLE, 12)
    assert [f["code"] for f in flags] == ["source_doi_mismatch"]
    assert "10.1016/j.pec.2016.08.018" in flags[0]["detail"]


def test_a_filename_that_is_not_a_doi_is_never_doi_flagged():
    assert source_checks.source_flags("Breslow et al. - 2024 - Lessons Learned", "Text " * 4000, 12) == []
    assert source_checks.source_flags("1068", "Text " * 4000, 9) == []


def test_a_thesis_length_or_very_short_export_is_flagged_as_not_an_article():
    assert [f["code"] for f in source_checks.source_flags("Dreger 2014", "Text " * 4000, 164)] == ["source_not_article"]
    assert [f["code"] for f in source_checks.source_flags("notice", "Short notice.", 3)] == ["source_not_article"]


def test_the_same_paper_downloaded_twice_is_a_duplicate_and_different_papers_are_not():
    one = "Mindfulness cognitive therapy diabetes emotional problems follow up anxiety depression outcomes " * 30
    other = "Forest bathing audio guided long covid fatigue walking intervention cortisol sleep quality " * 30
    index = [("Van Son 2014", "a" * 64, source_checks.signature(one))]
    assert source_checks.duplicate_of(source_checks.signature(one + " Downloaded from publisher."), index)[:2] == (
        "Van Son 2014", "a" * 64)
    assert source_checks.duplicate_of(source_checks.signature(other), index) is None


def test_source_flags_count_as_review_flags_and_read_as_a_plain_note():
    flags = source_checks.source_flags("10.1016_j.pec.2016.08.018", ARTICLE, 3)
    assert review_flag_counts({"source_flags": flags}) == {"source_doi_mismatch": 1}
    note = source_checks.source_note(flags)
    assert "10.1016/j.pec.2016.08.018" in note and "intended paper" in note
    assert source_checks.source_note([]) == ""


def test_a_doi_printed_only_in_the_page_header_or_footer_counts_as_found():
    # The parsed text leaves out running headers and footers; the PDF's own page text keeps them.
    body = "Mindfulness training results. " * 600
    assert source_checks.source_flags("10.1111_jan.12998", body, 12) != []
    assert source_checks.source_flags("10.1111_jan.12998", body, 12,
                                      pdf_text="J Adv Nurs 2016. doi: 10.1111/jan.12998") == []


def test_an_unreadable_pdf_gives_no_page_text_instead_of_stopping_preparation(tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 not really a pdf")
    assert source_checks.pdf_text(broken) == ""


def test_the_processed_index_leaves_out_papers_a_batch_never_extracted(tmp_path):
    import json
    batch = tmp_path / "Output/batches/stopped"
    (batch / "records").mkdir(parents=True)
    exports = {}
    for name in ("done", "unrun"):
        export = tmp_path / "Output/reports" / name / "p" / "document.md"
        export.parent.mkdir(parents=True)
        export.write_text(f"{name} mindfulness trial outcomes " * 30)
        exports[name] = export.parent
    jobs = [{"id": n, "paper": n, "doc_id": n[0] * 64, "report_dir": str(exports[n])} for n in ("done", "unrun")]
    (batch / "protocol.json").write_text(json.dumps({"jobs": jobs}))
    (batch / "records" / "done.json").write_text(json.dumps({"status": "extracted"}))
    assert [paper for paper, _, _ in source_checks.processed_index(tmp_path)] == ["done"]
