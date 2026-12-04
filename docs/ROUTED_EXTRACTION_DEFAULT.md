# Single-paper preparation and the routed extraction path

*Status: current reference for the released code.*

`main.py` prepares one paper for the same extraction path as the batch and makes no model calls; to extract one paper, run a one-paper batch ([commands](BATCH_EXTRACTION.md#commands)). This single-paper preview uses the default study model from `pipeline/production_profile.py`. To prepare requests for a different [extraction host](../README.md#choose-an-extraction-host), use `batch_pipeline prepare` with `--extraction-config`. The [technical framework](../TECHNICAL_FRAMEWORK_V0.md) describes the flow. There are 70 model-field identities and four workflow fields: filename Study ID, the inclusion check's column I (Yes, Yes* or No), actual extractor attribution and null reviewer Verification. `complete_schema=True` records structural scope, not factual accuracy or completed human review.

## Commands

Place your PDF in `Input/` and pass its path to either command. The first parses the paper. The second prepares its extraction requests.

```bash
.venv/bin/python main.py --pdf "Input/your paper.pdf"
.venv/bin/python main.py --mode prepare-extraction --pdf "Input/your paper.pdf"
```

Without `--report-dir`, the selected PDF goes through the cached local parsing/export path first; with it, an existing verified report directory is reused. `prepare-extraction` makes no hosted calls: cold categories save routing requests, and verified cached packets also freeze extraction requests. `--workers 1` to `4` sets the pool size. Source identity must match the selected PDF and report.

`--routing-imports` takes a JSON map of category names to existing classification directories (relative to the project root). An import must pass the source, image, request, response, score and reconstructed-packet checks against the current category definition; a compatible import populates `Output/full_routing_cache/` without billing the classification again.

## Execution and cache contract

`pipeline/full_routed_extraction.py` runs two bounded phases. Up to four routing workers acquire and verify packets for every category, then `pipeline/full_schema_runtime.py` runs the category extractions with up to four workers. Comparator Group 1 and Comparator Condition go first; Comparator Group 2 waits for both and is skipped only after agreeing, complete, source-backed arm accounting establishes absence. A present slot receives original identity passages and figures; unresolved or malformed metadata means an ordinary Group 2 call. No demographics or Golden answers enter the handoff. The [conditional comparator contract](CONDITIONAL_COMPARATORS.md) defines the checks.

Fresh routing sends one Jev request per uncached category through Vercel Gateway (`typesafe-ai/jev-1.14.0`), one attempt, 120-second timeout, with standard or long-context mode chosen before submission. The routing cache keys source, image, request and routing-policy identities; reuse verifies the saved artifacts and reconstructs the packet, and a corrupt matching entry fails instead of making a replacement call. A cold run makes 15 Jev calls and 14 or 15 extraction calls (14 when Group 2 is confirmed absent); a fully cached run makes no Jev calls.

Credentials come from the process environment; the adapter never loads or falls back to another credential.

## Outputs and accounting

For a paper run live (in a batch, or by an earlier single-paper run), artifacts go to `Output/full_routed_runs/<run-id>/` or the batch's paper folder; preparing one writes only its requests: classification provenance and accounting in the parent, frozen packets, requests, responses, failures, handoff decisions and output under the runtime. The output contract keeps each usable field and its availability; unavailable fields are never filled with `N/R`. The gate's four conditional `N/A` answers carry `skipped_not_applicable` and cost nothing. See the [output contract](OUTPUT_REVIEW_CONTRACT.md).

The private review compared extracted answers with Golden after extraction. The public copy omits that step; see [Golden](GOLDEN_SET.md).

Every attempt and available charge is retained; cached Jev usage costs zero for the current run. Prices are dated snapshots, not a new price verification. Wall time covers both phases without summing overlapping workers.
