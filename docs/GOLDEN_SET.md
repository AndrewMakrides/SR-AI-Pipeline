# How the Golden Data Set shaped the extraction prompts

*Status: record of the review as it stood on 1 December 2026.*

## What it is

The **Golden Data Set** paired the review’s workbook schema with the answers reviewers expected from selected papers. It is the ground truth the model was tested against: the Golden workbook and its rows, which reviewers extracted by hand or checked against the paper. (Earlier design documents use “ground truth” for the field questionnaire, which fixed what each field means.) We used it to design the extraction calls. When the model and a reviewer read the same passage differently, we asked what distinction the reviewer had made and how the model could apply it to the next paper. Those decisions shaped field definitions, shared recording rules and instructions for exceptions. The resulting prompts carried general rules and fictional examples. The private workbook supplied the expected answers when we checked each run.

## From a checked answer to an instruction

- **What belongs in Adverse effects?** Comparison with the checked rows showed that the model counted deaths mentioned only in participant flow as adverse effects. The team narrowed the instruction for deaths and hospitalisations. If the authors give the event only as a reason for withdrawal, it goes in Attrition. If they discuss it as a safety event, it belongs in Adverse effects. A reviewer later confirmed that distinction. [Reviewer decision history](REVIEWER_GUIDANCE.md#decision-history)
- **What should the inclusion call ask?** The model flagged a population concern on a reviewed case because participants also had a comorbid condition. The reviewers had already agreed that a qualifying chronic physical condition could coexist with a condition from an excluded class. The team wrote that decision into the population question so it would apply across diagnoses.

A change in what counts as an answer goes in the extractor’s instructions. A change in which passages count as evidence belongs in Jev’s relevance description. The field catalog feeds the extractor’s instructions and the descriptions in its response schema. [Where each kind of rule lives](RULE_CHANGES.md#where-each-kind-of-rule-lives)

## What was scored

The workbook held 36 rows, of which 29 qualified for extraction-field scoring. Five rows lacked a PDF, one was unverified and one was excluded. The excluded row also counted in the separate column I inclusion-agreement tally, alongside the 29 verified rows. The workbook and the matching and scoring tools are not included in this public copy.

## How ours was built

The workbook contained 16 original Golden rows, some edited by the reviewers, and 20 rows that began as pipeline output and were then checked by both reviewers. Four frozen versions recorded the review:

1. The reviewed workbook.
2. The changes the reviewers' cell comments asked for, applied to the cells in pipeline format, with no reviewer wording, names or instructions in cell values.
3. Their answers on recording conventions.
4. One reviewer’s answers on adverse effects.

Earlier versions were never edited. A further reviewer answer made a new version.

## How it was used

Golden won when a rule disagreed with a reviewed answer. A suspected error in Golden went back to the reviewers. Rules had to generalise beyond the benchmark papers.

Structured cells were compared by code. Narrative cells were read against Golden and the paper and graded, rather than judged by exact wording. Prompt changes received a targeted check before a full check on the standing seven papers when shared text changed. Code-only changes were replayed offline against saved records. Changes that cost more than they gained were reverted.

These were the private review's procedures; see the [public differences](../README.md#differences-from-the-pipeline-as-run).

## Limits

Twenty of the 36 rows began as pipeline output. Unedited cells therefore matched the originating run by construction. The set guided prompt changes over several rounds, so it is a development set and not a held-out test. Agreement on it does not establish accuracy on new papers. Exact matching also penalises equivalent narrative wording.

The available records do not establish independent dual extraction or how every disagreement between reviewers was resolved. The private PDFs, workbooks and run outputs are absent, so the public code alone cannot reproduce the reported Golden comparisons.
