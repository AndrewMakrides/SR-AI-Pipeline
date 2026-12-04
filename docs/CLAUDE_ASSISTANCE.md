# How Claude filled the extraction gaps

*Status: record of the review as it stood on 1 December 2026.*

From 15 to 18 November 2026, the team used Claude Code to read papers the pipeline had skipped or only partly extracted. Claude followed the same field rules and schema. The team saved its additions in a separate workbook. [Original pipeline results](RESULTS.md)

| Recovery task | Papers | Cells filled or corrected |
|---|---:|---:|
| Extract a whole paper into the review schema | 9 | 639 (71 per paper) |
| Complete or correct an existing pipeline row | 35 | 181 |
| **Total** | **44** | **820** |

Six whole-paper extractions added rows. Three replaced preprints with their published articles. In the existing rows, Claude filled **176 blank fields**, supplied three missing outcome-presence answers, and corrected two cells after reading the page images. The team flagged other suspected problems for reviewers. [Observed limitations](LIMITATIONS.md)

## Reading and recording an answer

Claude worked from the original PDF, consulting page images when the text layer was unreadable. It followed the extraction prompts’ field definitions, word limits, recording conventions and schema column order. For whole-paper extractions, Claude also applied the review’s inclusion criteria to column I. [Field dictionary and recording conventions](../PROJECT_PLAN.md)

Claude used the same permitted calculations as the pipeline, such as converting a reported group percentage to a count when the denominator supported it. Before marking an absent comparison arm as `N/A`, it counted the study arms described in the paper. Of the 181 cells in existing rows, 101 received a reported or derived value, 61 received `N/A` (inapplicable), and 19 received `N/R` (unreported).

## Attribution and verification

The private workbook has a **Papers** sheet for whole-paper extractions and a **Completed rows** sheet for existing rows. Yellow cells mark Claude’s changes. The **Claude assistance** column tells reviewers what to check. [Workbook markers](REVIEWER_GUIDANCE.md#cells-filled-by-claude-2026-11-15-to-2026-11-18)

Of the 820 cells, **773** had a note identifying where in the paper the answer came from and why it was entered. **Ten** had a note for an earlier value that changed when the workbooks were combined, and **37** had no source note. The recovery workbook did not store the pipeline’s machine-readable evidence anchors for these entries. As of the December 1 reporting snapshot, the Claude-assisted cells still awaited reviewer verification and had received no Golden score. [Recovery and note accounting](FAILURE_HANDLING.md#how-claude-filled-the-gaps)
