# Documentation

Each page says at the top whether it is a current reference, a record of the review, or a design record. New here? The [glossary](GLOSSARY.md) explains the pipeline's words, starting with Jev.

## Read the review

- [Results](RESULTS.md) covers how many fields the pipeline filled, what it cost, what the 460 papers studied, and why the team switched models.
- [Observed limitations](LIMITATIONS.md) explains which PDFs were too large and which calls failed repeatedly. [Failure handling](FAILURE_HANDLING.md) gives the full counts.
- [Claude-assisted recovery](CLAUDE_ASSISTANCE.md) explains how the team filled missing data and marked it for verification. [The Golden Data Set](GOLDEN_SET.md) shows how reviewer decisions became field definitions, exceptions and questions for the model.

## Run the pipeline

- [Check it yourself](CHECK_IT_YOURSELF.md) follows one fictional paper through the pipeline and lists what you can verify with no key and no papers.
- [Quick start](../README.md#quick-start) takes one PDF through to Excel.
- [Batch guide](BATCH_EXTRACTION.md) covers selecting papers, approving costs, recovering from failures and exporting saved results.
- [Single-paper preparation](ROUTED_EXTRACTION_DEFAULT.md) explains how to inspect the parsed paper before a live run.

## Read or change an extraction rule

- [Field dictionary](FIELD_DICTIONARY.md) gives the current rule for every Excel column, generated from the definitions the prompts use. [Field catalog glossary](../schemas/v2/README.md#field-catalog-glossary) explains the two catalog files behind it. [R1–R6](../PROJECT_PLAN.md#recording-conventions) gives the conventions shared by all columns.
- [Reviewer guidance](REVIEWER_GUIDANCE.md) explains inclusion decisions, reviewer flags and workbook examples. [Output review contract](OUTPUT_REVIEW_CONTRACT.md) defines availability and code checks.
- [Changing a rule](RULE_CHANGES.md) describes how the team tested and recorded revisions. [Conditional comparators](CONDITIONAL_COMPARATORS.md) explains the study-arm decisions.

## Technical reference

[Technical framework](../TECHNICAL_FRAMEWORK_V0.md) · [Excel layout](../schemas/v2/README.md#excel-layout) · [Repository layout](REPOSITORY_LAYOUT.md) · [How changes were recorded](RULE_CHANGES.md#the-change-log)

## Design records

These pages record decisions as they stood when written. Where one differs from the field dictionary, the dictionary is current.

- [Project plan and schema v2](../PROJECT_PLAN.md) holds the schema's shared definitions and the six recording conventions, which are current, with the design history around them.
- [Field decisions v2](FIELD_DECISIONS_V2.md) records the questionnaire decisions accepted by 23 October 2026.
- [Original field dictionary](history/ORIGINAL_FIELD_DICTIONARY.md) is the October 2026 dictionary, before reviewer guidance changed 44 definitions.
- [Historical records](history/README.md) lists the earlier schema reviews and milestones.
