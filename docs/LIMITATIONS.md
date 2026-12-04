# Where the pipeline fell short

*Status: record of the review as it stood on 1 December 2026.*

Five PDFs were too large for Jev to select passages. Among the 460 papers that did reach extraction and had a retained row, failed calls and incomplete answers left **176 blank fields in 35 papers**. Three more cells in those papers were blank because the model returned a permitted empty answer. Run status counts those as available, so they are not among the 176.

## Papers that never reached extraction

There was no fixed page cutoff. Dense text and expanded tables could make a short PDF too large. The pipeline first checked whether the passages and questions fit in a standard request. In long-context mode, the entire request and its largest question with shared text each had to fit within 262,000 bytes, including framing. All 6,945 Jev requests that passed the size check and were sent completed. [Request-size check](../pipeline/programme_routing.py)

| What happened | Frequency | What the pipeline or an existing row covered | What needed Claude |
|---|---:|---|---|
| Parsed content exceeded the Jev request bound | 5 PDFs | Preparation set the files aside and continued. One study already had a row from another copy. | The other four files represented two papers, both extracted in full. |
| The parser could not produce checked text | 7 PDFs | For six files the same study had a row from another copy. | One paper required full extraction. |
| Word overlap caused distinct articles or published versions to be skipped as repeats | 5 PDFs | Two articles resembled other papers and three publications resembled their preprints. Selection skipped all five. | Claude extracted all five. The three published versions replaced their preprint rows. |

The table accounts for eight of the nine papers Claude extracted in full. The ninth was supplied outside the pool of PDFs and never entered the pipeline. Several PDFs could represent one study. [Full input accounting](FAILURE_HANDLING.md#inputs-without-a-row-of-their-own)

## Papers that reached extraction but had gaps

The 464 runs covered 6,960 paper–category combinations, including skips. Four runs were superseded. Each category below counts once per run regardless of retries. The last column counts only gaps in retained rows.

| What happened | Affected categories | Recovery during pipeline runs | What needed Claude |
|---|---:|---|---|
| The answer hit the 16,000-token output limit | 155 | 123 recovered automatically. In 32 cases every attempt hit the limit, with two attempts in 15 cases and four in 17. Twelve of those cases belonged to superseded runs. | 89 fields across 20 categories in 11 papers. |
| The host refused the text (HTTP 400) | 9 | The runner did not retry a refusal automatically. A fresh run on the same host also encountered refusals. Five cases belonged to a superseded run. | 23 fields across four categories in one paper. |
| Requests timed out | 6 | Two recovered automatically. The other four exhausted their retries. | 20 fields across four categories in one paper. |
| Some returned fields were unreadable | 20 | The pipeline kept readable sibling fields. One category recovered automatically. | 28 fields across 19 papers. |
| A later answer contradicted an earlier finding that Comparator Group 2 was absent | 4 | The pipeline withdrew the four conditional N/A values in each affected row. | 16 fields across four papers. |

The timeout paper also had output-limit failures, so summing the paper counts would count it twice. The table leaves out 37 cases with no lasting effect: 12 rate-limit, connection and server errors that recovered, and 25 in interrupted runs that were run again. Across all 231 categories that needed handling, 138 recovered automatically, 42 belonged to superseded runs, and 51 left the 176 blank fields. The extraction-field count excludes the separate inclusion judgment in column I. [Full call accounting](FAILURE_HANDLING.md#failed-calls)

These counts are outcomes, not accuracy: the review had no held-out set of checked papers, so accuracy on new papers was not measured. [What the Golden Data Set can and cannot show](GOLDEN_SET.md#limits)

Claude read the source papers under the same extraction rules and schema to fill the gaps. The recovery workbook records the changes separately from the pipeline output. [Claude assistance](CLAUDE_ASSISTANCE.md) · [Results](RESULTS.md)
