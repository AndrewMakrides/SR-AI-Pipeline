# Full-paper export — implemented

> Historical milestone record. Findings, test counts and artifact hashes below describe that milestone. See the current code audit (local archive: `CODE_AUDIT.md`) and five-paper ledger (local archive: `parsing-pilot/README.md`) for subsequent changes and current limitations.

2026-10-19. Full-document exporter v1; report export v5. This changes presentation and export orchestration only. Canonical parsing, table selection, review decisions, schema, source PDFs and workbooks are unchanged.

## Output contract

Each `main.py` processing run assembles the paper after selected table bundles are available:

| File in the report directory | Role |
|---|---|
| `document.md` | Assembled narrative and selected evidence, with page markers, context references, figures and limitations. |
| `document.raw.md` | Direct Docling export; this was previously named `document.md`. |
| `document.html` | Local rendered preview of `document.md`, linked from the report and pilot index. |
| `document.manifest.json` | Source-item/fragment coverage, output line locations, exporter identity and artifact checksums. |

`pipeline/full_document.py` owns assembly and publication; `main.py` logs duration, export identity and cache activity. Report and index links expose all three reading formats. Image links are relative to the report folder; preserve its `figures/` directory when moving the Markdown.

The assembler reads structured source items and page spans, not paper-specific substitutions in a generated Markdown string. Exact uniquely linked parser captions/notes can move beside the corresponding table. Proposed or uncertain associations retain the original source text and use a cross-reference; unmatched supplementary evidence is clearly labeled. It does not remove ambiguous content to make the reading copy look cleaner.

Simple grids use Markdown; checked anchor spans may expand repeated labels with an explicit presentation note. Complex tables retain sanitized HTML, including row/column spans. An HTML-capable viewer is needed for those tables. Continuation fragments remain at their source-page positions, with inherited headings labeled by their original page. Source numerical discrepancies and glyph errors are preserved.

## Identity and recovery

Identity includes the document/parse, canonical document, page exports, selected bundles, exporter version/code, table sanitizer code and Markdown renderer version. Unchanged artifacts are reused only after checksum verification. Missing/corrupt outputs or changed inputs cause regeneration without parsing/OCR. Required image links are checked even when text exports hit cache.

Files are written through atomic replacement, with the completion manifest published last. If publication fails, the processing run fails and the manifest cannot certify the partial new generation. Existing canonical caches and source artifacts remain usable for recovery.

Source coverage accounts for body items traversed by Docling and detected table fragments. Missing/duplicated page text or table coverage fails assembly. Items lacking a represented page location are preserved in a labeled appendix with a warning. Coverage does not establish that Docling detected everything printed in the source PDF.

## Verification

- **164 tests passed**. Ten new assembly tests cover selected table rows, raw export equality, notes/page separation, complex headers, local versus inherited themes, complete parsed-item coverage, no input mutation, cache reuse, missing/corrupt output recovery, version changes, missing images, interrupted publication, literal text escaping, absent provenance and duplicate source entries.
- All five originals and the synthetic OCR control were processed and repeated with `PdfParser.parse` replaced by a function that raises if called. All used cached parses; no OCR, Jev or LLM calls occurred.
- Every `document.raw.md` matched its pre-change `document.md` byte-for-byte. All three output artifacts were byte-identical across cached repeats. Deleting an assembled file rebuilt it identically without parsing.
- All **40 protected input, canonical-cache and workbook files** remained unchanged. Historical pilot benchmark data was preserved.
- Browser checks opened the full-paper link from all six reports: all **22 table fragments**, **31 figure images**, and internal source links rendered without missing images, broken anchors or JavaScript errors. All five original-paper index links were present. Visual checks covered group rows, continuation pages and complex grouped headers.
- Initial assembly took approximately 0.007–0.038 seconds per document in this local refresh; verified cached assembly took 0.003–0.022 seconds. These are single observations, not benchmark guarantees.

Exact code hashes, output hashes, document/bundle identities and verification records are in full_document_export_v1.json (local archive: `full_document_export_v1.json`). Local pre-change exports and execution/browser checks are under `Output/full_document_migration/`. The earlier manual example remains a historical demonstration; automatic outputs now live in each report directory.

Human evidence review and LLM extraction evaluation remain separate future work. The assembled file is a reading and planning artifact, not an automatically approved extraction input.
