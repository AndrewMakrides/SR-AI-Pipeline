# Batch extraction and Excel delivery

The reusable `pipeline.batch_pipeline` interface prepares and processes unique PDFs, retains field-level answers, and exports a Golden-layout workbook through `pipeline.excel_export`. The workbook is delivery output; no Golden comparison is made.

## Current configuration

- Schema v2: 15 categories, 74 final columns, 70 model-field identities. Filename Study ID, the inclusion check's column I (Yes, Yes* or No, written after extraction by `pipeline/eligibility.py`), actual extractor attribution and reviewer Verification are workflow values.
- Every production setting lives in `pipeline/production_profile.py` (`PRODUCTION`, recorded in each protocol as `pipeline_profile` next to one `components` block of every component version, from `component_versions()`); config, the batch runner and packet selection read it.
- Current prompts, lean Jev packets (`lean-packets-v1.1`: Jev-selected blocks only, thresholds .25 for the group categories, .50 for study characteristics and other, .40 elsewhere, page 1 kept for study characteristics, safeguarded .20 fallback when nothing clears the threshold or the Jev-selected blocks total under 1,500 bytes), low reasoning, temperature 0, 16,000 output tokens with one fresh attempt after a response stops at the cap. Four routing workers finish before the four extraction workers begin. The Comparator Group 2 dependency gate remains active.
- Transport `extraction-transport-v1`: read 240 seconds; connect/write/pool 120 seconds; zero minimum start gap; at most two existing transport retries. SDK retries remain disabled. These client settings do not change model request bodies. Historical frozen protocols retain their recorded policy.
- At most 20 figures / 30 MB per request; figures a packet links beyond that keep their link and caption as text (`omitted_image_anchors`). A paper may export up to 60 figures / 120 MB.
- Each sealed record then gets its study identity (DOI and year from the PDF metadata and CrossRef) and its inclusion check.
- Component versions are recorded in every protocol's `components` block (`pipeline.production_profile.component_versions()`); read them there rather than from this page. Schema v2 and framework v0 remain independently versioned.

## Commands

Run from the repository root with the project virtual environment:

```sh
.venv/bin/python -m pipeline.batch_pipeline prepare Output/batches/example --input-dir Input
.venv/bin/python -m pipeline.batch_pipeline run Output/batches/example --live
.venv/bin/python -m pipeline.batch_pipeline resume Output/batches/example --live
.venv/bin/python -m pipeline.batch_pipeline export Output/batches/example
.venv/bin/python -m pipeline.batch_pipeline report Output/batches/example
```

**Model.** Every new batch runs on `alibaba/qwen3.8-flash`, pinned to the Alibaba host on Vercel AI Gateway at temperature 0: low reasoning and a 16,000-token output cap for category extraction, medium reasoning and a 4,000-token cap for the column I inclusion check. `prepare` freezes it (`NEW_BATCHES_USE` in `pipeline/production_profile.py`; sealed protocols call it `backup: qwen`), and there is no option to choose another. Batches before 2026-11-12 ran on DeepSeek V4.1 Flash, since retired by its host. Batches using protocols v1.1 and v1.2 still support offline export and reporting. Their frozen code hashes prevent execution and resume with the public code. The original v1 protocol requires its original software.

**Inclusion check.** It runs when a paper's record is first sealed, and again when a resume pass rebuilds it: code rules plus one small model call (about $0.001). No command runs it on its own. If it is interrupted after dispatch and before the judgement is saved, the extracted values stay available in report and export and the paper carries an uncertain charge; run the paper again for a new judgement (`scripts/run_new_papers.py --rerun PAPER`, about $0.05; the master keeps the rerun only if it is at least as complete). Changing a criterion applies to papers run from then on ([changing a rule](RULE_CHANGES.md#where-each-kind-of-rule-lives)).

Preparation makes no hosted model calls. The first local parse needs network access to download parser weights. It inventories PDFs by SHA-256, records exact duplicate aliases, excludes the registered synthetic fixture, reuses verified parsing/classifications, and locally parses new inputs. Files in the input folder are taken to be the intended papers: a PDF that cannot be parsed completely, or whose passage-selection (Jev) request cannot be built (usually a text too long for the request bound), is recorded under `not_prepared` in the protocol with a reviewer note and the others are prepared (`prepare` no longer stops at the first bad PDF). A PDF whose text matches a paper already processed (a job of any batch under `Output/batches`; whole-text word overlap at least 0.8) is a repeat copy and is not prepared again. Each prepared paper carries **source flags** (`pipeline/source_checks.py`, thresholds in `pipeline/production_profile.py`): `source_doi_mismatch` when the filename is a DOI that appears neither in the parsed text nor in the PDF's own first, second and last pages, and `source_not_article` for more than 40 pages or under 15,000 characters of text. A flag never changes an answer; it appears in the readiness template's notes, the Run status sheet's Review flags and Reviewer note columns, `report.md` and `report.json`. Not-prepared papers are listed under "Papers not prepared" in `report.md` and in `report.json`. An optional `--sources PATH` selects verified source bundles by PDF hash. Complete the generated `source-readiness-template.json` as `source-readiness.json` after checking table/page provenance and images; every review is bound to the prepared source identity. `run` requires that review and the explicit live flag. `AI_GATEWAY_API_KEY` from the process environment serves Jev, extraction and inclusion. Credentials are never persisted in protocols or exports.

Local prerequisites are input PDFs and any selected cached artefacts. The committed answer-free template supplies the Excel layout.

Every stage freezes source/image hashes, prepared routing requests, code/prompts, settings and prices. The coordinator freezes each generated packet and actual extraction request before submission. It processes one paper at a time. Existing cache entries must pass integrity checks; new classifications have one attempt, with the supported context mode selected before submission. No truncation, semantic retries, model substitution or automatic answer reuse occurs.

`run` is one-use. A batch lock prevents concurrent writers. A durable marker precedes each paper. `resume` skips previously attempted papers, recovers their saved responses offline where possible, and schedules papers that never started. It does not automatically submit the unstarted categories of an interrupted paper: those remain explicitly unavailable. An uncertain in-flight request remains uncertain, with a possible unknown charge. Authentication, configuration, request-limit or frozen-input failures stop future scheduling. Isolated category failures retain readable siblings and allow the planned paper sequence to continue.

**Targeted checks (2026-11-03).** `run --live --only "<paper>=<category>,<category>" --only "<paper>"` schedules only the named papers, and within a paper only the named categories (a fragment of the paper name or a doc_id prefix; comparator group 2 brings its two prerequisites). It is the cheap way to see whether a rule change fixed the calls it was meant to fix: prepare the batch as usual, then run the two or three categories that regressed for a few cents instead of the whole set. The other papers are not scheduled and the other categories of a targeted paper stay unattempted in its record, so only those cells are attempted; `resume` on such a batch schedules the unstarted papers in full.

**Unresolved categories and the resume pass (2026-11-03).** A category whose every attempt came back from the provider but none could be decoded (the two reasoning-cap attempts, or a malformed answer) is *unresolved*: its cells stay blank (never N/R or N/A), each carries an `unresolved_category` flag on the Run status sheet, and the record lists it under `unresolved_categories`. For a finished paper `resume --live` runs one further pass over those categories only, under `<paper>/resume/pass-2/` with its own frozen protocol, from the warm parse and routing caches (comparator group 2 brings its two prerequisites along, because its handoff needs them). The record is rebuilt from both passes, the inclusion check is refreshed, and a category still unresolved after that pass stays blank for the reviewer: there is no third pass. A transport failure is not unresolved, because its request may have been charged. Separately, a null outcome Presence that the model left unresolved no longer carries bare N/R or N/A in its dependent cells: those stay blank with the same `unresolved_outcome_presence` flag as the Presence cell, while a readable dependent answer is kept.

## Workbook and records

The exporter reads the committed answer-free `schemas/v2/extraction_layout.xlsx`: Sheet1's exact A:BV headers, category bands and visual styles. One row represents each unique paper. It adds wrapping, frozen headers and filters, and writes valid DOI hyperlinks. It does not copy reference answers, the erroneous data-row merge, or incompatible dropdown validation.

Numeric values remain numeric; strings remain literal text, including text beginning with `=`. AJ displays plain comparator Type names; ordered arrays, duplicate labels and unresolved placeholders remain in canonical JSON and the export manifest. Available siblings survive partial categories. Permitted nulls and unavailable values are blank in Sheet1 but distinct in the Run status sheet and machine-readable manifest. Study ID follows the filename rule rather than Golden IDs; column I is the inclusion check's Yes, Yes* or No, with the brief reason appended to Notes as "Inclusion: ...", and Verification stays null. Extractor attribution names the actual extractor.

The original Golden widths and wrapped row previews are retained. Long answers can extend beyond the visible row height; expand the row/formula bar or use the complete CSV/JSON to read them. This display limit does not truncate the saved cell value.

Unrepresentable values are flagged rather than silently truncated or converted. Their complete saved representation remains in the manifest and runtime records. Export reopens the workbook and checks every written cell's value and type. It updates `extracted_studies.xlsx` once at the end of each run/resume invocation. Offline `export` can rebuild delivery without any model calls.

Each batch includes an immutable protocol/inventory, per-paper requests/responses/checkpoints, sealed records, `report.md`, `report.json`, `categories.csv`, `extracted_studies.xlsx`, and its manifest. Reports separate available answers, conditional answers, code findings and source review. They retain tokens, cache usage, timing, every attempt and unknown charges. Overlapping worker durations are not summed as elapsed time; nonstreaming logs cannot separate provider queueing from generation.

## Running new PDFs

**One command** (select, prepare, readiness review, confirm, run, one resume pass):

```sh
.venv/bin/python scripts/run_new_papers.py --dry-run      # list the 50 papers it would take; nothing copied or spent
.venv/bin/python scripts/run_new_papers.py --rerun 836 --rerun 335   # run partial papers again; the master keeps the better row
.venv/bin/python scripts/run_new_papers.py                # --pdfs FOLDER, --count N (default 50), --yes
```

The runner selects new PDFs from `--pdfs FOLDER` (default `Input/`), copies the selected PDFs to `Input/<batch name>/`, prepares a batch, writes an automated readiness review (`human_verified: false`), shows the estimated cost (about $0.05 a paper) and waits for `RUN` before paid calls. Set `AI_GATEWAY_API_KEY` in the environment. Selection uses one folder listing and skips processed PDFs, identical files already selected, and text matches to processed papers. `--count` must be a positive integer. Scanned papers with little raw text may only be caught during preparation.

**Dashboard.** `.venv/bin/python scripts/batch_dashboard.py` writes `Output/dashboard/batch_dashboard.html` from the saved records and batch logs (offline): total cost, papers, cost per paper, median time per paper, tokens and calls; cost per batch, the token split (uncached and cached input, visible and reasoning output), cost by category, time per paper, and a per-batch table. It switches between the new-paper runs (the master workbook's batches) and all runs. Costs are the recorded per-call estimates; calls the provider returned unpriced are counted separately.

**Team summary.** `.venv/bin/python scripts/team_summary.py` writes `Output/dashboard/team_summary.html`, a plain page for the reviewers covering only the papers in the master workbook's batch list (offline). Each paper counts once by its best result: complete (status extracted), nearly complete (partial with at least 75% of its fields), incomplete (partial below that) or not processed (set aside at preparation, unless another copy was extracted later by PDF bytes or by the DOI its filename names). It shows papers in the master, fields filled, total cost and cost per paper (every call, including stopped runs), median time per paper, the incomplete and not-processed papers with plain reasons, and a per-batch table. It shares its style and chart helpers with the batch dashboard.

**Packet report.** `.venv/bin/python scripts/packet_report.py` writes `Output/dashboard/packet_report.html` (and `.json` with per-paper figures): for every paper in the master's batches, each category's saved extraction request is measured against the paper's parsed text (anchors and comments removed), giving the packet share by category and, by paper size (parsed characters: under 30k, 30–45k, 45–60k, 60–80k, 80k+), the text sent across all categories in multiples of the paper's length, cost, time and the share left partial. `scripts/run_new_papers.py` rebuilds the batch dashboard, the team summary and the packet report after every run.

The steps by hand:

1. Put the PDFs in one flat folder under `Input/` (for example `Input/Third Batch Inputs/`).
2. `prepare Output/batches/<name> --input-dir "<folder>"`. This hashes, deduplicates and parses locally using the parser weights.
3. Copy `source-readiness-template.json` to `source-readiness.json` and, for every `doc_id`, set `status` to `ready` or `ready_with_limitations`, `table_pages_checked` and `images_checked` to `true`, and `reviewer` to a name. `run` refuses otherwise.
4. `run Output/batches/<name> --live`, then `export` (and `report`). `resume --live` continues an interrupted batch.
5. **Master workbook.** `.venv/bin/python -m pipeline.master_workbook [--add BATCH_NAME]` rebuilds `Output/deliveries/master/master_extracted_studies.xlsx` from the answer-free layout and the batches listed in `Output/deliveries/master/included-batches.json`. It contains only extracted or partial pipeline rows. Row source names the batch; Duplicate of uses PDF identity; Review status is always “Pipeline: not reviewed”. A rerun keeps one row: extracted beats partial, then more fields, then the later batch. The Batches sheet links source workbooks and reports. Rebuilding overwrites manual edits. Separate manual deliveries are described in [failure handling](FAILURE_HANDLING.md).

`run` and `resume` accept `--workers N` (1 to 14) to set the extraction workers per paper for a rate test; the production profile's four apply when omitted, routing keeps its own pool, and `batch.jsonl`'s `batch_started` line records the count. A new model, host or effort is set in `QWEN_BACKUP` in `pipeline/production_profile.py`. Effort labels are not portable between hosts, so calibrate on the seven standing papers before adopting one. The [2026-11-04 comparison](reviews/2026-11-04-provider-and-effort-benchmark.md) is a record of how that was done; the options its commands use were removed on 2026-12-01.

## Pulling PDFs from Google Drive

During the review, a shared Drive folder supplied PDFs to a local pool before preparation. The public runner reads a local folder instead; see [the differences](../README.md#differences-from-the-pipeline-as-run).

## Operating notes

- Run one live batch at a time on a machine: the batch lock guards one batch directory, not the machine.
- A v1.1 or v1.2 batch still supports offline report and export.
- A paper that fails on a local error is marked failed and the batch continues with the next paper. Its run record keeps the error's message (`error_message`; `detail` and `location` in the category's `failure.json`), its reviewer note says what to do, and it is run again in a new batch; the routing cache means its Jev scores are not paid for again.
- **Measured throughput**: Qwen, 36 runs (2026-11-12 to 2026-11-20): mean $0.047 and median 102 seconds a paper. DeepSeek (retired), 428 runs (2026-11-04 to 2026-11-08): mean $0.116 and median 56 seconds. One paper at a time with four category workers. These are the pipeline's estimates from token counts, not the provider's invoice.

## Known limits

Found in November 2026 and still in the code. What they caused, and how it was handled, is in [failure handling](FAILURE_HANDLING.md).

- **The repeat check can skip a different paper.** `run_new_papers.py` skips a PDF whose word overlap with a processed one is at least 0.6, and does not list what it skipped. Five were not repeats: two separate articles with similar wording (0.61, 0.66) and three published versions of preprints (0.61 to 0.76). A true repeat scored 0.73, so no threshold separates them. Compare the pool with the master before telling anyone that every paper was run.
- **The model host can refuse a paper's text** (HTTP 400, content filter). The category stays blank, it is not retried, and a rerun on the same host was refused again.
- **A rebuild of the master overwrites anything typed into it** ([Running new PDFs](#running-new-pdfs), step 5).
- **A paper whose only gap is a withdrawn Comparator Group 2 has no reviewer note**, although it is partial.
- **The team summary** lists hand-extracted papers as not processed.

## Local delivery history

Batches and deliveries remain under `Output/`, outside Git: the eleven-paper batch and its offline recovered reviewer delivery (2026-10-23), the reviewer workbooks of 2026-10-24, 2026-10-25 and 2026-10-27, and the latest, `Output/deliveries/master/`. New runs require fresh preparation; completed schedules are not automatically rerun. Historical transport/quality experiments remain local.

Current prompt guidance and reviewer JSON/Excel presentation follow [reviewer guidance](REVIEWER_GUIDANCE.md). `reviewer_outputs.json` is separate from canonical records; source-based judgments remain separate.

## What happens when a paper fails

Since `batch-extraction-v1.2` one failure costs one paper, not the batch.

| What happened | Effect |
|---|---|
| Credentials rejected (401/403, or the project credential missing) | Scheduling stops; `STOP.json` names the paper and reason; later papers stay pending. |
| Quota exhausted (`insufficient_quota`, `credit_balance_exhausted`, `billing_hard_limit_reached`) | Scheduling stops. |
| Request too large (413) or an approved call bound reached | Scheduling stops. |
| A frozen input changed (PDF, parsed export, prepared request, code, readiness review, a sealed record) | Scheduling stops. |
| The provider returned a different model or reasoning effort than requested | Scheduling stops. |
| A timeout, connection failure, plain 429 or 5xx after the retries, or a 400 (never retried) | That category stays blank for that paper; the next paper starts. No automatic resubmission, because the request may have been charged. |
| An answer that could not be read (runaway or malformed) | That category is `unresolved`; `resume --live` gives it one more pass. |
| Any local error in one paper | That paper is marked failed; the next paper starts. Run the paper again in a new batch after fixing the cause. |
| A delivery (workbook or report) error after the last paper | No stop. Every record is sealed; `export` rebuilds delivery offline. |

**Watching a run.** `run` and `resume` print one readable line per event as it happens (`pipeline/progress.py`); `batch.jsonl` keeps the full JSON record of every event and is unchanged apart from a `scheduled` count in `batch_started`. A run reads like this:

```
Batch started: 20 papers to run · alibaba/qwen3.8-flash · low reasoning · 4 workers
[7/20] Eccles 2021 · started
[7/20] Eccles 2021 · 5/15 categories · 18s · $0.03 so far
        participant characteristics: timeout, retrying (attempt 2)
[7/20] Eccles 2021 · 10/15 categories · 41s · $0.06 so far
[7/20] Eccles 2021 → extracted · 71s · $0.11 · inclusion Yes* · 9 review flags · source: source_doi_mismatch
Batch: 7 done · 0 failed · $0.68 · about 14 min left
```

A category line appears every fifth category and whenever one fails; retries, timeouts and output-limit retries appear as they happen. On `resume`, papers finished earlier are listed as "Recovered from the earlier run" and are not counted in this run's progress or spend. To follow a run from a second terminal, `tail -f Output/batches/<name>/batch.jsonl`.

Every incomplete paper gets a **reviewer note** in plain English: what failed, at which stage, whether it may have cost money, and what to do next. It is built from fixed wording (`pipeline/failure_notes.py`), never from an error message, and appears in the **Reviewer note** column of the Run status sheet, in the `report.md` table and as `failure_note` in `report.json`. A clean paper has an empty note; a paper recovered by a resume pass says so.

`batch.jsonl` in the batch directory has one JSON line per event with a UTC timestamp: `batch_started`, `paper_started`, `paper_finished` (one per pass: status, elapsed seconds, known cost, unpriced attempts), `paper_recovered` (a started paper rebuilt offline on resume), `paper_failed` (stage, cause, error type), `pass_skipped` (a resume pass withheld because it would exceed the approved call allowance), `batch_stopped`, `delivery_failed`, `delivered`. The same lines go to stdout, so `tee` into a `.run.log` still works. No provider text, headers or secrets enter the log, the notes, the reports or the workbook; only error type names.
