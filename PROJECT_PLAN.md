# Project plan and schema v2

*Status: design record with two current parts. The [recording conventions](#recording-conventions) are the ones every prompt carries, word for word, and the shared value definitions still apply. For the current rule of any column, read the generated [field dictionary](docs/FIELD_DICTIONARY.md).*

## Goal and current state

Extract source-supported systematic-review data from local papers, retain usable field answers, and deliver reviewable Excel output. The schema has **15 categories and 74 uniquely mapped fields**; their current definitions are in the [field dictionary](docs/FIELD_DICTIONARY.md). Seventy fields are model-field identities; Study ID, the inclusion check (column I), extractor attribution and reviewer Verification are workflow fields. Explicit decisions by the project lead take precedence over questionnaire guidance; accepted calculation safeguards and ordered comparator associations remain unchanged.

The normal runtime covers all categories with the settings in `pipeline/production_profile.py`: lean Jev packets with per-category thresholds and a safeguarded .20 fallback, four workers, low reasoning on Qwen, 16,000 output tokens with one low-effort attempt after a runaway, at most 20 figures per request, and the Comparator Group 2 gate. After extraction the DOI and year are checked against the PDF and CrossRef and the inclusion check writes column I. Transport allows 240 seconds for response reading and 120 seconds for connection/write/pool, with zero start gap and at most two transport retries. See [technical framework](TECHNICAL_FRAMEWORK_V0.md) and [batch guide](docs/BATCH_EXTRACTION.md).

## Delivery and remaining work

Private review status on 2026-12-01 (historical deliveries, not the public master):

- The benchmark is `golden_reviewed_v4`: 36 rows, 29 of them scored. The rules follow it where it and the recording rules disagree, and a rule change must generalise to the review's other papers, not only the Golden ones. The Golden workbook itself is never modified.
- The pipeline has run 460 papers in the master's 13 batches: 425 complete, 33 nearly complete and 2 incomplete, 32,024 of 32,200 fields, $51.37. The pipeline master has 496 rows (36 Golden, 460 pipeline: 425 from DeepSeek V4.1 Flash, 35 from Qwen 3.8 Flash).
- Every paper supplied by 20 November is accounted for. What the pipeline could not produce was read from the papers and is kept in a separate workbook ([how failures were handled](docs/FAILURE_HANDLING.md)).
- Next: the reviewers' read of the rows.

Output artifacts and original research sources remain local. Completeness is not factual verification; Verification stays null until the reviewer supplies it.

## Reviewer feedback

Every round of the reviewer's feedback (2026-10-23 to 2026-10-27) is recorded with its rules in the [reviewer guidance](docs/REVIEWER_GUIDANCE.md) and, with reasons and measured effects, in the team's [change log](docs/RULE_CHANGES.md#the-change-log). The field definitions themselves live in `pipeline/field_catalog.py`. One comment is still deferred: **Study ID** (Sheet1!A2, "Use the sheet with the study ids to pull these"); Study ID keeps the filename rule and no reference-ID lookup is added.

## Versions and provenance

Schema **v2**, technical framework **v0** and runtime/output contracts are independently versioned. Historical v1 outputs and reference workbooks retain their original interpretation. Full runtime coverage does not alter historical records.

| Date | Accepted change |
|---|---|
| 2026-10-19–20 | Initial schema v0/v1 and reviewer decisions; provenance retained in [docs/history/SCHEMA_V1_REVIEW.md](docs/history/SCHEMA_V1_REVIEW.md). |
| 2026-10-21 | Questionnaire-backed broader N, resolved timepoint/attrition guidance, complete 15-category/74-field v2 specification and ordered comparator slots. |
| 2026-10-22 | Full runtime, field-level retention, conditional comparator gate and all-category default; medium/.20/four workers retained after experiments. Batch and Python Excel export added. |
| 2026-10-23 | Reviewer-guided concise definitions, fictional examples, JSON descriptions and lossless reviewer output added. Study ID and DOI deferred; routing and model settings unchanged. |
| 2026-10-23 | Authorized two-paper reviewer-guidance screen completed: 140/140 available, 29 nominal calls, one transport retry, zero new Jev calls. Source support unchanged overall, mixed field improvements/regressions, higher observed cost and elapsed time; no adaptive changes. |
| 2026-10-23 | Default output allowance raised to 32k; offline missing-answer recovery completed. Source repository separated from local archives, shared runtime dependencies extracted and answer-free schema/export resources committed. Field definitions and prompt content unchanged by repository cleanup. |
| 2026-10-23 | Architecture cleanup: one production profile, one field catalog, one prompt template, one Jev definition set; retired lean, compact-routing and clean-presentation profiles; lean Jev packets became the default; output cap back to 16k with one fresh attempt after a runaway. |
| 2026-10-24 | Reviewer workbook rules and return feedback (Presence after baseline, means, p-values and verdicts in Outcomes, one term per control type); the runaway attempt runs at low reasoning; small lean packets fall back to .20. |
| 2026-10-25 | Reviewer answers on the 10-paper workbook; condition vocabulary as data with exclusion classes; DOI and year from the PDF and CrossRef; citation repair; Golden repointed to the 2026-10-25 edit. |
| 2026-10-27 | Inclusion check writes column I from the reviewer's criteria and answers (Yes / Yes* / No); figure limits per request; local failure messages recorded. First 20-paper batch of new papers. |
| 2026-11-02–03 | Golden v1 to v4 from the reviewers' workbook, comments and answers; prompt rounds 1 to 8; batch resilience (one failure costs one paper). |
| 2026-11-04–07 | Drive intake, one-command runs, master workbook, dashboard and reports; Qwen 3.8 Flash approved as the backup; Yoga Nidra counted as meditation. |
| 2026-11-12 | Qwen 3.8 Flash in production after the primary model was retired by its host. |
| 2026-12-01 | 460 papers run; every paper supplied by 20 November accounted for; failed inputs and calls documented; one model and fewer commands. No schema change. |
| 2026-12-02 | Public copy removes private reference data and scoring; the master starts from the answer-free layout and contains only pipeline rows. Schema v2 is unchanged. See [Golden](docs/GOLDEN_SET.md). |

Reviewer guidance updates 44 field definitions and adds fictional examples to all 14 affected categories. New contracts are `reviewer-guidance-v1` and `reviewer-output-v1`; canonical v2 value types and evidence safeguards remain intact. See [reviewer guidance](docs/REVIEWER_GUIDANCE.md).

The original full plan, intermediate schema snapshots, detailed experiment ledgers and source documents are not in the repository; they are in the team's private archive (see [repository layout](docs/REPOSITORY_LAYOUT.md)). [FIELD_DECISIONS_V2](docs/FIELD_DECISIONS_V2.md), [SCHEMA_V2_REVIEW](docs/history/SCHEMA_V2_REVIEW.md), the [original field dictionary](docs/history/ORIGINAL_FIELD_DICTIONARY.md) and the [current extraction catalog](schemas/v2/field_catalog_reviewer_v1.json) remain in source control. The byte-identical [original catalog](schemas/v2/field_catalog.json) remains frozen for routing and historical comparisons. The team recorded later implementation changes in its [change log](docs/RULE_CHANGES.md#the-change-log).

### Operational evidence contracts

The optional clean packet presentation and lean evidence profiles were retired on 2026-10-23 after their screens showed no gain. The contracts below are the only ones.

The original four-category evidence contract below remains unchanged. The additive full contract extends the same population/timepoint, missingness and supplied-evidence boundaries to all categories, with typed comparator-slot associations, assessed Presence uncertainty, permitted mean-difference inputs and scientific qualifications retained in Notes. Internal code findings are now separate under `field-output-v1`. It supplies workflow attribution and leaves reviewer Verification null. Full-schema completeness and runtime audit validity are recorded separately; no failed request becomes a missing-information value. The full-stage review ledgers cover all 70 model fields on all five papers and remain outside requests.

`FieldEvidence` adds required properties whose values may be null where specified: `population` describes the source sample separately from the arm in `group`; `missingness_reason` is null or one of `not_found_in_supplied_evidence`, `unresolved_attribution`, `source_conflict`, `incomplete_scope`; and `visual_anchors` lists the cited anchors supported by attached pixels. `interpreted` is an evidence basis requiring source anchors and a note identifying the applied rule. Numerical calculations remain `derived`, with population context on calculation inputs and their existing baseline/denominator/unique-integer safeguards. This metadata adds no mapped fields or workbook columns.

Reported counts may retain unknown population/timepoint with explanatory notes; calculations need established compatible context. Cross-field count checks require known compatible population/timepoint and do not force total/group equality. A female denominator may differ from selected group N when they describe different populations. Anchored ambiguity/conflict may accompany N/R; no passage found keeps empty anchors. Request or validation failures are retained as failures, never recoded as N/R.

Each category request records supplied text, attached images and omitted material. Visual anchors must be cited and have pixels actually attached; other anchors require substantive supplied text. Captions remain usable without pixels, while image links alone supply neither. Full context means the supplied export plus attached exported figures, not guaranteed coverage of all original PDF elements or unavailable supplements. Section mode retains scope warnings and cannot automatically retry with broader context. The private review used Golden only after extraction; that comparison is absent from the public copy.

## Categories → Definitions

| Excel category | JSON category key | Columns | Definition |
|---|---|---|---|
| Study Characteristics | `study_characteristics` | A–I | Publication identity, study setting, design, and eligibility. |
| Participant Characteristics | `participant_characteristics` | J–M | Chronic conditions studied and sample sizes across groups and measurement timepoints. |
| Meditation Group | `meditation_group` | N–Q | Participant characteristics of the group receiving the meditation intervention. |
| Control group, if applicable | `control_group` | R–U | Participant characteristics of the control group, when the study has one. |
| Comparator group 1, if applicable | `comparator_group_1` | V–Y | Participant characteristics of additional comparator slot 1, linked to its condition. |
| Comparator group 2, if applicable | `comparator_group_2` | Z–AC | Participant characteristics of additional comparator slot 2, linked to its condition. |
| Meditation intervention | `meditation_intervention` | AD–AF | The meditation program’s type, dose, content, delivery, and adaptations. |
| Control condition | `control_condition` | AG–AI | Treatment or activities received by the control group, including their dose and delivery. |
| Comparator condition(s) | `comparator_condition` | AJ–AN | Ordered type labels and numbered dose/description pairs for up to two additional comparator slots. |
| Baseline / Moderator Measures | `baseline_moderator_measures` | AO–AP | Characteristics assessed, descriptive baseline findings, group differences, and factors examined as moderators of treatment effects. |
| Psychological Measures | `psychological_measures` | AQ–AV | Psychological, behavioral, and patient-reported assessments and findings, including quality of life and symptom questionnaires. |
| Biological Measures | `biological_measures` | AW–BB | Biological and physiological assessments and findings, including biomarkers, autonomic measures, and organ-function measures. |
| Neural Measures | `neural_measures` | BC–BH | Neuroimaging and electrophysiological assessments and findings. |
| Phenomenological Assessment | `phenomenological_assessment` | BI–BN | Qualitative methods, participant experiences, themes, barriers, and facilitators. |
| Other | `other` | BO–BV | Adverse effects, adherence, attrition, disclosed interests, extraction notes, and review administration. |

## Fields → Definitions

### Shared value definitions

| Value | Meaning | Use |
|---|---|---|
| `N/R` | Applicable information is not reported or cannot be resolved from the supplied evidence under the agreed rules. | Preserve the reason and material uncertainty in Notes/evidence; do not claim whole-paper absence from an incomplete packet. |
| `N/A` | The group/condition does not exist, or the field is genuinely inapplicable. | Use only when inapplicability is established; a blank legacy cell does not establish it. |
| `null` | Unfilled or unresolved value; also unresolved Presence. | JSON null, never the string "null". Notes distinguish a reviewed concern/uncertainty from work not yet done. |

A reported zero is `0`. An explicit negative finding is a finding, not missing information. For a confirmed absent group, all four participant fields are `N/A`; its dose/description fields are `N/A`, and comparator types follow the ordered-array contract below. For an existing group whose age is unreported, age is `N/R`. Keep unknown group existence unresolved rather than converting blank fields to absence.

All mapped keys stay present. Draft records may contain nulls. Completed fields use substantive values or the appropriate missing marker, except unresolved Presence and genuinely unfilled administrative fields may remain null with their context recorded. A record with unresolved structural assignment or unfilled substantive fields is not represented as fully reviewed. Workflow/evidence metadata is separate from the 74 mapped values; this specification does not add an audit column or implement an evidence system.

### Value types and allowed values

| Type | Allowed values and boundaries |
|---|---|
| Text | Reported or faithfully summarized string; `N/R`/`N/A` as appropriate; null while unfilled. Narrative lists remain text. |
| Count | Nonnegative integer or `N/R`/`N/A`; null while unfilled. Put population/timepoint qualifiers and calculation details in narrative fields/evidence, never inside the numeric cell. |
| Year | Integer 1900–2035 or `N/R`; null while unfilled. This inherited validation bound is not an eligibility criterion. |
| ID | Explicit filename-supplied review ID as a string, preserving leading zeros; otherwise null. |
| Eligibility | `Yes`, `Yes*` or `No`, written by the inclusion check after extraction. Yes: no extracted field points to an exclusion concern. Yes*: a possible concern, reason in Notes. No: a clear exclusion, reason in Notes. Null only when the check has not run. Historical `Unclear` values are not automatically recoded. |
| Presence | `Yes` or `No`; unresolved/unfilled assessment is null with context in Notes. The questionnaire's N/A clause was conditional; it does not broaden this closed type. |
| Admin | Actual supplied attribution/reviewer text, or null while unfilled. No invented verification. |
| ComparatorTypes | Ordered array of one or two condition-label strings, with null placeholders permitted only for unfilled/unresolved slots; the entire value may be null while unfilled. Follow the cardinality, slot and absence contract below. |

Preferred dropdown labels are open vocabularies, not exhaustive enums. Multiple source-supported labels can occur in ordinary Text fields; the sole array-valued mapped field is comparator `intervention_type`. A compound comparator programme remains one sourced label for its condition; its components do not consume another comparator slot. The raw workbook dropdown does not establish multi-select behavior or constrain a narrative field to one item.

### Recording conventions

**R1 — Sources, meaning and context.** Preserve reported terminology, population/group labels, units, timing and attribution. Use the relevant supplied evidence, including available figures/tables and supplements, without claiming that referenced external material was fetched. Record a material conflict and both source locations rather than inventing a narrative-versus-table winner. Methods may support an accurate study-design label; retain a conflicting author label in Notes. Do not silently rescreen, pool groups, select an experiment or infer unsupported facts. Qualify defensible answers and flag unresolved applications.

**R2 — Populations and counts.** Total N is the overall number of participants in the study sample being described; group N is the number in the corresponding study group. Use the reported sample definition, identify population/timepoint where needed, and retain other counts in N at each timepoint or Notes. A useful identified count does not become N/R merely because a preferred starting count is absent. Do not choose the largest count by default, mix populations silently, treat a specimen subset as the entire study or force totals to agree. The timepoint field can report attendance, complete datasets, valid specimens and analysis populations, with labels. Preserve percentages when conversion is not already permitted. Equal values invariant across supported arm assignments may be used once the relevant groups/population are established; equality does not identify unequal demographics. Labeled median/range age summaries are allowed when mean/SD is absent; never estimate a mean. Apply a study-wide prior-practice restriction only to covered groups and retain practice type/timeframe and restriction-versus-observed-experience meaning.

**R3 — Outcome assessment and placement.** Presence Yes means the measure was administered at least once after baseline according to Methods or other study evidence, even when findings are N/R or reported only in a separate publication. Presence No means the measure was taken at baseline or screening only, or not at all, within the assessed source scope; a baseline-only measure is listed under Baseline/Moderator characteristics, and Presence No makes every other field of that category N/A. The absence of any such measure is No, not an unresolved null; null is reserved for a genuinely unclear post-baseline administration, with a note. Use the questionnaire's field-specific overlap rules, preserve assessment purpose and distinguish neural acquisition from an analyzed neural outcome. Isolated quotations do not by themselves establish a systematic qualitative assessment. Do not infer an unadministered instrument/subscale or an unreported biological construct.

**R4 — Findings and summaries.** Details describe measurement/collection/analysis; outcomes retain findings with group, time, comparison, analysis population, units and uncertainty; key results give a concise faithful interpretation. Preserve material null, mixed, negative or contradictory findings and primary/prespecified emphasis. Within-group change is not a between-group effect; nonsignificance is not equivalence, and a reported association is not automatically moderation. Outcomes give the group means (SD), every reported effect size, the p-value as reported (with the 95% CI when the paper gives one) and the verdict in words, and omit test statistics; Key results use qualitative construct-based statements without numerical statistics. Essential uncertainty remains expressed in words and source conflicts remain in evidence. No new mechanisms, clinical benefit, causal attribution, prevalence or effect sizes may be invented. Qualitative accounts remain attributed to their respondents and distinct from author interpretation; selected quotations do not establish frequency. Do not turn missing findings into a null result. Avoid raw-statistic duplication in concise key results without omitting meaning needed to interpret them.

**R5 — Conditions and participant experience.** Type identifies the reported programme/condition, Dose describes planned exposure, and Description explains content, delivery, facilitators, support and material adaptations/co-interventions. Preserve reported variation and distinguish planned dose from actual adherence. Do not fill unreported usual care or programme details from familiarity. Designed accommodations belong in descriptions; subjective reactions belong in qualitative/adherence fields, with harms also retained where relevant. Do not infer that conditions were matched or equivalent from brief labels.

**R6 — Missingness and review.** Distinguish unreported information, unresolved attribution, an unfilled field, source-packet omissions and extraction failures in Notes/evidence. Do not infer absence or explicit No from silence. Administrative attribution and verification come from the actual workflow. Copied questionnaire/reference examples do not certify paper facts. Specific paper ambiguities stay in the remaining-attention record (local archive: `docs/REMAINING_REVIEW_QUESTIONS.md`) and do not reopen settled generic field meanings.

### Comparator slots and shared type array

Slot 1 links `comparator_group_1` (V:Y), `intervention_type[0]` and dose/description 1 (AK:AL). Slot 2 links `comparator_group_2` (Z:AC), `intervention_type[1]` and dose/description 2 (AM:AN). Comparator Type is one mapped field at AJ, although its value contains an array. Preserve the paper's arm names and these associations in Notes/evidence; never sort, deduplicate or infer group roles from type order alone.

| Established state | Type value | Required interpretation |
|---|---|---|
| Both comparator groups absent | `["N/A"]` | The one-element N/A value is shorthand for both absent; all eight group values and all four dose/description values are N/A. |
| Only comparator 1 exists, type CBT | `["CBT"]` | Slot 2 absence is established; group 2 and its dose/description are N/A. |
| Two distinct CBT comparators | `["CBT", "CBT"]` | Two positions, two arm identities and separate dose/description pairs; no deduplication. |
| Two present comparators, first type unreported | `["N/R", "CBT"]` | Preserve first position; present but unreported is N/R, not absence. |
| Slot 1 known; slot 2 unfilled/unresolved | `["CBT", null]` | Draft/needs-review state; do not shorten the array and imply absence. |
| Slot 1 confirmed absent; an identified slot 2 exists | `["N/A", "CBT"]` | Preserve the established slot association and explain it in Notes; do not shift the second arm into the first slot. |
| No type/slot assessment yet | `null` | Unfilled, not a claim that no comparator exists. |

Omit a trailing slot only when its absence is established. A one-element substantive or N/R value therefore requires confirmed absence of slot 2. Use two positions when slot 2 exists or is unresolved; an absent first position keeps N/A and an unfilled first position keeps null. Empty arrays, missing positions, more than two entries, blank strings and deduplication that loses a present arm are not valid completed representations. N/A denotes absence only for its position, except the documented `["N/A"]` both-absent shorthand. A present condition with an unreported type uses N/R. Null entries are draft/unresolved states, not reported type labels.

Current reviewer Excel/JSON displays AJ as readable ordered Type names, while canonical JSON and the export manifest preserve the exact array, duplicates and null positions with source-arm associations. A null whole value remains blank; an unresolved slot displays `unresolved`. Display text is not a reversible encoding and must never be split to reconstruct slots. Explicit exporter `ordered_json` compatibility preserves the earlier array-cell encoding. The existing scalar dropdown cannot represent ordered arrays and is not copied into generated workbooks. See [reviewer output contract](docs/REVIEWER_GUIDANCE.md).

The fixed layout has two comparator slots in addition to Meditation and Control. If the source needs more slots, retain extra arm identities/details in Notes/evidence and flag the representation for review. Do not arbitrarily choose, pool, drop or split rows to make the source fit, or present the record as fully represented. A legacy record's missing comparator-2 columns or blank cells do not establish absence; new slots remain unfilled until source evidence resolves them.

### Filename Study IDs and permitted calculations

Where this section differs from the [field dictionary](docs/FIELD_DICTIONARY.md), the dictionary is current.

**Study ID.** Use only an explicit review identifier in the selected PDF filename. For example, `study_id_004536_paper.pdf` supplies `"004536"`. A numeric-only filename such as `4536.pdf` supplies `"4536"` only when established as a review ID. Author/year, DOI-style or generic filenames supply null. Multiple plausible IDs remain null with a note. Internal content hashes, run IDs and the historical Golden comparison crosswalk are separate and are not fallback ID sources.

**Baseline-sum permission, unchanged.** A total may be calculated only from complete, known, non-overlapping groups at the same baseline when a baseline total is needed and not explicitly reported. Do not sum later analyzed samples, repeated crossover observations, overlapping subgroups or incomplete groups. Preserve a reported total and note any incompatible group sum. This permission does not force the selected reported total to be baseline, displace another clearly identified reported sample, authorize arbitrary timepoint sums or require N/R solely because baseline is unavailable. Store a derived integer with its inputs, population and calculation in Notes/evidence. No allocation-ratio or general follow-up/dose conversion is added.

**Female counts from percentages.** Prefer an explicitly reported count. Otherwise code converts a reported percentage that refers to the group's N, rounded to the nearest whole number ([field dictionary](docs/FIELD_DICTIONARY.md#meditation-group), column P). The original, stricter rule converted only when exactly one count fitted the reported precision; it is kept in the [original field dictionary](docs/history/ORIGINAL_FIELD_DICTIONARY.md#female-counts-from-percentages).

**Mean differences.** In any outcome category with reported numerical means, a simple difference may be calculated if the two means represent the same measure, scale, units, and compatible populations/comparison. State whether it is between groups at a specified timepoint or within a group across specified timepoints. Label the value “calculated,” identify subtraction direction, and retain the input means. Prefer a reported difference when supplied; do not replace an adjusted estimate with subtraction of unadjusted means. Narrative qualitative themes, medians, incompatible units, and unmatched measures are not means eligible for this rule. Do not calculate effect sizes or infer statistical significance from a difference alone.

### Eligibility definition

The authoritative criteria are the reviewer's Inclusion_Exclusion.docx (2026-10-27), kept verbatim in `pipeline/eligibility_criteria.py` with the reviewer's answers of the same day and the search list of included conditions; the inclusion check reads them from there. The summary below is for orientation only.

Include human empirical peer-reviewed studies with more than one participant, adults generally aged 18–75, a chronic physical health condition with symptoms or burden for at least three months, and meditation training or practice as a primary intervention component.

Exclude reviews, meta-analyses, preprints, dissertations, conference abstracts, single-person case studies, books, opinion pieces, animal studies, populations primarily defined by chronic pain, cancer, post-acute conditions, or chronic psychiatric disorders, and samples primarily under 18 or over 75. Also exclude interventions centered on out-loud chanting, deliberate breathing alteration/deep breathing/pranayama, or movement/postural practices such as yoga, Tai Chi, or Qi Gong. The presence of a movement exercise within a primarily meditation-based program does not by itself establish that the program is movement-centered.

This is a confirmation field for already-screened studies. Record Yes when no explicit exclusion concern is identified, Yes* with a brief Notes reason for a possible concern, and No with its reason only for a clear exclusion; do not silently drop a paper or choose an experiment. With multiple experiments, identify the extracted experiment in Notes (two studies of which one was extracted is Yes). Age counts only when most participants are outside 18–75. A breathing, relaxation or movement component beside meditation does not exclude; it does when it is the primary practice. A physical-condition sample selected for distress is a physical-condition population; the psychiatric exclusion applies only when a psychiatric condition is the only thing defining the sample. The Yes / Yes* / No type supersedes the old Yes/null and Yes/No/Unclear specifications, without altering historical records.

### Field dictionary

The current rule for every column, with the reviewers' dropdown lists, is in the generated [field dictionary](docs/FIELD_DICTIONARY.md). It is built from `pipeline/field_catalog.py`, the same definitions the prompts use, so it cannot drift from what the model is asked.

The dictionary and dropdown inventory written for schema v2 in October 2026 are kept as a design record in the [original field dictionary](docs/history/ORIGINAL_FIELD_DICTIONARY.md). Reviewer guidance later changed 44 of those definitions, so do not read that record as the current rules.

### Source discrepancies and reviewer notes

The [v2 provenance/migration review](docs/history/SCHEMA_V2_REVIEW.md) and the remaining-attention record (private, not distributed) retain paper-specific disagreements, incomplete examples, workbook mechanics and future engineering work. Original v1 source discrepancies and adopted reference corrections remain in the [historical schema review](docs/history/SCHEMA_V1_REVIEW.md). Their old cell addresses refer to v1/reference workbooks, not the shifted target map. A new definition or column mapping does not certify or correct any paper value.

## JSON Structure

One object represents one paper/extraction row and contains `schema_version: "v2"` plus the **15 category objects in workbook order**. Each category contains exactly the mapped keys, totaling **74 mapped fields**, plus the version metadata. All mapped keys remain present, including unused slots. All narrative lists remain strings; the sole mapped array is `comparator_condition.intervention_type`. Counts/years are numbers or their permitted missing markers; IDs, N/R, N/A and categorical responses are strings; null is unquoted. Source arm names and population/timepoint qualifications belong in existing narratives/Notes or separate evidence metadata, not additional unapproved spreadsheet columns.

Legacy v1 JSON keeps its own schema version. Do not rename old keys, add absent-arm claims, reinterpret eligibility or restamp saved results automatically. The [complete migration map](docs/history/SCHEMA_V2_REVIEW.md#v1-to-v2-field-map) describes a future coordinated migration; it is not an executable conversion.

### Example record

A current fictional example is in [check it yourself](docs/CHECK_IT_YOURSELF.md). The pre-guidance structural example is kept with the [original field dictionary](docs/history/ORIGINAL_FIELD_DICTIONARY.md#historical-structural-example-v2-before-reviewer-guidance).
