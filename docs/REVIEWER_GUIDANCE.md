# Reviewer guidance

*Status: current reference for the released code.*

## Reviewing a row

Open the batch workbook alongside the paper. **Sheet1** holds the extracted answers. **Run status** tells you which fields were available, which checks raised a flag, and what went wrong if a paper was incomplete. The master workbook adds the source batch, duplicate status and review status. Pipeline rows are marked “Pipeline: not reviewed”.

| In the workbook | How to read it |
|---|---|
| `N/R` | The extractor recorded that the paper did not report the information. |
| `N/A` | The field does not apply, such as a second comparator in a two-arm study. |
| Blank | Check **Run status** to distinguish a permitted empty answer from a field that failed extraction. |
| Present = Yes | The extractor found an assessment after baseline. The paper may report the results elsewhere. |
| `IG` or `CG` | The meditation or control group. Check the named arms when a paper compares two active programmes or has additional groups. |

For the meaning of a specific column, use its `interpretation_detail` in the reviewer catalog. The shared conventions R1–R6 cover sources, populations, measures, findings, interventions and missing information. [Field catalog glossary](../schemas/v2/README.md#field-catalog-glossary) · [R1–R6](../PROJECT_PLAN.md#recording-conventions)

### When to open the paper

A code check can catch a count that fails to add up. It takes a reader to tell whether that count describes the right study arm, population or visit.

- **Numbers and findings.** Check denominators, signs, confidence intervals, and whether a result belongs to baseline or follow-up. Compare narrative answers with the authors’ meaning.
- **Review flags.** For `group_total_mismatch`, check whether the group counts and total refer to the same sample. For `source_doi_mismatch` or `source_not_article`, verify that the PDF is the intended article. An `unresolved_category` means the section returned no usable answer. [Output checks](OUTPUT_REVIEW_CONTRACT.md) · [Batch recovery](BATCH_EXTRACTION.md#what-happens-when-a-paper-fails)
- **Rows from another extraction host.** Column BU (**Extracted by**) identifies the requested model and endpoint for a custom run. Compare its pilot answers with the PDF before applying the study’s model-specific findings to that batch. [Host setup](../README.md#choose-an-extraction-host)
- **Qwen rows.** The review found omitted secondary measures, missing journal names or years, and unsupported statements about blinding, adherence and adverse events. Also check visit labels and whether an author had a role in the programme. The same field definitions apply to the earlier DeepSeek rows.

## The inclusion check (columns I and BT)

After extraction, the pipeline checks study design, whether meditation was central to the intervention, whether the sample had a qualifying chronic physical condition, and whether the required majority qualified. Column I shows **Yes** when the checks raise no concern, **Yes\*** when a concern needs review, and **No** only when a code rule identifies a clear exclusion. A concern raised by the model alone gives Yes\*. Read the reason in Notes (BT) and check it against the paper. [Criteria and reviewer answers](../pipeline/eligibility_criteria.py)

If Run status shows a missing, failed, unusable or interrupted inclusion judgement, the decision rests on the code checks alone. An accompanying `inclusion_record` flag means a core section was empty and column I reads Yes\*. [How the decision is made](../pipeline/eligibility.py)

## Cells filled by Claude (2026-11-15 to 2026-11-18)

The private recovery workbook marks Claude’s additions in yellow. **Claude assistance** names the affected cells and what to check. A whole-paper extraction has the review status “Claude-assisted: not reviewed”, including its inclusion judgement. Rows with only a few additions usually retain their original extractor label. When a published paper replaces its preprint, keep the published row and count the study once. These entries still awaited reviewer verification on 1 December 2026. [Claude’s method and source notes](CLAUDE_ASSISTANCE.md)

## Fictional answer examples

The prompts include examples to illustrate how to record ages, study arms, outcome statistics and attrition. For instance, `48.6 (9.2)` illustrates a reported mean age and standard deviation. [Examples by extraction section](../prompts/reviewer_examples.py)

## Decision history

The dated tables preserve the reviewers’ decisions and later revisions. Use the reviewer catalog for the rule applied in the released code.

<details>
<summary>Workbook feedback, inclusion decisions and revisions</summary>

### Rules and source coverage


The first round, implemented on 2026-10-23 from the private `Feedback/reviewer_dataset.xlsm` (27 commented cells, 32 individual comments) and `Feedback/New rules.docx`. It changed extraction guidance and reviewer presentation; it made no new model or Jev calls and rewrote no earlier results.

At the time the project lead's instruction deferred both Study ID and DOI. Study ID is still the filename only. The DOI deferral ended on 2026-10-25.

| Rule | Workbook comments | Implemented behavior |
|---|---|---|
| Study ID and DOI | A2; F3 | Study ID: filename only. DOI: since 2026-10-25 a missing DOI is taken from the PDF metadata or text, then CrossRef (`pipeline/study_identity.py`), and conflicts are flagged. |
| Concise clinical population | J8, J12, K3 | Names only in Type; clinically defining qualifiers in Details. No age/language/checklist dump or mandatory reproduction of full criteria in notes. |
| Compact counts and ages | M3; O3, O8 | Keep meaningful group/population/timepoint labels without recruitment-flow narratives. Mean (SD) when available; preserve labeled alternatives when it is not. (Round 2, 2026-11-02: the age cell is Mean (SD) and nothing else.) |
| Canonical programme names | AD3, AD4, AD6, AD8 and its reply | Short consistent names. MBSR stays MBSR when adapted; describe adaptations elsewhere. Do not infer a standard programme from unsupported content. |
| Separate dose and content | AE3; AH3 and its reply | Prescribed session/home-practice quantities in Dose; content in Description; attendance in Adherence. Non-intervention control dose is N/A. |
| Readable comparator type | AJ3, AJ11 | Reviewer JSON and Excel show plain names or N/A; internal ordered types, source arms and gate associations remain intact. |
| Baseline summary | AO3; AP3 and its reply; BT3 | Bare type list excluding gender; short baseline differences/population/generalizability summary, without copied tables (quantified with percentages and means since 2026-10-25). |
| Instruments and timepoints | AR3, AS3, AT3 | Type names only, instrument abbreviations allowed. Details name constructs and reported item/scoring information. Short timepoint labels retain their correct reference point. (2026-11-02: full instrument name with the acronym in parentheses.) |
| Results | AU3, AV3 | Label numerical estimates by their actual statistic; keep every reported effect size and, since 2026-10-24, the group means (SD) and the p-value as reported; omit test statistics. Key results are qualitative construct-based statements with instrument names. (The 2026-10-24 rule gave the 95% CI only when the paper had no p-value; round 2 on 2026-11-02 reversed that, and the CI is kept beside the p-value.) |
| Adherence and attrition | BP3 and its reply; BQ3 and its reply; BR3 | Retain design-based attendance criteria without asserting compliance. Concise adherence methods/results and outcome relationships; source-supported attrition n/N, timepoint and reasons. |

The same conventions apply across the parallel biological, neural and phenomenological fields. Instrument constructs, scoring and timings are included only when supported. Qualitative findings remain themes; numbers are not fabricated to fit a template. Null, mixed, negative and conflicting findings remain visible. Timepoint labels and instrument names can contain digits even though Key results omit numerical statistics.

### Reviewer feedback of 2026-10-24 to 2026-10-27

Six workbook comments on the 5-paper delivery, then the return feedback and the reviewer's answers. They went into the catalog and shared prompt rules (`full-schema-v2.11`).

| Rule | Where | Effect |
|---|---|---|
| Presence means measured after baseline | all four Present fields; R3 | Yes when Methods describe the measure at any post-baseline timepoint, results or not (results missing or published elsewhere are N/R). Baseline-only or no measure is No, and No makes type, details, timepoints, outcomes and key results N/A; baseline-only clinical measures are listed under Baseline/Moderator characteristics. The 2026-10-23 "reported in a separate publication = No" exception is withdrawn. A paper with no such measure is No, never null. |
| Effect sizes stay | Outcomes (AU, BA, neural, qualitative) | Every reported effect size is kept, labelled. The 2026-10-24 return feedback restored the group means (SD) and p-values beside them (limit raised to 200 words; AU is 250 since 2026-11-02). |
| Conflict of interest only | Risk of bias (BS) | "No" when none is declared; otherwise the declared conflict in one clause. Neutral funders are not listed. |
| Female N inference | Female (N) in every group | Python rounds a group percentage to the nearest whole number; "all participants were women" is percentage 100 of the group N. |
| Construct first | Details (AS, AY, neural, qualitative) | One entry per instrument: "Instrument: measures <construct>; items; scoring". |
| One sample stage for N | Total (N) and every group N | Total N and the group Ns describe the one stage the baseline characteristics table reports (randomised or analysed, whichever it gives), so the group Ns sum to the total; other stages go to N at each timepoint. The validator and output contract flag `group_total_mismatch` for review when they do not add up. |
| Own-measure administration | Psychological Present, Timepoints, Outcomes, Key results | Baseline questionnaire items (general health, coping, sleep, exercise) are baseline characteristics even when the questionnaire is given again, and Presence Yes needs a named instrument or construct after baseline (tie-break added 2026-10-25 after a reasoning runaway); timepoints come from this category's own schedule; satisfaction ratings and interview themes go to Phenomenological assessment (added 2026-10-24 after the second batch). |
| Significance in words, p-values and means | Outcomes and Key results (AU, AV, BA, BB, neural) | Every result gives the group means (SD) where reported, the p-value as reported and ends with the paper's verdict, "significant", "not significant" or "significance not reported", naming the comparison (between-group or within-group); subscale and timepoint claims follow what the paper tested; an untested comparison is the authors' interpretation. The output contract flags `outcome_missing_significance` on a numerical Outcomes result with no verdict (reviewer return feedback, 2026-10-24: AU4, BA5). |
| One term per control type | Control condition Type (AG), comparator Type (AJ) | The reviewers' AG list (golden_reviewed_v1, 2026-10-30): TAU, Enhanced TAU, Wait-listed, Educational control, Active/attention control, Health Enhancement Program (HEP), Brief mindfulness training, Mind-wandering, N/A, N/R. The output contract maps usual/routine/standard care and treatment as usual to "TAU" and every wait-list variant to "Wait-listed" (`condition_type_normalised`); `pipeline/reviewer_conventions.py` maps the other plain synonyms and flags a term off the list (`control_type_off_list`). Whether a control is enhanced or educational is a judgement left to the model and reviewer. The paper's own wording goes in Description (2026-10-24: AG5; terms updated 2026-10-30). |
| Programme stake only | Risk of bias (BS) | A conflict is a financial stake in the programme itself; unrelated pharma honoraria or advisory roles and free programme access for the trial are not conflicts; when they are the only interests declared, or none are declared, the answer is "No"; no statement at all is N/R (reviewer answers, 2026-10-25). |
| Inclusion check | Meets criteria for inclusion (I) and Notes (BT) | See [the inclusion check](#the-inclusion-check-columns-i-and-bt). Each flagged check is a review flag (`inclusion_design`, `inclusion_intervention`, `inclusion_population`, `inclusion_majority`) (reviewer rule 2026-10-25; criteria and answers 2026-10-27). |
| Parent condition category | Chronic condition type (J) and details (K) | Type names the parent category the same way across papers, from the condition vocabulary in `pipeline/condition_vocabulary.py` (Chronic kidney disease, IBD, Parkinson's, Diabetes, COPD and the other listed parents); subtype, stage and treatment go in details with subtype percentages. The output contract maps known subtypes to the parent (`chronic_condition_normalised`), flags a condition it does not know (`chronic_condition_unlisted`) so the vocabulary grows as data, and flags a population the review excludes (`chronic_condition_excluded`: cancer, post-acute, chronic pain, psychiatric, per Inclusion_Exclusion.docx 2026-10-27) while keeping the label in J (reviewer comment J10, 2026-10-25; generalised 2026-10-25; exclusion classes 2026-10-27). |
| Quantified baseline summary | Baseline characteristics (AP) | Percentages beside mostly/predominantly, mean (SD) of a marking trait such as BMI, subtype percentages and the numbers behind reported between-group differences; limit 80 words; no test statistics (reviewer comment AP12, 2026-10-25). |
| Baseline table settles N | Total N (L), group N (N, R, V, Z) | Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the stage is settled and other stages go to N at each timepoint (tie-break added 2026-10-25 after a reasoning runaway). |
| Named source is not a method | Qualitative Present, Type, Details, Timepoints | A named data source alone (observations, field notes, session recordings) with no collection procedure or analysis described is a bare mention: Present may be Yes, Type, Details and Timepoints stay N/R (reviewer answer 3, generalised 2026-10-25). |
| IG and CG | Attrition (BR), N at each timepoint (M) | Arms are IG and CG; a third arm takes its short programme name; never G1/G2 (reviewer comment BR8, 2026-10-25). |
| Untested and conflicting verdicts | Outcomes (AU, BA, neural) | An untested comparison is reported as the authors' interpretation "not tested statistically"; when the authors' verdict disagrees with their statistic, both are given and the conflict noted (reviewer answers 4 and 5, 2026-10-25). |
| Comma lists | Type fields and characteristics lists | Comma-separated names, never "and" or semicolons; the output contract normalises separators and flags a top-level "and" for review. |

### Second-batch review (2026-10-30 to 2026-11-02)

Source: the reviewed workbooks (`golden_reviewed_v1.xlsx`, then `golden_reviewed_v2.xlsx` with the comments applied) and one reviewer’s “Notes for model changes”. Code: `reviewer-conventions-v2`, `study-identity-v1.4`. Prompts: `full-schema-v2.22` / `comparator-arm-handoff-v1.22`, `recording-rules-v1.3`, `golden-length-v3`, Jev clauses `jev-v2.2` to `jev-v2.4` (2026-11-02). Benchmark `golden-reviewed-v4` (2026-11-03). The reviewers' dropdown lists live in `pipeline/reviewer_vocabulary.py`, shared by the prompts and the code.

| Rule | Columns | Where |
|---|---|---|
| Control types from the reviewers' list | AG, AJ | Output contract + `reviewer_conventions` (above) |
| Countries as USA and UK | G | `reviewer_conventions` |
| Study design uses the dropdown terms ("Qualitative", not "qualitative study"; analyst/assessor-blinded is Single-blinded) | H | `reviewer_conventions` maps synonyms, flags others (`design_term_off_list`) |
| "Focus group", not "focus group discussion" | BJ | `reviewer_conventions` maps, flags off-list terms (`qualitative_type_off_list`) |
| Only included chronic conditions in J; comorbidities in K | J, K | Prompt rule; code removes an excluded condition from J when K already describes it (`comorbidity_moved_to_details`), otherwise flags (`condition_not_included_in_type`) |
| Uncontrolled study: every control column N/A | R-U, AG-AI | Code turns N/R into N/A; a filled column is flagged (`uncontrolled_control_not_na`) |
| Check the sign of reported results | Outcomes | Flag when an estimate lies outside its own CI (`estimate_outside_ci`) |
| Year and journal must not be N/R when the DOI resolves | C, E | `study_identity` fills an N/R year or journal from CrossRef |
| A minimally adapted common programme takes the common name (MBCT-Brief is MBCT); a coined name the authors use stays as written (eMBI, e-SMART/EST); a descriptively named programme is Full name (ACRONYM) (answer 3, 2026-11-02) | AD, AJ | Prompt rule; code maps adapted MBSR/MBCT names |
| Prospective for any interventional study that enrols and follows participants; Longitudinal only for an observational cohort; never both (answer 2) | H | Prompt rule; Golden v3 applies it to every row |
| Journal name in full as printed, never an abbreviation (answer 4) | E | Prompt rule; Golden v3 |
| Enhanced TAU = usual care plus a one-off session or materials; Educational control = education is the main activity of the arm across the programme (answer 5) | AG | Prompt rule; Golden v3 applies the revised distinction |
| Patient-reported questionnaires are psychological; clinician-rated or performance-based clinical scales (mMRC, NYHA class, 6MWT, grip strength, EDSS) are biological (answer 1) | AQ, AR, AW, AX | Prompt rule; Jev clauses `jev-v2.4` (psychological) and `jev-v2.3` (biological) |
| A defined term (responders) is defined once, in the Outcomes cell or in Notes (answer 6) | AU, BA, BG | Prompt rule |
| A qualitatively analysed feedback survey is a qualitative method, listed beside the interviews (answer 7) | BJ | Prompt rule; `Mixed-methods feedback survey` added to the BJ vocabulary |
| Meditation arm used as the control is reported once | R-U | Prompt rule; code clears a control group identical to the meditation group (`control_group_repeats_meditation_group`); Control condition still names it |

Prompt rules added from 2026-11-02 (field catalog, one definition per field). The later rounds each name the check they followed:

| Rule | Columns | Where |
|---|---|---|
| Session structure with minutes, so meditation time is visible (also an orientation session) | AF | |
| The authors' own control label in Description when it differs from Type | AI | |
| Full instrument name with acronym in parentheses, never an acronym alone | AR, AX (standard abbreviations such as HbA1c, BMI, EEG, fMRI may stand alone) | |
| One home per measure: quality-of-life and symptom questionnaires in psychological only; brain/CNS recording or imaging in neural only (a neural-only paper is Biological No) | AR, AW, AX | |
| "HRQOL questionnaire" stated in Details when an instrument is one | AS | |
| Primary outcome named; defined terms (responders) explained; every tested subscale (significant ones with full statistics); p-value with the 95% CI when the paper gives one (round 2 reversed the earlier CI-only-without-p rule: Golden v2 keeps both in 11 outcome cells); timepoint labels as the table defines them; table and text, and sign and stated direction, checked, with conflicts in Notes | AU, BA, BG, key results | |
| Standardised implementation questionnaires (FIM, AIM, IAM) are psychological, with mean scores | AR, AU | |
| Design from the methods, using the preferred labels; blinding of one role is Single-blinded; the authors' differing label goes in Notes | H, BT | |
| Female (N) counts the women or female category only; other gender categories and what Female (N) counts go in Baseline measures | P, T, X, AB, AP | |
| One sentence per qualitative theme or barrier with concrete detail | BM | |
| How non-completers differed, with p-values | BR | |
| Round 2 (2026-11-02, after the 7-paper check): the control is an arm of this study, never a group from a cited pilot or protocol; single-arm, qualitative and focus-group studies have none | AG, R | |
| Round 2: no filler about missing detail (never "timings not reported" in a description or dose) | AE, AF, AH, AK, AM | |
| Round 2: a design qualifier only where the methods report that feature or the authors use the word | H | |
| Round 2: the age cell is Mean (SD) and nothing else, even when a median or IQR is also reported | O, S, W, AA | |
| Round 2: copy signs and interval bounds exactly (an estimate lies inside its own interval); separate practice types and predictors stay separate; predictor/moderator analyses are results | AU, BA, BG | |
| Round 2: every instrument administered after baseline, including cognitive batteries and predictor measures (MACFIMS); Jev routes them (`jev-v2.3` for psychological_measures) | AR, AU | |
| Round 2: IG = meditation arm, CG = control arm; two active programmes are labelled by programme name so the labels cannot swap | BR, M | |
| Round 2: a visit that applies to only some instruments says which (1-month follow-up (ISI only)) | AT, AZ, BF, BL | |
| Round 2: comparator full name unless as widely known as CBT or MBSR; structural MRI listed beside the functional scan; the collection method (Focus group), not the interview guide | AJ, BD, BJ | |
| Round 4 (2026-11-03, after the v2.17 check): a generic approach the control list names (Brief mindfulness training) keeps the list term even when the authors abbreviate it (BMT); an abbreviation of a plain description is not a coined name | AD, AJ | |
| Round 4: a feedback or evaluation survey mixing open answers and ratings is listed beside the interviews whether analysed thematically or only summarised | BJ | |
| Round 4: "No adverse events reported" is the value when the paper says so, never N/R; a reported death, hospitalisation or disease progression is recorded with its arm even when also in Attrition (narrowed by rounds 5 and 8 below) | BO | |
| Round 4: several measures from one device or assay keep one entry each, the device named once | AY | |
| Round 4: Mixed-methods is not a design label; the quantitative design goes in H and the qualitative work in BI to BN | H | |
| Round 5 (2026-11-03, after the v2.18 check): a death or hospitalisation goes in Adverse effects only when the authors present it as a safety matter; one that appears only in the participant flow stays in Attrition; a worse outcome score is a result, not a harm | BO | |
| Round 5: data gathered in the design or adaptation phase (theatre testing, pre-design focus groups) is formative work for Notes, not a qualitative method of the study | BJ | |
| Round 6 (2026-11-03, after the v2.19 check): a sample recruited for a cardiac diagnosis or event or under cardiac care is CVD, with the event in Details; Post-MI only for a sample defined by the past event alone. In code, Post-MI is a conditional population: never a firm No on the label, the model's population verdict decides (reviewer's answer "Post MI is no unless they have CVD") | J, I | Prompt rule; `condition_vocabulary` CONDITIONAL tier, `eligibility` provisional rule |
| Round 6 tie-break: when the arm the source calls its control is itself the meditation arm, it is meditation arm and Control at once, fills no slot, and every other arm is a comparator in source order | AJ-AN, V-AC | `COMPARATOR_RULES` |
| Round 6 tie-break: a procedure performed on the participants at screening (medical history, physical examination, a diagnostic interview such as the MINI) is a measured characteristic named by the procedure; an eligibility threshold alone is not | AO | Prompt rule |
| Round 6 tie-break: a Presence question is answered No, not null, when the supplied methods and measures name no such assessment; null is for a described assessment whose timing is unclear, never for a lean packet | AQ, AW, BC, BI | `COMMON` |
| Round 7 (2026-11-03, after the v2.20 check): a cognitive or neuropsychological test battery or performance task (MACFIMS, SDMT, Stroop) is a psychological measure, never biological, although performance-based | AQ, AR, AW, AX | Prompt rule |
| Round 7: a comorbid condition from an excluded class beside the chronic physical condition does not exclude the sample (reviewer's answer 4: comorbid populations are included) | I | `eligibility_criteria` question text |
| Round 8 (2026-11-03, the reviewer's adverse-effects answers): N/R only when the paper neither discusses harms nor reports negative experiences of the programme; "No adverse events reported" when the authors state it, and also when the paper makes no adverse-event statement but reports negative experiences, which follow it and stay in Qualitative outcomes too; a death or hospitalisation that appears only as a drop-out reason stays in Attrition (confirmed) | BO, BM, BR | Prompt rule |

R4 was brought into line with the field definitions (means, effect sizes, p-value or CI, verdict). Word limits were raised where the new content needs room (AF 120, AI 35, AR 45, AU 250, BM 160, BR 40, K 35).

**Reviewer note (2026-11-03).** The Run status sheet gained the "Reviewer note" column (also in `report.md` and `report.json`). The wording is fixed in `pipeline/failure_notes.py`. Extraction cells and the Notes column never carry it.

**Source checks (2026-11-04).** The Reviewer note can also carry a "Source check:" sentence made when the batch was prepared. Either the filename names a DOI the paper's text does not contain (it may be another document or a repository manuscript), or the document is too long or too short to be an article (it may be a thesis, report or supplement). The paper is still extracted. A repeat copy of a paper already processed, and a PDF that could not be parsed, are not extracted; `report.md` lists them under "Papers not prepared".

**Reviewer answers on inclusion, 2026-10-27** (Google Doc in the shared project folder; kept as `eligibility_criteria.ANSWERS` and shown to the model after the criteria):

- Column I is Yes, Yes* for a possible concern, or No for a clear exclusion, each with a brief reason in Notes.
- Meditation must be the primary practice. A small breathing or relaxation component beside it does not exclude; breathing, relaxation, movement or chanting as the primary practice does. Meditation is primary when the programme's type or name says so, when most named practices are meditation, or when the home practice is meditation; a stress-management or lifestyle label does not change that.
- Long COVID, endometriosis, Alzheimer's and other neurological conditions are included. A sample defined by a past heart attack without cardiovascular disease, and premanifest Huntington's gene carriers, are excluded.
- A physical-condition sample selected for distress is a physical-condition population; the psychiatric exclusion applies only when a psychiatric condition is the only thing defining the sample. Comorbid samples are included.
- Age counts only when most participants are outside 18 to 75. An eligibility rule merely admitting participants under 18 is not a concern.
- An article reporting two studies, of which one was extracted, is Yes with the extracted study named in Notes.
- The non-English exclusion is ignored: every article was vetted for language before screening.
- The review's search list of included conditions is not exhaustive (`eligibility_criteria.SEARCH_CONDITIONS`; its conditions are parents in `pipeline/condition_vocabulary.py`).

Twenty rows of the batch of 2026-11-04 carry `inclusion_judgement_not_performed`: the criteria version changed after their inclusion request, so the saved model judgement was not reused and code rules alone decided column I. Their extracted values remain available for review.

</details>

## Technical record

<details>
<summary>Version changes and verification at the time of the review</summary>

### Versions and compatibility

- The structural schema remains **v2**: 15 categories, 74 mapped fields, 70 model-field identities.
- Extraction definitions are **reviewer-guidance-v1**, written once as `FieldSpec` rows in `pipeline/field_catalog.py`. The registry, every category prompt (`render_fields`), the request JSON descriptions and `schemas/v2/field_catalog_reviewer_v1.json` (regenerated with `python scripts/render_reviewer_catalog.py`) derive from them.
- The original `schemas/v2/field_catalog.json` stays byte-identical for historical comparison and Jev routing. Routing definitions, threshold, safeguards, images and cache identities did not change.
- Since 2026-10-23 all 15 prompts render through one template (`prompts/full_schema_common.py`); the current prompt and comparator prompt versions are in each run's `components` block. The original four categories keep their response schemas (`four-category-evidence-v2.0`) and validator; evidence shapes and calculation permissions are unchanged.
- Request descriptions match their field rules, with no new length limits, enum restrictions or answer-withholding rules. Examples are fictional and category-specific; no Golden answer enters a request.
- The full runtime writes `reviewer_output.json` beside the canonical extraction JSON. Batch reports write `reviewer_outputs.json` with paper and run identities.
- Reviewer contract **reviewer-output-v1** holds readable `values`, untouched `canonical_values`, availability, ordered comparator types and association declarations, and advisory formatting issues. Reviewer displays are not input to the comparator gate. The [output review contract](OUTPUT_REVIEW_CONTRACT.md) covers retention.
- The Excel exporter uses the same reviewer formatting. Its manifest retains original values and the reviewer projection. `comparator_encoding="ordered_json"` remains an explicit compatibility option for historical AJ serialization only.

Canonical comparator types `["CBT", "CBT"]` display as `CBT; CBT`; `["CBT", null]` displays as `CBT; unresolved`. Canonical positions and original source-arm declarations remain separate. A compound label is never split on punctuation. Display text alone is not a lossless import format; use canonical metadata for round trips. A wholly unfilled null stays null or blank, distinct from N/A and from an absent key.

Only unambiguous formatting is automated: exact programme-name aliases and an isolated Mean ± SD expression. Commentary, source conflicts and unclear demographic attribution are not stripped or silently repaired. Mechanical style findings are advisory and cannot hide readable siblings. Source review remains necessary to judge factual support and completeness.

### Explicit rule presentation

All 15 category system prompts render every field definition as `***RULE***: "…"`, including continuation text and missingness guidance. Shared system guidance requires following each rule alongside the existing evidence and calculation safeguards; example facts and matching labels inside paper text cannot override the rules.

`prompts/explicit_rules.py` applies this format before requests are built. Editable definitions, response schemas, example facts and user/source messages are preserved. `explicit-rules-v1` is recorded separately as `rule_presentation_version`, so existing definition versions remain meaningful. Study's rendered system prompt gained the same labels and guidance, while its ID/DOI meanings and user message stayed the same. Saved requests and results were not rewritten, and cached Jev identities were unchanged.

### Verification scope

These are the results recorded when each change was made, not the state of today's suite.

- **Reviewer guidance v1: 787 offline tests passed.** They covered prompt/rule consistency, JSON descriptions, unchanged Study meanings/settings/routing, comparator order and placeholders, safe display formatting, retention despite style findings, and integrated runtime/Excel outputs, using injected clients with the network blocked. An independent implementation review was completed; its comparator batch-linkage finding was fixed and tested. Preservation checks verified 34 protected files, all 15 Jev profiles and the exact Study request.
- **Explicit rule presentation: 819 offline tests passed.** Independent review found no formatter or integration issues. No model or Jev calls occurred.

No improved model accuracy, speed or conciseness was claimed without a later, separately authorized comparison. Original papers, feedback files, Golden workbooks and saved deliveries were left unchanged.

</details>
