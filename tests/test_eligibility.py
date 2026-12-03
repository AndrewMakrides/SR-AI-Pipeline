"""The inclusion check: column I from the extracted cells and the review criteria, never from the PDF."""
import json
from copy import deepcopy

import pytest

from config import NEBIUS_API_PRICING
from pipeline import eligibility, eligibility_criteria as criteria
from pipeline.output_contract import review_flag_counts
from tests.test_excel_export import record as fictional_record

MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"
MET = {"verdict": "met", "fields": "H", "reason": ""}
ALL_MET = {"design": MET, "intervention": {**MET, "fields": "AD, AF"}, "population": {**MET, "fields": "J, K"},
           "majority": {**MET, "fields": "K, O, S"}}


def clean_record():
    """A sealed-record shape for a paper that passes every check: a diabetes MBSR trial in adults."""
    data = fictional_record()
    v = data["values"]
    v["study_characteristics"].update(study_design="Randomized controlled trial, two-arm, parallel",
                                      paper_title="Mindfulness for type 2 diabetes: a randomized trial", journal="Diabetes Care")
    v["participant_characteristics"].update(chronic_conditions="Diabetes",
        chronic_condition_details="Type 2 diabetes diagnosed at least 1 year; adults aged 18 to 70 years; HbA1c above 7%")
    v["meditation_group"]["mean_age_sd"] = "54.2 (9.8)"
    v["control_group"]["mean_age_sd"] = "53.1 (10.4)"
    v["comparator_group_1"]["mean_age_sd"] = "N/A"
    v["comparator_group_2"]["mean_age_sd"] = "N/A"
    v["meditation_intervention"].update(intervention_type="MBSR",
        intervention_description="Eight weekly 2.5-hour MBSR sessions: body scan, sitting meditation, mindful movement, home practice")
    v["control_condition"].update(intervention_type="Usual care", intervention_description="Usual diabetes care; no additional programme")
    v["other"]["notes"] = "Pilot, not powered for efficacy"
    data["identity"] = {"crossref": {"type": "journal-article", "container": "Diabetes Care"}}
    data["attempts"] = {"extraction": [], "routing": []}
    data["response_artifacts"] = {}
    return data


def with_cells(**cells):
    """A clean record with the given workbook cells changed (by column letter)."""
    data = clean_record()
    by_column = {f.column: f for f in eligibility.FIELD_CATALOG}
    for column, value in cells.items():
        field = by_column[column]
        data["values"][field.category][field.key] = value
    return data


def response(checks, *, status="completed"):
    return {"id": "resp_fixture", "status": status, "model": MODEL,
            "output": [{"type": "message", "status": "completed",
                        "content": [{"type": "output_text", "text": json.dumps(checks)}]}],
            "usage": {"input_tokens": 1500, "output_tokens": 120, "input_tokens_details": {"cached_tokens": 0},
                      "output_tokens_details": {"reasoning_tokens": 40}}}


class FakeClient:
    def __init__(self, checks=ALL_MET, *, raw=None, error=None):
        self.raw, self.error, self.calls = raw or response(checks), error, []
        self.responses = self

    def create(self, **request):
        self.calls.append(request)
        if self.error:
            raise self.error
        return self.raw


# ------------------------------------------------------------------ criteria

def test_criteria_keep_the_reviewer_document_verbatim_and_name_four_checks():
    assert criteria.INCLUSION_TEXT.startswith("The inclusion criteria for study design are randomized controlled trials")
    assert "volitional alteration of normal breathing patterns (e.g. breathwork, deep breathing, pranayama)" in criteria.EXCLUSION_TEXT
    assert criteria.CHECK_CODES == ("design", "intervention", "population", "majority")
    text = criteria.criteria_text()
    assert criteria.INCLUSION_TEXT in text and criteria.EXCLUSION_TEXT in text
    assert "3. population (Chronic physical condition)" in text
    assert criteria.check("majority")["name"] == "Majority rules"


# ------------------------------------------------------------------ code rules

def test_a_clean_adult_meditation_trial_raises_no_rule():
    assert eligibility.rule_findings(clean_record()) == []


@pytest.mark.parametrize("cells, check, fragment", [
    ({"J": "Fibromyalgia"}, "population", "excluded population, Fibromyalgia"),
    ({"J": "Breast cancer"}, "population", "excluded population, Cancer"),
    ({"J": "Major depressive disorder"}, "population", "excluded population, Depression"),
    ({"J": "Post-stroke"}, "population", "excluded population, Stroke"),
    ({"J": "Diabetes, Migraine"}, "majority", "mixed sample includes Migraine"),
    ({"J": "Hypertension"}, "population", "condition not on the review list, Hypertension"),
    ({"J": "Post-MI"}, "population", "conditional population, Post-MI"),
    ({"J": "N/R"}, "population", "no condition identified"),
    ({"AD": "Hatha yoga"}, "intervention", "movement-based practice as the intervention, Hatha yoga"),
    ({"AD": "Tai Chi"}, "intervention", "movement-based practice as the intervention, Tai Chi"),
    ({"AD": "Pranayama"}, "intervention", "breathing or chanting practice as the intervention, Pranayama"),
    ({"AD": "Breathwork"}, "intervention", "breathing or chanting practice as the intervention, Breathwork"),
    ({"AD": "Kirtan chanting"}, "intervention", "breathing or chanting practice as the intervention, Kirtan"),
    ({"AD": "N/R", "AF": "N/R"}, "intervention", "no meditation intervention described"),
    ({"O": "15.4 (1.2)"}, "majority", "mean age 15.4 outside 18 to 75"),
    ({"O": "15.4 ± 1.2 years"}, "majority", "mean age 15.4 outside 18 to 75"),
    ({"S": "IG 44.1 (9.0); CG 79.5 (4.2)"}, "majority", "mean age 79.5 outside 18 to 75"),
    ({"H": "Systematic review and meta-analysis"}, "design", "review or meta-analysis"),
    ({"H": "Single-case experimental design (N = 1)"}, "design", "single-case report"),
    ({"H": "Study protocol for a randomized trial"}, "design", "study protocol"),
])
def test_each_rule_names_its_check_and_the_cell_it_read(cells, check, fragment):
    found = eligibility.rule_findings(with_cells(**cells))
    hits = [f for f in found if f["check"] == check]
    assert hits and any(fragment in f["reason"] for f in hits), found
    assert all(f["fields"] for f in found)


@pytest.mark.parametrize("cells", [
    {"K": "Type 2 diabetes; adults aged 18 years and older"},
    {"K": "Diagnosed ≥ 5 years; eligible adults 18-75 years"},
    {"K": "Disease duration 2 to 10 years since diagnosis"},
    {"AF": "Mindful breathing: attention to the natural breath without changing it"},
    {"AF": "Weekly MBSR sessions with body scan, sitting meditation and gentle mindful movement"},
    {"O": "N/R", "S": "Not reported"},
    {"H": "Pre-post feasibility and acceptability study, single group"},
    {"H": "Non-randomised quasi-experimental trial"},
    {"J": "Diabetes, Prediabetes"},
    # aghaie: category counts are not means, and the first number of a range is never one.
    {"O": "Categorical only: 15-25 n=1; 26-35 n=17; 36-45 n=25 (no mean/SD)",
     "S": "Mean (SD) not reported; age given as categories: 15-25 n=3, 26-35 n=18, 36-45 n=23"},
    {"O": "Median 34 (IQR 28-41)"},
])
def test_missing_or_ordinary_detail_is_not_a_concern(cells):
    assert eligibility.rule_findings(with_cells(**cells)) == [], cells


def test_an_eligibility_rule_admitting_minors_is_not_a_concern_but_a_mean_age_under_18_is():
    # The reviewer flags age only when most participants are outside 18 to 75 (answer of 2026-10-27).
    assert eligibility.rule_findings(with_cells(K="HIV-positive women diagnosed >6 months, aged 15-45; no psychiatric illness")) == []
    assert eligibility.rule_findings(with_cells(K="Asthma; eligibility age ≥16 years")) == []
    with_mean = eligibility.rule_findings(with_cells(K="aged 15-45", O="16.1 (0.8)"))
    assert [r["reason"] for r in with_mean] == ["mean age 16.1 outside 18 to 75"]
    assert eligibility.decide(with_mean, {"status": "received", "checks": ALL_MET})["value"] == "Yes*"


def test_a_registry_record_type_that_is_not_an_article_is_a_design_concern():
    data = clean_record()
    data["identity"]["crossref"]["type"] = "posted-content"
    found = eligibility.rule_findings(data)
    assert found == [{"check": "design", "reason": "registry record type is preprint", "fields": "DOI record"}]
    assert eligibility.decide(found, {"status": "received", "checks": ALL_MET})["value"] == "Yes*"
    data["identity"] = {"crossref": None}
    assert eligibility.rule_findings(data) == []


def test_a_mixed_sample_reports_each_excluded_label_once():
    found = eligibility.rule_findings(with_cells(J="Crohn's disease, Ulcerative colitis, Chronic low back pain, Migraine"))
    assert [f["reason"] for f in found] == ["mixed sample includes Chronic pain, Migraine"]


# ------------------------------------------------------------------ the decision

def test_everything_met_is_yes_with_no_note_and_no_finding():
    decision = eligibility.decide([], {"status": "received", "checks": ALL_MET})
    assert decision == {"value": "Yes", "note": None, "concerns": [], "findings": []}


def test_a_rule_hit_is_yes_star_with_the_reviewer_style_note():
    rules = [{"check": "population", "reason": "excluded population, Fibromyalgia", "fields": "J"}]
    decision = eligibility.decide(rules, {"status": "received", "checks": ALL_MET})
    assert decision["value"] == "Yes*"
    assert decision["note"] == "Inclusion: excluded population, Fibromyalgia (J)."
    assert [f["code"] for f in decision["findings"]] == ["inclusion_population"]
    assert decision["findings"][0]["field"] == "meets_inclusion_criteria"


def test_the_model_concern_adds_its_own_check_and_the_note_keeps_two_reasons():
    rules = [{"check": "majority", "reason": "mixed sample includes Migraine", "fields": "J", "provisional": True},
             {"check": "majority", "reason": "mean age 16.2 outside 18 to 75", "fields": "O"}]
    checks = {**ALL_MET, "intervention": {"verdict": "possible_concern", "fields": "AF, AI",
                                           "reason": "CBT and exercise components not in control"}}
    decision = eligibility.decide(rules, {"status": "received", "checks": checks})
    assert decision["value"] == "Yes*"
    # One reason per check, the firmest first: the provisional mixed-sample rule yields to the mean age.
    assert decision["note"] == "Inclusion: mean age 16.2 outside 18 to 75 (O); CBT and exercise components not in control (AF, AI)."
    assert [f["code"] for f in decision["findings"]] == ["inclusion_majority", "inclusion_intervention"]
    assert decision["concerns"][-1]["source"] == "model" and len(decision["concerns"]) == 3


def test_a_rule_and_the_model_naming_the_same_concern_make_one_note():
    rules = [{"check": "intervention", "reason": "diaphragmatic breathing component named in the intervention type", "fields": "AD"}]
    checks = {**ALL_MET, "intervention": {"verdict": "possible_concern", "fields": "AD, AE, AF",
                                           "reason": "Programme includes diaphragmatic breathing, a volitional breathing alteration"}}
    decision = eligibility.decide(rules, {"status": "received", "checks": checks})
    assert decision["note"] == "Inclusion: diaphragmatic breathing component named in the intervention type (AD)."
    assert len(decision["concerns"]) == 2 and [f["code"] for f in decision["findings"]] == ["inclusion_intervention"]
    three = [{"check": c, "reason": c + " reason", "fields": "H"} for c in ("design", "population", "majority")]
    assert eligibility.decide(three, {"status": "received", "checks": ALL_MET})["note"] == "Inclusion: design reason (H); population reason (H); +1 more."


def test_cannot_tell_on_a_core_fact_is_a_concern_with_a_default_reason():
    checks = {**ALL_MET, "population": {"verdict": "cannot_tell", "fields": "J", "reason": ""}}
    decision = eligibility.decide([], {"status": "received", "checks": checks})
    assert decision["value"] == "Yes*" and decision["note"] == "Inclusion: chronic physical condition cannot tell (J)."


def test_without_the_judgement_the_rules_decide_and_the_gap_is_a_visible_flag():
    decision = eligibility.decide([], {"status": "not_performed"})
    assert decision["value"] == "Yes" and decision["note"] is None
    assert [f["code"] for f in decision["findings"]] == ["inclusion_judgement_not_performed"]
    failed = eligibility.decide([{"check": "design", "reason": "review or meta-analysis: review", "fields": "H"}], {"status": "failed"})
    assert failed["value"] == "Yes*" and [f["code"] for f in failed["findings"]] == ["inclusion_design", "inclusion_judgement_failed"]


def test_an_incomplete_record_is_yes_star_record_incomplete_and_never_judged():
    data = clean_record()
    data["values"].pop("meditation_intervention")
    assert eligibility.record_complete(data) is False
    client = FakeClient()
    block = eligibility.resolve(data, client=client)
    assert client.calls == []
    assert block["value"] == "Yes*" and block["note"] == "Inclusion: record incomplete."
    assert block["judgement"]["status"] == "not_performed" and block["judgement"]["reason"] == "record_incomplete"
    assert [f["code"] for f in block["findings"]] == ["inclusion_record", "inclusion_judgement_not_performed"]


# ------------------------------------------------------------------ the request and the call

def test_the_request_carries_the_cells_and_the_criteria_and_nothing_from_the_pdf():
    data = clean_record()
    data["values"]["comparator_condition"]["intervention_type"] = ["CBT", None]
    data["field_availability"]["other"]["notes"] = False
    request = eligibility.build_request(data)
    assert request["model"] == MODEL and request["temperature"] == 0.0 and request["reasoning"] == {"effort": "medium"}
    assert request["store"] is False and request["max_output_tokens"] == eligibility.MAX_OUTPUT_TOKENS
    schema = request["text"]["format"]
    assert schema["strict"] is True and schema["name"] == "eligibility_judgement"
    assert set(schema["schema"]["properties"]) == set(criteria.CHECK_CODES)
    assert schema["schema"]["additionalProperties"] is False
    system, user = (item["content"] for item in request["input"])
    assert criteria.INCLUSION_TEXT in system and criteria.EXCLUSION_TEXT in system
    assert "J Chronic Condition(s) (type) [participant_characteristics]: Diabetes" in user
    assert "AJ Type [comparator_condition]: CBT" in user
    assert "BT Notes [other]: (not extracted)" in user
    assert "DOI registry record (CrossRef): type journal-article, container Diabetes Care" in user
    assert "anchors" not in user.lower() and "markdown" not in user.lower()
    json.dumps(request)


def test_decode_accepts_only_one_completed_schema_valid_answer():
    assert eligibility.decode(response(ALL_MET))["majority"]["fields"] == "K, O, S"
    with pytest.raises(ValueError, match="not completed"):
        eligibility.decode(response(ALL_MET, status="incomplete"))
    with pytest.raises(ValueError, match="schema"):
        eligibility.decode(response({**ALL_MET, "design": {"verdict": "maybe", "fields": "H", "reason": ""}}))
    with pytest.raises(ValueError, match="schema"):
        eligibility.decode(response({k: v for k, v in ALL_MET.items() if k != "majority"}))
    refusal = response(ALL_MET)
    refusal["output"][0]["content"] = [{"type": "refusal", "refusal": "no"}]
    with pytest.raises(ValueError, match="refusal"):
        eligibility.decode(refusal)


def test_one_priced_call_and_its_artifacts_are_kept_under_the_paper_directory(tmp_path):
    data = clean_record()
    client = FakeClient({**ALL_MET, "intervention": {"verdict": "possible_concern", "fields": "AF",
                                                      "reason": "mindful movement may be exercise-based"}})
    block = eligibility.resolve(data, client=client, directory=tmp_path / "eligibility", pricing=NEBIUS_API_PRICING)
    assert len(client.calls) == 1 and client.calls[0]["text"]["format"]["name"] == "eligibility_judgement"
    assert block["value"] == "Yes*"
    assert block["note"] == "Inclusion: mindful movement may be exercise-based (AF)."
    assert block["judgement"]["status"] == "received" and block["judgement"]["checks"]["intervention"]["verdict"] == "possible_concern"
    attempts = block["judgement"]["attempts"]
    assert len(attempts) == 1 and attempts[0]["status"] == "received" and attempts[0]["cost_estimate"]["complete"]
    assert 0 < attempts[0]["estimated_cost_usd"] < 0.001
    names = {p.name for p in (tmp_path / "eligibility").iterdir()}
    assert {"request.json", "response-1.json", "attempts.json", "judgement.json"} <= names
    assert block["version"] == eligibility.VERSION and block["criteria_version"] == criteria.VERSION
    assert eligibility.current(block)


def test_a_transport_failure_or_unusable_answer_leaves_the_rules_in_charge(tmp_path):
    data = with_cells(J="Fibromyalgia")
    failing = FakeClient(error=RuntimeError("socket closed"))
    block = eligibility.resolve(data, client=failing, directory=tmp_path / "a", pricing=NEBIUS_API_PRICING)
    assert block["judgement"]["status"] == "failed" and block["value"] == "No"
    assert [f["code"] for f in block["findings"]] == ["inclusion_population", "inclusion_judgement_failed", "inclusion_no"]
    garbled = FakeClient(raw={**response(ALL_MET), "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}]})
    block = eligibility.resolve(data, client=garbled, directory=tmp_path / "b", pricing=NEBIUS_API_PRICING)
    assert block["judgement"]["status"] == "unusable" and block["value"] == "No"
    assert block["judgement"]["attempts"][0]["status"] == "received"


def test_offline_resolution_never_calls_and_says_so():
    block = eligibility.resolve(clean_record())
    assert block["judgement"] == {"status": "not_performed", "checks": None, "attempts": [], "reason": "no_client"}
    assert block["value"] == "Yes" and block["note"] is None
    assert [f["code"] for f in block["findings"]] == ["inclusion_judgement_not_performed"]
    with pytest.raises(ValueError, match="directory"):
        eligibility.resolve(clean_record(), client=FakeClient())


# ------------------------------------------------------------------ where it shows

def test_the_inclusion_line_follows_the_extracted_notes():
    block = {"note": "Inclusion: possible minors (K)."}
    assert eligibility.notes_with_inclusion("Pilot study", block) == "Pilot study. Inclusion: possible minors (K)."
    assert eligibility.notes_with_inclusion("Two sites; see methods.", block) == "Two sites; see methods. Inclusion: possible minors (K)."
    assert eligibility.notes_with_inclusion("None", block) == "Inclusion: possible minors (K)."
    assert eligibility.notes_with_inclusion(None, block) == "Inclusion: possible minors (K)."
    assert eligibility.notes_with_inclusion("Kept as is", {"note": None}) == "Kept as is"


def test_review_flag_counts_include_the_inclusion_findings():
    record = {"categories": [{"category": "other", "findings": [{"code": "group_total_mismatch"}]}],
              "eligibility": {"findings": [{"code": "inclusion_population"}, {"code": "inclusion_judgement_not_performed"}]}}
    assert review_flag_counts(record) == {"group_total_mismatch": 1, "inclusion_judgement_not_performed": 1, "inclusion_population": 1}


def test_the_replay_rechecks_sealed_records_without_re_extraction(tmp_path):
    from pipeline import batch_pipeline
    from pipeline.storage import file_hash
    from tests.test_portable_runtime import LocalParser, synthetic_source
    project, pdf, report, _ = synthetic_source.__wrapped__(tmp_path)
    directory = project / "batch"
    protocol = batch_pipeline.prepare_batch(directory, project_root=project, sources={file_hash(pdf): {"report_dir": str(report)}},
                                            parser=LocalParser())
    job = protocol["jobs"][0]
    sealed = {**batch_pipeline._pending_record(job, "finished"), **{k: v for k, v in clean_record().items()
              if k in {"values", "field_availability", "identity", "attempts", "response_artifacts"}}}
    sealed.update(run_id="fictional-recorded-run", status="extracted", workflow={**sealed["workflow"], "study_id": "0001"})
    sealed["values"]["other"]["notes"] = "Single centre"
    (directory / "checkpoints").mkdir(exist_ok=True)
    (directory / "checkpoints" / (job["id"] + ".started.json")).write_text("{}")
    target = directory / "records" / (job["id"] + ".json")
    batch_pipeline._seal(target, sealed)
    client = FakeClient({**ALL_MET, "majority": {"verdict": "possible_concern", "fields": "K", "reason": "adolescents may be a majority"}})
    result = batch_pipeline.eligibility_batch(directory, client=client)
    assert len(client.calls) == 1
    assert result["eligibility_replay"]["checked"] == [{"paper": job["paper"], "inclusion": "Yes*",
        "note": "Inclusion: adolescents may be a majority (K).", "judgement": "received"}]
    assert result["totals"]["inclusion"] == {"Yes": 0, "Yes*": 1, "No": 0, "pending": 0}
    resealed = batch_pipeline._sealed(target)
    assert resealed["workflow"]["meets_inclusion_criteria"] == "Yes*" and resealed["eligibility"]["value"] == "Yes*"
    assert resealed["values"]["other"]["notes"] == "Single centre"  # the extracted cell is never rewritten
    assert resealed["attempts"]["eligibility"][0]["status"] == "received" and resealed["cost"]["known_cost_usd"] > 0
    assert any(name.endswith("eligibility/response-1.json") for name in resealed["response_artifacts"])
    assert "inclusion_majority x1" in (directory / "report.md").read_text()
    offline = batch_pipeline.eligibility_batch(directory, force=True)
    assert offline["eligibility_replay"]["checked"] == result["eligibility_replay"]["checked"]
    again = batch_pipeline.eligibility_batch(directory, client=client)
    assert len(client.calls) == 1 and again["eligibility_replay"]["skipped"] == [job["paper"]]
    forced = batch_pipeline.eligibility_batch(directory, client=client, force=True)
    assert len(client.calls) == 2 and forced["eligibility_replay"]["checked"][0]["inclusion"] == "Yes*"
    with pytest.raises(ValueError, match="live"):
        batch_pipeline.eligibility_batch(directory, live=True, client=client)


# ------------------------------------------- provisional population rules and retractions (2026-10-27)

def test_an_unlisted_condition_alone_is_yes_and_the_model_verdict_decides():
    rules = eligibility.rule_findings(with_cells(J="Hypertension"))
    assert [r["reason"] for r in rules] == ["condition not on the review list, Hypertension"] and rules[0]["provisional"] is True
    assert eligibility.decide(rules, {"status": "received", "checks": ALL_MET})["value"] == "Yes"
    concern = {**ALL_MET, "population": {"verdict": "possible_concern", "fields": "J, K",
                                         "reason": "Chronic low back pain is a chronic pain population"}}
    decision = eligibility.decide(rules, {"status": "received", "checks": concern})
    assert decision["value"] == "Yes*" and decision["note"] == "Inclusion: Chronic low back pain is a chronic pain population (J, K)."


def test_a_post_event_sample_is_never_a_firm_no_on_its_label_alone():
    """The population verdict resolves whether the post-event sample has current cardiovascular disease."""
    rules = eligibility.rule_findings(with_cells(J="Post-MI"))
    assert [r["reason"] for r in rules] == ["conditional population, Post-MI"] and rules[0]["provisional"] is True
    assert "firm" not in rules[0]
    assert eligibility.decide(rules, {"status": "received", "checks": ALL_MET})["value"] == "Yes"
    concern = {**ALL_MET, "population": {"verdict": "possible_concern", "fields": "J, K",
                                         "reason": "Sample defined by a heart attack five years earlier with no current cardiovascular disease"}}
    decision = eligibility.decide(rules, {"status": "received", "checks": concern})
    assert decision["value"] == "Yes*" and decision["note"].startswith("Inclusion: Sample defined by a heart attack")
    # Without a judgement the provisional rule stands alone and does not decide.
    assert eligibility.decide(rules, None)["value"] == "Yes"
    assert "past heart attack without cardiovascular disease" in criteria.criteria_text()


def test_a_distress_selected_physical_sample_is_left_to_the_population_question():
    rules = eligibility.rule_findings(with_cells(J="IBD", K="Crohn's disease or ulcerative colitis; HADS anxiety or depression ≥ 11"))
    assert rules == []
    text = criteria.criteria_text()
    assert "selected for psychological distress" in text and "only thing defining the sample" in text
    # The reviewer criteria include comorbid populations.
    assert "comorbid populations are included" in text
    assert eligibility.rule_findings(with_cells(J="HIV", K="Comorbid chronic pain (at least 3 months) and clinical insomnia")) == []


def test_a_mixed_sample_is_a_concern_only_with_the_model_majority_verdict():
    rules = eligibility.rule_findings(with_cells(J="Diabetes, Migraine"))
    assert rules[0]["provisional"] is True
    assert eligibility.decide(rules, {"status": "received", "checks": ALL_MET})["value"] == "Yes"
    concern = {**ALL_MET, "majority": {"verdict": "cannot_tell", "fields": "J, K", "reason": "Share with migraine not reported"}}
    decision = eligibility.decide(rules, {"status": "received", "checks": concern})
    assert decision["value"] == "Yes*" and [f["code"] for f in decision["findings"]] == ["inclusion_majority"]
    # Excluded beside unlisted is a mixed sample too, not an excluded population.
    assert eligibility.rule_findings(with_cells(J="Hypertension, Migraine"))[0]["check"] == "majority"


def test_a_retracted_record_or_a_retraction_notice_is_a_design_concern():
    data = clean_record()
    data["identity"]["crossref"]["retracted"] = True
    assert [r["reason"] for r in eligibility.rule_findings(data)] == ["registry record marks the article retracted"]
    data["identity"]["crossref"]["retracted"] = False
    data["identity"]["crossref"]["update_type"] = "retraction"
    assert [r["reason"] for r in eligibility.rule_findings(data)] == ["registry record is a retraction notice"]
    data["identity"]["crossref"]["update_type"] = "correction"
    assert eligibility.rule_findings(data) == []


# ------------------------------------------------------- the reviewer's answers of 2026-10-27

def test_a_clear_exclusion_is_no_with_the_reason_in_notes():
    decision = eligibility.decide(eligibility.rule_findings(with_cells(J="Fibromyalgia")), {"status": "received", "checks": ALL_MET})
    assert decision["value"] == "No" and decision["note"] == "Inclusion: excluded population, Fibromyalgia (J)."
    assert [f["code"] for f in decision["findings"]] == ["inclusion_population", "inclusion_no"]
    design = eligibility.decide(eligibility.rule_findings(with_cells(H="Systematic review and meta-analysis")), {"status": "received", "checks": ALL_MET})
    assert design["value"] == "No"
    # The model's concern alone is never a No.
    concern = {**ALL_MET, "population": {"verdict": "possible_concern", "fields": "J, K", "reason": "Premanifest Huntington's gene carriers"}}
    assert eligibility.decide([], {"status": "received", "checks": concern})["value"] == "Yes*"


def test_a_firm_reason_leads_the_note_over_a_possible_concern():
    rules = [{"check": "population", "reason": "excluded population, Cancer", "fields": "J", "firm": True}]
    checks = {**ALL_MET, "intervention": {"verdict": "possible_concern", "fields": "AF", "reason": "Yoga postures take most of each session"}}
    decision = eligibility.decide(rules, {"status": "received", "checks": checks})
    assert decision["value"] == "No"
    assert decision["note"] == "Inclusion: excluded population, Cancer (J); Yoga postures take most of each session (AF)."


def test_a_breathing_or_movement_component_beside_meditation_does_not_exclude():
    # A component in the description is never a rule; in the type cell it is provisional (agland, 2026-10-27).
    assert eligibility.rule_findings(with_cells(AF="MBSR sessions with body scan, sitting meditation and diaphragmatic breathing")) == []
    rules = eligibility.rule_findings(with_cells(AD="Mindfulness meditation with diaphragmatic breathing"))
    assert rules == [{"check": "intervention", "reason": "diaphragmatic breathing component named in the intervention type",
                      "fields": "AD", "provisional": True}]
    assert eligibility.decide(rules, {"status": "received", "checks": ALL_MET})["value"] == "Yes"
    concern = {**ALL_MET, "intervention": {"verdict": "possible_concern", "fields": "AD, AF", "reason": "Breathing is the main practice"}}
    assert eligibility.decide(rules, {"status": "received", "checks": concern})["value"] == "Yes*"
    # The practice itself, with no meditation word, is a clear exclusion.
    yoga = eligibility.rule_findings(with_cells(AD="Yoga-based lifestyle programme"))
    assert yoga[0]["firm"] is True and eligibility.decide(yoga, {"status": "not_performed"})["value"] == "No"


def test_the_reviewer_answers_reach_the_model_and_the_vocabulary():
    text = criteria.criteria_text()
    assert "Long COVID is an included" in text and "non-English exclusion is ignored" in text and "two studies" in text
    from pipeline.condition_vocabulary import canonical_condition, status
    assert status("Long COVID") == "included" and status("Huntington's disease") == "included"
    assert status("Post-myocardial infarction") == "conditional" and canonical_condition("Heart failure") == "CVD"
    assert eligibility.rule_findings(with_cells(J="Long COVID")) == []
    # The reviewer's search list (2026-10-27): all included, none unlisted, and the model sees it as not exhaustive.
    for name in ("Chronic fatigue syndrome", "Myalgic encephalomyelitis", "Sleep apnea", "Cystic fibrosis", "Tinnitus",
                 "Sickle cell anaemia", "Atrial fibrillation", "Osteoarthritis", "Chronic pancreatitis", "Hashimoto's thyroiditis"):
        assert status(name) == "included", name
    assert status("Insomnia") == "excluded" and "not exhaustive" in text


def test_a_movement_word_naming_a_meditation_tradition_is_flagged_not_excluded():
    # Raja yoga meditation (Brahma Kumaris) is seated meditation; batch 3, 2026-11-04, was a firm No on the word
    # alone. Project lead, 2026-11-04: Yes* so a reviewer checks that meditation is the primary practice.
    rules = eligibility.rule_findings(with_cells(AD="Raja yoga meditation"))
    assert rules == [{"check": "intervention", "fields": "AD",
                      "reason": "yoga named with meditation; check meditation is the primary practice"}]
    assert eligibility.decide(rules, {"status": "received", "checks": ALL_MET})["value"] == "Yes*"
    assert eligibility.decide(rules, {"status": "not_performed"})["value"] == "Yes*"
    # A movement practice that is not followed by a meditation word still excludes.
    for cell in ("Hatha yoga", "Yoga-based lifestyle programme", "Kundalini yoga and breathing", "Tai chi"):
        assert eligibility.rule_findings(with_cells(AD=cell))[0]["firm"] is True, cell


def test_yoga_nidra_is_flagged_as_meditation_not_excluded_as_movement():
    # Yoga Nidra (iRest) is a guided meditation done lying still; batch-20261107-150papers had two firm Nos
    # on the word "yoga" alone ("Yoga Nidra"; "Chair yoga Nidra and meditation"). Project lead, 2026-11-07: Yes*.
    for cell in ("Yoga Nidra", "Yoga Nidra (iRest)", "Chair yoga Nidra and meditation", "yoga-nidra"):
        rules = eligibility.rule_findings(with_cells(AD=cell))
        assert rules == [{"check": "intervention", "fields": "AD",
                          "reason": "yoga named with meditation; check meditation is the primary practice"}], cell
        assert eligibility.decide(rules, {"status": "received", "checks": ALL_MET})["value"] == "Yes*", cell
    assert eligibility.rule_findings(with_cells(AD="iRest")) == []
    assert eligibility.rule_findings(with_cells(AD="Hatha yoga"))[0]["firm"] is True
