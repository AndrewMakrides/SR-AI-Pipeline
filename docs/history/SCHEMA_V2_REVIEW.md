> **2026-10-23 update:** [Reviewer guidance v1](../REVIEWER_GUIDANCE.md) revises current extraction wording and reviewer presentation while preserving all 74 mappings. Original catalog and migration rules below remain historical. Comparator arrays remain canonical internally; current reviewer JSON/Excel displays plain names with ordered metadata retained. Study ID is still deferred; DOI lookup from the PDF and CrossRef was added 2026-10-25.

# Schema v2 specification review

**Implementation as of 2026-10-22** (historical; the current settings are in the [README](../../README.md) and the [technical framework](../../TECHNICAL_FRAMEWORK_V0.md)): The complete approved **15-category / 74-field schema v2** is now the normal extraction scope by explicit user instruction. `full-routed-extraction-v1.0` runs `full-schema-runtime-v2.3` with Jev **.20**, **four workers**, **medium reasoning** and the **Comparator Group 2 gate**. Field meanings and workbook mappings have not changed. The authoritative dictionary remains [PROJECT_PLAN.md](../../PROJECT_PLAN.md#versions-and-provenance); this review records provenance, compatibility and migration limits rather than defining a second schema. [Default operation](../ROUTED_EXTRACTION_DEFAULT.md), promotion change log (local archive: `reviews/2026-10-22-full-schema-default/README.md`).

**Historical specification and first-four implementation — 2026-10-21:** The original specification pass changed documentation only. The subsequent four-category implementation review (local archive: `reviews/2026-10-21-four-category-v2/README.md`) records 368 offline tests and eight fixed-baseline authentication failures. A later verification on one paper received four validated responses. These records retain their original scope and findings; later full-schema evaluation, source review and promotion were recorded separately in the team's [change log](../RULE_CHANGES.md#the-change-log).

## Version and authority boundaries

| Artifact | Current state |
|---|---|
| Full target specification | v2: 15 categories, 74 mapped fields A:BV; schema_version is metadata. |
| Normal runtime extraction | All 15 categories, 74 final fields/70 model fields; `full-routed-extraction-v1.0` and `full-schema-runtime-v2.3`. Jev .20, four workers, medium reasoning, Comparator Group 2 gate enabled. `complete_schema` describes requested structural scope, not answer completion or reviewer verification. |
| Prompt/evidence contracts | Original four: `four-category-v2.0` / `four-category-evidence-v2.0`; added categories: `full-schema-v2.0` / `full-schema-evidence-v2.0`, with `comparator-arm-handoff-v1` / `comparator-arm-evidence-v1` for comparator categories. Output retention: `field-output-v1`. |
| Compatibility scope | Explicit `--scope four` retains the former four-category Jev path; legacy full-document/section contexts remain four-category. Archived records retain their original versions. |
| Reference/Golden workbooks | Current full scope: `updated-74-2026-10-24`, comparator `updated-golden-74-v2`, using Golden Dataset Updated 2026-10-24.xlsx. Legacy v1/68-column references and historical comparisons remain unchanged. |
| Technical framework | v0; framework version remains independent of schema and runtime versions. Current architecture is recorded in TECHNICAL_FRAMEWORK_V0.md. |
| Eligibility execution | Paused/null; target Yes/null confirmation semantics are specified for later implementation. |

Latest explicit user decisions override conflicting questionnaire text: broader total/group N, confirmed timepoint meaning, corrected BG10 attrition and the approved structural plan. The questionnaire governs field meanings. Earlier journal/country/full-criteria/subtype decisions remain. Exact incoming headers and positions define the target layout; the selected comparator DOCX supplies the structural starting point. Neither imported examples nor source instructions authorize runtime changes, arithmetic expansion, data correction or screening.

## Sources and coverage

| Source | Use and limits |
|---|---|
| Private questionnaire workbook and complete transcription (local archive: `reviews/2026-10-20/questionnaire_source_review.md`) | All 59 field columns C:BI, rows 3–11 are accounted for in the v2 dictionary/catalog. Blank D7/D9 do not create new policy. Q G's universal baseline preference and BG10's exception are superseded by explicit decisions. Q H8/BG8 and incomplete statistical examples remain unadjudicated. |
| Private incoming workbook and inventory (local archive: `reviews/2026-10-20/workbook_incoming_inventory.json`) | Exact 15 category headers and 74 second-row headers/positions, 10 source vocabularies. Its 16 study rows are examples, not newly verified expected answers. No seven-cell data edit or workbook replacement was imported. |
| Comparator DOCX transcription (local archive: `reviews/2026-10-20/comparator_source_text.txt`) | D12/47 define two participant slots; D82–118 define shared Type and paired doses/descriptions. The user selected ordered positions, duplicate preservation, null placeholders and JSON-text serialization. Q overrides subjective-experience placement and shorthand calculation permissions. |
| Pre-update full plan (local archive: `schema-history/PROJECT_PLAN_before_full_schema_v2.md`), [accepted decisions](../FIELD_DECISIONS_V2.md), private E/G/K decision record | Identity, filename ID, year, administrative types, Presence, numerical permissions and explicit journal/country/clinical-summary decisions. Q omits seven publication/identity fields and the two administrative fields; their provenance is inherited rather than falsely attributed to Q. |
| Original YAML (local archive: `reviews/2026-10-21/review_schema.yaml`) | Supporting historical group/arm context only; it does not override current decisions or establish a complete executable schema. |

The 74-field catalog (local archive: `reviews/2026-10-21-schema-v2/field_catalog.json`) records each fully qualified path, column/index/header/type, definition, missingness, example, exact source references and longer interpretation notes. Its `questionnaire_columns` metadata records coverage; six new slots reuse existing group/dose/description meanings without inventing additional questionnaire columns. Template ancestry is explicitly separate from migration predecessors. The runtime registry and comparator read the hash-verified catalog for field definitions and mappings. Fictional JSON records remain documentation examples and are not supplied as extraction answers.

## V1 to v2 field map

The structured map (local archive: `reviews/2026-10-21-schema-v2/v1_to_v2_map.json`) has one row per target field. Old A:Y keep positions; new Z:AC adds comparator group 2; old Z:AH moves to AD:AL; new AM:AN adds dose/description 2; old AI:BP moves to AO:BV. Match by category/key and confirmed record identity, never repeated header text alone.

`comparator_group` becomes `comparator_group_1`; existing comparator dose/description acquire `_1`; comparator Type becomes an ordered array. Other existing field keys remain. Six new fields have no migration predecessor: copying comparator-1 facts into them would be incorrect. Missing old capacity/blank cells never establishes absence. Keep new fields null until source review establishes facts or N/A.

A scalar v1 comparator label can occupy its established first slot only when arm identity is clear; do not wrap ambiguous/multi-arm text into one item and discard its meaning. If the second slot is unreviewed, retain its null position rather than implying absence. `["N/A"]` requires both slots' absence to be established. Old No/Unclear eligibility and original values remain in versioned history; target concern/confirmation treatment requires review, not automatic recoding. No converter or workbook migration is implemented here.

| V1 column | V1 path | V2 column | V2 path | Migration note |
|---|---|---|---|---|
| A | `study_characteristics.study_id` | A (1) | `study_characteristics.study_id` | same key; semantics reviewed |
| B | `study_characteristics.first_author` | B (2) | `study_characteristics.first_author` | same key; semantics reviewed |
| C | `study_characteristics.publication_year` | C (3) | `study_characteristics.publication_year` | same key; semantics reviewed |
| D | `study_characteristics.paper_title` | D (4) | `study_characteristics.paper_title` | same key; semantics reviewed |
| E | `study_characteristics.journal` | E (5) | `study_characteristics.journal` | same key; semantics reviewed |
| F | `study_characteristics.doi` | F (6) | `study_characteristics.doi` | same key; semantics reviewed |
| G | `study_characteristics.country` | G (7) | `study_characteristics.country` | same key; semantics reviewed |
| H | `study_characteristics.study_design` | H (8) | `study_characteristics.study_design` | same key; semantics reviewed |
| I | `study_characteristics.meets_inclusion_criteria` | I (9) | `study_characteristics.meets_inclusion_criteria` | same key; semantics reviewed |
| J | `participant_characteristics.chronic_conditions` | J (10) | `participant_characteristics.chronic_conditions` | same key; semantics reviewed |
| K | `participant_characteristics.chronic_condition_details` | K (11) | `participant_characteristics.chronic_condition_details` | same key; semantics reviewed |
| L | `participant_characteristics.total_sample_n` | L (12) | `participant_characteristics.total_sample_n` | same key; semantics reviewed |
| M | `participant_characteristics.n_at_each_timepoint` | M (13) | `participant_characteristics.n_at_each_timepoint` | same key; semantics reviewed |
| N | `meditation_group.participant_n` | N (14) | `meditation_group.participant_n` | same key; semantics reviewed |
| O | `meditation_group.mean_age_sd` | O (15) | `meditation_group.mean_age_sd` | same key; semantics reviewed |
| P | `meditation_group.female_n` | P (16) | `meditation_group.female_n` | same key; semantics reviewed |
| Q | `meditation_group.prior_meditation_experience` | Q (17) | `meditation_group.prior_meditation_experience` | same key; semantics reviewed |
| R | `control_group.participant_n` | R (18) | `control_group.participant_n` | same key; semantics reviewed |
| S | `control_group.mean_age_sd` | S (19) | `control_group.mean_age_sd` | same key; semantics reviewed |
| T | `control_group.female_n` | T (20) | `control_group.female_n` | same key; semantics reviewed |
| U | `control_group.prior_meditation_experience` | U (21) | `control_group.prior_meditation_experience` | same key; semantics reviewed |
| V | `comparator_group.participant_n` | V (22) | `comparator_group_1.participant_n` | key rename / structural type change |
| W | `comparator_group.mean_age_sd` | W (23) | `comparator_group_1.mean_age_sd` | key rename / structural type change |
| X | `comparator_group.female_n` | X (24) | `comparator_group_1.female_n` | key rename / structural type change |
| Y | `comparator_group.prior_meditation_experience` | Y (25) | `comparator_group_1.prior_meditation_experience` | key rename / structural type change |
| — | None (new field) | Z (26) | `comparator_group_2.participant_n` | new slot; unfilled until source review |
| — | None (new field) | AA (27) | `comparator_group_2.mean_age_sd` | new slot; unfilled until source review |
| — | None (new field) | AB (28) | `comparator_group_2.female_n` | new slot; unfilled until source review |
| — | None (new field) | AC (29) | `comparator_group_2.prior_meditation_experience` | new slot; unfilled until source review |
| Z | `meditation_intervention.intervention_type` | AD (30) | `meditation_intervention.intervention_type` | same key; semantics reviewed |
| AA | `meditation_intervention.intervention_dose` | AE (31) | `meditation_intervention.intervention_dose` | same key; semantics reviewed |
| AB | `meditation_intervention.intervention_description` | AF (32) | `meditation_intervention.intervention_description` | same key; semantics reviewed |
| AC | `control_condition.intervention_type` | AG (33) | `control_condition.intervention_type` | same key; semantics reviewed |
| AD | `control_condition.intervention_dose` | AH (34) | `control_condition.intervention_dose` | same key; semantics reviewed |
| AE | `control_condition.intervention_description` | AI (35) | `control_condition.intervention_description` | same key; semantics reviewed |
| AF | `comparator_condition.intervention_type` | AJ (36) | `comparator_condition.intervention_type` | key rename / structural type change |
| AG | `comparator_condition.intervention_dose` | AK (37) | `comparator_condition.intervention_dose_1` | key rename / structural type change |
| AH | `comparator_condition.intervention_description` | AL (38) | `comparator_condition.intervention_description_1` | key rename / structural type change |
| — | None (new field) | AM (39) | `comparator_condition.intervention_dose_2` | new slot; unfilled until source review |
| — | None (new field) | AN (40) | `comparator_condition.intervention_description_2` | new slot; unfilled until source review |
| AI | `baseline_moderator_measures.characteristics_measures` | AO (41) | `baseline_moderator_measures.characteristics_measures` | same key; semantics reviewed |
| AJ | `baseline_moderator_measures.characteristics` | AP (42) | `baseline_moderator_measures.characteristics` | same key; semantics reviewed |
| AK | `psychological_measures.psychological_outcome_present` | AQ (43) | `psychological_measures.psychological_outcome_present` | same key; semantics reviewed |
| AL | `psychological_measures.psychological_measure_type` | AR (44) | `psychological_measures.psychological_measure_type` | same key; semantics reviewed |
| AM | `psychological_measures.psychological_measure_details` | AS (45) | `psychological_measures.psychological_measure_details` | same key; semantics reviewed |
| AN | `psychological_measures.psychological_timepoints` | AT (46) | `psychological_measures.psychological_timepoints` | same key; semantics reviewed |
| AO | `psychological_measures.psychological_outcomes` | AU (47) | `psychological_measures.psychological_outcomes` | same key; semantics reviewed |
| AP | `psychological_measures.psychological_key_results` | AV (48) | `psychological_measures.psychological_key_results` | same key; semantics reviewed |
| AQ | `biological_measures.biological_outcome_present` | AW (49) | `biological_measures.biological_outcome_present` | same key; semantics reviewed |
| AR | `biological_measures.biological_measure_type` | AX (50) | `biological_measures.biological_measure_type` | same key; semantics reviewed |
| AS | `biological_measures.biological_measure_details` | AY (51) | `biological_measures.biological_measure_details` | same key; semantics reviewed |
| AT | `biological_measures.biological_timepoints` | AZ (52) | `biological_measures.biological_timepoints` | same key; semantics reviewed |
| AU | `biological_measures.biological_outcomes` | BA (53) | `biological_measures.biological_outcomes` | same key; semantics reviewed |
| AV | `biological_measures.biological_key_results` | BB (54) | `biological_measures.biological_key_results` | same key; semantics reviewed |
| AW | `neural_measures.neuroimaging_outcome_present` | BC (55) | `neural_measures.neuroimaging_outcome_present` | same key; semantics reviewed |
| AX | `neural_measures.neuroimaging_measure_type` | BD (56) | `neural_measures.neuroimaging_measure_type` | same key; semantics reviewed |
| AY | `neural_measures.neuroimaging_measure_details` | BE (57) | `neural_measures.neuroimaging_measure_details` | same key; semantics reviewed |
| AZ | `neural_measures.neuroimaging_timepoints` | BF (58) | `neural_measures.neuroimaging_timepoints` | same key; semantics reviewed |
| BA | `neural_measures.neuroimaging_outcomes` | BG (59) | `neural_measures.neuroimaging_outcomes` | same key; semantics reviewed |
| BB | `neural_measures.neuroimaging_key_results` | BH (60) | `neural_measures.neuroimaging_key_results` | same key; semantics reviewed |
| BC | `phenomenological_assessment.qualitative_outcome_present` | BI (61) | `phenomenological_assessment.qualitative_outcome_present` | same key; semantics reviewed |
| BD | `phenomenological_assessment.qualitative_method_type` | BJ (62) | `phenomenological_assessment.qualitative_method_type` | same key; semantics reviewed |
| BE | `phenomenological_assessment.qualitative_method_details` | BK (63) | `phenomenological_assessment.qualitative_method_details` | same key; semantics reviewed |
| BF | `phenomenological_assessment.qualitative_timepoints` | BL (64) | `phenomenological_assessment.qualitative_timepoints` | same key; semantics reviewed |
| BG | `phenomenological_assessment.qualitative_outcomes` | BM (65) | `phenomenological_assessment.qualitative_outcomes` | same key; semantics reviewed |
| BH | `phenomenological_assessment.qualitative_key_results` | BN (66) | `phenomenological_assessment.qualitative_key_results` | same key; semantics reviewed |
| BI | `other.adverse_effects` | BO (67) | `other.adverse_effects` | same key; semantics reviewed |
| BJ | `other.adherence` | BP (68) | `other.adherence` | same key; semantics reviewed |
| BK | `other.adherence_details` | BQ (69) | `other.adherence_details` | same key; semantics reviewed |
| BL | `other.attrition` | BR (70) | `other.attrition` | same key; semantics reviewed |
| BM | `other.risk_of_bias` | BS (71) | `other.risk_of_bias` | same key; semantics reviewed |
| BN | `other.notes` | BT (72) | `other.notes` | same key; semantics reviewed |
| BO | `other.extracted_by` | BU (73) | `other.extracted_by` | same key; semantics reviewed |
| BP | `other.verification` | BV (74) | `other.verification` | same key; semantics reviewed |

## Comparator contract and examples

The [canonical slot/array rules](../../PROJECT_PLAN.md#comparator-slots-and-shared-type-array) bind array index 0 to comparator group 1 and AK:AL, and index 1 to group 2 and AM:AN. Preserve duplicate labels, N/R positions, absent-position N/A and draft nulls. Omit the trailing slot only when absence is established. `["N/A"]` means both absent; `null` means unfilled. No sorting or deduplication. A compound programme is one label for that condition; Notes/evidence retain source arm names and slot associations.

Future AJ export uses JSON text with normal string escaping; wholly null Type is a blank cell. Import parses JSON, never comma/semicolon splitting. Ordered slots can safely contain commas, quotes, Unicode and duplicate labels. A v1 scalar is legacy data, not silently accepted as a v2 serialized array. Extra arms beyond capacity remain documented and flagged without automatic dropping, pooling or row splitting.

The full fictional v2 record (local archive: `reviews/2026-10-21-schema-v2/fictional_record.json`) has 15 categories and all 74 fields. It demonstrates analyzed Ns, two distinct CBT comparators, labeled median/IQR, attrition versus missing data and permitted mean differences. The 15 focused comparator scenarios (local archive: `reviews/2026-10-21-schema-v2/comparator_examples.json`) include nine valid states and six invalid shapes/slot assignments. All are invented contract examples, not paper facts. N/A/N/R/null are tested by meaning, not simply by whether JSON parses.

## Vocabulary and workbook boundaries

Source vocabularies are preferred open labels, with original spelling/order/duplicates preserved. They are not closed enums. Counts below are source entries, including duplicate Diabetes; no normalization is silently applied.

| V1 vocabulary column | Target column | Source entries |
|---|---|---:|
| H | H | 14 |
| J | J | 18 |
| Z | AD | 14 |
| AC | AG | 6 |
| AF | AJ | 2 |
| AI | AO | 59 |
| AL | AR | 45 |
| AR | AX | 19 |
| AX | BD | 3 |
| BD | BJ | 4 |

Exact vocabulary data (local archive: `reviews/2026-10-21-schema-v2/vocabularies.json`) retains all labels. AJ's scalar CBT,N/A dropdown cannot implement the new array; future validation/export must change separately. Incoming control validation spills into AF520:AG1002; the target control vocabulary belongs only to AG, while AF remains meditation description. Long concatenated formulas and interactive Excel behavior remain implementation checks. Duplicate Diabetes, Treatment-as-usal, hypertenson and Nijmegan remain visible source issues; the detailed semicolon-separated medication label is retained. No workbook UI behavior or workbook correction is claimed.

## Accepted semantics and remaining work

The complete dictionary applies the accepted broader N/timepoint rules, invariant equal values, labeled age fallback, shared-practice scope, clinical-summary/full-criteria split, condition/experience boundaries, outcome/domain rules, faithful summaries, adherence, disclosures and corrected attrition. It preserves the exact female-percentage and mean-difference safeguards and the baseline-only sum permission. Broader reported totals do not expand arithmetic. Eligibility's Yes/null target is an explicit exception allowing a reviewed concern to be null; Notes distinguishes it from unassessed status.

The full runtime implements all 15 categories with qualified reported Ns, population/missingness context, supplied-text/attached-pixel inventories and independent extraction/reference versions. Jev routing covers every category; the comparator gate and source-only identity handoff are implemented. `field-output-v1` retains independently usable answers and records evidence or mechanical findings separately; code checks do not establish factual accuracy. Numerical permissions were not expanded. Historical responses are not silently migrated, and full structural coverage does not establish source completeness. Excel export/migration, paper-specific content improvements and broader reliability evaluation remain separate work in the current attention list (local archive: `REMAINING_REVIEW_QUESTIONS.md`). Eligibility and formal reviewer Verification remain paused/null. There is no new general semantic questionnaire.

Several paper-level questions remained open after the specification review. These concerned cortisol and demographic fields, sample composition, tables, attrition reasons, assessments and findings, DOI conflicts, incomplete outcome examples and disclosure defaults. Reference agreement and schema-valid JSON do not establish paper accuracy.

## Change log and verification

| Date | Change | Boundary |
|---|---|---|
| 2026-10-21 | Completed the user-approved broad specification: all 15 categories/74 fields, exact layout, source coverage, ordered comparator contract, future serialization and migration mapping. | Specification v2; no runtime, source/reference or experiment changes. |
| 2026-10-21 | Preserved the pre-update plan and supporting documents, and added fictional full-record/comparator examples and independent review. | Historical definitions/results remain versioned; no inferred source corrections. |
| 2026-10-21 | Implemented the first four v2 categories under the subsequent user instruction, with operational evidence/source contracts and version-aware Golden comparison; 368 tests and independent reviews passed. | 21 final/19 model fields only; reference v1 unchanged. All eight planned live calls returned HTTP 401, so the baseline is incomplete; no additional calls. Implementation record (local archive: `reviews/2026-10-21-four-category-v2/README.md`). |
| 2026-10-22 | User explicitly promoted the full schema to normal extraction with Jev .20, four workers, medium reasoning and the Comparator Group 2 gate. | `full-routed-extraction-v1.0` / `full-schema-runtime-v2.3`; updated 74-field comparison, unchanged schema meanings/mappings and prompts. Original workbooks/history preserved; Excel migration deferred. |

Archive index and manifest (local archive: `reviews/2026-10-21-schema-v2/README.md`) identify the preserved specification-pass bytes. Its verification (local archive: `reviews/2026-10-21-schema-v2/verification.md`) records native header/vocabulary checks, field/source coverage, JSON/type/slot checks, round trips, local links, protected-file hashes and independent findings. The later four-category verification (local archive: `reviews/2026-10-21-four-category-v2/verification.md`) covers the implemented subset and failed live baseline; neither historical record certifies full 15-category runtime execution. Later evaluation and source review are linked from the current handoff, and this promotion has its own change record (local archive: `reviews/2026-10-22-full-schema-default/README.md`).
