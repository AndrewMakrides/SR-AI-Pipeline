"""Deterministic, source-linked evidence packets; no model or Golden values used."""
import re
from pipeline.storage import digest

ANCHOR = re.compile(r'<a id="([^"]+)"></a>')
TABLE = re.compile(r'^\*\*Table\s+\d', re.M | re.I)


def split_sections(markdown):
    """Split at source-block boundaries, preserving table rows and notes verbatim.

    Blocks carry their enclosing heading. A logical-table marker and its following
    source block remain one unit. Cross-block footnotes are included by routing.
    Offsets reconstruct the entire original document exactly.
    """
    protected = [m.span() for m in re.finditer(r'<table\b.*?</table>', markdown, re.I | re.S)]
    protected += [m.span() for m in re.finditer(r'^\|[^\n]*(?:\n\|[^\n]*)*', markdown, re.M)]
    starts = [0] + [m.start() for m in ANCHOR.finditer(markdown) if m.start() != 0
                   and not any(start <= m.start() < end for start,end in protected)]
    units = []
    section = 'Publication front matter'
    for i, start in enumerate(starts):
        end = starts[i+1] if i+1 < len(starts) else len(markdown)
        text = markdown[start:end]
        headings = re.findall(r'^(#{1,3}) (.+)$', text, re.M)
        if headings:
            level, title = headings[-1]
            section = 'Publication front matter' if level == '#' else title
        unit = {'start': start, 'end': end, 'section': section, 'text': text}
        # A table has one marker block followed by the complete table/notes block.
        if (units and '<!-- logical_table=' in units[-1]['text']
                and not TABLE.search(units[-1]['text']) and '<table' not in units[-1]['text'].lower()):
            units[-1]['text'] += text
            units[-1]['end'] = end
        else:
            units.append(unit)
    for i, unit in enumerate(units):
        unit.update(id=f'section-{i+1:03d}', anchors=ANCHOR.findall(unit['text']),
                    sha256=digest(unit['text']), bytes=len(unit['text'].encode()))
    if ''.join(u['text'] for u in units) != markdown:
        raise ValueError('Section splitting changed source content')
    return units


def assemble_packet(units, selected_ids):
    """Assemble already selected whole blocks in source order, marking gaps.

    Selection/closure policy belongs to the caller. Unknown IDs are errors.
    """
    selected_ids = set(selected_ids)
    known = {u['id'] for u in units}
    if selected_ids - known:
        raise ValueError('Unknown selected source block')
    ordered = [u for u in units if u['id'] in selected_ids]
    if not ordered:
        raise ValueError('No selected evidence')
    pieces, last_end = [], None
    for unit in ordered:
        if last_end is not None and unit['start'] != last_end:
            pieces.append('\n\n<!-- Omitted source blocks between evidence excerpts. -->\n\n')
        pieces.append(unit['text'])
        last_end = unit['end']
    text = ''.join(pieces)
    return {
        'markdown': text, 'anchors': sorted({a for u in ordered for a in u['anchors']}),
        'selected_ids': [u['id'] for u in ordered],
        'omitted_ids': [u['id'] for u in units if u['id'] not in selected_ids],
        'source_bytes_selected': sum(u['bytes'] for u in ordered),
        'request_markdown_bytes': len(text.encode()), 'sha256': digest(text),
    }


