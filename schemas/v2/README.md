# Schema v2 runtime resources

`field_catalog.json` is the byte-identical accepted 15-category / 74-field dictionary formerly located in the local schema review archive. Its SHA-256 is `d5e407671785bc368b4930a49521f45bf5ad0706e05aa4c2fc036162475c535b`; `pipeline/field_catalog.py` checks it on every load. Moving this resource changes no definitions or workbook mappings.

`extraction_layout.xlsx` contains only the two schema header rows, the 15 category bands and presentation styles. The third row is blank and supplies body styles. It contains no study answers, formulas, validation lists, hyperlinks, comments, other sheets or named ranges. The exporter defaults to this answer-free template, so no private Golden workbook is read for extraction or Excel delivery.

The layout was derived offline from the original updated Golden presentation (source SHA-256 `d6cb52a5d72f649c5a4402aedec7b10e5b018180511e0d45a95eda5b7f835025`). Data-row merges and incompatible validation rules were omitted. Schema template SHA-256: `6da2a00eb5b016b61477fe364d4cb13b3a003a2f107f4f035901be3dddd0518e`.

Golden comparison is absent from the public copy. Code checks or template conformity never establish factual accuracy.

`field_catalog_reviewer_v1.json` is the current extraction-definition revision. It preserves all category/key/column mappings and the Study ID/DOI definitions. The original catalog above remains the frozen routing/reference dictionary. See `docs/REVIEWER_GUIDANCE.md` for precedence, examples and presentation compatibility.
