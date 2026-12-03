# The Golden answer set

## What it is

Golden was the reviewed answer set used as the development benchmark for this review. It held 36 rows, of which 29 qualified for extraction-field scoring. Five rows lacked a PDF, one was unverified and one was excluded. The excluded row also counted in the separate column I inclusion-agreement tally, alongside the 29 verified rows. The workbook and the matching and scoring tools are not included in this public copy.

## How ours was built

The workbook contained 16 original Golden rows, some edited by the reviewers, and 20 rows that began as pipeline output and were then checked by Alex and Mia. Four frozen versions recorded the review:

1. The reviewed workbook.
2. The changes the reviewers' cell comments asked for, applied to the cells in pipeline format, with no reviewer wording, names or instructions in cell values.
3. Their answers on recording conventions.
4. Alex's answers on adverse effects.

Earlier versions were never edited. A further reviewer answer made a new version.

## How it was used

Golden won when a rule disagreed with a reviewed answer. A suspected error in Golden went back to the reviewers. Rules had to generalise beyond the benchmark papers.

Structured cells were compared by code. Narrative cells were read against Golden and the paper and graded, rather than judged by exact wording. Prompt changes received a targeted check before a full check on the standing seven papers when shared text changed. Code-only changes were replayed offline against saved records. Changes that cost more than they gained were reverted.

These were the private review's procedures; see the [public differences](../README.md#differences-from-the-pipeline-as-run).

## Limits

Twenty of the 36 rows began as pipeline output. Unedited cells therefore matched the originating run by construction. The set guided prompt changes over several rounds, so it is a development set and not a held-out test. Agreement on it does not establish accuracy on new papers. Exact matching also penalises equivalent narrative wording.

The available records do not establish independent dual extraction or how every disagreement between reviewers was resolved. The private PDFs, workbooks and run outputs are absent, so the public code alone cannot reproduce the reported Golden comparisons.
