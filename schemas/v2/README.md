# Schema v2 field guide

## Field catalog glossary

**Looking up a column? The [field dictionary](../../docs/FIELD_DICTIONARY.md) lists every column with its current rule. The same rules are in the [reviewer catalog](field_catalog_reviewer_v1.json) as JSON: find the Excel heading and read `interpretation_detail` and `missingness_detail`.** For a rule cited by number, such as R3, see the [six recording conventions (R1–R6)](../../PROJECT_PLAN.md#recording-conventions). Every extraction prompt includes those conventions.

### Why there are two catalogs

Take **Journal**, column E. First, Jev looks for passages that might identify the journal. It uses the original field descriptions in the [frozen catalog](field_catalog.json) together with [section-specific relevance instructions](../../prompts/jev_prompts.py). Keeping that wording fixed lets the pipeline reuse passage scores when extraction instructions change.

Next, the extractor decides what to write. The Journal entry in the reviewer catalog explains when to use an approved abbreviation, when to write the name in full, and what to enter if the paper omits it. That rule speaks of “the explicit mapping below”. The mapping is not in the catalog: it follows the field rules in the prompt, and there is one, which shortens “Multiple Sclerosis Journal - Experimental, Translational and Clinical” to “Multiple Sclerosis Journal” ([study rules](../../prompts/study_characteristics.py)). Both catalogs describe the same 74 fields in 15 sections. The `v1` in `field_catalog_reviewer_v1.json` identifies the reviewer guidance version. [Read the Journal entry](field_catalog_reviewer_v1.json#L100)

| Key in the reviewer JSON | Meaning |
|---|---|
| `column`, `header`, `path` | Excel column letter, displayed heading, and field identifier. |
| `interpretation_detail` | Current rule for choosing and recording an answer. |
| `missingness_detail` | What to enter when information is unreported or the field does not apply. |
| `definition`, `missingness` | Earlier wording kept with the field for reference. |
| `source_detail` | Where the rule came from, such as a reviewer decision. Evidence for a particular answer stays with the paper’s extraction. |
| `example` | An illustration of the expected answer format. |

The extractor and reviewer JSON get their field rules from the same Python definitions. In Python, `FieldSpec.definition` **is** the current rule. The generator writes it to `interpretation_detail` in the JSON. To update a field, edit its Python definition and run `python scripts/render_reviewer_catalog.py`. [Field definitions](../../pipeline/field_catalog.py) · [How to change a rule](../../docs/RULE_CHANGES.md)

## Excel layout

The [Excel template](extraction_layout.xlsx) supplies the headers, section bands and styles. Its data row is blank. The exporter fills it from saved extractions, so users can build a workbook without the private reviewed answers.

<details>
<summary>File provenance and checksums</summary>

The frozen catalog’s original `purpose` label predates its use for Jev routing. The pipeline checks its SHA-256 on load: `d5e407671785bc368b4930a49521f45bf5ad0706e05aa4c2fc036162475c535b`.

The Excel layout was derived from the original updated Golden workbook (`d6cb52a5d72f649c5a4402aedec7b10e5b018180511e0d45a95eda5b7f835025`). The answer-free template’s SHA-256 is `6da2a00eb5b016b61477fe364d4cb13b3a003a2f107f4f035901be3dddd0518e`.

</details>
