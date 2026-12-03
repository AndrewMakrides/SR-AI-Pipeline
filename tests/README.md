# Offline tests

```bash
.venv/bin/python -m pytest -q
```

Every `tests/test_*.py` file is collected. The tests use generated PDFs, fictional answers, temporary workbooks and injected clients; no source papers, Golden answers, caches or saved model responses are needed. `conftest.py` blocks network connections, so no hosted extraction, Jev or CrossRef call can run.

They cover parsing, cache and export, routing integrity and lean packets, all 74 field mappings, prompts and evidence contracts, field retention, comparator decisions, pricing, transport, the production profile, per-request figure limits, the condition vocabulary, study identity, the inclusion check, full-category execution, batch preparation without a reference workbook and Excel round trips.

Add each new test file's path to `repository-files.json` so the boundary check accepts it.

Public-release tests cover the absence of private reference tools and fixtures, batch-only master rows, old-protocol offline export, table identity preservation and current public documents.
