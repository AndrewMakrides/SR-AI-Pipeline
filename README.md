# Systematic Review Pipeline

This is the pipeline we used for a systematic review of meditation interventions. Give it a folder of research PDFs and it produces an Excel workbook with one row per paper. It reads each PDF locally, uses Jev to select relevant passages, then asks an extraction model to fill the workbook. The fields and inclusion criteria are specific to this review.

Use the [tagged release](https://github.com/AndrewMakrides/SR-AI-Pipeline/tree/public-release-2026-12-03) to cite the code. We keep this repository as a record of that review.

The reviewers first tried off-the-shelf AI tools on individual PDFs. Each paper used many tokens, the process was slow and it could not scale to hundreds of papers, so the project lead built this pipeline. To run your own review, use the general version, [review-pipeline](https://github.com/AndrewMakrides/review-pipeline), where the fields, rules and settings are text files.

## Results from the review

Across 13 batches, the pipeline returned **32,024 of 32,200 expected fields (99.5%)** for 460 papers. That measures how often it returned an answer, including “not reported” and “not applicable.” The answers still needed reviewer verification. The recorded model cost was **$51.37**, including reruns.

DeepSeek V4.1 Flash on Nebius Token Factory extracted 425 of those papers. After Nebius retired the model, Qwen 3.8 Flash extracted the remaining 35. Claude later filled gaps in a separate workbook. After adding reviewed and recovered rows and reconciling duplicates, the review counted **497 distinct studies**. [Results and model comparison](docs/RESULTS.md) · [Observed limitations](docs/LIMITATIONS.md) · [Claude-assisted recovery](docs/CLAUDE_ASSISTANCE.md)

## How to read the rules

We designed the extraction prompts using the **Golden Data Set**, which paired the workbook schema with reviewer-checked answers for selected papers. Disagreements showed us where a field needed a clearer definition or an exception, such as how to record a hospitalisation mentioned only as a reason for withdrawal. [How the Golden Data Set shaped the prompts](docs/GOLDEN_SET.md)

| If you want to know… | Read |
|---|---|
| Which passages Jev looks for | The [frozen catalog](schemas/v2/field_catalog.json) supplies the original field wording for passage selection. |
| What goes in a particular Excel column | Find its heading in the [reviewer catalog](schemas/v2/field_catalog_reviewer_v1.json). `interpretation_detail` gives the field rule. `missingness_detail` says what to record when information is missing or inapplicable. |
| What applies across all fields | [R1–R6, the six recording conventions](PROJECT_PLAN.md#recording-conventions), appear in every extraction prompt. |

Both catalogs describe the same 74-column workbook. The [field catalog glossary](schemas/v2/README.md#field-catalog-glossary) walks through one column from passage selection to the final cell.

## Quick start

Use Python 3.12. From the repository root, install the pinned dependencies, set your Vercel AI Gateway key, and point the runner at your PDFs. This example runs one paper using Jev and the study’s final Qwen extraction model on Vercel.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
export AI_GATEWAY_API_KEY='your-key'
.venv/bin/python scripts/run_new_papers.py --pdfs "/path/to/your/pdfs" --count 1
```

The first parse downloads parser models. With the default configuration, the runner shows its estimated cost after local preparation and waits for you to type `RUN` before calling Jev or the extraction model. Budget about **$0.05 per paper** with the default study settings. A key rejected by the gateway will fail at the first hosted call.

Open `Output/batches/<batch name>/extracted_studies.xlsx`. **Sheet1** holds the answers. **Run status** lists incomplete fields and reviewer notes. For larger batches, previews and recovery, see the [batch guide](docs/BATCH_EXTRACTION.md). To check the installation without paid calls, run `.venv/bin/python -m pytest -q`.

### Choose an extraction host

Jev scores passages through Vercel AI Gateway using `AI_GATEWAY_API_KEY`. You can send the selected passages and figures, and the later inclusion check, to your own extraction host. Choose a model that accepts Responses API requests, strict JSON schemas, reasoning effort and image inputs.

Create `extraction.toml` with three values from your host. For example, to run GPT-5.4 mini directly on OpenAI, use its dated model ID. The batch checks the model identity in each response. [OpenAI model capabilities](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

```toml
[provider]
endpoint = "https://api.openai.com/v1/responses"
model = "gpt-5.4-mini-2026-03-17"
key_env = "OPENAI_API_KEY"
```

To use another host, replace all three settings.

| Extraction host | `endpoint` | `model` | `key_env` |
|---|---|---|---|
| Nebius Token Factory | `https://api.tokenfactory.nebius.com/v1/responses` | `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `NEBIUS_API_KEY` |
| OpenRouter gateway | `https://openrouter.ai/api/v1/responses` | `openai/gpt-5.4-mini` | `OPENROUTER_API_KEY` |

**Nebius Token Factory** hosted DeepSeek V4.1 Flash for 425 of the study’s 460 papers. Its successor, Flash-1017, matched 78 of 90 structured reference answers on six papers where the original matched all 90. We adopted Qwen after the original model was retired. The Nebius row shows how to connect to Token Factory. [Nebius model capabilities](https://nebius.com/models/deepseek-ai/DeepSeek-V4.1-Flash-1017) · [Study comparison](docs/RESULTS.md#why-extraction-moved-from-deepseek-to-qwen)

OpenRouter can route GPT-5.4 mini to OpenAI or Azure. Review your account’s upstream provider and data settings before sending papers. [OpenRouter Responses API](https://openrouter.ai/docs/api/reference/responses/overview) · [Providers for this model](https://openrouter.ai/openai/gpt-5.4-mini/providers)

Export the named extraction key alongside the Vercel key from the quick start. The runner reads keys from the shell environment. Only the variable name belongs in the TOML file. The following command uses the OpenAI example.

```sh
export OPENAI_API_KEY='your-openai-key'
.venv/bin/python scripts/run_new_papers.py --pdfs "/path/to/your/pdfs" --count 1 --extraction-config extraction.toml
```

Custom runs request low reasoning effort for extraction and medium for inclusion. They leave temperature and the upstream provider to your host. We checked the host settings offline. Run a one-paper pilot and compare its answers with the PDF before committing to a larger batch.

The runner shows the extraction destination before you approve spending. Custom-host runs have no dollar estimate. Check your host’s rates for extraction and inclusion, plus Vercel’s rate for Jev. The batch saves the host and model for resume.

## Differences from the pipeline as run

The research PDFs, reference answers (the “Golden” workbook), run outputs and credentials stay private. This release preserves the review’s extraction prompts, response schemas, Jev definitions and inclusion checks.

| During the review | In this release |
|---|---|
| Reviewers supplied PDFs through Google Drive. | The runner reads the folder passed to `--pdfs`, or `Input/` by default. It reads the gateway key from the environment. |
| A private registry matched papers to reviewed answers for scoring and included reviewed rows in the master workbook. | Reports and the master workbook use pipeline rows only. For byte-identical PDFs, the first path in sorted order supplies the paper label. That can change labels in reports and `--only` selections. |
| Five benchmark papers had manually pinned table selections. | Those papers use the default table handling. Other papers retain their table identities. |

Workbook notes and the CrossRef user agent use neutral wording. Batches from protocols v1.1 and v1.2 still support offline export and reporting. [Release and version details](docs/REPOSITORY_LAYOUT.md#release-compatibility)

## Documentation

[Documentation index](docs/README.md) · [Technical framework](TECHNICAL_FRAMEWORK_V0.md) · [How changes were recorded](docs/RULE_CHANGES.md#the-change-log) · [MIT licence](LICENSE)

<!-- Add a link to the paper when it is published. -->
