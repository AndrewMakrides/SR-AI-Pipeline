# Where the pipeline fell short

Two limits accounted for different kinds of missing data. Five PDFs exceeded the input limit for Jev passage selection and could not start extraction. Other papers reached the extraction model, but repeated failures and incomplete answers left 176 blank fields across 35 of the 460 retained pipeline rows.

## Papers that never reached extraction

Jev needs the parsed passages and questions together before it can select evidence. The pipeline measured the UTF-8 size of the serialized request with an allowance for framing, first in standard mode and then, if needed, in long-context mode. In long-context mode, both the full request and the largest individual question with its shared text had to fit a conservative bound of 262,000 bytes including the framing allowance. Text density and the way tables expanded during parsing affected whether a paper fit. Page count alone could not predict the outcome. All 6,945 Jev requests actually sent completed. [Request-size check](../pipeline/programme_routing.py)

| What happened | Frequency | What the pipeline or an existing row covered | What needed Claude |
|---|---:|---|---|
| Parsed content exceeded the Jev request bound | 5 PDFs | Preparation set the files aside and continued. One study already had a row from another copy. | The other four files represented two papers, both extracted in full. |
| The parser could not produce checked text | 7 PDFs | For six files the same study had a row from another copy. | One paper required full extraction. |
| Word overlap caused distinct articles or published versions to be skipped as repeats | 5 PDFs | Two articles resembled other papers and three publications resembled their preprints. Selection skipped all five. | Claude extracted all five. The three published versions replaced their preprint rows. |

These are counts of files. A second copy of the same paper can explain several files and still contribute only one study to the results. [Full input accounting](FAILURE_HANDLING.md#inputs-without-a-row-of-their-own)

## Papers that reached extraction but had gaps

Across 13 batches, 464 paper runs comprised 6,960 paper–category combinations, including categories skipped or never reached. Four runs were superseded. The table counts one case per affected category in a run, even if the host received several requests for it. The final column counts gaps in the rows the team kept.

| What happened | Affected categories | Recovery during pipeline runs | What needed Claude |
|---|---:|---|---|
| The answer hit the 16,000-token output limit | 155 | 123 recovered automatically. In 32 cases every attempt hit the limit, with two attempts in 15 cases and four in 17. Twelve of those cases belonged to superseded runs. | 89 fields across 20 categories in 11 papers. |
| The host refused the text (HTTP 400) | 9 | The runner did not retry a refusal automatically. A fresh run on the same host also encountered refusals. Five cases belonged to a superseded run. | 23 fields across four categories in one paper. |
| Requests timed out | 6 | Two recovered automatically. The other four exhausted their retries. | 20 fields across four categories in one paper. |
| Some returned fields were unreadable | 20 | The pipeline kept readable sibling fields. One category recovered automatically. | 28 fields across 19 papers. |
| A later answer contradicted an earlier finding that Comparator Group 2 was absent | 4 | The pipeline withdrew the four conditional N/A values in each affected row. | 16 fields across four papers. |

The timeout paper also had output-limit failures, so summing the paper counts would count it twice. Across all 231 categories that needed handling, 138 recovered automatically, 42 belonged to superseded runs, and 51 left the 176 blank fields. The extraction-field count excludes the separate inclusion judgment in column I. [Full call accounting](FAILURE_HANDLING.md#failed-calls)

Claude read the source papers under the same extraction rules and schema to fill the gaps. The recovery workbook records the changes separately from the pipeline output. [Claude assistance](CLAUDE_ASSISTANCE.md) · [Results](RESULTS.md)
