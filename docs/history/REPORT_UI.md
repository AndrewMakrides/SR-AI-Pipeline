# Original and Markdown comparison — 2026-10-19

Report export version 7 shows two panes: independently rendered original PDF pages and **formatted Markdown**. This corrects version 6, which misinterpreted the request and displayed raw source text. The Markdown selector switches between assembled `document.md` and direct Docling `document.raw.md`; both render headings, paragraphs, lists, figures and tables. Downloads preserve the exact Markdown files.

Rendering uses the installed Markdown package followed by a restricted HTML sanitizer. Table spans and local figure images are preserved; scripts, active attributes and remote images are excluded. Reports work from `file://` without fetching documents or contacting a server. Regenerate the report after changing an export. Original-page navigation and document scrolling remain independent.

The interface contains no diagnostics, overlays, inspection menus or review forms. Detailed evidence, source notes, runtime records and historical review files remain separate artifacts. No parser output, evidence selection, schema or extraction behavior changed.

Verification: 149 Python tests pass, including formatting, table spans, safe HTML, exact download source and publication failure checks. All five papers and the synthetic control regenerated from cached parses with parsing/OCR prohibited; both Markdown files and evidence bundles stayed unchanged. Browser checks cover formatted tables in both file variants, local figures and downloads across all six reports. Results are under `Output/formatted_report/`.

See [single-paper preparation](../ROUTED_EXTRACTION_DEFAULT.md#commands) for current instructions. Earlier audit notes describe historical interfaces and test totals.
