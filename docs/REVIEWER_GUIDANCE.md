# Reviewer guidance v1

Implemented from the local `Feedback/reviewer_dataset.xlsm` (27 commented cells, 32 individual comments) and `Feedback/New rules.docx`. The user's subsequent instruction explicitly defers Study ID and DOI. This change updates extraction guidance and reviewer presentation; no new model/Jev calls or retrospective result rewrites occur.

The extractor attribution identifies the model requested for category extraction. Papers before 2026-11-12 were extracted by DeepSeek V4.1 Flash, later ones by Qwen 3.8 Flash, with the same prompts. Review their outputs against the same criteria. On Qwen rows check first for secondary measures left out of psychological and biological outcomes, a journal or year given as N/R, a conflict-of-interest cell (BS) that misses an author's role in the programme, general adverse-event, adherence or blinding statements the paper does not make, and timepoint labels. For narrative cells, check the meaning against the paper, including which visit an effect or null result describes. The private review also used [Golden](GOLDEN_SET.md); that set and its scoring tools are absent from this copy.

## Rules and source coverage

| Rule | Workbook comments | Implemented behavior |
|---|---|---|
| Study ID and DOI | A2; F3 | Study ID deferred: filename only. DOI: since 2026-10-25 a missing DOI is taken from the PDF metadata or text, then CrossRef (`pipeline/study_identity.py`), and conflicts are flagged. |
| Concise clinical population | J8, J12, K3 | Names only in Type; clinically defining qualifiers in Details. No age/language/checklist dump or mandatory reproduction of full criteria in notes. |
| Compact counts and ages | M3; O3, O8 | Keep meaningful group/population/timepoint labels without recruitment-flow narratives. Mean (SD) when available; preserve labeled alternatives when it is not. |
| Canonical programme names | AD3, AD4, AD6, AD8 and its reply | Short consistent names. MBSR stays MBSR when adapted; describe adaptations elsewhere. Do not infer a standard programme from unsupported content. |
| Separate dose and content | AE3; AH3 and its reply | Prescribed session/home-practice quantities in Dose; content in Description; attendance in Adherence. Non-intervention control dose is N/A. |
| Readable comparator type | AJ3, AJ11 | Reviewer JSON and Excel show plain names or N/A; internal ordered types, source arms and gate associations remain intact. |
| Baseline summary | AO3; AP3 and its reply; BT3 | Bare type list excluding gender; short baseline differences/population/generalizability summary, without copied tables (quantified with percentages and means since 2026-10-25). |
| Instruments and timepoints | AR3, AS3, AT3 | Type names only, instrument abbreviations allowed. Details name constructs and reported item/scoring information. Short timepoint labels retain their correct reference point. |
| Results | AU3, AV3 | Label numerical estimates by their actual statistic; keep every reported effect size and, since 2026-10-24, the group means (SD) and the p-value as reported (or the 95% CI when the paper gives no p-value); omit test statistics. Key results are qualitative construct-based statements with instrument names. |
| Adherence and attrition | BP3 and its reply; BQ3 and its reply; BR3 | Retain design-based attendance criteria without asserting compliance. Concise adherence methods/results and outcome relationships; source-supported attrition n/N, timepoint and reasons. |

**Reviewer feedback of 2026-10-24** (six workbook comments on the 5-paper delivery) added these conventions, in the catalog and shared prompt rules (`full-schema-v2.11`):

| Rule | Where | Effect |
|---|---|---|
| Presence means measured after baseline | all four Present fields; R3 | Yes when Methods describe the measure at any post-baseline timepoint, results or not (results missing or published elsewhere are N/R). Baseline-only or no measure is No, and No makes type, details, timepoints, outcomes and key results N/A; baseline-only clinical measures are listed under Baseline/Moderator characteristics. The 2026-10-23 "reported in a separate publication = No" exception is withdrawn. A paper with no such measure is No, never null. |
| Effect sizes stay | Outcomes (AU, BA, neural, qualitative) | Every reported effect size is kept, labelled. The 2026-10-24 return feedback restored the group means (SD) and p-values beside them (limit raised to 200 words). |
| Conflict of interest only | Risk of bias (BS) | "No" when none is declared; otherwise the declared conflict in one clause. Neutral funders are not listed. |
| Female N inference | Female (N) in every group | Python rounds a group percentage to the nearest whole number; "all participants were women" is percentage 100 of the group N. |
| Construct first | Details (AS, AY, neural, qualitative) | One entry per instrument: "Instrument: measures <construct>; items; scoring". |
| One sample stage for N | Total (N) and every group N | Total N and the group Ns describe the one stage the baseline characteristics table reports (randomised or analysed, whichever it gives), so the group Ns sum to the total; other stages go to N at each timepoint. The validator and output contract flag `group_total_mismatch` for review when they do not add up. |
| Own-measure administration | Psychological Present, Timepoints, Outcomes, Key results | Baseline questionnaire items (general health, coping, sleep, exercise) are baseline characteristics even when the questionnaire is given again, and Presence Yes needs a named instrument or construct after baseline (tie-break added 2026-10-25 after a reasoning runaway); timepoints come from this category's own schedule; satisfaction ratings and interview themes go to Phenomenological assessment (added 2026-10-24 after the second batch). |
| Significance in words, p-values and means | Outcomes and Key results (AU, AV, BA, BB, neural) | Every result gives the group means (SD) where reported, the p-value as reported and ends with the paper's verdict, "significant", "not significant" or "significance not reported", naming the comparison (between-group or within-group); subscale and timepoint claims follow what the paper tested; an untested comparison is the authors' interpretation. The output contract flags `outcome_missing_significance` on a numerical Outcomes result with no verdict (reviewer return feedback, 2026-10-24: AU4, BA5). |
| One term per control type | Control condition Type (AG), comparator Type (AJ) | The reviewers' AG list (golden_reviewed_v1, 2026-10-30): TAU, Enhanced TAU, Wait-listed, Educational control, Active/attention control, Health Enhancement Program (HEP), Brief mindfulness training, Mind-wandering, N/A, N/R. The output contract maps usual/routine/standard care and treatment as usual to "TAU" and every wait-list variant to "Wait-listed" (`condition_type_normalised`); `pipeline/reviewer_conventions.py` maps the other plain synonyms and flags a term off the list (`control_type_off_list`). Whether a control is enhanced or educational is a judgement left to the model and reviewer. The paper's own wording goes in Description (2026-10-24: AG5; terms updated 2026-10-30). |
| Programme stake only | Risk of bias (BS) | A conflict is a financial stake in the programme itself; unrelated pharma honoraria or advisory roles and free programme access for the trial are not conflicts; when they are the only interests declared, or none are declared, the answer is "No"; no statement at all is N/R (reviewer answers, 2026-10-25). |
| Inclusion check | Meets criteria for inclusion (I) and Notes (BT) | Written after extraction by `pipeline/eligibility.py` from the extracted cells and the criteria in `pipeline/eligibility_criteria.py` (the reviewer's Inclusion_Exclusion.docx of 2026-10-27, verbatim, as four checks: study type, meditation-centred intervention, chronic physical condition, majority rules). Code rules settle what the cells state outright (the whole sample in an excluded condition class, a movement, breathing or chanting practice as the intervention type itself (a movement word directly followed by a meditation word names a meditation tradition, such as Raja yoga meditation, and Yoga Nidra or iRest, a guided meditation done lying still: never a No, always Yes* with "check meditation is the primary practice"), a mean (SD) age outside 18 to 75, an excluded design, a registry record type that is not an article or a retracted record); a mixed included-and-excluded sample, a condition the vocabulary does not list or an excluded practice named beside meditation in the type count only when the model's verdict on that check backs them up; an eligibility rule merely admitting participants under 18 is not a concern (age counts only when most participants are outside 18 to 75). One small model call over the same cells judges the rest (is meditation the core, does the control isolate it, is the sample a physical-condition population even when selected for distress, do most participants qualify), with the reviewer's answers of 2026-10-27 after the criteria text (a small breathing or relaxation component does not exclude; Long COVID, endometriosis and neurological conditions are in; post-heart-attack without cardiovascular disease and premanifest Huntington's are out; language is pre-vetted; two studies in one article is Yes with the extracted study named in Notes). Everything met: "Yes". A possible concern: "Yes*". A clear exclusion the code is certain of: "No". Either way one line is appended to Notes, "Inclusion: reason (column)", at most two reasons. Information that is merely not reported is not a concern; a missing core fact (no condition, no intervention) is. Each flagged check is a review flag (`inclusion_design`, `inclusion_intervention`, `inclusion_population`, `inclusion_majority`); in the private scoring, a Golden "No" and a pipeline "Yes*", or the reverse, counted as agreeing on the flag (reviewer rule 2026-10-25; criteria and answers 2026-10-27). |
| Parent condition category | Chronic condition type (J) and details (K) | Type names the parent category the same way across papers, from the condition vocabulary in `pipeline/condition_vocabulary.py` (Chronic kidney disease, IBD, Parkinson's, Diabetes, COPD and the other listed parents); subtype, stage and treatment go in details with subtype percentages. The output contract maps known subtypes to the parent (`chronic_condition_normalised`), flags a condition it does not know (`chronic_condition_unlisted`) so the vocabulary grows as data, and flags a population the review excludes (`chronic_condition_excluded`: cancer, post-acute, chronic pain, psychiatric, per Inclusion_Exclusion.docx 2026-10-27) while keeping the label in J (reviewer comment J10, 2026-10-25; generalised 2026-10-25; exclusion classes 2026-10-27). |
| Quantified baseline summary | Baseline characteristics (AP) | Percentages beside mostly/predominantly, mean (SD) of a marking trait such as BMI, subtype percentages and the numbers behind reported between-group differences; limit 80 words; no test statistics (reviewer comment AP12, 2026-10-25). |
| Baseline table settles N | Total N (L), group N (N, R, V, Z) | Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the stage is settled and other stages go to N at each timepoint (tie-break added 2026-10-25 after a reasoning runaway). |
| Named source is not a method | Qualitative Present, Type, Details, Timepoints | A named data source alone (observations, field notes, session recordings) with no collection procedure or analysis described is a bare mention: Present may be Yes, Type, Details and Timepoints stay N/R (reviewer answer 3, generalised 2026-10-25). |
| IG and CG | Attrition (BR), N at each timepoint (M) | Arms are IG and CG; a third arm takes its short programme name; never G1/G2 (reviewer comment BR8, 2026-10-25). |
| Untested and conflicting verdicts | Outcomes (AU, BA, neural) | An untested comparison is reported as the authors' interpretation "not tested statistically"; when the authors' verdict disagrees with their statistic, both are given and the conflict noted (reviewer answers 4 and 5, 2026-10-25). |
| Comma lists | Type fields and characteristics lists | Comma-separated names, never "and" or semicolons; the output contract normalises separators and flags a top-level "and" for review. |

When a paper carries `inclusion_judgement_not_performed` (no call was made; 20 rows of the batch of 2026-11-04), `inclusion_judgement_failed` (the call failed), `inclusion_judgement_unusable` (its answer could not be used) or `inclusion_judgement_interrupted`, column I reflects the code rules alone. With `inclusion_record` beside it, a core section was empty and column I is Yes*. Its extracted values remain available for review.

**Reviewer answers on inclusion, 2026-10-27** (Google Doc in the shared project folder; kept as `eligibility_criteria.ANSWERS` and shown to the model after the criteria):

- Column I is Yes, Yes* for a possible concern, or No for a clear exclusion, each with a brief reason in Notes.
- Meditation must be the primary practice. A small breathing or relaxation component beside it does not exclude; breathing, relaxation, movement or chanting as the primary practice does. Meditation is primary when the programme's type or name says so, when most named practices are meditation, or when the home practice is meditation; a stress-management or lifestyle label does not change that.
- Long COVID, endometriosis, Alzheimer's and other neurological conditions are included. A sample defined by a past heart attack without cardiovascular disease, and premanifest Huntington's gene carriers, are excluded.
- A physical-condition sample selected for distress is a physical-condition population; the psychiatric exclusion applies only when a psychiatric condition is the only thing defining the sample. Comorbid samples are included.
- Age counts only when most participants are outside 18 to 75.
- An article reporting two studies, of which one was extracted, is Yes with the extracted study named in Notes.
- The non-English exclusion is ignored: every article was vetted for language before screening.
- The review's search list of included conditions is not exhaustive (`eligibility_criteria.SEARCH_CONDITIONS`; its conditions are parents in `pipeline/condition_vocabulary.py`).

The new rules additionally apply these conventions across parallel biological, neural and phenomenological fields. Instrument constructs, scoring and timings are included only when supported. Qualitative findings remain themes; numbers are not fabricated to fit a template. Null, mixed, negative and conflicting findings remain visible. Timepoint labels and instrument names can contain digits even though Key results omit numerical statistics.

## Versions and compatibility

- Structural schema remains **v2**, 15 categories / 74 mapped fields / 70 model-field identities.
- Extraction definitions are **reviewer-guidance-v1**, written once as `FieldSpec` rows in `pipeline/field_catalog.py`; the registry, every category prompt (`render_fields`), the request JSON descriptions and `schemas/v2/field_catalog_reviewer_v1.json` (regenerated with `python scripts/render_reviewer_catalog.py`) all derive from them.
- Original `schemas/v2/field_catalog.json` stays byte-identical for historical comparison and Jev routing. Routing definitions, threshold, safeguards, images and cache identities do not change.
- Since 2026-10-23 all 15 prompts render through one template (`prompts/full_schema_common.py`; the current prompt and comparator prompt versions are in the run's `components` block). The original four categories keep their response schemas (`four-category-evidence-v2.0`) and validator; evidence shapes and calculation permissions are unchanged.
- New requests use descriptions matching their field rules, without new length limits, enum restrictions or answer-withholding rules. Examples are fictional and category-specific; no Golden answer enters a request.
- The full runtime writes `reviewer_output.json` alongside canonical extraction JSON. Batch reports write `reviewer_outputs.json` with paper/run identities.
- Reviewer contract **reviewer-output-v1** contains readable `values`, untouched `canonical_values`, availability, ordered comparator types/association declarations and advisory formatting issues. Reviewer displays are not input to the comparator gate.
- The Excel exporter uses the same reviewer formatting. Its manifest retains original values and the reviewer projection. `comparator_encoding="ordered_json"` remains an explicit compatibility option for historical AJ serialization only.

For example, canonical comparator types `["CBT", "CBT"]` display as `CBT; CBT`; `["CBT", null]` displays as `CBT; unresolved`. Canonical positions and original source-arm declarations remain separate. A compound label is never split on punctuation. Display text alone is not a lossless import format; use canonical metadata for round trips. Wholly unfilled null stays null/blank, distinct from N/A and an absent key.

Only unambiguous formatting is automated: exact programme-name aliases and an isolated Mean ± SD expression. Commentary, source conflicts and unclear demographic attribution are not stripped or silently repaired. Mechanical style findings are advisory and cannot hide readable siblings. Source review remains necessary to judge factual support and completeness.

## Fictional answer examples

These demonstrate format, not facts to reuse in any paper:

- Condition Type: `Asthma`; Details: `Adults with physician-diagnosed moderate asthma receiving stable treatment.`
- Age: `48.6 (9.2)`.
- Intervention Type: `MBSR`; Dose: `8 weekly 90-minute sessions; 30 minutes of meditation per session; prescribed home practice 15 minutes/day.` Adaptations and teaching content belong in Description.
- Baseline Measures: `Groups were similar on reported baseline characteristics; participants predominantly had mild disease, limiting applicability to severe disease.` Use only if the source supports both claims.
- Outcomes: `At follow-up, stress scores improved more in the intervention group (between-group M diff. = −3 points; Cohen’s d = 0.4).` A median difference or adjusted estimate must retain its own label.
- Key results: `Stress (Example Stress Scale) improved more in the intervention group than control.`
- Adherence: `Analysis required attendance at at least six sessions; actual attendance distribution was not reported.` A requirement is not evidence that all randomized participants complied.
- Attrition: `Intervention, follow-up: 3/40 withdrew (illness).` Do not manufacture this ratio from an unexplained decrease in analyzed N.

## Verification scope

Offline tests cover prompt/rule consistency, JSON descriptions, unchanged Study meanings/settings/routing, comparator order and placeholders, safe display formatting, retention despite style findings, and integrated runtime/Excel outputs. They use injected clients with network blocked. No improved model accuracy, speed or conciseness is claimed without a later separately authorized comparison. Original papers, feedback files, Golden workbooks and saved deliveries remain unchanged.

Verification result: **787 offline tests passed**. Independent implementation review was completed; its comparator batch-linkage finding was fixed and tested. Preservation checks verified 34 protected files, all 15 Jev profiles and the exact Study request.

## Explicit rule presentation

All 15 category system prompts now render every field definition as `***RULE***: "…"`, including continuation text and missingness guidance. Shared system guidance requires following each rule alongside existing evidence and calculation safeguards; example facts and matching labels inside paper text cannot override the rules.

`prompts/explicit_rules.py` applies this format before requests are built. Editable definitions, response schemas, example facts and user/source messages are preserved. `explicit-rules-v1` is recorded separately as `rule_presentation_version`, so existing definition versions remain meaningful. Study's rendered system prompt gains the same labels/guidance, while its ID/DOI meanings and user message remain unchanged. Saved requests/results are not rewritten, and cached Jev identities are unchanged.

Explicit-rule verification: **819 offline tests passed**; independent review found no formatter/integration issues. No model/Jev calls occurred.

## Second-batch review (Alex Makrides and Mia Riedel, 2026-10-30 to 2026-11-02)

Source: the reviewed workbooks (`golden_reviewed_v1.xlsx`, then `golden_reviewed_v2.xlsx` with the comments applied) and Alex's Google Doc "Notes for model changes". Code: `reviewer-conventions-v2`, `study-identity-v1.4`. Prompts: `full-schema-v2.22` / `comparator-arm-handoff-v1.22`, `recording-rules-v1.3`, `golden-length-v3`, Jev clauses `jev-v2.2` to `jev-v2.4` (2026-11-02). Benchmark `golden-reviewed-v4` (2026-11-03). The reviewers' dropdown lists live in `pipeline/reviewer_vocabulary.py`, shared by the prompts and the code.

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

Prompt rules added on 2026-11-02 (field catalog, one definition per field):

| Rule | Columns |
|---|---|
| Session structure with minutes, so meditation time is visible (also an orientation session) | AF |
| The authors' own control label in Description when it differs from Type | AI |
| Full instrument name with acronym in parentheses, never an acronym alone | AR, AX (standard abbreviations such as HbA1c, BMI, EEG, fMRI may stand alone) |
| One home per measure: quality-of-life and symptom questionnaires in psychological only; brain/CNS recording or imaging in neural only (a neural-only paper is Biological No) | AR, AW, AX |
| "HRQOL questionnaire" stated in Details when an instrument is one | AS |
| Primary outcome named; defined terms (responders) explained; every tested subscale (significant ones with full statistics); p-value with the 95% CI when the paper gives one (round 2 reversed the earlier CI-only-without-p rule: Golden v2 keeps both in 11 outcome cells); timepoint labels as the table defines them; table and text, and sign and stated direction, checked, with conflicts in Notes | AU, BA, BG, key results |
| Standardised implementation questionnaires (FIM, AIM, IAM) are psychological, with mean scores | AR, AU |
| Design from the methods, using the preferred labels; blinding of one role is Single-blinded; the authors' differing label goes in Notes | H, BT |
| Female (N) counts the women or female category only; other gender categories and what Female (N) counts go in Baseline measures | P, T, X, AB, AP |
| One sentence per qualitative theme or barrier with concrete detail | BM |
| How non-completers differed, with p-values | BR |
| Round 2 (2026-11-02, after the 7-paper check): the control is an arm of this study, never a group from a cited pilot or protocol; single-arm, qualitative and focus-group studies have none | AG, R |
| Round 2: no filler about missing detail (never "timings not reported" in a description or dose) | AE, AF, AH, AK, AM |
| Round 2: a design qualifier only where the methods report that feature or the authors use the word | H |
| Round 2: the age cell is Mean (SD) and nothing else, even when a median or IQR is also reported | O, S, W, AA |
| Round 2: copy signs and interval bounds exactly (an estimate lies inside its own interval); separate practice types and predictors stay separate; predictor/moderator analyses are results | AU, BA, BG |
| Round 2: every instrument administered after baseline, including cognitive batteries and predictor measures (MACFIMS); Jev routes them (`jev-v2.3` for psychological_measures) | AR, AU |
| Round 2: IG = meditation arm, CG = control arm; two active programmes are labelled by programme name so the labels cannot swap | BR, M |
| Round 2: a visit that applies to only some instruments says which (1-month follow-up (ISI only)) | AT, AZ, BF, BL |
| Round 2: comparator full name unless as widely known as CBT or MBSR; structural MRI listed beside the functional scan; the collection method (Focus group), not the interview guide | AJ, BD, BJ |
| Round 4 (2026-11-03, after the v2.17 check): a generic approach the control list names (Brief mindfulness training) keeps the list term even when the authors abbreviate it (BMT); an abbreviation of a plain description is not a coined name | AD, AJ |
| Round 4: a feedback or evaluation survey mixing open answers and ratings is listed beside the interviews whether analysed thematically or only summarised | BJ |
| Round 4: "No adverse events reported" is the value when the paper says so, never N/R; a reported death, hospitalisation or disease progression is recorded with its arm even when also in Attrition | BO |
| Round 4: several measures from one device or assay keep one entry each, the device named once | AY |
| Round 4: Mixed-methods is not a design label; the quantitative design goes in H and the qualitative work in BI to BN | H |
| Round 5 (2026-11-03, after the v2.18 check): a death or hospitalisation goes in Adverse effects only when the authors present it as a safety matter; one that appears only in the participant flow stays in Attrition; a worse outcome score is a result, not a harm | BO |
| Round 5: data gathered in the design or adaptation phase (theatre testing, pre-design focus groups) is formative work for Notes, not a qualitative method of the study | BJ |
| Round 6 (2026-11-03, after the v2.19 check): a sample recruited for a cardiac diagnosis or event or under cardiac care is CVD, with the event in Details; Post-MI only for a sample defined by the past event alone. In code, Post-MI is a conditional population: never a firm No on the label, the model's population verdict decides (reviewer's answer "Post MI is no unless they have CVD") | J, I | Prompt rule; `condition_vocabulary` CONDITIONAL tier, `eligibility` provisional rule |
| Round 6 tie-break: when the arm the source calls its control is itself the meditation arm, it is meditation arm and Control at once, fills no slot, and every other arm is a comparator in source order | AJ-AN, V-AC | `COMPARATOR_RULES` |
| Round 6 tie-break: a procedure performed on the participants at screening (medical history, physical examination, a diagnostic interview such as the MINI) is a measured characteristic named by the procedure; an eligibility threshold alone is not | AO | Prompt rule |
| Round 6 tie-break: a Presence question is answered No, not null, when the supplied methods and measures name no such assessment; null is for a described assessment whose timing is unclear, never for a lean packet | AQ, AW, BC, BI | `COMMON` |
| Round 7 (2026-11-03, after the v2.20 check): a cognitive or neuropsychological test battery or performance task (MACFIMS, SDMT, Stroop) is a psychological measure, never biological, although performance-based | AQ, AR, AW, AX | Prompt rule |
| Round 7: a comorbid condition from an excluded class beside the chronic physical condition does not exclude the sample (reviewer's answer 4: comorbid populations are included) | I | `eligibility_criteria` question text |
| Round 8 (2026-11-03, the reviewer's adverse-effects answers): N/R only when the paper neither discusses harms nor reports negative experiences of the programme; "No adverse events reported" when the authors state it, and also when the paper makes no adverse-event statement but reports negative experiences, which follow it and stay in Qualitative outcomes too; a death or hospitalisation that appears only as a drop-out reason stays in Attrition (confirmed) | BO, BM, BR | Prompt rule |

R4 now matches the field definitions (means, effect sizes, p-value or CI, verdict). Word limits were raised where the new content needs room (AF 120, AI 35, AR 45, AU 250, BM 160, BR 40, K 35).

**Source checks (2026-11-04).** The Reviewer note can also carry a "Source check:" sentence made when the batch was prepared: the filename names a DOI the paper's text does not contain (check this is the intended paper; it may be another document or a repository manuscript), or the document is too long or too short to be an article (it may be a thesis, report or supplement). The paper is still extracted. A repeat copy of a paper already processed, and a PDF that could not be parsed, are not extracted; `report.md` lists them under "Papers not prepared".

**Reviewer note (2026-11-03).** When a paper did not fully extract, the Run status sheet's "Reviewer note" column (also `report.md` and `report.json`) says in plain English what failed, at which stage, whether it may have cost money and what to do next. The wording is fixed in `pipeline/failure_notes.py`; a clean paper has an empty note. Extraction cells and the Notes column never carry it.

## Cells filled by Claude (2026-11-15 to 2026-11-18)

Where the pipeline could not produce a paper or a section, Claude read the paper and filled it under the same field rules, at the owner's request. The cells are in the Claude workbook (`claude_extracted_studies.xlsx`) and copies made from it, never in the pipeline master. [Failure handling](FAILURE_HANDLING.md) says what was filled and why.

| Marker | Meaning |
|---|---|
| Yellow cell (`FFF2CC`) | Filled or corrected by Claude |
| "Claude assistance" (BZ) | What was filled on this row, and what to check |
| Review status (BY) "Claude-assisted: not reviewed" | The whole row was extracted by Claude |
| Extracted by (BU) naming Claude | The whole row, or most of it; a partly filled row usually keeps the pipeline model here |

These cells have not been reviewed, have no evidence anchors and were not scored against Golden, so check them against the paper. On a whole row, column I was also judged by Claude from the inclusion criteria. A row extracted from a published version replaces its preprint's row; keep one of the two.
