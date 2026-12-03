# Systematic Review Pipeline

This is the pipeline we used for a systematic review of meditation interventions. Give it a folder of research PDFs and it produces an Excel workbook with one row per paper. It reads each PDF locally, uses Jev to select relevant passages, then asks an extraction model to fill the workbook. The fields and inclusion criteria are specific to this review.

Use the [tagged release](https://github.com/AndrewMakrides/SR-AI-Pipeline/tree/public-release-2026-12-02) to cite the code. We keep this repository as a record of that review.

## Results from the review

Across 13 batches, the pipeline returned **32,024 of 32,200 expected fields (99.5%)** for 460 papers. That measures how often it returned an answer, including “not reported” and “not applicable.” The answers still needed reviewer verification. The recorded model cost was **$51.37**, including reruns.

DeepSeek V4.1 Flash on Nebius Token Factory extracted 425 of those papers. After Nebius retired the model, Qwen 3.8 Flash extracted the remaining 35. Claude later filled gaps in a separate workbook. After adding reviewed and recovered rows and reconciling duplicates, the review counted **497 distinct studies**. [Results and model comparison](docs/RESULTS.md) · [Observed limitations](docs/LIMITATIONS.md) · [Claude-assisted recovery](docs/CLAUDE_ASSISTANCE.md)

## How to read the rules

| If you want to know… | Read |
|---|---|
| Which passages Jev looks for | The [frozen catalog](schemas/v2/field_catalog.json) supplies the original field wording for passage selection. |
| What goes in a particular Excel column | Find its heading in the [reviewer catalog](schemas/v2/field_catalog_reviewer_v1.json). `interpretation_detail` gives the field rule. `missingness_detail` says what to record when information is missing or inapplicable. |
| What applies across all fields | [R1–R6, the six recording conventions](PROJECT_PLAN.md#recording-conventions), appear in every extraction prompt. |

Both catalogs describe the same 74-column workbook. The [field catalog glossary](schemas/v2/README.md#field-catalog-glossary) walks through one column from passage selection to the final cell.

## Quick start

Use Python 3.12. From the repository root, install the pinned dependencies, set your Vercel AI Gateway key, and point the runner at your PDFs. This example starts with one paper.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
export AI_GATEWAY_API_KEY='your-key'
.venv/bin/python scripts/run_new_papers.py --pdfs "/path/to/your/pdfs" --count 1
```

The first parse downloads parser models. After local preparation, the runner shows the estimated cost and waits for you to type `RUN` before calling Jev or Qwen. Budget about **$0.05 per paper**. A key rejected by the gateway will fail at the first hosted call.

Open `Output/batches/<batch name>/extracted_studies.xlsx`. **Sheet1** holds the answers. **Run status** lists incomplete fields and reviewer notes. For larger batches, previews and recovery, see the [batch guide](docs/BATCH_EXTRACTION.md). To check the installation without paid calls, run `.venv/bin/python -m pytest -q`.

## Differences from the pipeline as run

The research PDFs, reference answers (the “Golden” workbook), run outputs and credentials stay private. This release preserves the review’s extraction prompts, response schemas, Jev definitions and inclusion checks.

| During the review | In this release |
|---|---|
| Reviewers supplied PDFs through Google Drive. | The runner reads the folder passed to `--pdfs`, or `Input/` by default. It reads the gateway key from the environment. |
| A private registry matched papers to reviewed answers for scoring and included reviewed rows in the master workbook. | Reports and the master workbook use pipeline rows only. For byte-identical PDFs, the first path in sorted order supplies the paper label. That can change labels in reports and `--only` selections. |
| Five benchmark papers had manually pinned table selections. | Those papers use the default table handling. Other papers retain their table identities. |

Workbook notes and the CrossRef user agent use neutral wording. Batches from protocols v1.1 and v1.2 still support offline export and reporting. [Golden reference set](docs/GOLDEN_SET.md) · [Release and version details](docs/REPOSITORY_LAYOUT.md#release-compatibility)

## Documentation

[Documentation index](docs/README.md) · [Technical framework](TECHNICAL_FRAMEWORK_V0.md) · [Change log](CHANGELOG.md) · [MIT licence](LICENSE)

<!-- Add links to the paper and the general-purpose version when published. -->
