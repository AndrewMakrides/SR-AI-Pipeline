# Schema v2 runtime resources

## Field catalog glossary

**To read the extraction rule for a field**, open [the reviewer catalog](field_catalog_reviewer_v1.json), find the workbook column or heading, and read `interpretation_detail` and `missingness_detail`. Both catalogs describe the same 74 fields in 15 sections of workbook schema v2. The `v1` in `reviewer_v1` identifies the reviewer guidance version.

| Key in the reviewer catalog | What it tells you |
|---|---|
| `column`, `header`, `path` | The Excel column letter, its displayed heading, and the field’s identifier in the pipeline. |
| `interpretation_detail` | The current field rule. It tells the extractor what counts as an answer and how to record it. |
| `missingness_detail` | The current rule for what to record when the paper omits the information or the field does not apply. |
| `definition`, `missingness` | The original wording carried forward from the frozen catalog. Use the two detail keys above for the reviewer-guided instructions. |
| `source_detail` | Where the current rule came from, such as a reviewer decision. Evidence for an individual paper’s answer is recorded with that extraction. |
| `example` | An illustration of the expected answer format. |

For example, in column E (Journal), `interpretation_detail` explains when an abbreviated journal name is acceptable. If the paper omits its journal, `missingness_detail` gives the instruction to record `N/R` (“not reported”). [Journal entry](field_catalog_reviewer_v1.json#L100)

### Why there are two catalogs

Jev selects passages to send to the extractor. It reads `interpretation_detail` and `missingness_detail` from the **frozen** catalog and combines them with each section’s relevance instructions. Keeping that wording fixed lets extraction rules evolve while previously scored passages can still be reused. The frozen file’s original `purpose` label predates this use. The pipeline checks its SHA-256 on load (`d5e407671785bc368b4930a49521f45bf5ad0706e05aa4c2fc036162475c535b`). [Frozen catalog](field_catalog.json) · [Jev routing definitions](../../prompts/jev_prompts.py)

The extraction prompts and the **reviewer** catalog both get their current field rules from `pipeline/field_catalog.py`. To change a field rule, edit it there and regenerate the reviewer JSON with `python scripts/render_reviewer_catalog.py`. [Field definitions](../../pipeline/field_catalog.py) · [Rule-change procedure](../../docs/RULE_CHANGES.md) · [Reviewer guidance](../../docs/REVIEWER_GUIDANCE.md)

## Excel layout

`extraction_layout.xlsx` contains only the two schema header rows, the 15 category bands and presentation styles. The third row is blank and supplies body styles. It contains no study answers, formulas, validation lists, hyperlinks, comments, other sheets or named ranges. The exporter defaults to this answer-free template, so no private Golden workbook is read for extraction or Excel delivery.

The layout was derived offline from the original updated Golden presentation (source SHA-256 `d6cb52a5d72f649c5a4402aedec7b10e5b018180511e0d45a95eda5b7f835025`). Data-row merges and incompatible validation rules were omitted. Schema template SHA-256: `6da2a00eb5b016b61477fe364d4cb13b3a003a2f107f4f035901be3dddd0518e`.

Golden comparison is absent from the public copy. Code checks or template conformity never establish factual accuracy.
