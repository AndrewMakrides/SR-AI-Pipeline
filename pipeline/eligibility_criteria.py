"""The review's inclusion and exclusion criteria, as data.

The reviewer's document (Inclusion_Exclusion.docx, Alex Makrides, 2026-10-27) is
kept verbatim here and split into the checks the eligibility step applies. A
change to the criteria is an edit to this file, the same way the condition
vocabulary works; the version below travels with every record the step writes.
The reviewer's recording rule for the field is separate: Yes when nothing points
to an exclusion, Yes* for any potential exclusion, No for a clear exclusion, each
with a very brief reason in Notes. The reviewer's answers of 2026-10-27 to the
pipeline's questions are kept in ANSWERS and shown to the model after the text.
"""

VERSION = "eligibility-criteria-v1.5"
SOURCE = "Inclusion_Exclusion.docx (Alex Makrides, 2026-10-27)"

INCLUSION_TEXT = (
    "The inclusion criteria for study design are randomized controlled trials, observational studies, "
    "cross-sectional studies, phenomenological studies (e.g. qualitative interviews), longitudinal cohort "
    "studies, mixed-methods studies, and feasibility and acceptability studies, and case series. Studies "
    "must include (1) practice, intervention, or training centered on mindfulness and/or meditation (e.g. "
    "sitting or walking meditation, mantra, MBSR, mindful eating) in (2) a population with a chronic "
    "physical health condition. Studies that explore the feasibility and acceptability of meditation "
    "and/or mindfulness in a population with chronic physical health conditions will also be included. "
    "Studies that include a combined intervention (i.e. mindfulness and other primary components) will be "
    "included if the effect of meditation can be isolated (i.e. a control group also receives the "
    "non-meditation primary components). Study populations that meet the rest of the inclusion criteria "
    "but include a minority of participants outside of the intended age range (18-75) will be included. "
    "Mixed study populations that include conditions that are being included and excluded (e.g. diabetes "
    "and prediabetes, arthritis and migraine) will be included if the population that meets inclusion "
    "criteria comprises a majority of the population. Interventions with multiple components can be "
    "included if meditation/mindfulness is a primary part of the intervention."
)

EXCLUSION_TEXT = (
    "The exclusion criteria for the types of studies include case studies/series/reports (N = 1), books, "
    "audio/video recordings, retraction, meta-analyses, reviews, commentaries, animal studies, magazines, "
    "news, correspondence, blogs, podcasts, editorials, poems, transcripts, non-English articles, "
    "dissertations, preprints, and conference abstracts. Studies examining cancer and chronic post-acute "
    "symptom populations (e.g. post injury disability, post stroke, brain injury, transplant, surgery) will "
    "be excluded. Studies with chronic pain populations (including fibromyalgia, migraine, et cetera) will "
    "also be excluded. Studies examining chronic psychiatric populations (e.g. chronic depression, anxiety, "
    "schizophrenia, sleep-wake disorders) will be excluded. Studies including populations with chronic "
    "physical health conditions that do not comprise a majority of the total study population will be "
    "excluded. Cross-sectional studies that do not investigate meditation practice as a primary purpose or "
    "measure in the study will be excluded. Studies that do not include meditation and/or mindfulness as "
    "the primary component (i.e. where meditation or mindfulness is listed as one of several aspects of a "
    "multidimensional practice) will be excluded if the non-meditation components are not controlled for. "
    "Studies will be excluded that are primarily based on movement or exercise (e.g. postural yoga, Tai "
    "Chi, Qi Gong) will be excluded. Studies that include practices or interventions involving out-loud "
    "chanting or the volitional alteration of normal breathing patterns (e.g. breathwork, deep breathing, "
    "pranayama) will also be excluded."
)

# The conditions the reviewer's search string named (same document, 2026-10-27): all included, not exhaustive.
SEARCH_CONDITIONS = (
    "chronic illness, disease or condition", "chronic bronchitis", "chronic fatigue syndrome", "myalgic encephalomyelitis",
    "diabetes", "Parkinson's", "Alzheimer's", "neurodegenerative disease", "Huntington's", "dementia", "asthma", "arthritis",
    "epilepsy", "cystic fibrosis", "irritable bowel syndrome", "inflammatory bowel disease", "Crohn's", "colitis",
    "multiple sclerosis", "HIV", "chronic hepatitis", "pulmonary disease", "COPD", "interstitial lung disease",
    "pulmonary fibrosis", "kidney disease", "renal disease", "dialysis", "end-stage renal disease", "autoimmune disease",
    "arrhythmia", "coeliac disease", "heart disease", "heart failure", "Cushing's syndrome", "Addison's disease",
    "atrial fibrillation", "hypothyroidism", "Hashimoto's", "hyperthyroidism", "Graves' disease", "sleep apnoea",
    "osteoporosis", "gastroesophageal reflux disease", "liver disease", "lupus", "psoriasis", "ankylosing spondylitis",
    "Sjögren's", "endometriosis", "motor neurone disease", "amyotrophic lateral sclerosis", "sickle cell disease",
    "long COVID", "post-acute COVID", "post-treatment Lyme disease", "postural orthostatic tachycardia syndrome",
    "tinnitus", "cirrhosis", "nephrotic syndrome", "chronic pancreatitis", "polycystic ovary syndrome",
    "chronic prostatitis", "haemophilia", "muscular dystrophy", "myasthenia gravis", "myositis", "thalassaemia", "scleroderma",
)

# The reviewer's answers (Google Doc "Inclusion/Exclusion Questions for Alex", 2026-10-27) that
# refine the document; the model sees them after the two paragraphs.
ANSWERS = (
    "A small breathing or relaxation component beside meditation does not exclude a study; a study is "
    "excluded only when breathing, relaxation, movement or another excluded practice is the primary practice.",
    "A clear exclusion is recorded as No with the reason in Notes; a possible concern is Yes*.",
    "Long COVID is an included chronic physical condition. A sample defined by a past heart attack "
    "(post-MI) is excluded unless the population has cardiovascular disease. Premanifest Huntington's "
    "disease (gene carriers without symptoms) is excluded.",
    "A physical-condition sample selected for psychological distress or symptoms (an anxiety or depression "
    "score above a cut-off, psychological burden) is a physical-condition population; the psychiatric "
    "exclusion applies only when a psychiatric condition is the only thing defining the population. "
    "Comorbid populations are included.",
    "Endometriosis is included. Alzheimer's disease and other neurological conditions are included.",
    "Age is a concern only when most participants are outside 18 to 75; an eligibility rule that merely "
    "admits younger or older participants is not.",
    "An article reporting two studies where only one meets the criteria is Yes; Notes names the extracted "
    "study and only that study is extracted.",
    "The non-English exclusion is ignored: every article was vetted for language before screening.",
    "The review's search named these included conditions, and the list is not exhaustive (other chronic physical "
    "conditions may still be included): " + ", ".join(SEARCH_CONDITIONS) + ".",
)

# The checks the step applies, in the order the Notes line reports them. ``question`` is
# what the model judges from the extracted cells; ``rule`` is what the code checks first.
CHECKS = (
    {"code": "design", "name": "Study type",
     "question": "Is the paper an empirical study rather than an excluded publication type (single-case report, "
                 "review, meta-analysis, commentary, editorial, correspondence, dissertation, preprint, conference "
                 "abstract, animal study, retraction)? Any interventional or observational design is met, randomized "
                 "or not (the included list names randomized controlled trials, observational, cross-sectional, "
                 "qualitative or phenomenological, longitudinal cohort, mixed-methods, feasibility or acceptability "
                 "studies and case series, and is not exhaustive). The one design concern is a cross-sectional study "
                 "in which meditation practice is not a primary purpose or measure. Language is not a concern. An "
                 "article with two studies of which one was extracted is met.",
     "rule": "Design words in H that name an excluded type, or a retracted record (No); a registry record type that "
             "is not a journal article (Yes*)."},
    {"code": "intervention", "name": "Meditation-centred intervention",
     "question": "Is meditation or mindfulness the practice the intervention centres on? Decide in this order: "
                 "(1) if meditation or mindfulness is the intervention, or a primary part of a multi-component "
                 "programme, the check is met and the control arm does not matter. Meditation is primary when the "
                 "programme's type or name is a meditation or mindfulness programme, when most of the named practices "
                 "are meditation or mindfulness practices (sitting or walking meditation, body scan, breath awareness, "
                 "mantra, guided meditation recordings count), or when the home practice is meditation; a "
                 "stress-management or lifestyle label does not change that, and relaxation, breathing or education "
                 "components alongside do not make meditation secondary; "
                 "(2) only when meditation is a secondary element of a programme built around something else does "
                 "the control arm decide: met if the control arm also receives the non-meditation components, a "
                 "concern if it does not. A programme whose primary practice is movement or exercise (postural yoga, "
                 "Tai Chi, Qi Gong), out-loud chanting, or volitional alteration of breathing (breathwork, deep "
                 "breathing, pranayama) is a concern; a small breathing, relaxation or movement component beside "
                 "meditation is not.",
     "rule": "A movement, breathing or chanting practice named as the intervention type in AD: the practice itself "
             "(No), or a component beside a meditation practice when this judgement backs it up."},
    {"code": "population", "name": "Chronic physical condition",
     "question": "Does the sample have a chronic physical health condition that is not cancer, a chronic "
                 "post-acute condition (post-injury disability, post-stroke, brain injury, transplant, surgery), "
                 "chronic pain (including fibromyalgia and migraine) or a chronic psychiatric condition "
                 "(depression, anxiety, schizophrenia, sleep-wake disorders)? A physical-condition sample selected for "
                 "psychological distress or symptoms (an anxiety or depression score above a cut-off, psychological "
                 "burden) is still a physical-condition population; the psychiatric exclusion applies only when a "
                 "psychiatric condition is the only thing defining the sample. Likewise a comorbid condition from an "
                 "excluded class (chronic pain, depression, insomnia) recorded beside the chronic physical condition "
                 "does not exclude the sample, even when it was an eligibility requirement: comorbid populations are "
                 "included. Neurological conditions (Alzheimer's, "
                 "dementia, Parkinson's, multiple sclerosis, epilepsy, Huntington's) and Long COVID are included; a "
                 "sample defined by a past heart attack without cardiovascular disease, or by premanifest "
                 "Huntington's gene carriage, is a concern. A chronic physical condition the review's list does not "
                 "name is met when it is not one of the excluded classes.",
     "rule": "The condition vocabulary's status for J: the whole sample in an excluded class (No). A conditional class "
             "(a sample defined by a past heart attack) and a condition not on the review's list are left to this "
             "judgement; the unlisted condition is flagged for the vocabulary separately."},
    {"code": "majority", "name": "Majority rules",
     "question": "Do most participants have the qualifying condition, and are most within 18 to 75 years of age? "
                 "A minority outside the range, or a minority with an excluded condition, is fine.",
     "rule": "A mean age below 18 or above 75 in any group; a sample mixing included and excluded conditions when "
             "this judgement backs it up. An eligibility rule merely admitting participants outside the range is not "
             "a concern."},
)

CHECK_CODES = tuple(check["code"] for check in CHECKS)


def check(code):
    """The check dict for one code."""
    for item in CHECKS:
        if item["code"] == code:
            return item
    raise KeyError(code)


def criteria_text():
    """The reviewer's criteria as the model sees them: both paragraphs verbatim, then the checks."""
    lines = ["Inclusion criteria (verbatim): " + INCLUSION_TEXT, "",
             "Exclusion criteria (verbatim): " + EXCLUSION_TEXT, "",
             "The reviewer's clarifications (2026-10-27), which refine the two paragraphs above:"]
    lines += [f"- {answer}" for answer in ANSWERS]
    lines += ["", "The four checks to answer, each from the extracted cells only:"]
    for number, item in enumerate(CHECKS, 1):
        lines.append(f"{number}. {item['code']} ({item['name']}): {item['question']}")
    return "\n".join(lines)
