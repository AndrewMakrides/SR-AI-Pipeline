# Project plan and schema v2

## Goal and current state

Extract source-supported systematic-review data from local papers, retain usable field answers, and deliver reviewable Excel output. The authoritative definitions below contain **15 categories and 74 uniquely mapped fields**. Seventy fields are model-field identities; Study ID, the inclusion check (column I), extractor attribution and reviewer Verification are workflow fields. Explicit decisions by the project lead take precedence over questionnaire guidance; accepted calculation safeguards and ordered comparator associations remain unchanged.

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

The original full plan, intermediate schema snapshots, detailed experiment ledgers and source documents are not in the repository; on the Mac they are in a local archive outside the repository (see [repository layout](docs/REPOSITORY_LAYOUT.md)). [FIELD_DECISIONS_V2](docs/FIELD_DECISIONS_V2.md), [SCHEMA_V2_REVIEW](docs/history/SCHEMA_V2_REVIEW.md), the full dictionary below and the [current extraction catalog](schemas/v2/field_catalog_reviewer_v1.json) remain in source control. The byte-identical [original catalog](schemas/v2/field_catalog.json) remains frozen for routing and historical comparisons. The team recorded later implementation changes in its [change log](docs/RULE_CHANGES.md#the-change-log).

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

Where this section or the field dictionary below differs from the [current extraction catalog](schemas/v2/field_catalog_reviewer_v1.json), the catalog is current. For example, a female count is now derived by rounding the group percentage to the nearest whole number ([reviewer guidance](docs/REVIEWER_GUIDANCE.md)).

**Study ID.** Use only an explicit review identifier in the selected PDF filename. For example, `study_id_004536_paper.pdf` supplies `"004536"`. A numeric-only filename such as `4536.pdf` supplies `"4536"` only when established as a review ID. Author/year, DOI-style or generic filenames supply null. Multiple plausible IDs remain null with a note. Internal content hashes, run IDs and the historical Golden comparison crosswalk are separate and are not fallback ID sources.

**Baseline-sum permission, unchanged.** A total may be calculated only from complete, known, non-overlapping groups at the same baseline when a baseline total is needed and not explicitly reported. Do not sum later analyzed samples, repeated crossover observations, overlapping subgroups or incomplete groups. Preserve a reported total and note any incompatible group sum. This permission does not force the selected reported total to be baseline, displace another clearly identified reported sample, authorize arbitrary timepoint sums or require N/R solely because baseline is unavailable. Store a derived integer with its inputs, population and calculation in Notes/evidence. No allocation-ratio or general follow-up/dose conversion is added.

**Female counts from percentages.** Prefer an explicitly reported count. Otherwise use the percentage’s exact group and timepoint denominator, not an overall, recruited, or later sample merely because it is available. Convert only if that positive integer denominator and the percentage’s reported precision identify exactly one count from zero through the denominator. Preserve the displayed precision, including trailing zeros, when interpreting rounding. Record the source percentage, denominator, group/timepoint, and derivation in notes. Missing or ambiguous denominators, multiple possible counts, inconsistent percentages, ranges, or unclear rounding conventions produce `N/R`; retain the percentage and reason in notes.

For an ordinary percentage rounded to its displayed decimal places, consider the half-unit interval around that percentage at the displayed precision. For example, one decimal place gives a half-unit of 0.05 percentage points. Include both interval endpoints conservatively when the paper does not specify its tie-breaking convention. Candidate counts must have percentages inside that interval. Use an explicitly stated rounding convention when available; do not assume rounding for a percentage reported as truncated or approximate without adequate precision information. Never just round percentage × N to the nearest count.

| Source information | Result in Female (N) | Reason / note |
|---|---|---|
| Reported female count is 10; percentage is also supplied | `10` | Prefer the explicit count; note any inconsistent percentage. |
| 50% of 20 participants in the same group/timepoint | `10` | Only one count fits the reported precision; mark calculated in notes. |
| 33.3% of 30 participants in the same group/timepoint | `10` | Only one count fits the 33.25%–33.35% interval; mark calculated in notes. |
| 50% of 1,000 participants | `N/R` | Multiple counts, including 499 and 501, fit a percentage rounded to whole percent. |
| 50% female, but the applicable group/timepoint denominator is unclear | `N/R` | Preserve the percentage and denominator ambiguity in notes. |
| 50% of 3 participants | `N/R` | No whole-number count matches the reported precision; flag the inconsistency. |

**Mean differences.** In any outcome category with reported numerical means, a simple difference may be calculated if the two means represent the same measure, scale, units, and compatible populations/comparison. State whether it is between groups at a specified timepoint or within a group across specified timepoints. Label the value “calculated,” identify subtraction direction, and retain the input means. Prefer a reported difference when supplied; do not replace an adjusted estimate with subtraction of unadjusted means. Narrative qualitative themes, medians, incompatible units, and unmatched measures are not means eligible for this rule. Do not calculate effect sizes or infer statistical significance from a difference alone.

### Eligibility definition

The authoritative criteria are the reviewer's Inclusion_Exclusion.docx (2026-10-27), kept verbatim in `pipeline/eligibility_criteria.py` with the reviewer's answers of the same day and the search list of included conditions; the inclusion check reads them from there. The summary below is for orientation only.

Include human empirical peer-reviewed studies with more than one participant, adults generally aged 18–75, a chronic physical health condition with symptoms or burden for at least three months, and meditation training or practice as a primary intervention component.

Exclude reviews, meta-analyses, preprints, dissertations, conference abstracts, single-person case studies, books, opinion pieces, animal studies, populations primarily defined by chronic pain, cancer, post-acute conditions, or chronic psychiatric disorders, and samples primarily under 18 or over 75. Also exclude interventions centered on out-loud chanting, deliberate breathing alteration/deep breathing/pranayama, or movement/postural practices such as yoga, Tai Chi, or Qi Gong. The presence of a movement exercise within a primarily meditation-based program does not by itself establish that the program is movement-centered.

This is a confirmation field for already-screened studies. Record Yes when no explicit exclusion concern is identified, Yes* with a brief Notes reason for a possible concern, and No with its reason only for a clear exclusion; do not silently drop a paper or choose an experiment. With multiple experiments, identify the extracted experiment in Notes (two studies of which one was extracted is Yes). Age counts only when most participants are outside 18–75. A breathing, relaxation or movement component beside meditation does not exclude; it does when it is the primary practice. A physical-condition sample selected for distress is a physical-condition population; the psychiatric exclusion applies only when a psychiatric condition is the only thing defining the sample. The Yes / Yes* / No type supersedes the old Yes/null and Yes/No/Unclear specifications, without altering historical records.

### Field dictionary

Exact incoming workbook headers, including source spelling and punctuation, are preserved. Fully qualified category/key paths and column positions disambiguate repeated headers. Each row inherits the shared types, R1–R6 and numerical/slot rules above. Examples are illustrative only. Source spans cite the field's complete questionnaire answer, not proof of a paper value. The field catalog (local archive: `docs/reviews/2026-10-21-schema-v2/field_catalog.json`) retains longer interpretation/missingness notes and provenance for all 74 rows; it is documentation, not a runtime schema module.

#### Study Characteristics

JSON category: `study_characteristics`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| A (1) | Study ID | `study_id` | ID | Explicit review identifier in the selected PDF filename; preserve leading zeros. Never substitute author/year, DOI, page number, content hash or Golden reference ID. | null if absent or ambiguous; retain the reason in Notes. | "004536" from study_id_004536_paper.pdf | v1 filename-ID decision; Q omits this field |
| B (2) | First Author | `first_author` | Text | First author in Last name, First name(s) order, copied from the publication. | N/R if missing; flag an unresolved publication identity. | Example, Researcher | v1 identity rule; Q omits this field |
| C (3) | Publication Year | `publication_year` | Year | Year the paper was published; retain ambiguity about publication versions in Notes. The existing year bound is a validation convention, not an inclusion criterion. | N/R if absent; null while unfilled. | 2024 | v1 year rule / original YAML; Q omits this field |
| D (4) | Title | `paper_title` | Text | Full publication title, preserving the reported wording. | N/R if absent; flag an unresolved publication identity. | Fictional meditation study | v1 identity rule; Q omits this field |
| E (5) | Journal | `journal` | Text | Approved standardized short journal label when a mapping exists; otherwise use the published journal name. Preserve the full reported name in Notes/evidence. | N/R if absent; do not invent a journal or an unapproved short label. | Multiple Sclerosis Journal (approved mapping example) | Project lead's E6 journal decision; v1 field; Q omits this field |
| F (6) | DOI | `doi` | Text | Bare DOI text without a URL prefix. Future Excel presentation uses a DOI hyperlink with bare display text. Preserve conflicting printed/link identifiers for source review. | N/R if absent; do not silently select a conflicting DOI. | N/R | v1 DOI decision; Q omits this field |
| G (7) | Country | `country` | Text | Reported study/recruitment country or countries. An explicit study location takes precedence; otherwise an established country of an institution with a genuine study-oversight role, including ethics oversight, is sufficient. Mere coauthor affiliation is not. Retain the evidence route in Notes. | N/R when location cannot be established; preserve competing oversight evidence for case review. | Australia | Project lead's G1–G3 country decisions; Q omits this field |
| H (8) | Study Design | `study_design` | Text; vocabulary H | Concise author or methods-supported design labels, preserving experimental/observational status, comparison, established random allocation and relevant timing features. Random recruitment does not establish allocation; do not infer blinding from silence. Record label/method conflicts and distinguish multiple experiments in Notes, following existing screening decisions (R1). | N/R if design cannot be established after review; retain supported partial wording and material conflicts in Notes. Incomplete coverage follows R6. | Illustrative (fictional): Nonrandomized controlled study, prospective; authors' conflicting 'randomized' label and allocation concern retained in Notes. | Q C3:C11; D10; accepted screening boundary. |
| I (9) | Meets critieria for inclusion? | `meets_inclusion_criteria` | Eligibility | Confirm an already-screened study: the pipeline's inclusion check writes it after extraction from the extracted fields and the review criteria (`pipeline/eligibility_criteria.py`: study type, meditation-centred intervention, chronic physical condition, majority rules). Yes when no extracted field points to an exclusion concern; Yes* when any check raises a potential exclusion; No when the check is certain of a clear exclusion (the whole sample in an excluded condition class, an excluded design or record type, an excluded practice as the intervention itself, a retracted article); the brief reason is appended to Notes as "Inclusion: reason (column)". Preserve screening decisions and identify the extracted experiment when several are reported; do not silently rescreen (R1, R6). | Yes, Yes* or No. Null only while the check has not run. | Illustrative (fictional): Yes; Yes* with Notes ending "Inclusion: mean age 16.2 outside 18 to 75 (O)."; No with Notes ending "Inclusion: excluded population, Cancer (J)." | Q D3:D11; reviewer rule 2026-10-25 (Yes / Yes* with a very brief reason in Notes); Inclusion_Exclusion.docx 2026-10-27 and the reviewer's answers of 2026-10-27 (clear exclusions are No). |

#### Participant Characteristics

JSON category: `participant_characteristics`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| J (10) | Chronic Condition(s) (type) | `chronic_conditions` | Text; vocabulary J | List recruitment-defining chronic condition names only, using consistent supported names and no parenthetical qualifiers. Put stage, subtype, severity and comorbidity context in Chronic condition details. Distinguish a mixed sample from co-occurring conditions; do not promote incidental symptoms or outcome constructs into recruitment conditions (R1). | N/R if the defining condition cannot be established after review. Retain supported names and flag ambiguity over mixed versus co-occurring conditions in Notes; R6 applies. | Asthma | Q E3:E11; accepted clinical-summary decisions.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| K (11) | Chronic condition details | `chronic_condition_details` | Text | Briefly describe the clinical population: materially relevant stage, subtype, severity/activity, duration, diagnosis, treatment status and comorbidity/exclusion context. Distinguish eligibility restrictions from observed characteristics and eligible from represented subtypes; use all types only if explicit. Exclusion criteria do not prove observed absence. Omit age/language requirements and full inclusion/exclusion checklists from both this value and routine evidence notes; retain only a restriction or conflict essential to clinical meaning. Do not invent an umbrella diagnosis or broaden subtypes (R1). | Retain supported details and identify missing subtype/restriction information or conflicts in Notes. Use N/R when no relevant detail is reported after review; do not invent a clinically convenient summary (R6). | Persistent asthma; stable treatment; severe cardiac comorbidity excluded. | Q F3:F11; earlier explicit K1/K2 decisions supersede F6's optional full-criteria wording; Methods/diagnosis, baseline characteristics and available supplementary methods.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| L (12) | Total (N) | `total_sample_n` | Count | Overall number of participants in the study sample being described. Use the reported population and qualify its stage/timepoint in N at each timepoint or Notes; preserve alternative counts. No mandatory starting-stage or largest-count choice applies. Do not misrepresent measure-specific subsets or expand arithmetic permissions (R2). | Missing preferred starting N alone does not require N/R. Use N/R only when no defensible count is established; retain population/count conflicts (R6). | Illustrative (fictional): 38, qualified in Notes as the reported analyzed study sample; 40 allocated retained in N at each timepoint. | Q G3:G11; lead-approved broader N overrides starting-stage preference; v1 calculation limits. |
| M (13) | N at each time point | `n_at_each_timepoint` | Text | Use compact chronological sample-size entries: timepoint, group and count, with the counted population/entity only where needed. Preserve relevant reported timepoints and distinguish attendance, questionnaire/complete-data samples, valid specimens and analyzed samples. Omit screening/allocation-flow narratives and loss reasons, which belong in Attrition. Use n/N only when both numbers and their relationship are supported. Preserve reported percentages without new conversion, never carry a count to an unsupported visit, and never infer withdrawal from missing visits/specimens or analysis exclusions. Retain unresolved attribution and conflicts in evidence (R2). | Keep known counts/percentages and identify unreported counts, unclear populations or conflicts in Notes. Distinguish an unreported count from a visit that did not occur. N/R when no relevant counts are reported after review; R6 applies. | Baseline: meditation 28, control 27; week 9 questionnaire sample: meditation 26, control 25. | Q H3:H11; explicitly confirmed timepoint definition and accepted BG10 correction in FIELD_DECISIONS_V2; participant flow, follow-up tables and measure-specific analysis samples. H8 is illustrative and does not override H10's source caution.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Meditation Group

JSON category: `meditation_group`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| N (14) | N | `participant_n` | Count | Number of participants in the meditation group, using its reported sample definition. Qualify population/timepoint and preserve alternative counts in N at each timepoint or Notes; clearly identified completer/analyzed counts are usable. Invariant equal counts may resolve ambiguous established arm labels, but not unequal demographics or an unknown stage (R2). | N/A for confirmed absence; N/R when no defensible group count is established. Missing preferred starting N alone does not require N/R; note attribution/conflicts (R6). | Illustrative (fictional): 19 for the meditation group, identified in Notes as analyzed participants; allocated N=20 retained separately. | Q I3:I11; lead-approved broader N; v1 arithmetic limits. |
| O (15) | Mean Age (SD) | `mean_age_sd` | Text | Report age for the correct meditation group and population as Mean (SD) only when both are reported; normalize Mean ± SD to Mean (SD), omitting range, units and commentary from that value. Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope. | N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6). | 48.2 (6.4) | Q J3:J11; accepted interpretation of the specific median/range fallback in FIELD_DECISIONS_V2.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| P (16) | Female (N) | `female_n` | Count | Reported number of female participants in the meditation group, preserving source terminology and population/timepoint. Otherwise apply only the permitted unique-integer percentage conversion with clear female numerator, exact denominator and reported precision; document derivation. Do not infer from names, pronouns or eligibility, distribute overall percentages, or silently resolve conflicting values (R2). | N/A for confirmed absence; N/R if no count meets existing evidence/calculation rules. Preserve percentages, overall statements, uncertainties and count/percentage conflicts in Notes (R6). | Illustrative (fictional): 12 explicitly reported female participants in the meditation group. | Q K3:K11; accepted v1 unique-integer female-count rule. |
| Q (17) | Prior meditation experience | `prior_meditation_experience` | Text | Describe prior meditation exposure in the meditation group, retaining the study's practice type, definition and timeframe and distinguishing restrictions from observed characteristics. Apply a study-wide rule only to groups its wording covers. No recent practice or classes does not establish no lifetime experience (R1, R2). | N/A for confirmed absence; N/R when exposure or a relevant restriction is unreported. Explicit inexperience is content, not missingness; flag conflicting scope (R6). | Illustrative (fictional): Eligibility excluded regular meditation in the preceding 6 months; lifetime experience was not reported. | Q L3:L11; accepted shared-experience scope. |

#### Control group, if applicable

JSON category: `control_group`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| R (18) | N | `participant_n` | Count | Number of participants in the control group, using its reported sample definition. Qualify population/timepoint and preserve alternative counts in N at each timepoint or Notes; clearly identified completer/analyzed counts are usable. Invariant equal counts may resolve ambiguous established arm labels, but not unequal demographics or an unknown stage (R2). | N/A for confirmed absence; N/R when no defensible group count is established. Missing preferred starting N alone does not require N/R; note attribution/conflicts (R6). | Illustrative (fictional): 19 for the control group, identified in Notes as analyzed participants; allocated N=20 retained separately. | Q M3:M11; lead-approved broader N; v1 arithmetic limits. |
| S (19) | Mean Age (SD) | `mean_age_sd` | Text | Report age for the correct control group and population as Mean (SD) only when both are reported; normalize Mean ± SD to Mean (SD), omitting range, units and commentary from that value. Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope. | N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6). | 49.1 (7.2) | Q N3:N11; accepted interpretation of the specific median/range fallback in FIELD_DECISIONS_V2.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| T (20) | Female (N) | `female_n` | Count | Reported number of female participants in the control group, preserving source terminology and population/timepoint. Otherwise apply only the permitted unique-integer percentage conversion with clear female numerator, exact denominator and reported precision; document derivation. Do not infer from names, pronouns or eligibility, distribute overall percentages, or silently resolve conflicting values (R2). | N/A for confirmed absence; N/R if no count meets existing evidence/calculation rules. Preserve percentages, overall statements, uncertainties and count/percentage conflicts in Notes (R6). | Illustrative (fictional): 12 explicitly reported female participants in the control group. | Q O3:O11; accepted v1 unique-integer female-count rule. |
| U (21) | Prior meditation experience | `prior_meditation_experience` | Text | Describe prior meditation exposure in the control group, retaining the study's practice type, definition and timeframe and distinguishing restrictions from observed characteristics. Apply a study-wide rule only to groups its wording covers. No recent practice or classes does not establish no lifetime experience (R1, R2). | N/A for confirmed absence; N/R when exposure or a relevant restriction is unreported. Explicit inexperience is content, not missingness; flag conflicting scope (R6). | Illustrative (fictional): Eligibility excluded regular meditation in the preceding 6 months; lifetime experience was not reported. | Q P3:P11; accepted shared-experience scope. |

#### Comparator group 1, if applicable

JSON category: `comparator_group_1`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| V (22) | N | `participant_n` | Count | Number of participants in the first additional comparator group, using its reported sample definition. Qualify population/timepoint and preserve alternative counts in N at each timepoint or Notes; clearly identified completer/analyzed counts are usable. Invariant equal counts may resolve ambiguous established arm labels, but not unequal demographics or an unknown stage (R2). | N/A for confirmed absence; N/R when no defensible group count is established. Missing preferred starting N alone does not require N/R; note attribution/conflicts (R6). | Illustrative (fictional): 19 for the first additional comparator group, identified in Notes as analyzed participants; allocated N=20 retained separately. | Q Q3:Q11; lead-approved broader N; v1 arithmetic limits; D ¶12,24,30,36,42; approved slot 1. |
| W (23) | Mean Age (SD) | `mean_age_sd` | Text | Report age for the correct first additional comparator group and population as Mean (SD) only when both are reported; normalize Mean ± SD to Mean (SD), omitting range, units and commentary from that value. Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope. | N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6). | 47.6 (6.1) | Q R3:R11; accepted interpretation of the specific median/range fallback in FIELD_DECISIONS_V2; comparator DOCX paragraphs 12, 24, 30, 36, 42; approved v2 slot mapping.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| X (24) | Female (N) | `female_n` | Count | Reported number of female participants in the first additional comparator group, preserving source terminology and population/timepoint. Otherwise apply only the permitted unique-integer percentage conversion with clear female numerator, exact denominator and reported precision; document derivation. Do not infer from names, pronouns or eligibility, distribute overall percentages, or silently resolve conflicting values (R2). | N/A for confirmed absence; N/R if no count meets existing evidence/calculation rules. Preserve percentages, overall statements, uncertainties and count/percentage conflicts in Notes (R6). | Illustrative (fictional): 12 explicitly reported female participants in the first additional comparator group. | Q S3:S11; accepted v1 unique-integer female-count rule; D ¶12,24,30,36,42; approved slot 1. |
| Y (25) | Prior meditation experience | `prior_meditation_experience` | Text | Describe prior meditation exposure in the first additional comparator group, retaining the study's practice type, definition and timeframe and distinguishing restrictions from observed characteristics. Apply a study-wide rule only to groups its wording covers. No recent practice or classes does not establish no lifetime experience (R1, R2). | N/A for confirmed absence; N/R when exposure or a relevant restriction is unreported. Explicit inexperience is content, not missingness; flag conflicting scope (R6). | Illustrative (fictional): Eligibility excluded regular meditation in the preceding 6 months; lifetime experience was not reported. | Q T3:T11; accepted shared-experience scope; D ¶12,24,30,36,42; approved slot 1. |

#### Comparator group 2, if applicable

JSON category: `comparator_group_2`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| Z (26) | N | `participant_n` | Count | Number of participants in the second additional comparator group, using its reported sample definition. Qualify population/timepoint and preserve alternative counts in N at each timepoint or Notes; clearly identified completer/analyzed counts are usable. Invariant equal counts may resolve ambiguous established arm labels, but not unequal demographics or an unknown stage (R2). | N/A for confirmed absence; N/R when no defensible group count is established. Missing preferred starting N alone does not require N/R; note attribution/conflicts (R6). | Illustrative (fictional): 19 for the second additional comparator group, identified in Notes as analyzed participants; allocated N=20 retained separately. | Q Q3:Q11; lead-approved broader N; v1 arithmetic limits; D ¶47,59,65,71,77; approved slot 2. |
| AA (27) | Mean Age (SD) | `mean_age_sd` | Text | Report age for the correct second additional comparator group and population as Mean (SD) only when both are reported; normalize Mean ± SD to Mean (SD), omitting range, units and commentary from that value. Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope. | N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6). | Median 46; range 32–61 (mean/SD unreported) | Q R3:R11; accepted interpretation of the specific median/range fallback in FIELD_DECISIONS_V2; comparator DOCX paragraphs 47, 59, 65, 71, 77 repeat the group fields for comparator 2; approved v2 slot mapping.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AB (28) | Female (N) | `female_n` | Count | Reported number of female participants in the second additional comparator group, preserving source terminology and population/timepoint. Otherwise apply only the permitted unique-integer percentage conversion with clear female numerator, exact denominator and reported precision; document derivation. Do not infer from names, pronouns or eligibility, distribute overall percentages, or silently resolve conflicting values (R2). | N/A for confirmed absence; N/R if no count meets existing evidence/calculation rules. Preserve percentages, overall statements, uncertainties and count/percentage conflicts in Notes (R6). | Illustrative (fictional): 12 explicitly reported female participants in the second additional comparator group. | Q S3:S11; accepted v1 unique-integer female-count rule; D ¶47,59,65,71,77; approved slot 2. |
| AC (29) | Prior meditation experience | `prior_meditation_experience` | Text | Describe prior meditation exposure in the second additional comparator group, retaining the study's practice type, definition and timeframe and distinguishing restrictions from observed characteristics. Apply a study-wide rule only to groups its wording covers. No recent practice or classes does not establish no lifetime experience (R1, R2). | N/A for confirmed absence; N/R when exposure or a relevant restriction is unreported. Explicit inexperience is content, not missingness; flag conflicting scope (R6). | Illustrative (fictional): Eligibility excluded regular meditation in the preceding 6 months; lifetime experience was not reported. | Q T3:T11; accepted shared-experience scope; D ¶47,59,65,71,77; approved slot 2. |

#### Meditation intervention

JSON category: `meditation_intervention`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| AD (30) | Type (e.g., MBSR, MBCT) | `intervention_type` | Text; vocabulary AD | Use a short, consistent programme name only: MBSR, MBSR/MBCT for a supported combined programme, or Smith's mindfulness meditation protocol when identified as that protocol. An adapted MBSR remains MBSR in Type; put adaptations and substantial content differences in Description. No explanatory parentheticals or added training labels. If unnamed, use a concise source-supported name; never infer a standard protocol from familiarity. Preserve actual arm identity and name/content conflicts in evidence (R1, R5). | N/A only for a confirmed absent condition; use a supported descriptive label when no formal name is given, and N/R only when neither a name nor defensible content-based type is established after review. R6 applies. | MBSR | Q U3:U11; Q W6:W7; intervention methods, stated protocol/manual and actual-content description.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AE (31) | Dose (e.g., minutes per day, days per week, total length of time) | `intervention_dose` | Text | Give only prescribed meditation intervention exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Keep source-supported missing-dose qualifications concise and preserve the condition identity (R5). | N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6). | 7 weekly 90-minute sessions: 40 minutes meditation, 50 minutes other activities; prescribed home practice 15 minutes/day. | Q V3:V11; schedule, session protocol, home-practice instructions and adherence evidence for actual practice.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AF (32) | Description | `intervention_description` | Text | Concisely describe the meditation intervention's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5). | N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6). | Group body scan and breath awareness with discussion; chair-based movement substituted for standing exercises. | Q W3:W11; Methods, facilitator/training details and available protocol/manual/supplements.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Control condition

JSON category: `control_condition`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| AG (33) | Type | `intervention_type` | Text; vocabulary AG | Use the short source-supported control name only, without parenthetical descriptions. Preserve its comparison role; wait-list does not mean treatment as usual unless routine care is reported. Put what the control received, matching, and planned later treatment in Description; never imply permanently untreated controls or unsupported matching. Keep source arm identity and name/content conflicts in evidence (R1, R5). | N/A for a confirmed absent control condition; N/R if neither a reported name nor supported content-based label is established after review. Unclear condition existence is not confirmed absence; retain uncertainty under R6. | Wait-list | Q X3:X11; control intervention/procedure/protocol and Q Z3:Z11.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AH (34) | Dose (e.g., minutes per day, days per week, total length of time) | `intervention_dose` | Text | Give only prescribed control condition exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Keep source-supported missing-dose qualifications concise and preserve the condition identity (R5). Use N/A when the control is not an intervention during the comparison period; describe later offered treatment in Description rather than assigning it as control dose. | N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6). | N/A | Q Y3:Y11; schedule, session protocol, home-practice instructions and adherence evidence for actual practice.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AI (35) | Description | `intervention_description` | Text | Concisely describe the control condition's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5). Describe the comparison period and any later intervention separately; a wait-list is not permanently untreated. | N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6). | No programme during the comparison period; the same course offered after follow-up. | Q Z3:Z11; Methods, facilitator/training details and available protocol/manual/supplements; Q X10 governs later intervention and affected outcomes.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Comparator condition(s)

JSON category: `comparator_condition`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| AJ (36) | Type | `intervention_type` | ComparatorTypes; vocabulary AJ | Keep an ordered internal array of concise comparator condition names, one per approved slot, such as CBT. Use no explanatory parentheticals; adaptations and programme content belong in the matching Description. Slot order links each type to its participant group, dose and description. Preserve duplicate labels, absent/unknown placeholders and compound programmes; never deduplicate, reorder, pool or split arms. A comparator may include meditation. Preserve source arm names and material name/content conflicts in evidence. Reviewer-facing display renders plain labels while internal associations remain intact (R1, R5). | Per-slot N/R means an existing condition's type remains unreported after review; N/A means confirmed absence; null means unfilled/unresolved review state. ['N/A'] is the all-absent sentinel only when both slots are confirmed absent. A one-element array requires confirmed absence of slot 2; do not truncate an unknown second slot. Apply the common structural contract and R6. | ["CBT", "CBT"] | Q AA3:AA11; comparator DOCX paragraphs 8, 93–95; latest lead-approved ordered-array/slot-preservation contract, including duplicates and per-slot missingness.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AK (37) | Dose (e.g., minutes per day, days per week, total length of time) - 1 | `intervention_dose_1` | Text | Give only prescribed first comparator condition exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Keep source-supported missing-dose qualifications concise and preserve the condition identity (R5). | N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6). | 5 weekly 50-minute sessions; prescribed home exercises 10 minutes/day. | Q AB3:AB11; schedule, session protocol, home-practice instructions and adherence evidence for actual practice; comparator DOCX paragraphs 96–101; approved comparator slot contract.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AL (38) | Description - 1 | `intervention_description_1` | Text | Concisely describe the first comparator condition's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5). | N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6). | Individual cognitive restructuring and behavioural exercises. | Q AC3:AC11; Methods, facilitator/training details and available protocol/manual/supplements; comparator DOCX paragraphs 102–107 for slot structure; Q overrides its subjective-experience placement.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AM (39) | Dose (e.g., minutes per day, days per week, total length of time) - 2 | `intervention_dose_2` | Text | Give only prescribed second comparator condition exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Keep source-supported missing-dose qualifications concise and preserve the condition identity (R5). | N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6). | 5 weekly 50-minute sessions; prescribed home exercises 10 minutes/day. | Q AB3:AB11; schedule, session protocol, home-practice instructions and adherence evidence for actual practice; comparator DOCX paragraphs 108–113; approved comparator slot contract.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AN (40) | Description - 2 | `intervention_description_2` | Text | Concisely describe the second comparator condition's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5). | N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6). | Group cognitive restructuring and behavioural exercises. | Q AC3:AC11; Methods, facilitator/training details and available protocol/manual/supplements; comparator DOCX paragraphs 114–119 for slot structure; Q overrides its subjective-experience placement.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Baseline / Moderator Measures

JSON category: `baseline_moderator_measures`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| AO (41) | Characteristics / moderators (type) (e.g. ethnicity, socioeconomic status, pre-intervention meditation frequency) | `characteristics_measures` | Text; vocabulary AO | Return a bare list of measured baseline characteristic/moderator types, with short consistent names only. Never include gender/sex already covered by group fields, lead-in text, parenthetical subtype lists, results, correlations or explanations of analytical use. Include a characteristic explicitly measured even when its values are absent. Do not call a correlate a moderator without the reported analysis; place meaningful analytical role and findings in Measures (R1, R4). | Retain named measured characteristics when their results are unavailable; lack of table values is not N/A. N/R when measurement is not established after review; flag conflicting Methods/Results/table accounts in Notes. R6 applies. | Education; disease duration; symptom severity | Q AD3:AD11; particularly AD4/AD10 measurement-versus-result distinction; accepted baseline/moderator guidance.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AP (42) | Measures | `characteristics` | Text | Write a short sentence-style summary of reported significant baseline group differences, or reported lack of such differences, and the overall population composition, overrepresented subgroups and source-supported generalizability limits. Do not copy baseline tables, percentages or every descriptive value; absence of a reported test is not proof of no differences, and nonsignificance is not equivalence. Include material moderator/predictor roles when supported without promoting correlation to moderation. Generalizability belongs here rather than duplicated in Notes; do not invent limits from demographics alone (R1, R4). | Retain supported characteristic/role information and identify absent results; N/R if none can be established after review. Note measurement/role uncertainty and source conflicts rather than inventing a baseline or moderation finding (R6). | No significant baseline differences were reported. Highly educated participants were overrepresented, limiting generalizability as the authors noted. | Q AE3:AE11; Q AD5:AD7; common outcome-summary rules including Q AK4/AQ4/AW4; Methods/measures/statistical analysis, baseline table and Results.; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Psychological Measures

JSON category: `psychological_measures`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| AQ (43) | Present? (Yes/No) | `psychological_outcome_present` | Presence | Whether psychological outcomes were assessed in this study, independently of usable or significant findings. Use the described assessment purpose; background mentions, eligibility-only tests and baseline-only descriptive characteristics do not establish an outcome assessment (R3). | Yes/No once assessed; unresolved presence is null with a note. Missing findings do not mean No; retain baseline-only details under R3. | Yes — stress was assessed at baseline and follow-up, although results were not reported. | Q AF3:AF11; v1 Presence/baseline-only rule |
| AR (44) | Type (e.g. QOL, symptom severity, mental health questionaire) | `psychological_measure_type` | Text; vocabulary AR | List the psychological instruments actually used by concise official name, with reported instrument abbreviations permitted in parentheses. List each parent instrument once; put subscales, constructs, adaptations and explanation in Details. Preserve supported psychological/biological overlap in both relevant type fields; never substitute a construct for an instrument name unless no name is reported. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | Example Symptom Inventory (ESI-12) | Q AG3:AG11; Q AN10; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AS (45) | Details | `psychological_measure_details` | Text | State which construct each administered instrument/subscale measures, with reported item count, scoring/range/direction and adaptations essential to interpretation. Keep this brief; omit questionnaire administration logistics and unadministered subscales. Do not invent missing item counts, score direction, validation or measurement detail; results belong in Outcomes. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | ESI-12 measures symptom burden using 12 items scored 0–3; higher totals indicate greater burden. | Q AH3:AH11; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AT (46) | Timepoints | `psychological_timepoints` | Text | Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. | N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only timing even when Presence is No (R3, R6). | Baseline; week 9; month 4 | Q AI3:AI11; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AU (47) | Outcomes | `psychological_outcomes` | Text | Report concise psychological outcomes with the measure/construct, group/comparison, timepoint and relevant population. Label what each result number represents in parentheses, such as (M diff. = value), (M = value; SD = value) or a source-named estimate, retaining units. Include relevant reported effect sizes; omit p-values, confidence intervals and test statistics from the value. Preserve direction, material null/mixed findings and uncertainty in words. Distinguish within-group change from between-group differences and preserve conflicting sources in evidence/Notes. Only permitted comparable reported-mean differences may be requested under R4; do not derive effect sizes or discard a finding because no numerical estimate is reported. | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Week 9 symptom burden, meditation minus control: (M diff. = −2.4 points); (Cohen's d = −0.3). | Q AJ3:AJ11; FIELD_DECISIONS_V2.md: Outcomes and short results; Statistics and examples; v1 calculation rules; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AV (48) | Key results | `psychological_key_results` | Text | Summarize principal psychological findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Symptom burden (ESI-12) improved more with meditation than control at week 9; the difference was not sustained at month 4. | Q AK3:AK11; FIELD_DECISIONS_V2.md: Outcomes and short results; Statistics and examples; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Biological Measures

JSON category: `biological_measures`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| AW (49) | Present? (Yes/No) | `biological_outcome_present` | Presence | Whether biological or physiological outcomes were assessed in this study, independently of usable or significant findings. Preserve the reported assessment purpose; background, eligibility-only measurements and baseline-only descriptive characteristics do not establish an outcome assessment (R3). | Yes/No once assessed; unresolved presence is null with a note. Missing findings do not mean No; retain baseline-only details under R3. | Yes — a biological marker was collected as an outcome, but results were not reported. | Q AL3:AL11; v1 Presence/baseline-only rule |
| AX (50) | Type (e.g. cortisol levels, immune markers) | `biological_measure_type` | Text; vocabulary AX | Use a short list of names only, without parenthetical explanations (instrument abbreviations alone are permitted). Put subscales, procedures and qualifications in Details. List the specific biological markers, physiological measurements or clinical observation instruments/assays assessed. Prefer specific reported names; retain a general term such as inflammatory biomarkers when it is the only supported identifier and flag the ambiguity. Put assay/collection procedures in Details and exclude background-only mentions. Preserve supported psychological/biological overlap in both relevant type fields. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | Resting heart rate | Q AM3:AM11; Q AN10; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AY (51) | Details | `biological_measure_details` | Text | Briefly identify the construct each biological measurement assesses, with reported scoring/units and specimen/assay or sampling conditions only where needed to interpret it. Do not invent item counts for biomarkers, unreported validation, unstated constructs or acquisition detail. Keep results in Outcomes. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | Resting pulse in beats/minute, recorded after seated rest. | Q AN3:AN11; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| AZ (52) | Timepoints | `biological_timepoints` | Text | Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. | N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only timing even when Presence is No (R3, R6). | Baseline; week 9 | Q AO3:AO11; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BA (53) | Outcomes | `biological_outcomes` | Text | Report concise biological outcomes with the measure/construct, group/comparison, timepoint and relevant population. Label what each result number represents in parentheses, such as (M diff. = value), (M = value; SD = value) or a source-named estimate, retaining units. Include relevant reported effect sizes; omit p-values, confidence intervals and test statistics from the value. Preserve direction, material null/mixed findings and uncertainty in words. Distinguish within-group change from between-group differences and preserve conflicting sources in evidence/Notes. Only permitted comparable reported-mean differences may be requested under R4; do not derive effect sizes or discard a finding because no numerical estimate is reported. | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Week 9 resting heart rate, meditation minus control: (M diff. = −3 beats/minute). | Q AP3:AP11; FIELD_DECISIONS_V2.md: Outcomes and short results; Statistics and examples; v1 calculation rules; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BB (54) | Key results | `biological_key_results` | Text | Summarize principal biological findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Resting heart rate was lower with meditation than control at week 9; clinical importance was not established. | Q AQ3:AQ11; FIELD_DECISIONS_V2.md: Outcomes and short results; Statistics and examples; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Neural Measures

JSON category: `neural_measures`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| BC (55) | Present? (Yes/No) | `neuroimaging_outcome_present` | Presence | Whether a neural signal or imaging feature was assessed as a study outcome, independently of reported findings. Distinguish outcome assessment from recording/acquisition, diagnostic screening and baseline-only descriptions. Data collection with an unclear outcome role requires review rather than an assumed Yes (R3). | Yes/No once assessed; unresolved outcome role is null with a note. Missing findings do not mean No; retain baseline-only details under R3. | Yes — EEG was assessed as an outcome at baseline and follow-up, although results were not reported. | Q AR3:AR11, AS4:AS10; v1 Presence/baseline-only rule |
| BD (56) | Type (e.g. fMRI, EEG)) | `neuroimaging_measure_type` | Text; vocabulary BD | Use a short list of names only, without parenthetical explanations (instrument abbreviations alone are permitted). Put subscales, procedures and qualifications in Details. List actual neural recording or imaging methods used for outcome assessment, such as EEG, fMRI, structural MRI or PET. Distinguish an outcome modality from diagnostic/screening scans or acquisition with an unclear outcome role; preserve the uncertainty for review. Put task, regions, preprocessing and analytic procedures in Details. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | EEG | Q AS3:AS11; FIELD_DECISIONS_V2.md: Domain overlap and neural acquisition; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BE (57) | Details | `neuroimaging_measure_details` | Text | Briefly identify the neural construct or signal assessed, with the reported task/resting condition, relevant regions and scoring/analysis needed to interpret it. Keep only essential acquisition/preprocessing context; do not invent item counts, a mechanism, unreported procedure or scoring. Results belong in Outcomes. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | EEG assessed resting alpha-band activity during eyes-closed recording. | Q AT3:AT11; Q AS5; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BF (58) | Timepoints | `neuroimaging_timepoints` | Text | Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. | N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only timing even when Presence is No (R3, R6). | Baseline; post-programme | Q AU3:AU11; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BG (59) | Outcomes | `neuroimaging_outcomes` | Text | Report concise neural outcomes with the measure/construct, group/comparison, timepoint and relevant population. Label what each result number represents in parentheses, such as (M diff. = value), (M = value; SD = value) or a source-named estimate, retaining units. Include relevant reported effect sizes; omit p-values, confidence intervals and test statistics from the value. Preserve direction, material null/mixed findings and uncertainty in words. Distinguish within-group change from between-group differences and preserve conflicting sources in evidence/Notes. Only permitted comparable reported-mean differences may be requested under R4; do not derive effect sizes or discard a finding because no numerical estimate is reported. | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Post-programme alpha power, meditation minus control: (M diff. = 0.6 microvolt-squared). | Q AV3:AV11; FIELD_DECISIONS_V2.md: Outcomes and short results; Statistics and examples; v1 calculation rules; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BH (60) | Key results | `neuroimaging_key_results` | Text | Summarize principal neural findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Resting alpha activity (EEG) increased more with meditation than control; a functional mechanism was not established. | Q AW3:AW11; FIELD_DECISIONS_V2.md: Outcomes and short results; Statistics and examples; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Phenomenological Assessment

JSON category: `phenomenological_assessment`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| BI (61) | Present? (Yes/No) | `qualitative_outcome_present` | Presence | Whether participants’ experiences were systematically assessed as an outcome, independently of reported findings. Interviews or open-ended questionnaires may establish Yes; isolated quotations alone may be insufficient. Background, eligibility-only or baseline-only information does not establish an outcome assessment (R3). | Yes/No once assessed; unclear systematic-assessment status is null with a note. Missing findings do not mean No; retain baseline-only details under R3. | Yes — participants completed open-ended interviews after the intervention, although findings were not reported. | Q AX3:AX11; v1 Presence/baseline-only rule |
| BJ (62) | Type (e.g. IPA, interviews) | `qualitative_method_type` | Text; vocabulary BJ | Use a short list of names only, without parenthetical explanations (instrument abbreviations alone are permitted). Put subscales, procedures and qualifications in Details. List the phenomenological instruments, interviews, assessments or qualitative data sources actually used, using a descriptive term when no official name is reported. Distinguish collection methods from analytic approaches such as IPA. An interview consisting only of scaled psychological instruments is not a qualitative assessment; a phenomenological tool combining open-ended and discrete measures belongs primarily here, with its reported purpose preserved. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | Semi-structured interviews | Q AY3:AY11; FIELD_DECISIONS_V2.md: Domain overlap and neural acquisition; Qualitative reporting; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BK (63) | Details | `qualitative_method_details` | Text | Briefly identify the experience/construct assessed and the qualitative collection and analytic approach. Include reported item counts or scoring only for instruments that actually have them; open-ended themes need no numerical scoring. Preserve essential respondent/sample and method limitations without administrative detail. Do not invent validation, methods or findings. | N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only methods even when Presence is No; unresolved presence does not justify blanket N/A (R3, R6). | Interviews explored coping with symptoms; thematic analysis identified shared and contrasting experiences. | Q AZ3:AZ11; Q AY8; FIELD_DECISIONS_V2.md: Qualitative reporting; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BL (64) | Timepoints | `qualitative_timepoints` | Text | Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. | N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors. N/A only when no applicable assessment or baseline measurement exists. Preserve reported baseline-only timing even when Presence is No (R3, R6). | Post-programme | Q BA3:BA11; v1 shared missingness and baseline-only convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BM (65) | Outcomes | `qualitative_outcomes` | Text | Report concise author-supported qualitative themes and participant accounts, including important negative/minority experiences, barriers and facilitators. Retain respondent/group, timepoint and sample context needed for interpretation; do not infer prevalence from selected quotations or turn perceived benefit into efficacy. Qualitative themes stay qualitative: no invented numbers or required statistic labels. For actual reported numerical ratings/counts, label the statistic and denominator where supported, retain relevant effect sizes, and omit p-values/CIs/test statistics. Preserve mixed/conflicting findings; numerical calculations remain limited by R4. | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Themes: greater acceptance of symptoms; difficulty sustaining practice during symptom flares. | Q BB3:BB11; FIELD_DECISIONS_V2.md: Qualitative reporting; Outcomes and short results; v1 calculation rules; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BN (66) | Key results | `qualitative_key_results` | Text | Summarize principal experiential findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). | N/R when an outcome assessment is described but its results are unavailable; do not substitute no effect. N/A when there is no outcome assessment, including baseline-only descriptive assessment. Preserve actual null findings as results; unresolved presence requires review rather than blanket N/A (R3, R6). | Symptom acceptance (semi-structured interviews) improved in participants' accounts, while symptom flares remained a barrier to practice. | Q BC3:BC11; FIELD_DECISIONS_V2.md: Qualitative reporting; Outcomes and short results; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |

#### Other

JSON category: `other`.

| Column | Excel header | JSON field key | Type / allowed values | Definition | Missingness / uncertainty | Example | Source |
|---|---|---|---|---|---|---|---|
| BO (67) | Adverse effects | `adverse_effects` | Text | Record harms, adverse events and negative experiences, including reported symptoms, counts, severity/seriousness, persistence, attribution and related withdrawals. Distinguish absence of all events from absence of serious events only. Retain contradictory statements and relevant qualitative experiences without overstating treatment causation. | N/R if harms are unreported; not assessed requires evidence. Preserve explicit absence/zero and contradictions; silence is not safety (R6). | No serious events reported; one participant described a transient headache during practice. | Q BD3:BD11 |
| BP (68) | Adherence | `adherence` | Text | Briefly report the supported adherence/engagement result or design requirement. When session attendance or practice thresholds determine analysis eligibility, describe that requirement instead of N/R alone, and say when actual adherence was unreported. A requirement does not prove participants complied or establish adherence for all assigned participants. Distinguish attendance, practice and analysis subsets with the relevant group/denominator; put attendance detail, measurement methods and adherence-outcome relationships in Adherence details. Prescribed exposure belongs in Dose. | N/R only when neither adherence results nor a relevant design/analysis requirement is reported. If only a requirement is known, retain it and qualify actual adherence as unreported. Completion alone does not establish adherence. Preserve explicit zero and partial/subset reporting; N/A only when genuinely inapplicable (R6). | Analysis required attendance at 5 of 7 sessions; actual attendance distribution unreported. | Q BE3:BE11; FIELD_DECISIONS_V2.md: Harms, adherence and disclosures; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BQ (69) | Adherence details | `adherence_details` | Text | Briefly report attendance/practice detail, how adherence was measured and whether it related to outcomes, preserving the direction and construct of a supported relationship. Prioritize the relationship over descriptions of a graph or administrative procedure. Distinguish a design threshold from observed compliance and assigned participants from responders/analysis subsets; correlation does not establish causation. Keep important completeness limits and contradictions, without duplicating prescribed dose or the headline adherence answer. | Retain known measurement details and mark unreported parts N/R. If home practice was prescribed but actual practice was not measured/reported, state that distinction; do not fabricate completed dose. N/A only if genuinely inapplicable (R6). | Attendance logs determined analysis eligibility. Greater reported home practice correlated with lower symptom burden; this did not establish causation. | Q BF3:BF11; FIELD_DECISIONS_V2.md: Harms, adherence and disclosures; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BR (70) | Attrition | `attrition` | Text | Use concise group-specific attrition entries: supported n/N at the relevant timepoint (reason), omitting the full screening/flow-diagram narrative. If a denominator is unreported or incompatible, retain a labeled reported count/proportion without inventing n/N. Do not calculate attrition by subtracting samples or sum events. Distinguish established withdrawal/loss from missed assessments, missing specimens and analysis exclusions; these alone never establish permanent withdrawal. Put measure-specific availability in N at each timepoint. Preserve essential source qualifications and unknown reasons without treating an unexplained smaller N as attrition. | N/R when attrition information is not reported; an unexplained smaller analysis N does not establish attrition. Use reason not reported only when attrition itself is established. Preserve an explicit no-attrition statement and apply N/A only when genuinely inapplicable (R6). | Week 9: meditation 2/28 (relocation); control 1/27 (reason unreported). | Q BG3:BG11; Explicit lead-adopted BG10 correction, 2026-10-21, recorded in FIELD_DECISIONS_V2.md: Attrition; Q H5; BG8 example remains unadjudicated; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BS (71) | Risk of bias | `risk_of_bias` | Text | Record disclosed funding, conflicts, financial relationships and programme ownership/authorship/development. Preserve explicit no-conflict declarations alongside funding and ownership facts. This field summarizes disclosures, not formal methodological risk-of-bias ratings; neither funding nor programme ownership alone establishes bias or misconduct. | No requires explicit absence of relevant conflicts/interests; silence is N/R. Retain known disclosures, identify missing parts and preserve contradictions (R6). | University grant funded the study; authors declared no conflicts; one author developed the intervention programme. | Q BH3:BH11; v1 disclosure-field convention |
| BT (72) | Notes | `notes` | Text | Keep only material source conflicts, ambiguous arm assignments, unavailable-source limitations and unresolved scientific/extraction decisions not adequately captured elsewhere. Qualify defensible answers without repeating main values, full eligibility lists, table dumps, routine source commentary or internal validator messages. Put population composition and generalizability in baseline Measures. Preserve a limitation here only when it needs independent explanation; Notes do not replace main fields or establish reviewer verification. | Use the literal text None after review finds no material note; JSON null is permitted only while unfilled under R6. Do not disguise unresolved/source-coverage problems as None or N/R. | None | Q BI3:BI11; v1 Notes definition and shared unfilled-value convention; reviewer-guidance-v1: New rules and workbook comments, 2026-10-23 (Study ID/DOI excluded) |
| BU (73) | Extracted by | `extracted_by` | Admin | Name or initials of the person or system that actually performed this extraction, supplied by the workflow. Record the actual extractor rather than an author or reviewer, and do not inherit attribution from another record (R6). | JSON null while attribution is genuinely unfilled; never invent a name or reuse another record’s extractor attribution (R6). | AI | v1 Extracted by/Admin convention |
| BV (74) | Verification | `verification` | Admin | Reviewer verification status or comments actually supplied by the review workflow. Record the supplied review result; extraction completion, technical validation success or agreement with a workbook does not independently establish reviewer verification or factual correctness (R6). | JSON null until reviewer verification is supplied; do not infer a verified status from extraction, technical checks or workbook agreement (R6). | null until reviewer verification is supplied | v1 Verification/Admin convention |

### Workbook dropdown vocabularies

The 10 stored vocabularies in the incoming 74-column workbook occur at **H, J, AD, AG, AJ, AO, AR, AX, BD and BJ**. Their contents match the v1 source lists after relocation. The inventory below preserves source order, spelling, capitalization and duplicates; these are preferred open labels, not exhaustive enums. N/R remains permitted even where a dropdown omits it. The exact inventory and original/target positions are recorded in the [v2 review](docs/history/SCHEMA_V2_REVIEW.md#vocabulary-and-workbook-boundaries).

The incoming workbook's scalar AJ list is `CBT,N/A`; it neither implements the ordered array nor proves Excel multi-select support. Future AJ serialization/validation must follow the specification above. The control list spills into AF520:AG1002, although AF is meditation description; the target associates that vocabulary with AG only. Six stored lists concatenate quoted fragments. Interactive Excel validation behavior has not been tested or changed. Diabetes is duplicated, and Treatment-as-usal, hypertenson and Nijmegan remain source spellings to review. The detailed medication label with internal semicolons remains preserved. No source or active workbook was edited to produce this dictionary.

#### Vocabulary H: Study Design

- Randomized controlled trial
- Acceptability and feasibility study
- Pilot study
- Observational
- Longitudinal
- Cross-sectional
- Prospective
- Exploratory
- Uncontrolled/Single-arm
- Unblinded
- Single-blinded
- Double-blinded
- Non-randomized controlled trial (quasi-experimental)
- Multicentre

#### Vocabulary J: Chronic Condition(s) (type)

- CVD
- Asthma
- Diabetes
- HIV
- IBD
- IBS
- Lupus erythematosus
- Multiple Sclerosis
- Parkinson's
- Alzheimer's
- PCOS
- POTS
- Endometriosis
- Kidney failure
- Diabetes
- Rheumatoid arthritis
- Chronic kidney disease
- COPD

#### Vocabulary AD: Type (e.g., MBSR, MBCT)

- MBSR
- Mindful walking
- Mindful eating
- MBCT
- Mindfulness-based art therapy
- Hemomindful program
- Mindfulness-based lifestyle program
- Stress management programme
- MBSR/MBCT
- Smith's mindfulness meditation protocol
- Headspace (digital mindfulness app)
- MINDEX (Online Mindfulness-based Stress Reduction with Daily Exercise)
- Integrated Mindfulness-Based Programme (IMBP; CRM + MBSR)
- Digital mindfulness-based intervention (audio-guided meditations)

#### Vocabulary AG: Type

- Active/attention control (relaxation)
- Health Enhancement Program (HEP)
- Educational control
- N/A
- Treatment-as-usal
- Wait-listed

#### Vocabulary AJ: Type

- CBT
- N/A

#### Vocabulary AO: Characteristics / moderators (type) (e.g. ethnicity, socioeconomic status, pre-intervention meditation frequency)

- Race
- Live alone or with family
- Education
- Employment
- Economic level
- Previous treatment duration
- Comorbidities
- Use of psychotropic medication
- Disease onset/duration
- Country of birth
- Marital status
- Smoking status
- Study site
- Disease Severity
- Intervention adherence
- Spouse HIV infection
- History of sexual abuse
- History of domestic violence
- Condition type
- Expanded disability status scale (EDSS)
- BMI
- Healthcare utilisation
- Routine clinical data
- General health status
- Nutritional status
- Coping ability
- Daily sleeping hours
- Weekly exercise hours
- Previous engagement with psychotherapy
- Meditation experience
- Weekly internet use
- Ethnicity
- Nationality
- Family Status
- anti-hypertensive medication classes (ACEI/ARB; CCB; diuretics; beta-blockers; alpha-blockers)
- hypertenson
- eGFR
- diabetes
- hospital site
- IBD type (CD/UC)
- stoma
- medication class
- concurrent psychological treatment
- Disease status
- Prior surgery
- Living condition
- Disease family history
- Religion
- Insurance status
- CD4+ T-cell count
- Sexual orientation
- Gender
- Residence
- FEV1%
- PHQ-15 (somatic symptoms)
- PHQ-9 (depression)
- Previous mental health treatment
- Previous disease treatments
- Previous mind-body intervention experience

#### Vocabulary AR: Type (e.g. QOL, symptom severity, mental health questionaire)

- Profile of Chronic Pain: Screen (PCP:S) scale
- Mini-mental state examination (MMSE)
- Parkinson's disease Questionnaire (PDQ-39)
- Connor-Davidson resilience scale (CD-RISC)
- Depression Anxiety Stress Scale (DASS)
- Health Behaviors Questionnaire (HBQ)
- Multiple sclerosis international quality of life (MusiQoL) questionnaire
- Stress visual analogue scale (sVAS)
- Asthma Control Questionnaire (ACQ)
- Hospital Anxiety and Depression Scale (HADS)
- State-Trait Anxiety Inventory (STAI)
- Nijmegan Questionnaire (NQ)
- Mindful Attention Awareness Scale (MAAS)
- Medical Adherence Report Scale - Asthma (MARS-A)
- Asthma Quality of Life Questionnaire (AQLQ)
- Cohen Perceived Stress Scale (PSS)
- Fatigue Severity Scale (FSS)
- Difficulties in Emotion Regulation Scale (DERS)
- Five Facet Mindfulness Questionnaire (FFMQ)
- Stroop task
- Tower of London task (TOL)
- Wisconsin Card Sorting Task (WCST)
- Philadelphia Mindfulness Scale (PHLMS)
- N/A
- Kidney Disease Quality of Life (KDQOL-36)
- Emotion Regulation Questionnaire (ERQ)
- Perseverative Thinking Questionnaire (PTQ)
- Five Facet Mindfulness Questionnaire-Short Form (FFMQ-SF)
- Self-Compassion Scale-Short Form (SCS-SF)
- Mental Health Continuum-Short Form (MHC-SF)
- Pittsburgh Sleep Quality Index (PSQI)
- Functional Assessment of Chronic Illness Therapy-Fatigue (FACIT-F)
- IBD-Control
- Short Inflammatory Bowel Disease Questionnaire (SIBDQ)
- Generalized Anxiety Disorder-7 (GAD-7)
- Patient Health Questionnaire-9 (PHQ-9)
- Short Health Scale (SHS)
- PTSD Checklist-Civilian Version (PCL-C)
- Ruminative Responses Scale (RRS)
- Short Inventory of Mindfulness (SIM-C)
- Perceived Stress Scale (PSS-10)
- COPD Assessment Test (CAT)
- Chronic Respiratory Disease Questionnaire Self-Administered Standardized (CRQ-SAS)
- Client Satisfaction Questionnaire (CSQ-8)
- Perceived stress single-item 5-point scale

#### Vocabulary AX: Type (e.g. cortisol levels, immune markers)

- Inflammatory biomarkers
- Salivary cortisol
- Forced expiratory volume in first second of exhalation (FEV1)
- Forced vital capacity (FVC)
- N/A
- C-reactive protein (CRP)
- Tumor necrosis factor-alpha (TNF-a)
- Interleukin-6 (IL-6)
- Muscle sympathetic nerve activity (MSNA)
- Fecal calprotectin
- Hemoglobin
- Albumin
- Hair cortisol concentration
- Heart rate variability (RMSSD)
- Skin conductance level
- Resting BP
- Cardiac baroreflex sensitivity (cBRS)
- beat-beat BP
- Heart rate

#### Vocabulary BD: Type (e.g. fMRI, EEG))

- fMRI
- EEG
- N/A

#### Vocabulary BJ: Type (e.g. IPA, interviews)

- Semi-structured qualitative individual interviews
- Semi-structured phone interviews
- Focus group
- N/A

### Source discrepancies and reviewer notes

The [v2 provenance/migration review](docs/history/SCHEMA_V2_REVIEW.md) and remaining-attention record (local archive: `docs/REMAINING_REVIEW_QUESTIONS.md`) retain paper-specific disagreements, incomplete examples, workbook mechanics and future engineering work. Original v1 source discrepancies and adopted reference corrections remain in the [historical schema review](docs/history/SCHEMA_V1_REVIEW.md). Their old cell addresses refer to v1/reference workbooks, not the shifted target map. A new definition or column mapping does not certify or correct any paper value.

## JSON Structure

One object represents one paper/extraction row and contains `schema_version: "v2"` plus the **15 category objects in workbook order**. Each category contains exactly the mapped keys, totaling **74 mapped fields**, plus the version metadata. All mapped keys remain present, including unused slots. All narrative lists remain strings; the sole mapped array is `comparator_condition.intervention_type`. Counts/years are numbers or their permitted missing markers; IDs, N/R, N/A and categorical responses are strings; null is unquoted. Source arm names and population/timepoint qualifications belong in existing narratives/Notes or separate evidence metadata, not additional unapproved spreadsheet columns.

Legacy v1 JSON keeps its own schema version. Do not rename old keys, add absent-arm claims, reinterpret eligibility or restamp saved results automatically. The [complete migration map](docs/history/SCHEMA_V2_REVIEW.md#v1-to-v2-field-map) describes a future coordinated migration; it is not an executable conversion.

### Historical structural example (v2, before reviewer guidance)

This pre-guidance example preserves the original structural specification, not the current presentation style. For current concise values and placement, use [REVIEWER_GUIDANCE](docs/REVIEWER_GUIDANCE.md) and the fictional examples in the current prompts.

The following is a **wholly fictional four-arm record**, not a Golden/reference paper. `example_study.pdf` has no review ID, so Study ID is null. It demonstrates reported week-8 analysis Ns distinct from baseline allocation, two distinct CBT comparators, a labeled median/IQR, a missing visit that does not establish withdrawal, described biological assessment without findings, and a permitted calculated PSS mean difference. The numbers are invented solely to show the contract and do not authorize new arithmetic. Eligibility Yes illustrates the inclusion field; the current runtime writes it after extraction. The same example as JSON (local archive: `docs/reviews/2026-10-21-schema-v2/fictional_record.json`) and focused comparator scenarios (local archive: `docs/reviews/2026-10-21-schema-v2/comparator_examples.json`) are specification artifacts.

```json
{
  "schema_version": "v2",
  "study_characteristics": {
    "study_id": null,
    "first_author": "Example, Researcher",
    "publication_year": 2024,
    "paper_title": "Illustrative meditation study in adults with a chronic physical condition",
    "journal": "Illustrative Journal",
    "doi": "N/R",
    "country": "Australia",
    "study_design": "Randomized controlled trial, Prospective",
    "meets_inclusion_criteria": "Yes"
  },
  "participant_characteristics": {
    "chronic_conditions": "Kidney failure",
    "chronic_condition_details": "Adults receiving hemodialysis for at least 3 months.",
    "total_sample_n": 74,
    "n_at_each_timepoint": "Baseline: 80 randomized, 20 per arm. Week 8: 74 complete-case analysis participants (Meditation 18, Control 19, Comparator 1 18, Comparator 2 19). A control participant missed week 8 and returned at week 12; no overall week-12 N reported."
  },
  "meditation_group": {
    "participant_n": 18,
    "mean_age_sd": "52.5 (12.0)",
    "female_n": 12,
    "prior_meditation_experience": "No regular meditation practice in the preceding 12 months (eligibility restriction)."
  },
  "control_group": {
    "participant_n": 19,
    "mean_age_sd": "54.0 (11.0)",
    "female_n": 11,
    "prior_meditation_experience": "No regular meditation practice in the preceding 12 months (eligibility restriction)."
  },
  "comparator_group_1": {
    "participant_n": 18,
    "mean_age_sd": "Median: 50 (IQR: 43–60)",
    "female_n": 9,
    "prior_meditation_experience": "No regular meditation practice in the preceding 12 months (eligibility restriction)."
  },
  "comparator_group_2": {
    "participant_n": 19,
    "mean_age_sd": "51.0 (10.0)",
    "female_n": 10,
    "prior_meditation_experience": "No regular meditation practice in the preceding 12 months (eligibility restriction)."
  },
  "meditation_intervention": {
    "intervention_type": "Adapted MBSR",
    "intervention_dose": "8 total weekly sessions, 60 minutes each.",
    "intervention_description": "Instructor-led seated mindfulness practices adapted for fatigue during treatment."
  },
  "control_condition": {
    "intervention_type": "Wait-listed",
    "intervention_dose": "N/A",
    "intervention_description": "Usual care during the study; intervention offered after follow-up."
  },
  "comparator_condition": {
    "intervention_type": [
      "CBT",
      "CBT"
    ],
    "intervention_dose_1": "8 weekly 90-minute individual sessions.",
    "intervention_description_1": "Individual therapist-led cognitive restructuring and activity planning; programme label CBT.",
    "intervention_dose_2": "8 weekly 60-minute group sessions.",
    "intervention_description_2": "Group therapist-led cognitive restructuring and activity planning; programme label CBT."
  },
  "baseline_moderator_measures": {
    "characteristics_measures": "Education, Economic level",
    "characteristics": "The authors reported no between-group baseline differences in education or economic level."
  },
  "psychological_measures": {
    "psychological_outcome_present": "Yes",
    "psychological_measure_type": "Cohen Perceived Stress Scale (PSS)",
    "psychological_measure_details": "Questionnaire assessing perceived stress.",
    "psychological_timepoints": "Baseline, immediately post-intervention",
    "psychological_outcomes": "Week-8 complete-case PSS mean (SD): Meditation 18 (4), n=18; Control 22 (5), n=19. Calculated difference: -4 points, Meditation minus Control. Reported effect size and significance N/R; comparator results N/R.",
    "psychological_key_results": "Observed week-8 stress scores were lower for meditation than control; statistical significance and comparator findings were not reported."
  },
  "biological_measures": {
    "biological_outcome_present": "Yes",
    "biological_measure_type": "Salivary cortisol",
    "biological_measure_details": "Morning saliva collection; assay details N/R.",
    "biological_timepoints": "Baseline, immediately post-intervention",
    "biological_outcomes": "N/R",
    "biological_key_results": "N/R"
  },
  "neural_measures": {
    "neuroimaging_outcome_present": "No",
    "neuroimaging_measure_type": "N/A",
    "neuroimaging_measure_details": "N/A",
    "neuroimaging_timepoints": "N/A",
    "neuroimaging_outcomes": "N/A",
    "neuroimaging_key_results": "N/A"
  },
  "phenomenological_assessment": {
    "qualitative_outcome_present": "No",
    "qualitative_method_type": "N/A",
    "qualitative_method_details": "N/A",
    "qualitative_timepoints": "N/A",
    "qualitative_outcomes": "N/A",
    "qualitative_key_results": "N/A"
  },
  "other": {
    "adverse_effects": "N/R",
    "adherence": "16/18 meditation analysis participants reported attending at least four sessions; attendance for all 20 assigned participants N/R.",
    "adherence_details": "Attendance was logged by session; home practice N/R. The reported adherence denominator is the analysis subset.",
    "attrition": "1/20 meditation participants withdrew before week 8; reason N/R. One control participant missed week 8 and returned at week 12. Other analysis exclusions do not establish withdrawal; study status N/R.",
    "risk_of_bias": "N/R",
    "notes": "Entire record is fictional. Reported total and group Ns and female counts describe the week-8 complete-case population, not allocation; no total or female count is derived. Comparator 1 is the paper arm named Individual CBT and Comparator 2 is Group CBT; equal programme types do not merge these arms. Comparator 1 reports median/IQR, not mean/SD. Full fictional eligibility criteria: age 18–75, kidney failure for at least three months, receiving hemodialysis, no regular meditation practice during the preceding 12 months; unstable medical illness excluded. Pre-screened with no explicit exclusion concern. The PSS difference is calculated from the stated comparable group means, with direction and timepoint shown. Biological assessment was described but results were not reported.",
    "extracted_by": "Illustrative example",
    "verification": null
  }
}
```
