# Conditional comparator extraction

*Status: current reference for the released code.*

The full-schema runtime supports an explicit category scope and a source-linked gate for Comparator Group 2. Schema v2 still has 15 categories, 74 final fields and 70 model fields. Framework remains v0. The normal entry point uses all 15 categories with lean Jev packets, four workers, low reasoning on Qwen and this gate enabled. [Normal-run contract](ROUTED_EXTRACTION_DEFAULT.md).

## Decision and source handoff

Comparator Group 1 and Comparator Condition run independently, before Comparator Group 2. Both identify the study's original arm names and ordered additional comparator slots; Meditation and Control are separate roles. Their new category-level `arm_accounting` property is `complete_explicit`, `incomplete` or `conflicting`. This operational property is not an Excel field.

The gate skips Group 2 only when both prerequisites explicitly account for the arms, agree on resolved slot assignments and confirm slot 2 absent. It checks all raw declarations, actual supplied text/attached pixels, extra arms and contradictory condition values. Missing demographics, incomplete scope, unavailable evidence or a failed prerequisite cannot establish absence. Readable answers survive malformed structural metadata.

If both prerequisites agree that slot 2 exists, its request receives the original arm name and exact source blocks/images supporting the assignment. It receives no extracted demographics, Golden answers or model-written source summary. Group 2 must independently verify the handoff. Unresolved assignments receive ordinary extraction without an asserted identity.

Confirmed absence produces four conditional `N/A` answers in Z:AC with `execution_status=skipped_not_applicable` and `value_origin=conditional_inapplicability`. It creates no provider response and incurs no call, tokens or cost. Source-backed later contradictions withdraw those conditional answers and retain the review finding; no automatic replacement call follows.

Measure categories can still withdraw the answer when they label the meditation and control arms as slots 1 and 2. This left Comparator Group 2 blank in 3 of 35 Qwen papers, each time from `psychological_measures`. On DeepSeek one of 425 was withdrawn, because the paper has a third arm. Read a blank Z:AC as "check the arms", not as missing data.

## Interfaces and provenance

- `prepare_full_run(..., categories=None, comparator_gate=True)` preserves the all-category default. Explicit scope affects preparation, validation, scheduling, completion and reporting. A gate-enabled Group 2 scope requires both prerequisites.
- The full runtime prioritizes prerequisites while allowing unrelated categories to use its bounded worker pool. The normal all-category entry point enables this gate. Classification of all 15 packets happens before extraction, so a cold run still has 15 Jev calls even when Group 2 is skipped.
- Protocols freeze base requests, current code/prompt versions, the gate policy and permitted source material. A dynamic handoff and its actual request/inventory are persisted and hashed before the call.
- Reports separate requested field identities, model-requested fields, model-returned answers and conditional answers. Unrequested categories do not become failures. Schema coverage is separate from requested-scope completion and factual support.
- Introduced with `full-schema-runtime-v2.4`, `comparator-gate-v1`, comparator prompts `comparator-arm-handoff-v1`, comparator evidence `comparator-arm-evidence-v1` and registry `full-schema-registry-v2.1`; current versions are in each run's `components` block. Since 2026-10-24, comparator metadata emitted by the meditation and control categories is reported as `unexpected_comparator_metadata` but no longer withdraws the conditional N/A.
