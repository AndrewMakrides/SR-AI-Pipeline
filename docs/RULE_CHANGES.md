# Changing a rule

*Status: current reference for the released code.*

Field rules describe what the extractor should write. Jev instructions describe which passages it should read. Change Jev only when the relevant evidence changes. [Field catalog glossary](../schemas/v2/README.md#field-catalog-glossary) · [Shared recording conventions](../PROJECT_PLAN.md#recording-conventions)

## Where each kind of rule lives

| Kind of rule | File | Version to bump |
|---|---|---|
| What a field means, how its value is formatted, when it is N/A or N/R | `pipeline/field_catalog.py` (`FieldSpec.definition` / `missingness`) | `PROMPT_VERSION` in `pipeline/full_schema_models.py`; `COMPARATOR_PROMPT_VERSION` too when a comparator category's text changes; `VERSION` in `pipeline/full_schema_runtime.py` |
| A rule shared by every category (evidence scope, N/R and N/A, list cells) | `prompts/full_schema_common.py` (`COMMON`, `OUTCOME_RULES`, `GROUP_RULES`, `COMPARATOR_RULES`) | the same prompt versions |
| A rule for one category that is not a field rule (publication metadata, which participant counts to keep) | `prompts/study_characteristics.py` (`STUDY_RULES`), `prompts/participant_characteristics.py` (`PARTICIPANT_RULES`) | the same prompt versions |
| The recording conventions R1 to R6 | `PROJECT_PLAN.md` "Recording conventions" **and** `prompts/recording_rules.py`, word for word | `VERSION` in `prompts/recording_rules.py` |
| Word limits, shapes and fictional examples | `prompts/reviewer_examples.py` (`WORD_LIMITS`, `SHAPES`, `CATEGORY_EXAMPLES`) | `LENGTH_VERSION` (`golden-length-vN`) when a limit changes |
| Which passages are relevant to a category (Jev) | `prompts/jev_prompts.py` (`ROUTING_CLAUSES` plus a dated `CLAUSES_...` set) | the category's `-jev-vN` suffix in `_profile`, then re-pin `ROUTING_SIGNATURES` |
| A dropdown list the reviewers use (control types, design tags, qualitative types) | `pipeline/reviewer_vocabulary.py` | none; prompts and code read the same tuple and a test checks the prompt shows it |
| A synonym the code maps to the reviewer's term, or a cross-column flag | `pipeline/reviewer_conventions.py` | `VERSION` (`reviewer-conventions-vN`) |
| A chronic-condition parent or subtype | `pipeline/condition_vocabulary.py` | its `VERSION` |
| An inclusion criterion or a reviewer's answer about inclusion | `pipeline/eligibility_criteria.py` | its `VERSION` |
| A run setting (workers, output cap, retries, packet policy) | `pipeline/production_profile.py` | `PROFILE_ID` |

Record a behaviour change in `CODE_VERSION` as well. Each batch stores its component versions so researchers can tell which instructions produced the answers. A change to inclusion criteria applies to future runs. Existing rows keep their saved decisions. [Production versions](../pipeline/production_profile.py)

## The procedure for a field rule

1. **Start with the reviewer’s decision.** Compare the reviewer’s expected answer with the paper and the answer the model returned. During the study, the expected answer came from the private Golden workbook. Identify the distinction the field wording missed. The revised rule should also work for another paper. Use fictional examples in prompts and keep reviewer comments in the decision record.
2. **Edit the field once.** Change `FieldSpec.definition` or `missingness` in `pipeline/field_catalog.py`. Check the corresponding age, count, outcome or dose fields for other groups and sections. Adjust fictional examples, answer shapes and word limits if the answer format changes.
3. **Regenerate and version the change.** Run `.venv/bin/python scripts/render_reviewer_catalog.py`. Update the versions in the table and their test pins. For changes to R1–R6, update the project plan and prompt text together. A test compares them word for word.
4. **Check whether Jev needs different evidence.** If it does, revise the affected category’s relevance clause, bump its profile and update its routing signature. That category will need fresh paid scores on a later live run. Formatting-only changes can reuse prior scores. The original `schemas/v2/field_catalog.json` stays frozen.
5. **Verify and record.** Test the affected rules, including any parallel fields. Record the reason and observed effect in the change log and the reviewer decision history. [Reviewer decisions](REVIEWER_GUIDANCE.md#decision-history) · [The change log](#the-change-log)

Run the offline checks from the repository root:

```sh
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_repository_boundary.py
```

## Measuring the change

During the review, the team replayed code-only changes against saved records. Prompt changes received a targeted check first, then a seven-paper comparison when shared instructions changed. Code scored structured answers. Narrative answers were graded against the paper and the reviewed answers, allowing for equivalent wording. Changes whose costs outweighed their gains were reverted. [Development benchmark and its limits](GOLDEN_SET.md)

## The change log

During development the team kept a change log: one dated entry for every change to a rule, a setting or the code. Each entry said what changed, the reason (usually a reviewer decision or a failed run), which versions it bumped and the measured effect on the reviewer-checked papers or on a live batch.

It did three jobs:

- **It kept track of changes.** The project lead and the coding assistants could see how the pipeline reached its current state without rereading the code history. It was on the coding assistants' reading list at the start of each session.
- **It stopped mistakes being repeated.** A change that cost more than it gained was reverted, and its entry said why, so the same idea was not tried twice.
- **It tied every setting to a measurement.** The thresholds, the output limit, the worker count and the model choices each trace back to an entry that records the trial behind them. [Production settings](../pipeline/production_profile.py) · [Results](RESULTS.md)

The change log is the team's working record and is not published in this repository. Keep one for your own review: it costs a few lines per change.

## Changing Golden

The team used its private, reviewed workbook (Golden) to settle conflicts with extraction rules. A suspected error in a reviewed cell went back to the reviewers. Their answer produced a new version with a record of the changes. The public release provides the procedure and offline tests. Repeating the historical comparisons requires the private materials.
