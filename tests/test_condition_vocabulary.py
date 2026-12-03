"""The chronic condition vocabulary maps subtypes to parent labels and flags unknown ones."""
from pipeline.condition_vocabulary import EXCLUDED, INCLUDED, PARENTS, canonical_condition, is_listed, preferred_labels, split_conditions, status
from tests.test_output_contract import process


def test_subtypes_and_spellings_map_to_the_reviewer_parent_label():
    for subtype in ("Kidney failure", "End-stage renal disease", "ESRD (on haemodialysis)", "Hemodialysis", "chronic kidney disease"):
        assert canonical_condition(subtype) == "Chronic kidney disease", subtype
    for subtype in ("Inflammatory bowel disease", "Crohn's disease", "Ulcerative colitis", "IBD"):
        assert canonical_condition(subtype) == "IBD", subtype
    assert canonical_condition("Parkinson's disease") == "Parkinson's"
    assert canonical_condition("Type 2 diabetes mellitus") == "Diabetes"
    assert canonical_condition("Chronic obstructive pulmonary disease") == "COPD"
    assert canonical_condition("Hypertension") == "Hypertension" and not is_listed("Hypertension")
    for tumour in ("Breast cancer", "Non-small cell lung cancer", "Hepatocellular carcinoma", "Hodgkin lymphoma", "acute myeloid leukaemia"):
        assert canonical_condition(tumour) == "Cancer", tumour
    assert split_conditions("Cancer (breast, colorectal), HIV") == ["Cancer (breast, colorectal)", "HIV"]
    assert is_listed("asthma") and canonical_condition("asthma") == "Asthma"
    assert split_conditions("HIV, Type 2 diabetes") == ["HIV", "Type 2 diabetes"]
    assert preferred_labels().startswith("Asthma; COPD; Chronic kidney disease") and len(PARENTS) == len(set(PARENTS))
    assert not set(INCLUDED) & set(EXCLUDED) and "Populations the review excludes" in preferred_labels()


def test_excluded_populations_keep_their_label_but_carry_the_excluded_status():
    """Inclusion_Exclusion.docx (2026-10-27): cancer, post-acute, chronic pain and psychiatric populations are out."""
    for name, parent in (("Breast cancer", "Cancer"), ("chronic low back pain", "Chronic pain"), ("Fibromyalgia", "Fibromyalgia"),
                         ("migraines", "Migraine"), ("post-stroke", "Stroke"), ("traumatic brain injury", "Brain injury"),
                         ("kidney transplant", "Transplant"), ("major depressive disorder", "Depression"),
                         ("generalized anxiety disorder", "Anxiety"), ("insomnia", "Sleep disorder")):
        assert canonical_condition(name) == parent and status(name) == "excluded", name
    assert status("ESRD") == "included" and status("Hypertension") == "unlisted"
    got = process("participant_characteristics", {"values": {"chronic_conditions": "Major depressive disorder"}})
    assert got["values"]["chronic_conditions"] == "Depression"
    codes = {i["code"] for i in got["issues"]}
    assert "chronic_condition_excluded" in codes and "chronic_condition_unlisted" not in codes
    assert "chronic_condition_excluded" not in {i["code"] for i in process("participant_characteristics", {"values": {"chronic_conditions": "HIV"}})["issues"]}


def test_contract_records_the_parent_label_and_flags_unlisted_conditions():
    got = process("participant_characteristics", {"values": {"chronic_conditions": "Kidney failure", "chronic_condition_details": "ESRD on haemodialysis"}})
    assert got["values"]["chronic_conditions"] == "Chronic kidney disease"
    codes = {i["code"] for i in got["issues"]}
    assert "chronic_condition_normalised" in codes and "chronic_condition_unlisted" not in codes
    got = process("participant_characteristics", {"values": {"chronic_conditions": "HIV, Hypertension"}})
    assert got["values"]["chronic_conditions"] == "HIV, Hypertension"
    assert "chronic_condition_unlisted" in {i["code"] for i in got["issues"]}
    assert "chronic_condition_normalised" not in {i["code"] for i in got["issues"]}
    got = process("participant_characteristics", {"values": {"chronic_conditions": "N/R"}})
    assert not {i["code"] for i in got["issues"]} & {"chronic_condition_unlisted", "chronic_condition_normalised"}
    # Two subtypes of one parent collapse to the parent once (ter Avest: Crohn disease and ulcerative colitis).
    got = process("participant_characteristics", {"values": {"chronic_conditions": "Crohn's disease, Ulcerative colitis"}})
    assert got["values"]["chronic_conditions"] == "IBD"
    got = process("participant_characteristics", {"values": {"chronic_conditions": "Cancer (breast, colorectal)"}})
    assert got["values"]["chronic_conditions"] == "Cancer" and "chronic_condition_unlisted" not in {i["code"] for i in got["issues"]}
    got = process("participant_characteristics", {"values": {"chronic_conditions": "None"}})
    assert "chronic_condition_unlisted" not in {i["code"] for i in got["issues"]}


def test_prompt_lists_the_vocabulary_parents():
    from prompts.participant_characteristics import PROMPT
    assert "Preferred condition labels (parent categories" in PROMPT.system_prompt
    assert "Chronic kidney disease" in PROMPT.system_prompt and "Kidney failure" not in PROMPT.system_prompt
