# Systematic Review Pipeline

The pipeline parses local PDFs, scores passage relevance for each section with Jev, a hosted relevance-scoring model, and makes one extraction request per section. An inclusion check follows extraction, and the results are written to Excel for review.

This repository records the pipeline as it ran one review. It is not developed further.

Paper: _link added at publication_

General version: _link added at publication_

## Results from the review

Across 13 batches, the pipeline extracted 460 papers and recorded values for 32,024 of 32,200 expected model fields (99.5% coverage). The recorded model-call cost estimate was $51.37. Claude subsequently filled gaps from the source papers in a separate workbook. Coverage measures how many fields had an answer before that recovery.

DeepSeek V4.1 Flash on Nebius Token Factory produced 425 of the 460 retained extractions. After Nebius retired that model, Qwen 3.8 Flash produced the remaining 35. [Why the team switched models](docs/RESULTS.md#why-extraction-moved-from-deepseek-to-qwen)

- [What the papers studied, extraction coverage and Jev packet sizes](docs/RESULTS.md)
- [Observed limitations, retries and remaining gaps](docs/LIMITATIONS.md)
- [How Claude used the extraction rules to fill the gaps](docs/CLAUDE_ASSISTANCE.md)

## Quick start

Use Python 3.12 and the pinned dependencies. Set a Vercel AI Gateway key first: relevance scoring (Jev, `typesafe-ai/jev-1.14.0`), extraction (`alibaba/qwen3.8-flash`) and the inclusion check all use that gateway. A wrong key fails only after local preparation.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pytest -q
export AI_GATEWAY_API_KEY='your-key'
.venv/bin/python scripts/run_new_papers.py --pdfs FOLDER
```

Put your PDFs in FOLDER before running the last command. Extraction costs about $0.05 a paper on Qwen. The script shows the estimated cost and waits for confirmation before paid calls. Without `--pdfs`, it reads `Input/`; it accepts `.pdf` and `.PDF`, skips hidden files and expands `~`. Other options are `--count`, `--yes`, `--dry-run` and `--rerun PAPER`. Use `--yes` only when you have approved the run's cost.

The offline tests use synthetic inputs and block network access. The first parse downloads parser weights into `Output/models/` and needs a network connection. The finished batch workbook is `Output/batches/<batch name>/extracted_studies.xlsx`.

## What is not included

Papers, the reviewed Golden workbook, run outputs under `Output/` and keys are private research or credential material and are not distributed. The [Golden set page](docs/GOLDEN_SET.md) records how the reviewed answers were built and used.

During the review, reviewers supplied PDFs through a shared Google Drive folder.

## Differences from the pipeline as run

| Part | During the review | Public code |
|---|---|---|
| Drive step | `pipeline/drive_intake.py` signed in, downloaded new PDFs into a local pool and kept a manifest; the runner pulled before selection. | Reads a local folder with `--pdfs FOLDER` (default `Input/`). A single scan selects up to the positive `--count` limit and counts identical files once. The Drive module and `--no-pull` flag are removed. |
| Key setup | The runner could fall back to an export in the owner's shell profile. | Requires `AI_GATEWAY_API_KEY` in the environment; it does not read the shell profile. |
| Golden matching, scoring and category evaluation | `pipeline/golden_benchmark.py`, `pipeline/batch_reference.py` and `pipeline/programme_reference.py` linked papers to Golden rows; `scripts/score_benchmark.py` scored runs and offline replays, and `pipeline/category_eval.py` evaluated individual sections. The master started from Golden rows. The repeat check counted Golden papers as already processed. | Those tools and seven fixture JSON files are removed. For identical PDFs, the first path in sorted order supplies the filename and its stem supplies the paper label. Reports and `--only` selections can therefore use a different label from the private registry. The repeat check counts batches only. Reports have no Golden columns or inclusion agreement. The master contains only pipeline rows, all marked “Pipeline: not reviewed”. |
| Table choices for five benchmark papers | An independent table inventory and pinned table choices guided preparation for five Golden papers. | Those two fixtures are not published. `TABLE_POLICY` retains the version, preserving other papers' table identities; the five papers get default handling when parsed again. |
| Messages and user agent | Workbook notes referred readers to the owner by name; the CrossRef user agent named an account. | Notes use general wording and the user agent is `systematic-review-pipeline/1`. |

These version identifiers differ between the private code as it stood on 2026-12-01 and the public code: batch protocol `batch-extraction-v1.2` → `batch-extraction-v1.3`; `full_routed_extraction` v1.5 → v1.6; the master workbook's summary file `master-workbook-v1` → `master-workbook-v2`; `failure-notes-v1.1` → `failure-notes-v1.2`; `source-checks-v1` → `source-checks-v1.1`; and `code-2026-12-01a` → `code-2026-12-02b`. The `batch_comparison`, `comparison` and `reference_data` entries left the components block. The review's own batches record the code versions of their dates, the latest being `code-2026-11-07a`. Batches written by v1.1 and v1.2 still open for `export` and `report`.

The 15 system prompts, 15 response schemas, 15 Jev definitions and extraction requests for a made-up paper are unchanged. The inclusion check, Present? code check, Comparator Group 2 skip, number conversions, condition list and DOI lookup are also unchanged.

## Current extraction profile

- **15 categories / 74 final fields / 70 model-field identities**, schema v2.
All settings live in `pipeline/production_profile.py`; the [technical framework](TECHNICAL_FRAMEWORK_V0.md) has the flow diagram and module map.

- **Qwen 3.8 Flash** (`alibaba/qwen3.8-flash`, on the Alibaba host through Vercel AI Gateway) runs new batches at low reasoning effort for extraction and medium for inclusion. [Batch commands](docs/BATCH_EXTRACTION.md#commands)
- Lean Jev packets (per-category thresholds .25 / .40 / .50, page and figure pins, safeguarded .20 fallback), **low reasoning**, temperature 0, **four workers**, **16,000 output tokens** with one fresh attempt at low reasoning after a runaway.
- At most 20 figures / 30 MB per request; further linked figures go in as link plus caption.
- Source-supported Comparator Group 2 gate.
- After extraction: the DOI and year are checked against the PDF and CrossRef, and an inclusion check writes column I (Yes; Yes* for a possible concern; No for a clear exclusion, with the reason in Notes) from the extracted fields and the review criteria. Reviewer Verification remains null.
- Response-read allowance 240 seconds; connect/write/pool 120 seconds; zero start gap; up to two transport retries.
- Prompts follow [reviewer guidance](docs/REVIEWER_GUIDANCE.md): concise field-specific answers, a condition vocabulary kept as data, and separate readable JSON/Excel presentation. Study ID still comes only from the filename.
- Field-level retention: malformed optional evidence does not hide readable answers. Availability, code checks, review flags and source review are reported separately.

Measured one paper at a time, the 36 Qwen runs averaged $0.047 per run with a median duration of 102 seconds. The 428 DeepSeek runs averaged $0.116 with a median of 56 seconds. These figures include reruns and cover different papers in each period. The framework remains version v0, independently of schema and runtime versions.

## Prepare a paper

Put PDFs in ignored `Input/`. Local PDF processing does not call hosted extraction models:

```sh
.venv/bin/python main.py --pdf Input/paper.pdf
.venv/bin/python main.py --mode prepare-extraction --pdf Input/paper.pdf --report-dir Output/reports/PAPER/PARSE
```

Each assembled export includes source identities, tables, figure paths and a review HTML page. Check source coverage before hosted extraction. `main.py` makes no model calls: papers are extracted in batches.

## Batch and Excel

```sh
.venv/bin/python scripts/run_new_papers.py          # select new PDFs from Input/ and build the workbook; see the batch guide
.venv/bin/python -m pipeline.master_workbook         # rebuild the master workbook (overwrites anything typed into it)
.venv/bin/python scripts/batch_dashboard.py          # HTML dashboard of cost, time, tokens and calls per batch
.venv/bin/python scripts/team_summary.py            # plain cost, time and failure-rate page for the review team
.venv/bin/python scripts/packet_report.py           # evidence-packet size by category and by paper size
.venv/bin/python -m pipeline.batch_pipeline prepare Output/batches/example --input-dir Input
# Review the generated source-readiness template as described in the batch guide.
.venv/bin/python -m pipeline.batch_pipeline run Output/batches/example --live
.venv/bin/python -m pipeline.batch_pipeline export Output/batches/example
.venv/bin/python -m pipeline.batch_pipeline report Output/batches/example
```

Live batches need one key: `AI_GATEWAY_API_KEY` in the process environment, for Jev, extraction and inclusion. Never commit credentials. See [batch operation](docs/BATCH_EXTRACTION.md) and [single-paper operation](docs/ROUTED_EXTRACTION_DEFAULT.md) for exact scope, cached inputs and recovery rules.

The exporter is built into the Python pipeline. It uses the committed **answer-free** [layout template](schemas/v2/extraction_layout.xlsx), writes all 74 columns plus Run status, and can re-export saved results offline. No Golden workbook is read or compared by the public pipeline.

## Documentation

- [Field catalog glossary and where to read the extraction rules](schemas/v2/README.md#field-catalog-glossary)
- [Project plan and authoritative field dictionary](PROJECT_PLAN.md)
- [Technical framework](TECHNICAL_FRAMEWORK_V0.md)
- [Documentation index](docs/README.md)
- [Change log](CHANGELOG.md)

The private project's deliveries are not in this repository. They stay local under `Output/deliveries/` (the latest is `master/`: the pipeline master, and the Claude workbook with the papers and cells the pipeline could not produce; see [how failures were handled](docs/FAILURE_HANDLING.md)). They are research output, not part of the source distribution or proof of factual accuracy.

**Batch resilience (2026-11-03)**: `batch-extraction-v1.2`, `full-routed-extraction-v1.5`, `full-schema-runtime-v2.24`, `failure-notes-v1`. One failure costs one paper; the batch stops only for credentials, quota, request size, frozen integrity or a model/reasoning conflict. An interrupted inclusion check leaves the extraction available for reporting and export. Each paper is finalized as it finishes and the workbook is delivered once per invocation. Every incomplete paper carries a plain-English reviewer note (Run status sheet, `report.md`, `report.json`) and `batch.jsonl` logs one line per event. See [batch operation](docs/BATCH_EXTRACTION.md).

## Licence

[MIT](LICENSE). Copyright (c) 2026 AndrewMakrides.
