# Temporary DOI retention safeguard — 2026-10-19

**Provisional pilot exception, not a permanent parsing rule.** Keep this safeguard for now because otherwise meaningful printed DOI content is omitted. Revisit it when broader identifier and header/footer handling is evaluated; do not expand its thresholds or treat it as universal based on one paper.

## Source finding

On the first page of a pilot PDF, Docling split a printed DOI between a body item and a page-footer item. Its default Markdown omitted the footer and truncated the DOI. The embedded hyperlink pointed to a different identifier. The safeguard preserved the printed text and kept the conflicting link available for source review.

## Implemented scope

`pipeline/evidence.py::reading_items` temporarily retains a single page-footer item when it is immediately below and left-aligned with a body item consisting of a DOI prefix ending in a hyphen. Both items must have one source position on the same page; the continuation must be an identifier-like token containing letters. The left-edge tolerance is 3 PDF points; the gap is at most the prefix line height (minimum 4 points). Multiple candidate footers or competing prefixes cause abstention. These are pilot safeguards, not validated universal thresholds.

The page evidence retains both original strings, IDs, labels and bounding boxes. The assembled `document.md` joins the printed lines without removing the hyphen, records both source items and the temporary rule in `document.manifest.json`, and emits a runtime warning. Missing retained DOI evidence now fails assembly instead of passing the filtered coverage check.

Canonical Docling JSON and `document.raw.md` remain untouched for reproducible comparison. The raw Docling view therefore still shows the original truncation; the default assembled view shows the full printed DOI. Other footer content remains excluded. This does not establish complete coverage of every meaningful footer or every DOI layout.

Report export version 8 regenerates derivatives using existing parses. No OCR, hosted model call, schema change or table-evidence modification is needed.

## Review/removal criteria

Replace or remove this exception once a broader approach preserves bibliographic identifiers across tested body/footer boundaries, reports exclusions explicitly, and handles wrapped identifiers and conflicting hyperlink targets without silently choosing a value. Recheck this source case and its negative tests before removal. Keep the historical source discrepancy and original artifacts even after the rule is retired.

## Verification

The full suite passed 157 tests. Eight focused cases covered source immutability, DOI reconstruction and reading order, unrelated or distant items, cross-column and cross-page items, ambiguous candidates, page numbers and incomplete assembly. The formatted report showed the complete printed DOI in Chrome. Re-exporting the five papers and synthetic control from cached parses changed only the affected assembled Markdown. The direct Markdown and table bundles stayed identical.
