# Provider, host and effort benchmark (2026-11-04)

*Status: dated record of one comparison. The model it recommends has since been retired by its host.*

On 2026-11-04 the team compared alternatives to its production model, DeepSeek V4.1 Flash on Nebius Token Factory, ahead of its announced retirement on that service. Each configuration ran once on the same seven papers. The team compared structured fields with the private reference set and an independent reviewer model graded differing narrative cells. A separate ten-paper trial qualified Qwen as the backup. It became the production model on 2026-11-12. [Why extraction moved from DeepSeek to Qwen](../RESULTS.md#why-extraction-moved-from-deepseek-to-qwen)

## Setup

- **Papers:** Seven papers from the second batch, selected for a spread of lengths and the availability of reviewed reference rows.
- **Fixed for every run:** prompts `full-schema-v2.22`, lean Jev packets (routing cached, zero new Jev calls after the first run), temperature 0, 16k output cap with one low-effort retry, four extraction workers unless stated, code `code-2026-11-04b`.
- **Varied:** provider (Nebius or the Vercel AI Gateway), upstream host behind the gateway, model snapshot, reasoning-effort label, worker count.
- **Scoring:** 105 structured cells per seven papers (counts, years, presence flags, comparator types) are matched by code. 385 text cells are first matched exactly or after normalisation; every differing cell is then graded against Golden as equivalent, acceptable, worse or better (better only with PDF evidence). Two runs of an identical configuration differ by about five graded cells; that is the noise floor.
- **Golden caveat:** Golden v4 for these papers is the 2026-10-27 extraction as accepted by both reviewers (474 of 484 cells identical to that run). Exact-match text scores therefore flatter the October run and understate every later run on any host. Read the graded column, not the exact one.

## Results

| Configuration | Papers complete | Structured right / 105 | Text exact / 385 | Text graded worse | Reasoning tokens per call (median) | Median call | Extraction time | Cost (estimate) |
|---|---|---|---|---|---|---|---|---|
| Nebius, Flash, medium, 4 workers (production) | 7/7 | 105 | 233 | 58 | 1,029 | 7.7 s | 303 s | $0.67 |
| Nebius, Flash, medium, 8 workers | 7/7 | 105 | 233 | 50 | 1,100 | 9.3 s | 371 s | $0.46* |
| Nebius, Flash-1017, medium (6 papers) | 6/7 | 78 / 90 | n/a | not graded | 5,289 | 84 s | 3,087 s | $1.19 |
| Gateway, default host (Baseten), Flash, medium | 5/7 | 88 | 222 | not graded | 7,064 | 26.9 s | 928 s | not priced |
| Gateway, host `deepseek`, Flash, medium (served as high) | 7/7 | 102 | 219 | 60 | 4,497 | 29.6 s | 1,014 s | $0.46 |
| Gateway, host `deepseek`, Flash, low | 7/7 | 103 | 224 | 70 | 2,320 | 17.1 s | 590 s | $0.31 |

\* lower because one paper decoded only partly; not a saving.

### What the structured misses are

| Configuration | Judgement calls | Real errors |
|---|---|---|
| Nebius medium | 0 | 0 |
| Gateway `deepseek` medium | 3 | 0 |
| Gateway `deepseek` low | 2 | 0 |
| Gateway Baseten | 1 | 16 |
| Nebius 1017 | 2 | 10 |

Judgement calls involved ambiguous presence flags and single-arm comparator types. The genuine errors were missing counts that the papers reported. In some cases the model cited the number in its evidence note and left the field blank. These errors occurred only on Baseten and the 1017 snapshot.

### What the text misses are

Across all kept configurations the "worse" cells are the same kind and largely the same columns: a second or third reported item dropped from condition details (K), N at each timepoint (M), intervention description (AF), characteristics and measures (AO, AP), adherence details (BQ) and notes (BT). Outright wrong facts were about two per run. One cell per run was more correct than Golden.

Low effort on the DeepSeek host lost twelve more cells than Nebius, outside the noise floor, in intervention descriptions, follow-up availability, null results and exclusion criteria. Medium on that host lost two more, inside it.

### Why exact match is a length measure

Per column across the three kept runs: every count, year, DOI, author, journal, country, dropdown type and presence flag matched exactly 100 percent of the time; dropdown-vocabulary text cells 86 to 95 percent; composed cells of ten words or more 0 to 40 percent. A 20-word cell has many correct wordings and two runs almost never choose the same one. The structured score and the graded reading are the measures; the text exact-match figure is a property of the schema.

### Effort labels are not portable

At the time of the comparison, DeepSeek mapped medium effort to high on its own host. Nebius served medium with a smaller budget. The same requested label produced a median of 1,029 reasoning tokens per call on Nebius and 4,497 on the DeepSeek host. The comparison used reasoning-token counts, structured scores and graded text to calibrate effort. Low effort increased speed and lost text detail. Medium effort on the DeepSeek host came closest to Nebius quality.

### Why "the same model" behaves differently

The weights are the same file; the answer also depends on the thinking budget the host applies, the host's precision and decoding (Baseten uses speculative decoding; Nebius serves fp8), the snapshot (DeepSeek's own API now serves the 1017 snapshot, and it got every count right, so the count failures came from the serving stacks, not the weights), and ordinary run-to-run variation. Validation is of a configuration, not of a model name.

## Historical recommendation from the DeepSeek comparison

The team initially recommended Nebius at medium effort and four workers until its retirement, followed by the DeepSeek host through the gateway at medium effort. The latter configuration took about three times longer per call and cost about a third less, with graded results within the observed variation. The team ruled out the default gateway host, the 1017 snapshot, low effort and eight workers for that switch. Qwen superseded this recommendation.

## How the comparison was run

The team prepared the same seven inputs, reused cached routing and completed the readiness review before each live run. It scored saved outputs against the private answer set, then compared differing text cells side by side with the production run under the same four-grade rubric. The [Golden set history](../GOLDEN_SET.md) describes the scoring process and its limits. The [public differences](../../README.md#differences-from-the-pipeline-as-run) describe the tools omitted from this release.
