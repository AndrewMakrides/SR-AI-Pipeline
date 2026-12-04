# What the repository holds

*Status: current reference for the released code.*

## In Git

- `main.py`, `config.py`, `pyproject.toml` and the pinned `requirements.lock.txt`.
- `pipeline/` (production modules, listed for batch freezes in `pipeline/runtime_files.py`) and `prompts/`.
- `schemas/v2/`: the frozen field catalog, the generated reviewer catalog and the **answer-free** `extraction_layout.xlsx`.
- `fixtures/`: a README only; tests generate synthetic inputs.
- `tests/`: the offline suite (every `tests/test_*.py` is collected).
- `scripts/`: local PDF selection, catalog rendering, boundary checks and offline dashboards.
- Current documentation; superseded records live in [docs/history](history/README.md).

`repository-files.json` is the exact reviewed file list. `scripts/check_repository_boundary.py` checks the Git index against it and checks Python imports and resources; add a manifest entry with every new source file.

## Kept locally, ignored by Git

`Input/` (papers), `Output/` (parsed exports, caches, batches, deliveries), `Golden Dataset/`, `Feedback/` (the reviewer's returned workbooks), `.env*` (credentials) and `.venv/`. These are runtime resources, not code dependencies: extraction and export work without the Golden workbook; the public pipeline contains no reference comparison.

Early experiment modules, their tests and the research archive were moved out of the project folder on 2026-10-29 to the team's private archive, outside the repository. Nothing in the repository depends on them.

Never stage source PDFs, Golden answers, saved responses, caches, credentials, generated workbooks or experiment logs. Frozen batch protocols keep verifying their recorded file hashes; an old protocol may need its original source to execute again.

## Release compatibility

During the review the runner downloaded PDFs from Drive and could read a key from the project lead’s shell profile. The public runner reads local PDFs and takes the key from the process environment. The public release omits the scoring tools, private paper registry and seven fixture files. It checks for repeats against batch records, and the master contains only pipeline rows marked “Pipeline: not reviewed”. [Public release differences](../README.md#differences-from-the-pipeline-as-run)

| Component | Private code on 1 December 2026 | Public release on 2 December 2026 |
|---|---|---|
| Batch protocol | v1.2 | v1.3 |
| Full routed extraction | v1.5 | v1.6 |
| Master workbook summary | v1 | v2 |
| Failure notes | v1.1 | v1.2 |
| Source checks | v1 | v1.1 |
| Code version | `code-2026-12-01a` | `code-2026-12-02b` |

Code version `code-2026-12-03a` added an [optional extraction host](../README.md#choose-an-extraction-host) for new batches. The dated versions above identify the original public release.

The public component list omits `batch_comparison`, `comparison` and `reference_data`. The review batches record the code used when they ran, most recently `code-2026-11-07a`.
