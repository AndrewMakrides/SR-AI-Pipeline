"""Derive traceable review exports from one canonical parse."""
import html
import re

from pipeline.storage import atomic_json
from pipeline.table_context import table_context


def references_text(refs, document):
    return [ref.resolve(document).text for ref in refs
            if hasattr(ref.resolve(document), "text")]


def page_text(item, number):
    """Respect Docling character spans when a paragraph crosses a page boundary."""
    value = getattr(item, "text", "")
    provenance = getattr(item, "prov", [])
    if len({p.page_no for p in provenance}) <= 1:
        return value
    pieces = [value[p.charspan[0]:p.charspan[1]] for p in provenance]
    if re.sub(r"\s", "", "".join(pieces)) != re.sub(r"\s", "", value):
        # Docling's spans count characters its text no longer has (a hyphen dropped where a word
        # breaks across pages), so slicing would lose or repeat text. Keep the paragraph whole on
        # the page where it starts; its provenance still lists every page.
        return value if number == provenance[0].page_no else ""
    return " ".join(value[p.charspan[0]:p.charspan[1]] for p in provenance
                    if p.page_no == number)


def reading_items(document):
    """TEMPORARY pilot safeguard: retain an adjacent DOI footer continuation.

    Replace after broader footer/identifier evaluation; this is not a general
    footer inclusion or authoritative DOI-selection rule. Canonical items stay
    unchanged. See docs/history/DOI_RETENTION.md for limits and removal criteria.
    """
    from docling_core.types.doc import ContentLayer

    body = list(document.iterate_items())
    footers = [item for item, _ in document.iterate_items(
        included_content_layers={ContentLayer.FURNITURE})
        if getattr(item, 'label', None) == 'page_footer']
    candidates = {}
    for item, _ in body:
        text = getattr(item, 'text', '')
        if not re.fullmatch(r'DOI:\s*(?:https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/[^\s]+-', text.strip(), re.I):
            continue
        if len(item.prov) != 1:
            continue
        prov = item.prov[0]
        height = document.pages[prov.page_no].size.height
        box = prov.bbox.to_top_left_origin(page_height=height)
        matches = []
        for footer in footers:
            suffix = getattr(footer, 'text', '').strip()
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._;()/:-]*', suffix) or not re.search(r'[A-Za-z]', suffix):
                continue
            if len(footer.prov) != 1 or footer.prov[0].page_no != prov.page_no:
                continue
            tail = footer.prov[0].bbox.to_top_left_origin(page_height=height)
            if abs(tail.l - box.l) <= 3 and 0 <= tail.t - box.b <= max(4, box.b - box.t):
                matches.append(footer)
        if len(matches) == 1:
            candidates[item.self_ref] = matches[0]
    # Competing prefixes must not claim the same footer.
    counts = {}
    for footer in candidates.values():
        counts[footer.self_ref] = counts.get(footer.self_ref, 0) + 1
    continuations = {sid: footer for sid, footer in candidates.items() if counts[footer.self_ref] == 1}
    items = []
    for item, level in body:
        items.append((item, level))
        if item.self_ref in continuations:
            items.append((continuations[item.self_ref], level))
    return items, continuations


def export_evidence(document, source, report_dir, manifest, inventory, settings, layouts=None, anchors=None):
    import pypdfium2 as pdfium
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "pages").mkdir(exist_ok=True)
    (report_dir / "tables").mkdir(exist_ok=True)
    (report_dir / "figures").mkdir(exist_ok=True)
    tables = []
    for table in document.tables:
        table_id = table.self_ref.removeprefix("#/").replace("/", "-")
        caption = "\n".join(references_text(table.captions, document))
        footnotes = references_text(table.footnotes, document)
        candidates = table_context(document, table)
        md = table.export_to_markdown(doc=document)
        rendered = table.export_to_html(doc=document)
        warnings = []
        if any(c.row_span > 1 or c.col_span > 1 for c in table.data.table_cells):
            warnings.append("Merged cells: inspect Markdown for lost header/row relationships")
        if not caption:
            warnings.append("No linked caption; inspect surrounding page text")
        entry = {"id": table_id, "pages": sorted({p.page_no for p in table.prov}),
                 "caption": caption, "footnotes": footnotes, "html": rendered,
                 "markdown": md, "json": table.model_dump(mode="json"),
                 "provenance": [p.model_dump(mode="json") for p in table.prov],
                 "warnings": warnings, "context_candidates": candidates,
                 "source_layout": (layouts or {}).get(table_id),
                 "anchor_candidate": (anchors or {}).get(table_id)}
        tables.append(entry)
        annotated_md = f"<!-- {table_id}; PDF pages {entry['pages']} -->\n\n{caption}\n\n{md}\n\n" + "\n\n".join(footnotes)
        for candidate in candidates:
            annotated_md += (f"\n\n### Unverified nearby {candidate['kind']}\n\n"
                             f"Source {candidate['id']}, PDF page {candidate['page']}.\n\n"
                             f"{candidate['text']}\n\n{candidate['reason']}\n")
        (report_dir / "tables" / f"{table_id}.md").write_text(annotated_md)
        annotated_html = ("<!doctype html><meta charset='utf-8'><title>" + html.escape(table_id)
                          + "</title><h1>" + html.escape(caption or table_id) + "</h1>"
                          + f"<p>PDF pages: {entry['pages']}</p>" + rendered
                          + "".join("<p>" + html.escape(f) + "</p>" for f in footnotes))
        for candidate in candidates:
            annotated_html += ("<h2>Unverified nearby context</h2><p>"
                               + html.escape(f"{candidate['id']} · page {candidate['page']} · {candidate['kind']}")
                               + "</p><p>" + html.escape(candidate["text"]) + "</p><p>"
                               + html.escape(candidate["reason"]) + "</p>")
        (report_dir / "tables" / f"{table_id}.html").write_text(annotated_html)
        atomic_json(report_dir / "tables" / f"{table_id}.json", entry["json"])
        if entry["anchor_candidate"]:
            atomic_json(report_dir / "tables" / f"{table_id}.anchor-candidate.json", entry["anchor_candidate"])
        # Keep canonical cells separate from explicitly unverified supplemental evidence.
        atomic_json(report_dir / "tables" / f"{table_id}.evidence.json", {
            "doc_id": manifest["doc_id"], "parse_id": manifest["parse_id"], **entry})
        if entry["source_layout"]:
            layout = entry["source_layout"]
            atomic_json(report_dir / "tables" / f"{table_id}.source-layout.json", layout)
            text = layout["warning"] + "\n\n" + "\n\n".join(
                f"PDF page {excerpt['page']}\n{excerpt['text']}" for excerpt in layout["excerpts"])
            (report_dir / "tables" / f"{table_id}.source-layout.txt").write_text(text)

    pdf = pdfium.PdfDocument(str(source))
    pages = []
    items, continuations = reading_items(document)
    retained = {footer.self_ref: prefix for prefix, footer in continuations.items()}
    try:
        for index in range(len(pdf)):
            number = index + 1
            page = pdf[index]
            bitmap = page.render(scale=settings.image_scale)
            image = bitmap.to_pil().copy()
            bitmap.close()
            image.save(report_dir / "pages" / f"{number:04}.png")
            width, height = page.get_size()
            page.close()
            content = []
            for item, _ in items:
                provenance = getattr(item, "prov", [])
                if not any(p.page_no == number for p in provenance):
                    continue
                entry = {"id": item.self_ref, "kind": str(item.label.value),
                         "text": page_text(item, number),
                         "provenance": [p.model_dump(mode="json") for p in provenance]}
                if item.self_ref in retained:
                    entry['retention'] = {'rule': 'temporary_doi_footer_v1',
                                          'prefix_id': retained[item.self_ref]}
                if item.self_ref.startswith("#/tables/"):
                    entry["table_id"] = item.self_ref.removeprefix("#/").replace("/", "-")
                if item.self_ref.startswith("#/pictures/"):
                    prov = next(p for p in provenance if p.page_no == number)
                    b = prov.bbox.to_top_left_origin(page_height=height)
                    crop = image.crop((max(0, int(b.l * settings.image_scale)),
                                       max(0, int(b.t * settings.image_scale)),
                                       min(image.width, int(b.r * settings.image_scale)),
                                       min(image.height, int(b.b * settings.image_scale))))
                    name = f"{item.self_ref.split('/')[-1]}-p{number}.png"
                    crop.save(report_dir / "figures" / name)
                    entry["image"] = f"figures/{name}"
                    entry["text"] = "\n".join(references_text(item.captions, document))
                content.append(entry)
            pages.append({"number": number, "width": width, "height": height,
                          "image": f"pages/{number:04}.png", "items": content,
                          "markdown": document.export_to_markdown(page_no=number)})
    finally:
        pdf.close()
    payload = {"doc_id": manifest["doc_id"], "parse_id": manifest["parse_id"],
               "title": inventory.get("title", source.stem), "source_name": source.name,
               "page_count": len(pages), "pages": pages, "tables": tables,
               "inventory": inventory, "warnings": [], "timings": {}}
    return payload
