"""Chronic condition vocabulary: parent categories and the subtypes that map to them.

The reviewer records the parent condition the same way across papers (J) and keeps
the stage, subtype or treatment in the details (K). The vocabulary lives here, as
data, so a new condition is a one-line change rather than a prompt edit; the output
contract maps known subtypes deterministically and flags anything it does not know.
"""
import re

VERSION = "condition-vocabulary-v1.3"

# The reviewer's own spellings from the reference workbook come first; the rest are
# the labels the participant prompt already preferred. INCLUDED parents are chronic
# physical conditions the review covers.
INCLUDED = (
    "Asthma", "COPD", "Chronic kidney disease", "Diabetes", "HIV", "IBD",
    "Multiple Sclerosis", "Parkinson's", "Rheumatoid arthritis", "CVD", "IBS",
    "Lupus erythematosus", "Alzheimer's", "PCOS", "POTS", "Endometriosis",
    "Epilepsy", "Psoriasis", "Long COVID", "Huntington's", "Dementia",
    # The reviewer's search list of included conditions (2026-10-27), not exhaustive.
    "Chronic fatigue syndrome", "Osteoarthritis", "Arthritis", "Cystic fibrosis", "Chronic hepatitis",
    "Interstitial lung disease", "Autoimmune disease", "Coeliac disease", "Cushing's syndrome",
    "Addison's disease", "Thyroid disease", "Sleep apnoea", "Osteoporosis", "GERD", "Liver disease",
    "Ankylosing spondylitis", "Sjögren's syndrome", "Motor neurone disease", "Sickle cell disease",
    "Post-treatment Lyme disease", "Tinnitus", "Chronic pancreatitis", "Chronic prostatitis", "Haemophilia",
    "Muscular dystrophy", "Myasthenia gravis", "Myositis", "Thalassaemia", "Scleroderma", "Chronic illness",
)

# Populations the review's inclusion/exclusion criteria (Inclusion_Exclusion.docx, 2026-10-27)
# exclude: cancer, chronic post-acute conditions, chronic pain, chronic psychiatric
# populations. They keep a label so J still names the sample; the status drives the
# eligibility decision. Long COVID, endometriosis and the neurological conditions are
# included (reviewer's answers of 2026-10-27).
EXCLUDED = (
    "Cancer", "Chronic pain", "Fibromyalgia", "Migraine", "Stroke", "Brain injury",
    "Transplant", "Depression", "Anxiety", "Schizophrenia", "Sleep disorder",
)

# Populations the reviewer admits on a condition ("Post MI is no unless they have CVD",
# 2026-10-27). The label alone decides nothing: the eligibility judgement reads the paper
# and says whether the sample has the chronic condition (a cardiac sample is labelled CVD
# in J; Post-MI is the label only for a sample defined by the past event alone).
CONDITIONAL = ("Post-MI",)

PARENTS = INCLUDED + CONDITIONAL + EXCLUDED

# Lower-case subtype, stage or synonym -> parent. Matching is whole-cell after trimming
# and dropping a trailing qualifier in parentheses.
SUBTYPES = {
    "kidney failure": "Chronic kidney disease", "chronic kidney failure": "Chronic kidney disease",
    "renal failure": "Chronic kidney disease", "chronic renal failure": "Chronic kidney disease",
    "end-stage renal disease": "Chronic kidney disease", "end stage renal disease": "Chronic kidney disease",
    "end-stage kidney disease": "Chronic kidney disease", "end stage kidney disease": "Chronic kidney disease",
    "esrd": "Chronic kidney disease", "eskd": "Chronic kidney disease", "ckd": "Chronic kidney disease",
    "haemodialysis": "Chronic kidney disease", "hemodialysis": "Chronic kidney disease", "dialysis": "Chronic kidney disease",
    "inflammatory bowel disease": "IBD", "crohn's disease": "IBD", "crohn disease": "IBD", "crohns disease": "IBD",
    "ulcerative colitis": "IBD",
    "parkinson's disease": "Parkinson's", "parkinson disease": "Parkinson's", "parkinsons disease": "Parkinson's",
    "parkinsons": "Parkinson's",
    "diabetes mellitus": "Diabetes", "type 1 diabetes": "Diabetes", "type 2 diabetes": "Diabetes",
    "type 1 diabetes mellitus": "Diabetes", "type 2 diabetes mellitus": "Diabetes", "t1dm": "Diabetes", "t2dm": "Diabetes",
    "chronic obstructive pulmonary disease": "COPD",
    "hiv/aids": "HIV", "hiv infection": "HIV", "aids": "HIV", "people living with hiv": "HIV",
    "ms": "Multiple Sclerosis", "multiple sclerosis": "Multiple Sclerosis",
    "ra": "Rheumatoid arthritis", "rheumatoid arthritis": "Rheumatoid arthritis",
    "cardiovascular disease": "CVD", "coronary heart disease": "CVD", "coronary artery disease": "CVD",
    "heart failure": "CVD", "ischaemic heart disease": "CVD", "ischemic heart disease": "CVD",
    "irritable bowel syndrome": "IBS",
    "systemic lupus erythematosus": "Lupus erythematosus", "lupus": "Lupus erythematosus", "sle": "Lupus erythematosus",
    "alzheimer's disease": "Alzheimer's", "alzheimer disease": "Alzheimer's",
    "long covid": "Long COVID", "long-covid": "Long COVID", "post-covid syndrome": "Long COVID",
    "post-covid-19 syndrome": "Long COVID", "post-covid-19 condition": "Long COVID", "post covid-19 condition": "Long COVID",
    "post-acute sequelae of sars-cov-2": "Long COVID", "post-acute sequelae of covid-19": "Long COVID", "pasc": "Long COVID",
    "huntington's disease": "Huntington's", "huntington disease": "Huntington's", "huntingtons disease": "Huntington's",
    "vascular dementia": "Dementia", "mild cognitive impairment": "Dementia", "mci": "Dementia",
    "acute coronary syndrome": "CVD", "heart disease": "CVD", "atrial fibrillation": "CVD", "arrhythmia": "CVD",
    "arrhythmias": "CVD", "cardiac arrhythmia": "CVD",
    "chronic bronchitis": "COPD", "myalgic encephalomyelitis": "Chronic fatigue syndrome", "me/cfs": "Chronic fatigue syndrome",
    "cfs": "Chronic fatigue syndrome", "chronic fatigue": "Chronic fatigue syndrome",
    "pulmonary fibrosis": "Interstitial lung disease", "idiopathic pulmonary fibrosis": "Interstitial lung disease",
    "celiac disease": "Coeliac disease", "coeliac": "Coeliac disease", "celiac": "Coeliac disease",
    "hypothyroidism": "Thyroid disease", "hyperthyroidism": "Thyroid disease", "hashimoto's thyroiditis": "Thyroid disease",
    "graves' disease": "Thyroid disease", "graves disease": "Thyroid disease",
    "sleep apnea": "Sleep apnoea", "obstructive sleep apnoea": "Sleep apnoea", "obstructive sleep apnea": "Sleep apnoea", "osa": "Sleep apnoea",
    "gastroesophageal reflux disease": "GERD", "gastro-oesophageal reflux disease": "GERD", "gord": "GERD",
    "cirrhosis": "Liver disease", "liver cirrhosis": "Liver disease", "chronic liver disease": "Liver disease",
    "nephrotic syndrome": "Chronic kidney disease",
    "amyotrophic lateral sclerosis": "Motor neurone disease", "als": "Motor neurone disease", "motor neuron disease": "Motor neurone disease",
    "mnd": "Motor neurone disease", "sickle cell anaemia": "Sickle cell disease", "sickle cell anemia": "Sickle cell disease",
    "sickle cell": "Sickle cell disease", "hemophilia": "Haemophilia", "thalassemia": "Thalassaemia",
    "systemic sclerosis": "Scleroderma", "sjogren's syndrome": "Sjögren's syndrome", "sjögren's": "Sjögren's syndrome",
    "sjogren's": "Sjögren's syndrome", "chronic disease": "Chronic illness", "chronic diseases": "Chronic illness",
    "chronic conditions": "Chronic illness", "chronic illnesses": "Chronic illness", "chronic physical illness": "Chronic illness",
    "mixed chronic conditions": "Chronic illness", "multiple chronic conditions": "Chronic illness",
    "osteoarthritis": "Osteoarthritis", "knee osteoarthritis": "Osteoarthritis", "psoriatic arthritis": "Arthritis",
    "cushing syndrome": "Cushing's syndrome", "cushing's disease": "Cushing's syndrome", "addison disease": "Addison's disease",
    "post-treatment lyme disease syndrome": "Post-treatment Lyme disease", "ptlds": "Post-treatment Lyme disease",
    "myocardial infarction": "Post-MI", "post-myocardial infarction": "Post-MI", "post myocardial infarction": "Post-MI", "post-mi": "Post-MI",
    "after myocardial infarction": "Post-MI", "myocardial infarction survivors": "Post-MI", "heart attack survivors": "Post-MI",
    "polycystic ovary syndrome": "PCOS", "postural orthostatic tachycardia syndrome": "POTS",
    "chronic low back pain": "Chronic pain", "chronic back pain": "Chronic pain", "low back pain": "Chronic pain",
    "chronic musculoskeletal pain": "Chronic pain", "chronic headache": "Migraine", "migraines": "Migraine",
    "post-stroke": "Stroke", "post stroke": "Stroke", "stroke survivors": "Stroke",
    "traumatic brain injury": "Brain injury", "tbi": "Brain injury", "acquired brain injury": "Brain injury",
    "kidney transplant": "Transplant", "organ transplant": "Transplant", "transplant recipients": "Transplant",
    "major depressive disorder": "Depression", "mdd": "Depression", "major depression": "Depression",
    "chronic depression": "Depression", "depressive disorder": "Depression",
    "generalized anxiety disorder": "Anxiety", "generalised anxiety disorder": "Anxiety", "gad": "Anxiety",
    "anxiety disorder": "Anxiety", "anxiety disorders": "Anxiety",
    "insomnia": "Sleep disorder", "chronic insomnia": "Sleep disorder", "insomnia disorder": "Sleep disorder",
    "sleep-wake disorder": "Sleep disorder", "sleep disorders": "Sleep disorder",
}

_PARENT_BY_LOWER = {parent.lower(): parent for parent in PARENTS}
_TRAILING_QUALIFIER = re.compile(r"\s*\([^()]*\)\s*$")
# A single tumour type is recorded under the parent Cancer; the tumour type belongs in the details.
_TUMOUR = re.compile(r"\b(cancer|carcinoma|sarcoma|lymphoma|leuka?emia|melanoma|myeloma|glioma|tumou?r|neoplasm|malignanc(?:y|ies))\b", re.IGNORECASE)
_TOP_LEVEL_COMMA = re.compile(r",(?![^()]*\))")


def canonical_condition(name):
    """Return the parent label for one condition name, or the name unchanged when unknown."""
    if not isinstance(name, str):
        return name
    key = _TRAILING_QUALIFIER.sub("", name.strip()).strip().lower()
    if key in SUBTYPES or key in _PARENT_BY_LOWER:
        return SUBTYPES.get(key) or _PARENT_BY_LOWER[key]
    if _TUMOUR.search(key):
        return "Cancer"
    return name.strip()


def is_listed(name):
    """Whether a condition name is one of the parent labels (after canonicalisation)."""
    return canonical_condition(name) in PARENTS


def status(name):
    """'included', 'conditional', 'excluded' or 'unlisted' for one condition name, per the review criteria."""
    parent = canonical_condition(name)
    if parent in INCLUDED:
        return "included"
    if parent in CONDITIONAL:
        return "conditional"
    return "excluded" if parent in EXCLUDED else "unlisted"


def canonical_conditions(cell):
    """The parent labels for a comma-separated cell, in order, each parent once."""
    return list(dict.fromkeys(canonical_condition(n) for n in split_conditions(cell)))


def split_conditions(cell):
    """Split a comma-separated condition cell into its names; commas inside parentheses do not split."""
    return [part.strip() for part in _TOP_LEVEL_COMMA.split(cell) if part.strip()]


def preferred_labels():
    """The parent labels as the prompt lists them: the review's conditions, then the recorded-but-excluded ones."""
    return "; ".join(INCLUDED) + ". Populations the review excludes or decides case by case, still named the same way when a paper studies them: " + "; ".join(EXCLUDED + CONDITIONAL)
