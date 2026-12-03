from pipeline.study_identity import (same_journal, apply_identity, clean_doi, dois_in_text, issue_year, pdf_candidates,
                                     resolve_identity, summarise_item, title_similarity)


class FakeCrossref:
    def __init__(self, items=(), by_doi=None, fail=False):
        self.items, self._by_doi, self.fail, self.calls = list(items), by_doi or {}, fail, []

    def by_doi(self, doi):
        self.calls.append(("doi", doi))
        if self.fail:
            raise OSError("offline")
        return self._by_doi.get(doi)

    def search(self, title, author=None, rows=5):
        self.calls.append(("search", title, author))
        if self.fail:
            raise OSError("offline")
        return self.items


ITEM = {"DOI": "10.1000/ABC.123", "title": ["Mindfulness for asthma: a feasibility trial"],
        "published-print": {"date-parts": [[2022, 3, 1]]}, "published-online": {"date-parts": [[2021, 11, 2]]},
        "issued": {"date-parts": [[2021, 11, 2]]}, "volume": "59", "issue": "3",
        "author": [{"family": "Alisaleh", "given": "Ebrahimi", "sequence": "first"}, {"family": "Other", "given": "A", "sequence": "additional"}],
        "container-title": ["Journal of Asthma"]}


def test_doi_cleaning_and_text_scan():
    assert clean_doi("https://doi.org/10.1000/ABC.123.") == "10.1000/abc.123"
    assert clean_doi("doi: 10.1000/xyz-9;") == "10.1000/xyz-9"
    assert clean_doi("N/R") is None
    # PDF metadata joins fields with "|" (Li 2024, batch-20261105-75papers).
    assert clean_doi("10.62641/aep.v52i2.1600|issn:1578-2735") == "10.62641/aep.v52i2.1600"
    assert dois_in_text("doi 10.62641/AEP.v52i2.1600|issn:1578-2735") == ["10.62641/aep.v52i2.1600"]
    assert dois_in_text("see 10.1000/a and 10.1000/a, then 10.2000/B)") == ["10.1000/a", "10.2000/b"]
    assert title_similarity("Mindfulness for Asthma: A Feasibility Trial", "mindfulness for asthma a feasibility trial.") > 0.95


def test_pdf_candidates_prefer_metadata_then_first_pages():
    identity = {"metadata": {"Subject": "J Asthma 2022; doi:10.1000/abc.123"},
                "pages": {1: "Front page ... https://doi.org/10.1000/abc.123", 24: "References 10.9999/other"}}
    found = pdf_candidates(identity)
    assert [f["doi"] for f in found] == ["10.1000/abc.123", "10.9999/other"]
    assert found[0]["source"] == "pdf_metadata" and found[1]["where"] == "page 24"


def test_missing_doi_comes_from_pdf_then_year_and_author_from_crossref():
    values = {"doi": "N/R", "paper_title": "Mindfulness for asthma: a feasibility trial",
              "publication_year": 2021, "first_author": "Ebrahimi, Alisaleh"}
    client = FakeCrossref(by_doi={"10.1000/abc.123": ITEM})
    identity = resolve_identity(values, pdf_identity={"metadata": {}, "pages": {1: "doi:10.1000/ABC.123"}}, client=client)
    assert identity["doi"] == "10.1000/abc.123" and identity["doi_source"] == "pdf_text"
    assert identity["publication_year"] == 2021 and identity["year_source"] == "model"
    assert identity["crossref_issue_year"] == 2022
    codes = [f["code"] for f in identity["findings"]]
    assert codes == ["doi_resolved_from_pdf", "publication_year_check", "first_author_family_check"]
    availability = {"doi": False, "publication_year": True}
    assert apply_identity(values, availability, identity) == ["doi"]
    assert values["doi"] == "10.1000/abc.123" and values["publication_year"] == 2021 and availability["doi"] is True
    assert values["first_author"] == "Ebrahimi, Alisaleh"  # flagged, never rewritten


def test_crossref_title_search_fills_doi_only_on_a_close_title():
    values = {"doi": "N/R", "paper_title": "Mindfulness for asthma: a feasibility trial", "publication_year": 2022}
    client = FakeCrossref(items=[ITEM])
    identity = resolve_identity(values, pdf_identity={"metadata": {}, "pages": {}}, client=client)
    assert identity["doi"] == "10.1000/abc.123" and identity["doi_source"] == "crossref"
    assert [f["code"] for f in identity["findings"]] == ["doi_resolved_from_crossref"]
    other = FakeCrossref(items=[{**ITEM, "title": ["A completely different study of sleep"]}])
    identity = resolve_identity(values, pdf_identity=None, client=other)
    assert identity["doi"] is None and identity["lookup"] == "no_match" and not identity["findings"]


def test_conflicts_and_failures_keep_the_extracted_values():
    values = {"doi": "10.1000/abc.999", "paper_title": "Mindfulness for asthma: a feasibility trial", "publication_year": 2022,
              "first_author": "Alisaleh, Ebrahimi"}
    client = FakeCrossref(by_doi={"10.1000/abc.999": {**ITEM, "DOI": "10.1000/abc.123"}})
    identity = resolve_identity(values, pdf_identity=None, client=client)
    assert identity["doi"] == "10.1000/abc.999" and [f["code"] for f in identity["findings"]] == ["doi_conflict"]
    assert apply_identity(dict(values), {"doi": True}, identity) == []
    identity = resolve_identity(values, pdf_identity=None, client=FakeCrossref(fail=True))
    assert identity["lookup"] == "failed" and [f["code"] for f in identity["findings"]] == ["identity_lookup_failed"]
    assert resolve_identity(values, pdf_identity=None, client=None)["lookup"] == "not_performed"


def test_issue_year_prefers_print_then_issued_with_a_volume():
    assert issue_year(summarise_item(ITEM)) == 2022
    online_only = summarise_item({**ITEM, "published-print": None, "volume": None, "issue": None})
    assert online_only["online_year"] == 2021 and issue_year(online_only) is None
    assert issue_year(summarise_item({**ITEM, "published-print": None})) == 2021


def test_the_summary_records_retractions_and_notice_types():
    assert summarise_item(ITEM)["retracted"] is False and summarise_item(ITEM)["update_type"] is None
    retracted = summarise_item({**ITEM, "updated-by": [{"type": "Retraction", "DOI": "10.1000/abc.124"}]})
    assert retracted["retracted"] is True
    notice = summarise_item({**ITEM, "update-to": [{"type": "retraction", "DOI": "10.1000/abc.123"}]})
    assert notice["update_type"] == "retraction"
    assert summarise_item({**ITEM, "updated-by": [{"type": "correction"}]})["retracted"] is False


def test_journal_is_checked_against_crossref_but_never_rewritten():
    assert same_journal("J Asthma", "Journal of Asthma")
    assert same_journal("Behav Sleep Med", "Behavioral Sleep Medicine")
    assert same_journal("Journal of Neurology", "Journal of Neurology: Official Journal of the European Neurological Society")
    assert same_journal("BMJ Open", "BMJ open")
    assert not same_journal("Multiple Sclerosis Journal", "Journal of Neurology")
    assert not same_journal("Journal of Asthma", "Journal of Allergy")
    values = {"doi": "10.1000/abc.123", "paper_title": "Mindfulness for asthma: a feasibility trial",
              "publication_year": 2022, "first_author": "Alisaleh, Ebrahimi", "journal": "Journal of Allergy"}
    identity = resolve_identity(values, pdf_identity=None, client=FakeCrossref(by_doi={"10.1000/abc.123": ITEM}))
    assert [f["code"] for f in identity["findings"]] == ["journal_check"]
    assert "Journal of Asthma" in identity["findings"][0]["message"]
    assert apply_identity(values, {"journal": True}, identity) == [] and values["journal"] == "Journal of Allergy"
    agreeing = resolve_identity({**values, "journal": "J Asthma"}, pdf_identity=None, client=FakeCrossref(by_doi={"10.1000/abc.123": ITEM}))
    assert not agreeing["findings"]
    unreported = resolve_identity({**values, "journal": "N/R"}, pdf_identity=None, client=FakeCrossref(by_doi={"10.1000/abc.123": ITEM}))
    assert not unreported["findings"]


REFERENCE = {"DOI": "10.1177/1745691617709589", "title": ["Mind the Hype: A Critical Evaluation and Prescriptive Agenda for Research on Mindfulness and Meditation"],
             "issued": {"date-parts": [[2018]]}, "container-title": ["Perspectives on Psychological Science"]}
OWN = {**ITEM, "DOI": "10.1016/j.sleep.2023.03.022",
       "title": ["Effects of mindfulness meditation and Acceptance and Commitment Therapy in patients with obstructive sleep apnea "
                 "with residual excessive sleepiness: A randomized controlled pilot study"]}
SLEEP = {"doi": "N/R", "paper_title": "Effects of mindfulness meditation and Acceptance and Commitment Therapy in patients with "
                                      "obstructive sleep apnea with residual excessive sleepiness: A randomized controlled pilot study",
         "publication_year": 2023}
MANUSCRIPT = {"metadata": {}, "pages": {1: "Effects of mindfulness meditation ... Max Muster", 2: "Methods",
                                        22: "References van Dam NT. doi: 10.1177/1745691617709589"}}


def test_a_pdf_doi_whose_crossref_title_is_another_paper_is_rejected():
    # The 2026-11-04 sleep-apnoea manuscript: the only DOI in the file was a reference on its last page.
    client = FakeCrossref(items=[OWN], by_doi={"10.1177/1745691617709589": REFERENCE})
    identity = resolve_identity(dict(SLEEP), pdf_identity=MANUSCRIPT, client=client)
    assert identity["doi"] == "10.1016/j.sleep.2023.03.022" and identity["doi_source"] == "crossref"
    assert identity["crossref"]["doi"] == "10.1016/j.sleep.2023.03.022"
    codes = [f["code"] for f in identity["findings"]]
    assert codes[0] == "doi_rejected_title_mismatch" and "doi_resolved_from_pdf" not in codes
    assert "10.1177/1745691617709589" in identity["findings"][0]["message"]


def test_a_rejected_pdf_doi_leaves_the_doi_unfilled_when_no_title_matches():
    client = FakeCrossref(items=[], by_doi={"10.1177/1745691617709589": REFERENCE})
    identity = resolve_identity(dict(SLEEP), pdf_identity=MANUSCRIPT, client=client)
    assert identity["doi"] is None and identity["crossref"] is None
    assert [f["code"] for f in identity["findings"]] == ["doi_rejected_title_mismatch"]


def test_a_pdf_doi_whose_crossref_title_lacks_only_the_subtitle_is_kept():
    # Spruill 2025: CrossRef omits ": Results of a Multicenter Randomized Controlled Trial".
    item = {**ITEM, "DOI": "10.1016/j.jacadv.2024.101530",
            "title": ["Brief Mindfulness-Based Cognitive Therapy in Women With Myocardial Infarction"]}
    values = {"doi": "N/R", "publication_year": 2025, "paper_title": "Brief Mindfulness-Based Cognitive Therapy in Women With "
              "Myocardial Infarction: Results of a Multicenter Randomized Controlled Trial"}
    identity = resolve_identity(values, pdf_identity={"metadata": {"Subject": "doi:10.1016/j.jacadv.2024.101530"}, "pages": {}},
                                client=FakeCrossref(by_doi={"10.1016/j.jacadv.2024.101530": item}))
    assert identity["doi"] == "10.1016/j.jacadv.2024.101530" and identity["doi_source"] == "pdf_metadata"


def test_without_crossref_a_doi_seen_only_on_a_late_page_is_not_taken():
    identity = resolve_identity(dict(SLEEP), pdf_identity=MANUSCRIPT, client=None)
    assert identity["doi"] is None and identity["findings"] == []
    front = {"metadata": {}, "pages": {1: "doi:10.1000/ABC.123", 22: "References 10.9999/other"}}
    assert resolve_identity(dict(SLEEP), pdf_identity=front, client=None)["doi"] == "10.1000/abc.123"
