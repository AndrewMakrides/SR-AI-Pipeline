# How Claude filled the extraction gaps

Between November 15 and 18, 2026, the team used Claude Code to read original papers that the pipeline had skipped or extracted only partly. This work happened outside the batch runner. The team recorded the answers in a separate workbook so the pipeline’s [reported results](RESULTS.md) could still be traced to its own runs.

| Recovery task | Papers | Cells filled or corrected |
|---|---:|---:|
| Extract a whole paper into the review schema | 9 | 639 (71 per paper) |
| Complete or correct an existing pipeline row | 35 | 181 |
| **Total** | **44** | **820** |

Six of the nine whole-paper extractions supplied a missing row. Three supplied a published article that replaced its preprint. The 181 cells in existing rows comprised **176 fields left blank by the pipeline**, three outcome-presence answers returned as null, and two corrections made after reading page images from a paper with an unreadable text layer. The team recorded other suspected problems for reviewers and retained the original answers. [Observed failure modes](LIMITATIONS.md)

## Reading and recording an answer

Claude worked from the original PDF, consulting page images when the text layer was unreadable. It followed the extraction prompts’ field definitions, word limits, recording conventions and schema column order. For whole-paper extractions, Claude also applied the review’s inclusion criteria to column I. [Field dictionary and recording conventions](../PROJECT_PLAN.md)

Claude used the same permitted calculations as the pipeline, such as converting a reported group percentage to a count when the denominator supported it. Before marking an absent comparison arm as `N/A`, it counted the study arms described in the paper. Of the 181 cells in existing rows, 101 received a reported or derived value, 61 received `N/A` (inapplicable), and 19 received `N/R` (unreported).

## Attribution and verification

The private recovery workbook kept whole-paper extractions on the **Papers** sheet and the affected pipeline rows on **Completed rows**. Yellow cells identified Claude’s additions and corrections. The **Claude assistance** column described each row’s changes and the points a reviewer should check. [Workbook markers](REVIEWER_GUIDANCE.md#cells-filled-by-claude-2026-11-15-to-2026-11-18)

Of the 820 cells, **773** had a note identifying where in the paper the answer came from and why it was entered. **Ten** had a note for an earlier value that changed when the workbooks were combined, and **37** had no source note. The recovery workbook did not store the pipeline’s machine-readable evidence anchors for these entries. As of the December 1 reporting snapshot, the Claude-assisted cells still awaited reviewer verification and had received no Golden score. [Recovery and note accounting](FAILURE_HANDLING.md#how-claude-filled-the-gaps)
