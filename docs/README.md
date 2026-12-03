# Documentation

## Read the review

- [Results](RESULTS.md) covers what the 460 papers studied, how many fields the pipeline filled, what it cost, and why the team switched models.
- [Observed limitations](LIMITATIONS.md) explains which PDFs were too large and which calls failed repeatedly. [Failure handling](FAILURE_HANDLING.md) gives the full counts.
- [Claude-assisted recovery](CLAUDE_ASSISTANCE.md) explains how the team filled missing data and marked it for verification. [The Golden Data Set](GOLDEN_SET.md) shows how reviewer decisions became field definitions, exceptions and questions for the model.

## Run the pipeline

- [Quick start](../README.md#quick-start) takes one PDF through to Excel.
- [Batch guide](BATCH_EXTRACTION.md) covers selecting papers, approving costs, recovering from failures and exporting saved results.
- [Single-paper preparation](ROUTED_EXTRACTION_DEFAULT.md) explains how to inspect the parsed paper before a live run.

## Read or change an extraction rule

- [Field catalog glossary](../schemas/v2/README.md#field-catalog-glossary) explains the two catalogs and how to look up one Excel column. [R1–R6](../PROJECT_PLAN.md#recording-conventions) gives the conventions shared by all columns.
- [Reviewer guidance](REVIEWER_GUIDANCE.md) explains inclusion decisions, reviewer flags and workbook examples. [Output review contract](OUTPUT_REVIEW_CONTRACT.md) defines availability and code checks.
- [Changing a rule](RULE_CHANGES.md) describes how the team tested and recorded revisions. [Field decisions](FIELD_DECISIONS_V2.md) and [conditional comparators](CONDITIONAL_COMPARATORS.md) explain the questionnaire and study-arm decisions.

## Technical reference

[Technical framework](../TECHNICAL_FRAMEWORK_V0.md) · [Project plan and field dictionary](../PROJECT_PLAN.md) · [Excel layout](../schemas/v2/README.md#excel-layout) · [Repository layout](REPOSITORY_LAYOUT.md) · [How changes were recorded](RULE_CHANGES.md#the-change-log) · [Historical records](history/README.md)
