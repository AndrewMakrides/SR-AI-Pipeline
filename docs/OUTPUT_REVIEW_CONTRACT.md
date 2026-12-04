# Field-level output and source review

*Status: current reference for the released code.*

The output contract (`pipeline/output_contract.py`; its version is in each run's `components` block) separates returned answers, code checks and source review. Schema **v2**, framework **v0**, field meanings, editable extraction prompts and request schemas are unchanged. The normal execution profile covers all 15 categories with lean Jev packets, four workers, low reasoning on Qwen and the Comparator Group 2 gate. [Default operation](ROUTED_EXTRACTION_DEFAULT.md).

`raw_evidence` remains verbatim. Unknown/malformed declarations remain available to the comparator gate. Metadata failures cannot erase reported answers; rejected calculations cannot complete unfinished placeholders. Contract identity is frozen in preparation and persists in runtime/recovery reports. The optional lean evidence profile was retired on 2026-10-23.

## Answer retention

The full-schema runtime uses one shared decoder for all 15 categories. It returns `values`, `field_availability`, `issues`, and `status`:

- **extracted:** every requested model field has an available answer, possibly with review issues.
- **partial:** some requested model fields are unavailable; all independently usable answers remain visible.
- **failed:** no usable model answers are available.

An available answer is not necessarily correct. Explicit null remains distinct from an absent key where the field permits null; it does not establish absence or completed assessment. Workflow fields do not make a failed extraction appear successful.

Missing or malformed evidence properties, citations and marker formatting cannot erase an answer. Unknown keys stay in the raw response. Wrong value types affect their own field. Ambiguous/unreadable JSON, refusal and unusable responses are not repaired. Source/request/response identity failures remain integrity failures.

Optional Python calculations retain their original restrictions. Successful calculations preserve their raw inputs and provenance. A rejected calculation cannot overwrite a reported result. An unresolved calculation placeholder is not converted into confirmed N/R. Numeric comparisons require known compatible populations and timepoints; equivalent counts from different populations are not forced to agree.

Scientific qualifications remain in the extracted Notes. Internal validator findings are separate. Input-scope limitations appear once at run/report level. The public copy has no Golden comparison; see [Golden](GOLDEN_SET.md).

## Field-review policies

The registry maps all 70 model fields explicitly:

| Policy | Count | Excel columns |
|---|---:|---|
| Direct | 18 | B:F, L, N:P, R:T, V:X, Z:AB |
| Interpretive | 15 | G, H, J, AD, AG, AJ, AO, AQ:AR, AW:AX, BC:BD, BI:BJ |
| Narrative | 37 | Remaining model fields |

Workflow columns A, I, BU and BV are excluded. Code checks representation, permitted arithmetic and contextual consistency. Source review establishes the correct publication, arm, sample, timepoint, interpretation and material facts. Numbers in narrative fields still need valid arithmetic; direct numeric values still need correct attribution.

## Assistant source review

These grades were defined for a five-paper review during development, in which an AI assistant judged extracted answers against the papers. That review reads the original full supplied papers and verified figures. The questionnaire and the project lead's accepted decisions govern meaning. Primary reviewers do not consult old grades or Golden answers before judging the source.

- **supported:** defensible under the definition, allowing equivalent wording, reasonable conciseness and omitted optional detail.
- **needs improvement:** an incorrect/unsupported claim or missing essential qualification materially changes the answer. Suggested corrections remain separate from extracted values.
- **unresolved:** source conflicts or insufficient supplied information prevent a confident judgment.

Missing output has no semantic judgment. Correct N/R, N/A, zero and absence statements can be supported. Ancillary note issues are separate unless they change the answer's meaning or attribution. Publication details missing from the supplied export but present in the original paper are identified as source-coverage improvements, not metadata-format failures.

Every needs-improvement/unresolved judgment and the first supported field in workbook order per paper/category receive independent source review. Disagreements require explicit source adjudication. Reviewer type is `assistant`; formal workbook Verification remains null.

The report gives supported share as **supported / (supported + needs improvement)**, showing unresolved, missing and denominator counts alongside it. Code findings remain separate from source review. Field counts are not counts of independent factual errors: one source issue can affect several fields. No weighted composite score is introduced and historical scores are not rewritten.

## Reviewer presentation v1

[Reviewer guidance](REVIEWER_GUIDANCE.md) adds `reviewer-output-v1` as a separate projection; it does not replace `field-output-v1` retention. Canonical answers and availability remain intact, and style findings do not withhold values. Readable comparator strings must never be parsed back into slot assignments; use the preserved ordered metadata. New field descriptions and examples guide conciseness while source review assesses completeness.
