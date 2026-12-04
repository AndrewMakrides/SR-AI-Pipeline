# Technical framework v0

*Status: current reference for the released code. “v0” is the framework's version number, not a draft marker.*

Framework version v0 describes architecture; schema v2 describes the 15-category / 74-field dictionary in [PROJECT_PLAN.md](PROJECT_PLAN.md). Every production setting lives in one place, `pipeline/production_profile.py` (`PRODUCTION`, profile id recorded in every run as `pipeline_profile`), and every component version a run depends on is recorded beside it as one `components` block from `component_versions()`. The primary extraction profile is `prod-2026-10-24`.

- Production model since 2026-11-12: `alibaba/qwen3.8-flash`, pinned to Alibaba through Vercel AI Gateway, at temperature 0. Extraction runs at low reasoning with 16,000 output tokens and one fresh attempt at **low** reasoning effort after a response stops at the cap (a reasoning runaway); inclusion runs at medium reasoning with 4,000 output tokens. Preparation freezes this default (`NEW_BATCHES_USE`) or the extraction host and model supplied for the batch. Run and resume use that saved configuration.
- Batches before 2026-11-12 ran on DeepSeek V4.1 Flash, since retired. Legacy settings remain for saved batches and tests.
- Lean Jev packets `lean-packets-v1.1`: thresholds .25 for the meditation and control group categories, .50 for study characteristics and other, .40 elsewhere; page 1 pinned for study characteristics, figures for participant characteristics and other; the safeguarded .20 selection as fallback when nothing clears the threshold or the selected blocks total under 1,500 bytes.
- Four routing workers finish before four extraction workers begin; one paper at a time in a batch. Comparator Group 2 gate on.
- After extraction: study identity (DOI and year from the PDF and CrossRef), then the inclusion check that writes column I (Yes, Yes* or No). Only reviewer Verification stays null.

## Execution flow

```mermaid
flowchart TD
    A[PDF inventory, SHA-256 deduplication] --> B[Local parsing and verified cached exports]
    B --> C[Source text, table provenance, verified figures]
    C --> D[Jev category scoring: four workers, cached by source and definition]
    D --> E[Lean packets per category: per-category threshold, pins, .20 fallback]
    E --> F[Category extraction: four workers, low reasoning, 16k cap]
    F -->|runaway at cap| F2[One fresh attempt at low reasoning]
    F2 --> G
    F --> G[Field-level decoder and output contract: citation repair, vocabulary, flags]
    F --> J[Comparator Group 1 and Condition arm accounting]
    J --> K[Source-supported skip or Comparator Group 2 request]
    K --> G
    G --> S[Sealed record]
    S --> T[Study identity: PDF metadata, CrossRef DOI, year and first author checks]
    T --> U[Inclusion check: code rules plus one small model call, column I and Notes line]
    U --> H[Runtime records, batch report and Excel export]
    U --> R[Source review]
```

The PDF runner and `batch_pipeline prepare` accept [an extraction provider file](README.md#choose-an-extraction-host). It selects the host and model for extraction and the inclusion check. Jev continues to score relevance through Vercel. The batch start marker records the extraction model. Each child freezes it in its settings and requests. Both live execution and recovery check received responses against that child’s model.

Routing finishes before extraction begins. Within extraction the two comparator prerequisites take priority while unrelated categories share the four-worker pool. Group 2 is skipped only after agreeing, complete, source-supported arm accounting; missing metadata disables skipping, and a later contradiction withdraws the conditional absence without an automatic replacement call. Comparator metadata emitted by the meditation and control categories is reported but cannot withdraw it.

**Figures.** A paper's inventory may hold up to 60 figures / 120 MB. One request attaches at most 20 figures / 30 MB, in packet order; any further figures the packet links keep their link and caption as text, are listed in the request's `omitted_image_anchors`, and add a warning to the source block (`pipeline/extraction_images.py`).

**Study identity** (`pipeline/study_identity.py`) runs when a record is first sealed. A missing or malformed DOI is taken from the PDF metadata or the text of its first two and last pages, but only when CrossRef's title for that DOI is this paper's (0.9 similarity, or the same title without its subtitle); otherwise it is dropped with `doi_rejected_title_mismatch` and the title search runs. Without CrossRef, a DOI seen only on the last page (usually the reference list) is never taken; on a live run CrossRef is consulted (by DOI, else by title at 0.9 similarity) for the DOI, the issue year, the first author's family name, the record type and any retraction or update notice. Disagreements are flags (`doi_conflict`, `publication_year_check`, `first_author_family_check`); the extracted values are kept. An N/R year or journal is filled from the matched CrossRef record (`publication_year_from_crossref`, `journal_from_crossref`).

**Reviewer conventions** (`pipeline/reviewer_conventions.py`) run after the inclusion check, when a record is sealed. They rewrite plain synonyms to the reviewers' dropdown terms for control type, country, study design, qualitative method and condition spelling. They also flag off-list terms, control columns filled in an uncontrolled study, and estimates outside their own CI. Results go under `conventions` in the record.

**Inclusion check** (`pipeline/eligibility.py`) reads only the sealed record's cells and the criteria in `pipeline/eligibility_criteria.py` (the reviewer's Inclusion_Exclusion.docx of 2026-10-27 verbatim, the reviewer's answers of the same day, and the search list of included conditions), never the PDF. Code rules come in two strengths. Firm rules settle a clear exclusion on their own and give **No**: the whole sample in an excluded condition class, an excluded design in H, a retracted record or retraction notice, or an excluded practice as the intervention type itself. Provisional rules stand only when the model's verdict on the same check agrees: a condition the vocabulary does not list, a mixed included-and-excluded sample, an excluded practice named beside meditation in the type. One small model call (about $0.001) returns met, possible_concern or cannot_tell for the four checks (study type, meditation-centred intervention, chronic physical condition, majority rules). Python writes the cell: everything met is **Yes**; a concern is **Yes\***; one line "Inclusion: reason (column)" goes to Notes. It runs when a record is first sealed, and again when a resume pass rebuilds it; no command runs it on its own.

**Condition vocabulary** (`pipeline/condition_vocabulary.py`) is data: the parent labels the participant prompt lists, their synonyms and subtypes, and each parent's status (included, or an excluded class such as cancer, chronic pain, psychiatric conditions, post-MI). The output contract maps a known subtype to its parent (`chronic_condition_normalised`), flags an unknown label (`chronic_condition_unlisted`) and an excluded class (`chronic_condition_excluded`). Adding a condition is a one-line data change; it does not need a prompt change.

## Production modules

| Responsibility | Implementation |
|---|---|
| Settings and component versions | `pipeline/production_profile.py`; `config.py` carries the matching `ExtractionSettings` |
| Folder selection and batch intake | `scripts/run_new_papers.py` lists candidates once and selects up to the requested number of distinct new PDFs. |
| Local processing and preparing one paper's requests (no model calls) | `main.py --pdf INPUT_PATH`, `config.py` |
| Parsing, cache and document export | `pipeline/parsing.py`, `cache.py`, `full_document.py`, `evidence*.py`, `source_layout.py`, `table_*.py`, `context_enrichment.py` |
| Jev routing and packets | `pipeline/full_routed_extraction.py`, `full_routing_cache.py`, `programme_routing.py`; definitions from `prompts/jev_prompts.py` |
| Field definitions (one source) | `pipeline/field_catalog.py` (`FIELD_CATALOG`; `schemas/v2/field_catalog_reviewer_v1.json` is generated from it by `scripts/render_reviewer_catalog.py`) |
| Prompts | `prompts/full_schema_common.py` (shared template and rules), `prompts/<category>.py`, `prompts/recording_rules.py` (R1–R6, verbatim from PROJECT_PLAN), `prompts/explicit_rules.py`, `prompts/reviewer_examples.py` |
| Requests, figures and execution | `pipeline/full_schema_registry.py`, `full_schema_models.py`, `full_schema_requests.py`, `extraction_images.py`, `full_schema_runtime.py`, `extraction.py` (attempt and runaway retry) |
| Output retention, vocabulary and comparator dependencies | `pipeline/output_contract.py`, `full_schema_validation.py`, `condition_vocabulary.py`, `comparator_gate.py` |
| Source checks at preparation (repeat copies, DOI mismatch, not an article) | `pipeline/source_checks.py`, thresholds in `pipeline/production_profile.py` |
| A researcher's own extraction host (`--extraction-config`) | `pipeline/extraction_route.py`; Jev stays on Vercel AI Gateway |
| Study identity and inclusion | `pipeline/study_identity.py`, `eligibility.py`, `eligibility_criteria.py` |
| Reviewer conventions and dropdown lists | `pipeline/reviewer_conventions.py`, `pipeline/reviewer_vocabulary.py` |
| Source content review | `pipeline/content_review.py` |
| Shared operational rules, credentials, saved response recovery | `pipeline/runtime_policy.py`, `credentials.py`, `response_recovery.py` |
| Batch lifecycle, reviewer output and Excel | `pipeline/batch_pipeline.py`, `reviewer_output.py`, `reviewer_schema.py`, `excel_export.py` |
| Stop policy, reviewer notes and the batch log | `pipeline/runtime_policy.py`, `pipeline/failure_notes.py` (see Batch resilience below) |
| Master workbook (every included batch, one file) | `pipeline/master_workbook.py` |
| Readable live progress in the terminal during `run`/`resume` | `pipeline/progress.py` (fed by the batch log and each category's attempt log; writes no file) |
| Timing, transport and costs | `pipeline/transport.py`, `pricing.py`, `telemetry.py` |

`pipeline/classification.py` and `pipeline/routing_cache.py` are the old four-category router and its cache; production uses `programme_routing` and `full_routing_cache`, and folding the two remains a cleanup step. `pipeline/runtime_files.py` enumerates production Python modules and required resources for new batch freezes; the repository boundary manifest additionally covers docs, tests and presentation assets.

**Where a rule change goes.** A field definition is one `FieldSpec` row in `field_catalog.py`, which feeds the registry, the prompts, the JSON descriptions and the generated reviewer catalog; the Jev definition for the same category is generated in `prompts/jev_prompts.py` and should say the same thing. A shared prompt rule goes in `prompts/full_schema_common.py`; an inclusion criterion or reviewer answer in `eligibility_criteria.py`; a condition in `condition_vocabulary.py`; a setting in `production_profile.py`. Rules must hold across the review's papers, not only the Golden ones. The step-by-step procedure, including versions, Jev re-pinning and how a change is measured, is `docs/RULE_CHANGES.md`.

## Sources, schema and references

`schemas/v2/field_catalog.json` is the hash-verified accepted 74-field catalog and stays frozen for routing and historical comparison. `schemas/v2/extraction_layout.xlsx` contains header rows and styles only: no study answers, formulas, dropdown validation, data-row merges or extra sheets. Excel delivery is therefore independent of private Golden data.

No private reference data or per-paper table policy is distributed. The answer-free layout supplies workbook headers and styles.

No cache or historical protocol is silently migrated. Existing protocols keep checking their recorded filenames and hashes, and the full runtime refuses to resume a protocol whose `components` block differs from the current one.

## Calls, retention and accounting

Transport `extraction-transport-v1`: response read 240 seconds; connect, write and pool 120 seconds; zero start gap; at most two bounded transport retries; SDK retries disabled. Jev uses one attempt per new classification and a preselected standard or long-context mode. The only semantic retry is the low-effort attempt after a runaway; the batch keeps its selected model and evidence for retries.

The output contract (`field-output-v1.5`) exposes values, field availability, concise issues and extracted/partial/failed status. Bad optional metadata cannot erase a usable answer; invalid value types affect only that field; invalid calculations cannot overwrite reported values. Citation slips (a figure listed only under visual anchors, an anchor id missing its last one or two characters) are repaired before validation and recorded as `citation_repaired`, an informational code outside the review-flag totals. Review flags are counted once per field in the batch log, report and workbook.

Reports preserve attempts, unknown charges, source and request hashes, requested and returned reasoning effort, input/output/reasoning/cache tokens and distinct phase timings. Overlapping durations are not summed into wall time. A local configuration or integrity stop records its message and code location (`error_message` in the run record; `detail` and `location` in a category's `failure.json`); provider and transport errors keep only their type.

## Batch persistence and delivery

The reusable commands are `prepare`, `run`, `resume`, `export` and `report`; hosted calls require `--live`. One paper runs at a time. A durable lock and checkpoint precede submission; resume recovers saved output, skips attempted work rather than resubmitting uncertain in-flight requests, and gives a finished paper's unresolved categories (every attempt answered, nothing decoded; cells blank and flagged `unresolved_category`) one further pass from the warm caches. Authentication, configuration and integrity failures stop future scheduling; isolated category failures keep valid siblings. See [batch extraction](docs/BATCH_EXTRACTION.md) for the procedure, measured throughput and cost.

Excel export writes one row per unique PDF hash in the exact A:BV layout plus Run status. Numeric types and literal text are preserved; comparator Type displays plain ordered names with duplicate and null slots kept in canonical JSON and the export manifest. Unavailable and null cells are blank but distinguished in Run status and machine-readable records. Oversized or unsupported values are flagged, never silently truncated. Reopening validates values and types. Export and reporting make no model calls.

## Verification

The clean-checkout test suite (every `tests/test_*.py`, 1,200 tests) uses synthetic sources and injected clients with the network blocked. It covers the production profile, source integrity, figure limits, field retention, the condition vocabulary, study identity, the inclusion check, comparator gating, concurrency, transport and workbook export.

See [repository boundaries](docs/REPOSITORY_LAYOUT.md), [batch operation](docs/BATCH_EXTRACTION.md), [output contract](docs/OUTPUT_REVIEW_CONTRACT.md), [reviewer guidance](docs/REVIEWER_GUIDANCE.md) and [schema resources](schemas/v2/README.md). The team recorded each change, with its reason and measured effect, in a [change log](docs/RULE_CHANGES.md#the-change-log).

## Reviewer guidance and presentation

Extraction definitions and JSON descriptions follow `reviewer-guidance-v1` as amended by the reviewer's later feedback (see [reviewer guidance](docs/REVIEWER_GUIDANCE.md)). `pipeline/reviewer_schema.py` adds field descriptions to request schemas without new rejection constraints. `prompts/explicit_rules.py` renders each authored field rule as `***RULE***: "…"` before request assembly; it never processes paper messages or example JSON.

`pipeline/reviewer_output.py` projects canonical answers into readable JSON and Excel values while keeping canonical data, availability and comparator associations. The full runtime saves `reviewer_output.json`; batches save `reviewer_outputs.json`. Formatting findings are advisory, not completion failures. The comparator gate uses canonical values.

## Batch resilience (2026-11-03)

Current versions: `batch-extraction-v1.3`, `full-routed-extraction-v1.6`, `full-schema-runtime-v2.24`, `failure-notes-v1.2`.

- **One stop policy** (`pipeline/runtime_policy.py`: `stop_reason_for`, `STOP_REASONS`, `FrozenIntegrityError`, `CredentialError`). Scheduling stops only for credentials (401/403 or a missing credential), an allowlisted quota code, request size (413), a changed frozen input, or a model/reasoning conflict. Every other failure, local or transport, fails that paper and the next paper starts. The routing worker, the routed parent, the runtime worker and batch recovery all classify through the same function; the Jev and eligibility calls follow it too.
- **Per-paper finalization, one delivery.** `run_batch` verifies the inventory once, checks only the current paper's frozen inputs before dispatch (`_verify_paper_inputs`), seals each paper as it finishes (`_finalize_paper`, with the three cumulative call bounds), and builds the workbook and reports once at the end (`_deliver`), also after a stop. A delivery error logs its type and propagates without a stop; offline `export` repairs it.
- **Durable records.** The record seal is one atomic JSON file with an embedded digest (the `.sha256` sidecar stays for old readers). Eligibility acquisition and record publication checkpoint their evidence so an interruption at any point is recovered offline without another provider call; a dispatched inclusion check without a saved judgement retains verified attempts, flags possible unknown charges and leaves column I to the code rules. Contradictory or substituted evidence raises an integrity failure. Resume merges a second pass field by field, so a partial pass cannot erase first-pass answers.
- **Reviewer notes and the batch log** (`pipeline/failure_notes.py`). A fixed vocabulary of stages and causes; `failure_note(record, checkpoint, stop)` renders one to three sentences per incomplete paper from structured fields only, never from exception or provider text. The note is sealed into the record and shown in the Run status sheet, `report.md` and `report.json`. `batch.jsonl` records `batch_started`, `paper_started`, `paper_finished`, `paper_failed`, `batch_stopped`, `delivery_failed` and `delivered`, mirrored to stdout.
- **Preparation fails one paper, not the batch** (2026-11-04, `source-checks-v1`, `failure-notes-v1.1`). A PDF that cannot be parsed completely, or that repeats a processed paper, is recorded in the protocol's `not_prepared` list with a fixed-wording note; the rest are prepared. A paragraph whose page pieces do not rejoin to its text (docling drops the hyphen of a word broken across pages but its spans still count it) is kept whole on its first page (`pipeline/evidence.page_text`). A page whose PDF content stream is empty is blank, not a lost page (`pipeline/validation.inspect_document`). Exports of papers that parsed before are byte-identical. Source flags are shown beside the record (`source_note`, `failure_notes.reviewer_note`), never sealed into it.
- **Legacy batches.** The public code writes `batch-extraction-v1.3`. A `batch-extraction-v1.1` or `batch-extraction-v1.2` batch still supports offline `export` and `report`; execution requires the current version.
