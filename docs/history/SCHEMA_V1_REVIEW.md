# Schema v1 review integration

**2026-10-21 superseding semantic decisions:** The questionnaire is now the user-designated field-definition ground truth and broader N definitions are accepted in [reviewed v2 guidance](../FIELD_DECISIONS_V2.md). The baseline-only total restriction below remains a record of v1/runtime behavior, not the target definition. The subsequent user-adopted BG10 correction also resolves attrition: analysis exclusion or a missed visit alone does not establish permanent withdrawal. The v2 addendum is recorded in the project plan version history with a preserved prior snapshot. Current dispositions (local archive: `REVIEW_QUESTION_DISPOSITION_2026-10-21.md`) replace the old adoption queue. No workbook, runtime or reference-data migration occurred; v1 sources and all earlier decisions remain preserved. See the project plan's v2 history entry and pre-change snapshot (local archive: `schema-history/PROJECT_PLAN_v1_before_questionnaire_authority.md`).

**Date:** 2026-10-19  
**Status:** Reviewer revisions and user decisions integrated; schema remains a draft.

**Subsequent field review — feedback reconciled, 2026-10-20:** The three-file feedback record (local archive: `REVIEW_FEEDBACK_2026-10-20.md`) and 104-question crosswalk (local archive: `REVIEW_QUESTION_CROSSWALK_2026-10-20.md`) now document draft field answers, conflicts, outstanding items and a candidate 74-column comparator extension. Seven aligned data edits in the supplied workbook are proposals, including separate adherence details; none was imported into the active reference or Golden. The new workbook's control-type spill is AF520:AG1002; the old positions below remain correct for active v1. Exact inputs and manifests (local archive: `reviews/2026-10-20/README.md`) and a pre-feedback v1 snapshot (local archive: `schema-history/PROJECT_PLAN_v1_before_feedback.md`) are preserved. Earlier accepted journal/country/population-summary decisions remain unimplemented. Schema v1, reference-data v1 and eligibility's paused status are unchanged. The rest of this record describes the 2026-10-19 integration; future semantic adoption requires a new version in the project plan.

The historical v1 contract remains the unchanged runtime/reference baseline and is preserved in the pre-v2 plan (local archive: `schema-history/PROJECT_PLAN_before_full_schema_v2.md#schema-version`). The current target is the complete [v2 specification](../../PROJECT_PLAN.md#versions-and-provenance), with [migration/provenance review](SCHEMA_V2_REVIEW.md). The v1 record below is historical. It retains 14 categories, 68 mapped fields, and the existing JSON category/field keys. This update changes definitions and reference material. It does not implement extraction, change PDF processing, approve existing parsed outputs, or populate human verification fields.

## Sources and precedence

- Previous project plan, including schema v0 (local archive: `schema-history/PROJECT_PLAN_v0.md`): exact snapshot of the local document before integration, including its technical-framework and pilot-progress sections.
- Reviewer Markdown (local archive: `reviews/2026-10-19/reviewer_PROJECT_PLAN.md`): exact copy of the reviewed Downloads file.
- The private archive retains exact copies of the reviewed and previous reference workbooks.
- Snapshot manifest (local archive: `reviews/2026-10-19/manifest.json`): SHA-256 checksums for previous files, reviewer inputs, and protected project files. Previous architecture, README, and agent-context documents are preserved beside it.

The user’s agreed decisions resolve the reviewer’s ambiguous filename-ID and percentage-conversion wording. Reviewed field meanings inform v1; the reviewed workbook defines its actual dropdown inventory. On the user’s subsequent instruction, the working Golden Dataset was synchronized with the two applicable corrections and three dropdown changes; its original values and nine dropdown lists are preserved in the private v0 archive. Historical YAML guidance does not override v1. Archived Markdown preserves original bytes, including links relative to its original location; the snapshots are held locally.

## Accepted changes and reasons

| Area | v1 decision | Reason |
|---|---|---|
| Study ID | Use only an explicit review ID in the selected PDF filename; otherwise null. Preserve leading zeros. | Avoid mistaking author names, years, DOI fragments, or generic filenames for review IDs. |
| Baseline total | Prefer the reported baseline total; otherwise sum complete, non-overlapping baseline groups. Store the raw integer and document a derived sum. | Separate baseline enrollment from later analyzed samples. |
| Group and timepoint Ns | Prefer baseline group counts. Place alternative-timepoint context and analyzed-sample changes in the timepoint field and notes. | Prevent summing samples from incompatible timepoints. |
| Female counts | Prefer reported counts. Convert only with a known applicable denominator and exactly one integer consistent with percentage precision. Record the derivation; otherwise N/R with the percentage retained in notes. | Allow reliable conversion without treating ambiguous estimates as exact counts. |
| Mean differences | Permit labeled differences of comparable reported means in any outcome category. Keep reported and calculated findings distinct; no new effect sizes. | Apply the reviewer’s rule consistently across measures. |
| DOI | Keep the bare DOI in JSON; specify a DOI hyperlink with bare display text in Excel. | Combine clean identifiers with accessible article links. |
| Descriptions | Use consistent labels, list multiple applicable measures, identify timepoints, and include a biological construct only when stated. | Improve comparability without adding unsupported interpretation. |
| Comparator type | Reference vocabulary AF: CBT and N/A. | Match the new comparator dropdown. |
| Medication vocabulary | Retain the reviewed workbook’s detailed label with semicolon separators, plus the broad medication class label. | Document the actual workbook choices despite the Markdown omission. |
| Missing-information conventions | Keep N/R, N/A, and null meanings unchanged. | Preserve distinctions between absent reporting, no applicable data, and unfilled values. |

The full numerical and filename rules live in the project plan rather than being duplicated here. Changes to schema semantics require a new schema version even when JSON keys stay the same. The technical framework remains independently versioned as v0.

## Workbook changes adopted

The reviewed workbook retained the sheet, headers, 68 columns, 16 study rows and merged ranges. Four cell corrections addressed a follow-up timepoint, a DOI, recorded baseline characteristics and an instrument spelling. Two corrections applied to the five-row working benchmark.

Dropdown changes are AF3:AF1002 (`CBT`, `N/A`), the AI medication-class label’s internal semicolons, and the corrected FACIT-F name in AL. All other stored list formulas are retained. Hyperlink targets are unchanged between the workbook versions; the DOI field’s hyperlink requirement is now explicit in the schema. Copying the file intact also preserves reviewer formatting and workbook-native features.

The 26 actual threaded comments are unchanged. Three legacy comment representations differ at AB2, AD2, and AR2; they are not adopted as instructions to rename fields or add columns. The reviewed Markdown’s formatting artifacts and broken HTTP file links are not imported. Its omission of the newer local technical-framework and pilot content is not treated as a request to delete that content.

## Golden Dataset synchronization

**2026-10-19 — Reference-data v1, aligned with schema v1.** The user authorized updating the working Golden Dataset and keeping the original as v0. This reference-data revision does not change schema semantics or require another schema version.

- Preserved the original workbook byte-for-byte in the private archive.
- Applied the two reviewed corrections. The DOI hyperlink already had the correct target.
- Added comparator choices `CBT` and `N/A` to AF3:AF991; adopted the reviewed AI medication-label semicolons and AL FACIT-F spelling through row 991. All seven other dropdown definitions remain unchanged.
- Preserved all five study identifiers, row order, other values, formatting, hyperlinks and native comments.
- Left unresolved source issues listed below for review. No additional studies were imported from the larger workbook.

The Golden v1 manifest (local archive: `reviews/2026-10-19/golden_dataset_v1_manifest.json`) records exact cell changes, dropdown formulas, verification results, and SHA-256 checksums for the archive, working workbook, and reviewer source. The original integration manifest remains a historical record of the earlier state.

## Pilot reference matching

The review team matched the five original papers to benchmark rows by PDF byte identity. The extractor populated Study ID only when the working filename contained an explicit review identifier. The private crosswalk kept the historical IDs and row positions separate from the new extraction field. The [Golden set history](../GOLDEN_SET.md) describes how the benchmark developed.

## Remaining review items

- The current dropdown inventory is verified from stored workbook definitions. Interactive dropdown behavior has not been exercised in Excel.
- Duplicate Diabetes and the labels Treatment-as-usal, hypertenson, and Nijmegan remain as source vocabulary issues.
- Control-type validation still spans AB520:AC1002 in the reviewed workbook; AB remains a narrative description field in the schema. The Golden file has the analogous AB509:AC991 issue.
- The reviewed Markdown removes the detailed medication-class vocabulary item while the reviewed workbook retains it. Both the detailed option and medication class remain documented, with the workbook taking precedence for the inventory.
- Existing Golden ambiguities remain open, including the qualitative presence flag, baseline-versus-analyzed counts, the merged adherence cells, and conflict-disclosure defaults. These require source adjudication rather than automatic correction.
- This update creates no standalone executable extraction schema or runtime count-conversion code. The field contract is maintained in PROJECT_PLAN.md; downstream validation and export remain future implementation stages.

## Verification

Initial schema integration, completed on 2026-10-19: 14 groups of document/reference checks passed. The Golden Dataset was unchanged at that stage; the subsequently authorized synchronization is recorded separately above.

- Parsed the JSON example, rejected duplicate keys, and verified schema version v1, all 14 categories, all 68 fields, unchanged key sets, field types, exact Excel headers, column order, and one-to-one mappings.
- Reconstructed all ten stored dropdown lists and matched their complete content against the current reviewed workbook. Confirmed obsolete active rules and Markdown-export artifacts were removed.
- Checked the percentage examples with exact rational arithmetic: exact and uniquely rounded counts, ambiguous whole-percent counts, inconsistent percentages, unknown/zero denominators, and sensitivity to displayed precision. Checked the example’s baseline sum, female count, and mean difference against its notes.
- Verified the five pilot input/source mappings by PDF byte equality and the legacy IDs against Golden rows 3–7. Checked current schema/review-log file links and documentation references.
- Compared checksums for all 45 protected files, including parser code, tests, source fixtures, PDFs, Golden data, historical pilot reports, and reviewer inputs; all were unchanged. Confirmed every pre-change snapshot is byte-exact and the adopted workbook is byte-identical to the reviewer’s file.
- Confirmed the original project goal, technical-framework abstract, and newer PDF-pilot improvement paragraph were retained, with only the relevant schema-status wording updated.

Golden synchronization checks, completed on 2026-10-19: the archive checksum matches the original integration manifest; exactly two cell values changed; all five IDs and records remain; ten dropdowns match the intended changes; original styles, merges, hyperlinks, comments, and other native workbook parts are preserved. Only shared-string content and worksheet validation definitions changed within the XLSX package. Before/after previews retain the existing layout, including its pre-existing clipped text.

These are documentation, reference-integrity, and arithmetic checks. No runtime extraction implementation or pipeline-generated Excel export was exercised, and interactive Excel dropdown rendering remains untested. Historical pilot test reports remain unchanged and are not evidence that the new extraction rules have been implemented.
