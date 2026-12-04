# How failed inputs and failed calls were handled

*Status: record of the review as it stood on 1 December 2026.*

State on 2026-12-01. Every figure is counted from the saved records of the 13 batches in the master; nothing was rerun to write this. It covers the papers run through the pipeline, not the original Golden rows. The item-by-item lists are in the Claude workbook on the Mac (`Output/deliveries/master/claude_extracted_studies.xlsx`), which is not in Git.

For the published summary, see [observed limitations](LIMITATIONS.md). The [Claude assistance methods](CLAUDE_ASSISTANCE.md) describe how the remaining papers and fields were recovered.

## In short

| | Total | Went through | Needed handling | Without a recorded outcome |
|---|---:|---:|---:|---:|
| PDFs in the pool | 536 | 489 (460 extracted by the pipeline, 29 Golden) | 47 | 0 |
| Category calls (15 for each of 464 paper runs) | 6,960 | 6,729 (6,374 answered fully first time, 355 not needed) | 231 | 0 |
| Fields in the master's pipeline rows | 32,200 | 32,024 | 176 | 0 |

The 489 counts PDFs, not rows. Seven Golden rows have no PDF in the pool (two have one elsewhere, five have none), so the pipeline master has 489 + 7 = 496 rows. With the six papers Claude extracted that had no row, there are 502 rows; five studies appear twice, which leaves 497 different studies. The three published versions replace rows and add none.

A paper run is one pass of one paper through a batch; four of the 464 were superseded by another run of the same paper. "Not needed" is Comparator Group 2 in a paper confirmed to have no second comparator. Of the 231 calls, 138 recovered by themselves, 42 belong to rows that a later run replaced, and 51 left 176 fields blank in 35 rows. Claude filled those fields from the papers, and extracted nine papers in full. Handled does not mean reviewed: see [what this does not claim](#what-this-does-not-claim).

## Where something can fail

| Stage | What can go wrong | What the pipeline does by itself | What is left for a person |
|---|---|---|---|
| Selection (`run_new_papers.py`) | A different paper, or the published version of a preprint, looks like a repeat | Skips the PDF without listing it | Compare the pool with the master |
| Preparation | The PDF cannot be read into checked text, is too long for passage selection, or repeats a processed paper | Sets that PDF aside with a reviewer note; the others continue | Another copy of the PDF, or extraction by hand |
| Passage selection (Jev) | The call fails | One attempt; the category has no passages | All 6,945 calls completed |
| Extraction | The answer hits the output limit | One fresh attempt at low reasoning (on Qwen, already low, the same request again), then one resume pass if the batch has calls left in its allowance of 15 a paper | Fill the blank fields |
| | A timeout, dropped connection, rate limit or server error | Up to two more attempts | Rerun the paper, or fill the fields |
| | The host refuses the text (HTTP 400) | Nothing: it is not retried, by rule | Fill the fields; a rerun on the same host was refused again |
| | Some fields cannot be read | Keeps the readable ones | Fill the rest |
| | A later answer contradicts "no second comparator" | Withdraws the N/A and leaves the cells blank | Check the arms |
| Inclusion check | The call fails or is not made | The code rules decide column I alone, with a flag | Confirm column I (20 rows) |
| | A core section (study, participants or intervention) is empty | No rule runs; column I is Yes*, "record incomplete" | Decide column I (2 rows) |
| The run | It stops or is interrupted | Finished papers are kept; `resume --live` runs the papers that had not started | Run an interrupted paper again in a new batch |

## Failed calls

The 13 batches made 14,222 requests: 6,945 for passage selection (all completed), 6,817 for extraction (6,779 answered, 38 transport errors) and 460 for inclusion (one rate limit, repeated successfully). Counted by category call:

| What happened | Calls | Recovered by itself | In a row later replaced | Left blank | Fields | Papers |
|---|---:|---:|---:|---:|---:|---:|
| Answer hit the output limit (16,000 tokens) | 155 | 123 | 12 | 20 | 89 | 11 |
| Some fields unreadable | 20 | 1 | 0 | 19 | 28 | 19 |
| Text refused by the host (HTTP 400) | 9 | 0 | 5 | 4 | 23 | 1 |
| Timeout | 6 | 2 | 0 | 4 | 20 | 1 |
| Comparator 2 N/A withdrawn | 4 | 0 | 0 | 4 | 16 | 4 |
| Rate limit (429) | 6 | 6 | 0 | 0 | 0 | 0 |
| Connection dropped | 4 | 4 | 0 | 0 | 0 | 0 |
| Server error (504) | 2 | 2 | 0 | 0 | 0 | 0 |
| Run interrupted, or stopped before its calls | 25 | 0 | 25 | 0 | 0 | 0 |
| **Total** | **231** | **138** | **42** | **51** | **176** | **35** |

- **Recovered by itself:** 108 by the low-effort retry, 16 by the resume pass, 14 by repeating the request.
- **In a row later replaced:** one paper in a batch that stopped, run again in the next batch; one interrupted paper, rerun in full; one rerun that did worse than the first run, so the first was kept; one refused paper whose rerun filled more fields. When that batch stopped, 43 more papers had not been reached; the next batch ran all of them, and they are not counted in the calls above.
- **Papers** adds to 36 because one paper, whose text layer is unreadable, has both timeouts and output-limit failures.
- **By model:** DeepSeek V4.1 Flash left 44 of 6,375 calls in the kept rows incomplete (31 papers), Qwen 3.8 Flash 7 of 525 (4 papers). All seven Qwen cases are the refused paper and three comparator withdrawals.
- **Inclusion:** 22 kept rows have no model judgement. In 20 the code rules alone decided column I, because they were re-checked offline after a rule change on 2026-11-04. Two had an empty core section and are Yes* ("record incomplete").

## Inputs without a row of their own

| Why | PDFs | Where the paper is now |
|---|---:|---|
| Not selected: a repeat of a processed paper | 27 | Its existing row. Each was confirmed by title, DOI, or journal and authors, not by word overlap alone |
| Set aside: could not be read into checked text | 7 | Six: the row of the same study, from another file. One: extracted by Claude |
| Set aside: too long for passage selection | 5 | One: the row of the same study. Four files of two papers: extracted by Claude |
| Set aside: a repeat of a processed paper | 1 | Its existing row |
| Not selected: second copy of a paper whose first copy was then set aside | 2 | Extracted by Claude from one of the copies. The two files are now in the private handled-input folder, so that no run selects them |
| Not selected: a different article with similar wording | 2 | Extracted by Claude |
| Not selected: a published version taken for a repeat of its preprint | 3 | Extracted by Claude; the row replaces the preprint's |
| **Total** | **47** | |

One more paper was supplied outside the pool and extracted by Claude. The nine papers extracted in full are therefore three set aside, two with similar wording, three published versions and the one supplied separately.

## How Claude filled the gaps

Claude here means Claude Code, working at the project lead's request between 2026-11-15 and 2026-11-18, with no model call through the pipeline. It filled 820 cells: 639 in the nine papers (71 each) and 181 in the 35 rows. The 181 are the 176 missing fields, three Presence answers the model had returned as null, and two answers corrected in the paper with the unreadable text layer.

- **Source.** Only the paper, under the same field rules, word limits and N/A and N/R conventions the pipeline uses. Page images were read where the text layer was unreadable.
- **Arithmetic.** Only the conversions the rules allow (a percentage of a group to a count, a group minus the reported men).
- **Absent arms.** N/A only after counting the arms in the paper. Of the 181 cells, 101 hold a value, 61 N/A and 19 N/R.
- **The pipeline's own answers were left alone**, apart from those two corrections and the three null Presence answers. In the 35 completed rows every other extracted cell equals the pipeline's; "Extracted by" names Claude on one row. Answers that looked wrong were listed for the reviewers, not changed.
- **Record.** 773 cells have a note saying where in the paper the answer is and why. Ten have a note for a value that was edited when merged. Thirty-seven have none: one refused paper, three comparator withdrawals and the two corrections were filled directly.

## The Claude workbook

| Sheet | What it holds |
|---|---|
| Read me | The rules above and the counts |
| Papers | The nine papers, in the master's columns |
| Completed rows | The 35 pipeline rows with the blanks filled; yellow cells are Claude's |
| Cell notes | One line per Claude cell |
| Failed calls | All 231 calls: section, what happened, requests made, columns left blank, how it was handled |
| Inputs | The 47 PDFs and the one supplied separately: why, and where the paper is now |
| To check | Points for the reviewers found on the way |

The team kept manual changes in a separate workbook. Rebuilding the master on 2026-11-20 erased 35 hand-filled cells. To combine the two deliveries, the team used a separately named copy and matched rows by paper. The recorded master row numbers refer to the workbook as of 2026-12-01. A later run can move those rows.

## Finding incomplete inputs in a public run

The batch report lists papers set aside during preparation. The Run status sheet identifies partial rows. PDFs skipped during selection stay in the folder passed to `--pdfs`, which defaults to `Input/`. The [batch guide](BATCH_EXTRACTION.md#commands) describes recovery and reruns. Save any manual edits in a separate copy because each master rebuild replaces the generated workbook.

## What this does not claim

- The cells Claude filled have not been reviewed, graded or scored against Golden, and have no evidence anchors. The pipeline's own answers in those rows are no better checked than before.
- "Recovered" means that a complete answer came back, not that it is right.
- The counts are outcomes, not accuracy. For what the comparison with reviewer-checked rows can and cannot show, see the [Golden Data Set limits](GOLDEN_SET.md#limits).
- The weaknesses behind some of these failures are still in the code: [known limits](BATCH_EXTRACTION.md#known-limits).
