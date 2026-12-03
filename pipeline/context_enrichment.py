"""Source-backed supplementary table context, without changing canonical links.

Relations are proposals, never approvals. Native word IDs are page-global within
this extractor version. Their bounding boxes preserve the original PDF evidence;
spaces/newlines in the presentation text do not claim semantic cell structure.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import re
from pathlib import Path

from pipeline.table_context import _box, _distance, _slice

VERSION = "1"


def _bounds(words):
    return [min(w['bbox'][0] for w in words), min(w['bbox'][1] for w in words),
            max(w['bbox'][2] for w in words), max(w['bbox'][3] for w in words)]


def _inside(words, box, tolerance=1):
    return [w for w in words if box[0]-tolerance <= (w['bbox'][0]+w['bbox'][2])/2 <= box[2]+tolerance
            and box[1]-tolerance <= (w['bbox'][1]+w['bbox'][3])/2 <= box[3]+tolerance]


def _lines(words):
    lines = []
    for word in sorted(words, key=lambda w: (w['bbox'][1], w['bbox'][0])):
        # Superscript markers can sit above their line's ordinary words.
        target = next((line for line in reversed(lines[-2:])
                       if abs(line[0]['bbox'][3]-word['bbox'][3]) <= 3), None)
        if target is None:
            lines.append([word])
        else:
            target.append(word)
    return [sorted(line, key=lambda w: w['bbox'][0]) for line in lines]


def _transcript(words):
    return '\n'.join(' '.join(w['text'] for w in line) for line in _lines(words))


def _native_record(kind, page, words, table_id, reason, *, row_codes=None, status='proposed'):
    text = _transcript(words)
    ids = [w['id'] for w in words]
    identity = hashlib.sha256((kind+'|'+','.join(ids)).encode()).hexdigest()[:20]
    record = {'id': f'context:{identity}', 'kind': kind, 'text': text, 'page': page,
              'provenance': [{'page_no': page, 'bbox': dict(zip(('l','t','r','b'), w['bbox']), coord_origin='TOPLEFT'),
                              'source_word_id': w['id'], 'text': w['text']} for w in words],
              'source_item_ids': [], 'source_word_ids': ids,
              'scope': {'fragment_ids': [table_id]}, 'association_status': status,
              'reason': reason, 'transformations': [{'rule': 'native_word_layout', 'version': VERSION,
                'description': 'Source words ordered by geometric lines with presentation spaces/newlines; raw words retained in provenance.'}]}
    if row_codes:
        record['scope']['row_codes'] = row_codes
    return record


def _normalized(candidate, table_id):
    record = deepcopy(candidate)
    record.update(source_item_ids=[candidate['id']], source_word_ids=[],
                  scope={'fragment_ids': [table_id]}, association_status='proposed')
    return record


def _geometry(document, tables):
    result = {}
    for table in tables:
        for prov in table.get('provenance', []):
            page = document.pages.get(prov['page_no'])
            if page is None:
                continue
            from docling_core.types.doc import BoundingBox
            box = _box(BoundingBox.model_validate(prov['bbox']), page.size.height)
            if box:
                result.setdefault(prov['page_no'], []).append((table['id'], box))
    return result


def _nearest(box, page, geometry, kind='footnote'):
    matches = {}
    for table_id, table_box in geometry.get(page, []):
        match = _distance(box, table_box, kind)
        if match and match[0] < matches.get(table_id, (float('inf'),))[0]:
            matches[table_id] = match
    ranked = sorted(matches, key=lambda key: matches[key][0])
    if not ranked or len(ranked)>1 and matches[ranked[1]][0]-matches[ranked[0]][0] <= 3:
        return None
    return ranked[0]


def _caption_parts(record, table_id, box, words, page_height):
    """Split a merged side caption only if source words prove a textual prefix."""
    if record['kind'] != 'caption' or not record.get('provenance'):
        return [record]
    source_box = record['provenance'][0]['bbox']
    from docling_core.types.doc import BoundingBox
    item_box = _box(BoundingBox.model_validate(source_box), page_height)
    if item_box is None:
        return [record]
    if source_box['l'] >= box.left or source_box['r'] <= box.left:
        return [record]
    # Work in the same source item region, not the entire neighboring column.
    region_words = [w for w in words if w['bbox'][0] >= source_box['l']-1
                    and w['bbox'][2] <= source_box['r']+1
                    and item_box.top-1 <= (w['bbox'][1]+w['bbox'][3])/2 <= item_box.bottom+1]
    left = [w for w in region_words if w['bbox'][2] < box.left-2]
    right = [w for w in region_words if w['bbox'][0] >= box.left-2]
    prefix = ' '.join(_transcript(left).split())
    suffix = ' '.join(_transcript(right).split())
    original = record['text']
    if not left or not right or not original.startswith(prefix) or original[len(prefix):].strip() != suffix:
        record['association_status'] = 'uncertain'
        record['reason'] += ' Possible caption/header overlap; source text does not establish an exact split.'
        return [record]
    caption = _native_record('caption', record['page'], left, table_id,
                            'Proposed side caption: exact source-item prefix separated from table header by source x coordinates.')
    header = _native_record('header_context', record['page'], right, table_id,
                           'Source text sliced from merged caption item inside the table boundary; header ancestry is not inferred.')
    for part, start, end in [(caption,0,len(prefix)), (header,len(prefix)+len(original[len(prefix):])-len(original[len(prefix):].lstrip()),len(original))]:
        part['source_item_ids'] = record['source_item_ids']
        prov = deepcopy(record['provenance'][0])
        offset = prov.get('charspan', [0,0])[0]
        prov['charspan'] = [offset+start,offset+end]
        # Native word boxes, rather than the merged item's oversized box, are authoritative.
        part['provenance'].append(prov)
        part['text'] = original[start:end]
        part['transformations'].append({'rule':'source_item_geometry_slice','version':VERSION,
                                       'source_item_id':record['id'],'charspan':prov['charspan'], 'original_text': original})
    return [caption,header]


def _shared_blocks(page, words, table_id, box):
    inside = _inside(words, [box.left,box.top,box.right,box.bottom])
    groups = {}
    for word in inside:
        match = re.fullmatch(r'([A-Z]{2,8})-([A-Z])', word['text'])
        if match:
            groups.setdefault(match[1], []).append(word)
    records = []
    for codes in groups.values():
        if len({w['text'] for w in codes}) < 3 or max(w['bbox'][0] for w in codes)-min(w['bbox'][0] for w in codes)>3:
            continue
        codes.sort(key=lambda w:w['bbox'][1])
        left = [w for w in inside if w['bbox'][2] < min(c['bbox'][0] for c in codes)-2
                and codes[0]['bbox'][1]-4 <= w['bbox'][1] <= codes[-1]['bbox'][3]]
        lines = _lines(left)
        suffixes = {w['text'].split('-')[1] for w in codes}
        matches = [i for i,line in enumerate(lines)
                   if any(f'({suffix})' in ' '.join(w['text'] for w in line) for suffix in suffixes)]
        if len(matches)<2:
            continue
        start,end = matches[0],matches[-1]
        if start and ' '.join(w['text'] for w in lines[start-1]).endswith(':'):
            start -= 1
        selected = lines[start:end+1]
        if any(b[0]['bbox'][1]-a[0]['bbox'][3]>16 for a,b in zip(selected,selected[1:])):
            continue
        block = [w for line in selected for w in line]
        records.append(_native_record('shared_definition',page,block,table_id,
            'Possible shared label/definition block: several parenthesized suffixes beside aligned repeated row codes. Full block retained; no one-to-one label or semantic assignment is asserted.',
            row_codes=list(dict.fromkeys(w['text'] for w in codes)),status='uncertain'))
    return records


def enrich_document_context(document, source: Path, tables: list[dict]) -> dict[str,list[dict]]:
    """Return supplementary context only; input objects and files are never changed.

    Native source reading is local and uncached here; the caller owns derivative
    caching. A missing/unreadable PDF is an error, not an empty successful result.
    Image-only or dimension-mismatched pages retain existing candidates only.
    """
    import pdfplumber
    from pipeline.table_context import _Box
    geometry = _geometry(document,tables)
    output = {t['id']: [_normalized(c,t['id']) for c in t.get('context_candidates',[])] for t in tables}
    linked = {ref.cref for t in document.tables for ref in [*t.captions,*t.footnotes]}
    by_id = {t['id']:t for t in tables}
    with pdfplumber.open(source) as pdf:
        for number, regions in geometry.items():
            if not 1 <= number <= len(pdf.pages):
                continue
            page = pdf.pages[number-1]
            size = document.pages[number].size
            if abs(size.width-page.width)>1 or abs(size.height-page.height)>1:
                continue
            native = page.extract_words(x_tolerance_ratio=.15,extra_attrs=['size'])
            words = [{'id':f'native:p{number}:w{i}','text':w['text'],
                      'bbox':[w['x0'],w['top'],w['x1'],w['bottom']], 'size':w['size']} for i,w in enumerate(native)]
            if not words:
                continue
            for table_id,box in regions:
                output[table_id] = [part for record in output[table_id]
                    for part in (_caption_parts(record,table_id,box,words,page.height) if record['page']==number else [record])]
                output[table_id].extend(_shared_blocks(number,words,table_id,box))
                # A short native legend directly under the grid can survive bad
                # Docling paragraph/page geometry (notably rotated-page items).
                band = _inside(words,[box.left-2,box.bottom-1,box.right+2,box.bottom+25])
                lines = _lines(band)
                if not lines:
                    continue
                selected = [w for line in lines for w in line]
                text = _transcript(selected)
                markers = re.findall(r'(?:^|\s)([a-z])\s*(?:significant|one-sided|two-sided)\s+(?:finding|test)\b',text,re.I)
                legend = (len(set(markers)) >= 2 and len(text) <= 500
                          and bool(re.search(r'\beffect\s+size\s+(?:is|:|defined)\b',text,re.I)))
                # Do not convert arbitrary adjacent narrative into notes.
                if not legend:
                    continue
                b = _bounds(selected)
                if _nearest(_Box(*b),number,geometry) != table_id:
                    continue
                record = _native_record('footnote',number,selected,table_id,
                    'Proposed legend: explicit significance/test markers and effect-size definition directly below the uniquely compatible table; native positions override no canonical provenance.')
                if not any(' '.join(r['text'].split())==' '.join(text.split()) for r in output[table_id]):
                    output[table_id].append(record)
            # Unmarked table-font qualification: require a measurement reference
            # shared with this table, follow-up/sample limitation wording, full-width
            # geometry and compatible typography. Ordinary narrative references are excluded.
            for item in document.texts:
                if item.self_ref in linked:
                    continue
                for prov in item.prov:
                    if prov.page_no != number:
                        continue
                    text = _slice(item,prov)
                    if not text or len(text)>500 or not re.search(r'\b(?:patients|participants)\b',text,re.I) or not re.search(r'\b(?:did not|only|missing)\b',text,re.I):
                        continue
                    if not re.search(r'\b(?:follow-up|follow up)\b',text,re.I) or not re.search(r'\b(?:measures?|assessments?|outcomes?)\b',text,re.I):
                        continue
                    box = _box(prov.bbox,page.height)
                    if box is None:
                        continue
                    table_id = _nearest(box,number,geometry)
                    if table_id is None:
                        continue
                    codes = re.findall(r'\(([A-Z][A-Z0-9-]{1,12})\)',text)
                    if not any(code in by_id[table_id].get('markdown','') for code in codes):
                        continue
                    region = _inside(words,[box.left,box.top,box.right,box.bottom])
                    if not region:
                        continue
                    table_box = next(b for tid,b in regions if tid==table_id)
                    body = _inside(words,[table_box.left,table_box.top,table_box.right,table_box.bottom])
                    if (not body or box.width < table_box.width*.8
                            or max(w['size'] for w in region) > sorted(w['size'] for w in body)[len(body)//2]*1.02):
                        continue
                    if any(item.self_ref in r['source_item_ids'] for r in output[table_id]):
                        continue
                    record = _native_record('footnote',number,region,table_id,
                        'Proposed qualification: sample/follow-up limitation with a measurement code printed in the table, table-sized source type, full table-width alignment and a unique directly-below geometry match.')
                    record['text'] = text
                    record['source_item_ids'] = [item.self_ref]
                    record['provenance'].append(prov.model_dump(mode='json'))
                    output[table_id].append(record)
    return output
