# Documentation index

Start with the [README](../README.md), the [project plan and field dictionary](../PROJECT_PLAN.md) and the [technical framework](../TECHNICAL_FRAMEWORK_V0.md).

| Need | Document |
|---|---|
| Findings across the 460 pipeline papers, coverage and cost | [Results](RESULTS.md) |
| Papers that could not run, repeated call failures and recovery | [Observed limitations](LIMITATIONS.md) |
| How Claude extracted missing papers and fields into a separate workbook | [Claude-assisted extraction](CLAUDE_ASSISTANCE.md) |
| Flow, module map, where a rule change goes | [Technical framework](../TECHNICAL_FRAMEWORK_V0.md) |
| Step-by-step procedure for changing a rule, measuring it and changing Golden | [Changing a rule](RULE_CHANGES.md) |
| Batch, new PDFs from a local folder, resume, Excel, throughput and cost | [Batch extraction](BATCH_EXTRACTION.md) |
| Inputs and calls that failed, and how they were handled | [Failure handling](FAILURE_HANDLING.md) |
| Preparing one paper from the command line | [Single-paper preparation](ROUTED_EXTRACTION_DEFAULT.md) |
| Available answers, code checks, source review | [Output review contract](OUTPUT_REVIEW_CONTRACT.md) |
| Ordered comparator identity and the Group 2 gate | [Conditional comparators](CONDITIONAL_COMPARATORS.md) |
| Reviewer rules, inclusion answers and examples | [Reviewer guidance](REVIEWER_GUIDANCE.md) |
| Accepted questionnaire decisions (cited by the frozen catalog) | [Field decisions v2](FIELD_DECISIONS_V2.md) |
| Which catalog and keys contain the current extraction rules | [Field catalog glossary](../schemas/v2/README.md#field-catalog-glossary) |
| Workbook columns and answer-free Excel template | [Excel layout](../schemas/v2/README.md#excel-layout) |
| How the private reviewed answer set was built and used | [Golden set](GOLDEN_SET.md) |
| What is in Git and what stays local | [Repository layout](REPOSITORY_LAYOUT.md) |
| Changes, with reasons and measured effects | [Change log](../CHANGELOG.md) |
| Superseded records (schema v1/v2 reviews, early export notes) | [History](history/README.md) |

Paths marked **local archive** in older documents point to files on the Mac that are not in the repository.
