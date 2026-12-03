# What the repository holds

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

Early experiment modules, their tests and the research archive were moved out of the project folder on 2026-10-29 to a local archive outside the repository on the Mac. Nothing in the repository depends on them.

Never stage source PDFs, Golden answers, saved responses, caches, credentials, generated workbooks or experiment logs. Frozen batch protocols keep verifying their recorded file hashes; an old protocol may need its original source to execute again.
