# Run a batch and review the workbook

*Status: current reference for the released code.*

## Running new PDFs

After [installation and credential setup](../README.md#quick-start), use the runner from the repository root. First preview the selection, then run it.

```sh
.venv/bin/python scripts/run_new_papers.py --pdfs "/path/to/your/pdfs" --count 5 --dry-run
.venv/bin/python scripts/run_new_papers.py --pdfs "/path/to/your/pdfs" --count 5
```

The preview lists files without copying them or spending money. The runner takes up to 50 new PDFs by default. It scans one folder, skips hidden files and byte-identical copies, and looks for papers already processed. `--count` must be positive. Without `--pdfs`, it reads `Input/`.

The runner copies the selected files into a new batch, parses them locally and records an **automated** readiness check (`human_verified: false`). The first parse downloads model weights. It waits for you to type `RUN` before hosted calls. The default Qwen configuration costs about **$0.05 per paper**. With `--extraction-config extraction.toml`, the runner names each destination and prints “cost not estimated.” Your extraction host bills extraction and inclusion, and Vercel bills Jev. [Provider settings and examples](../README.md#choose-an-extraction-host) Use `--yes` only when you have already approved the cost. If you decline, the prepared batch remains available for later.

At the end, open `extracted_studies.xlsx` in the batch directory printed by the runner. The runner also updates the master workbook and dashboards. To review source tables and figures yourself before any paid call, prepare the batch by hand.

## Commands

### By hand

Choose an unused batch directory and run the following command, substituting your PDF folder.

```sh
batch="Output/batches/example"
.venv/bin/python -m pipeline.batch_pipeline prepare "$batch" --input-dir "/path/to/your/pdfs"
```

To use a different extraction host, append `--extraction-config extraction.toml` to `prepare`. Preparation freezes the endpoint, model and credential variable name for extraction and inclusion. Supply the corresponding key when running or resuming the batch. Jev uses Vercel’s `AI_GATEWAY_API_KEY`.

Copy `source-readiness-template.json` inside that directory to `source-readiness.json`. For each document, check the table and page references and images. Set `status` to `ready` or `ready_with_limitations`, set `table_pages_checked` and `images_checked` to true, and enter your name in `reviewer`. Preparation also accepts `--sources PATH` to use verified source bundles.

Start the prepared batch with the command below. **Passing `--live` authorizes paid calls** without the runner’s interactive confirmation. `run` starts a batch once. Use `resume` for a batch that already started.

```sh
.venv/bin/python -m pipeline.batch_pipeline run "$batch" --live
```

Progress appears in the terminal. On a custom route, “known (host calls unpriced)” means the running dollar total includes only known charges. Check the extraction host’s bill for the remaining cost. The batch saves one event per line in `batch.jsonl`, with timestamps, status, known costs and failure reasons. `report.md` lists papers set aside before extraction. A long or unreadable PDF can be set aside while the rest proceed.

### Targeted checks

On a newly prepared batch, add `--only "paper-label=category,category"` to `run --live` to extract selected sections. Use a paper label fragment or document ID prefix. The second comparator group also requires two related sections. Other categories of a targeted paper stay unattempted, and resuming can start other papers in full. `--workers N` on `run` or `resume` sets 1–14 extraction workers per paper. [Single-paper preparation and routing](ROUTED_EXTRACTION_DEFAULT.md)

## What happens when a paper fails

Start with **Run status** in the workbook or the reviewer note in `report.md`. A blank field can mean a failed call or a permitted empty answer. The status sheet and export manifest distinguish them.

| What you find | What to do |
|---|---|
| The process stopped unexpectedly and there is no `STOP.json` | Run `.venv/bin/python -m pipeline.batch_pipeline resume "$batch" --live`. It recovers saved responses where possible and starts papers that never ran. It avoids repeating an interrupted request that may already have been billed. |
| A completed paper has unresolved categories | A live resume can retry those categories once. The runner does this automatically when eligible. If the retry cannot produce a readable answer, the fields stay blank for review. |
| There is a `STOP.json` | Read its reason. Credentials, quota, request limits, changed frozen inputs or a model mismatch can stop scheduling. `run` and `resume` refuse further work in that batch. Export the saved records, fix the cause and prepare a new batch for pending papers. |
| A paper failed, the host refused its text, or a transport failure exhausted retries | Inspect the reviewer note before approving another run. For a paper in a master batch, use `.venv/bin/python scripts/run_new_papers.py --rerun PAPER`, or prepare a new batch from its PDF. The same host can refuse the text again. |
| The inclusion check was interrupted | The extracted fields are available for export. Getting a fresh inclusion decision requires running the paper again. |
| Workbook generation failed | Rebuild it from the saved records with the offline commands below. |

A resume preserves completed work. Unstarted categories of an already interrupted paper stay unavailable. A completed paper gets at most one further pass for unresolved answers, within the approved call allowance. [Failure handling in the review](FAILURE_HANDLING.md)

## Offline export and reports

```sh
.venv/bin/python -m pipeline.batch_pipeline export "$batch"
.venv/bin/python -m pipeline.batch_pipeline report "$batch"
```

Both commands work from saved records without model calls. Protocols v1.1 and v1.2 also support offline export and report. Running or resuming an old batch requires its frozen inputs and code. The original v1 protocol needs its original software.

| File | What to look for |
|---|---|
| `extracted_studies.xlsx` | **Sheet1** has 74 columns. Column I holds the inclusion decision, and Notes gives its reason. **Run status** records availability, review flags and failures. Expand the formula bar to read long cell values. |
| `report.md`, `report.json`, `categories.csv` | Paper and category status, recorded cost, time, retries and unpriced attempts. |
| Export manifest and per-paper records | Full saved values, source references, requests and responses. Use these to investigate a flagged cell. |

### The master workbook

`.venv/bin/python -m pipeline.master_workbook --add BATCH_NAME` adds a batch to the master. Run without `--add` to rebuild from the included batches. The result is `Output/deliveries/master/master_extracted_studies.xlsx`. Rebuilding **overwrites manual edits**, so annotate a separate copy. For repeated runs of the same PDF the master prefers a complete row, then the row with more available fields, then the later batch.

The runner refreshes three offline reports in `Output/dashboard/`. Open `batch_dashboard.html` for cost and timing, `team_summary.html` for completeness and outstanding papers, or `packet_report.html` for the share of the parsed text sent per section. The team summary covers pipeline batches and can still list papers recovered separately by Claude as unprocessed.

## Current configuration

By default, new batches use Qwen 3.8 Flash on the Alibaba host through Vercel AI Gateway. Jev selects passages for 15 sections. The extractor processes one paper at a time with four section workers, low reasoning effort and a 16,000-token output limit. The inclusion check uses medium effort. The batch freezes its model, settings, source identities and readiness review. [Production settings](../pipeline/production_profile.py) · [Technical framework](../TECHNICAL_FRAMEWORK_V0.md) · [Model history and costs](RESULTS.md#why-extraction-moved-from-deepseek-to-qwen)

## Known limits

- **Run one live batch at a time on a machine.** The lock protects a single batch directory. Another batch directory can start its own run.
- **Similar wording can hide a distinct paper.** The runner skips files with word overlap of at least 0.6 against a processed paper. Preparation also checks parsed text at 0.8. Selection skips stay in the input folder. Reconcile it with the master if every paper must be accounted for.
- **Length and source quality affect what runs.** A source flag asks the reviewer to inspect the file. A failed parse or an oversized Jev request can prevent extraction altogether. [Observed limits and counts](LIMITATIONS.md)
- **A partial row can lack a reviewer note.** If the only missing fields belong to a second comparator group whose earlier values were withdrawn, inspect the field flags. [Reviewer guidance](REVIEWER_GUIDANCE.md)
