"""Conservative, unverified caption/footnote candidates from source text geometry.

These candidates supplement review exports only. They never amend Docling links or
canonical JSON. Exact provenance slices prevent a merged paragraph's other pages
from being presented as a table note. Ambiguous matches are deliberately omitted.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class _Box:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.bottom - self.top


def _box(bbox, page_height: float):
    """Normalize both Docling origins; decline unknown or invalid geometry."""
    try:
        origin = getattr(bbox.coord_origin, 'value', bbox.coord_origin)
        left, right = sorted((float(bbox.l), float(bbox.r)))
        if origin == 'BOTTOMLEFT':
            top, bottom = sorted((page_height - float(bbox.t), page_height - float(bbox.b)))
        elif origin == 'TOPLEFT':
            top, bottom = sorted((float(bbox.t), float(bbox.b)))
        else:
            return None
        if not all(math.isfinite(v) for v in (left, right, top, bottom, page_height)):
            return None
        if page_height <= 0 or left < -2 or top < -2 or bottom > page_height + 2:
            return None
        box = _Box(left, top, right, bottom)
        return box if box.width > 0 and box.height > 0 else None
    except (AttributeError, TypeError, ValueError):
        return None


def _slice(item, provenance):
    text = getattr(item, 'text', '')
    span = getattr(provenance, 'charspan', None)
    if span is None:
        return text.strip() if len(getattr(item, 'prov', [])) == 1 else ''
    if (len(span) != 2 or any(type(x) is not int for x in span)
            or not 0 <= span[0] < span[1] <= len(text)):
        return ''
    return text[span[0]:span[1]].strip()


def _kind(text, label):
    """Require semantic evidence as well as proximity; never take arbitrary prose."""
    if not text or len(text) > 1600:
        return None
    caption = re.match(r'^Table\s+(?:\d+[A-Za-z]?|[IVX]+)\b[.:\s–—-]*(.*)', text, re.I)
    if caption and len(text) <= 600:
        # A sentence referring to a table is not its caption.
        if re.match(r'^(?:shows?|presents?|summari[sz]es?|provides?|illustrates?|reports?|lists?|indicates?|demonstrates?|contains?|compares?|depicts?)\b', caption[1], re.I):
            return None
        return 'caption'
    if len(text) > 1000 and label != 'footnote':
        return None
    if label == 'footnote':
        return 'footnote'
    if re.match(r'^(?:Note|Notes|Abbreviations?|Legend)\s*[:.−–—-]', text, re.I):
        return 'footnote'
    if re.match(r'^[*†‡§¶]+\s*\S', text):
        return 'footnote'
    if re.match(r'^[a-z](?:[.)]\s*|\s+)[A-Z]', text):
        return 'footnote'
    if re.match(r'^[A-Z][A-Z0-9/−-]{1,12}\s*[:=]', text):
        return 'footnote'
    if re.match(r'^(?:Data|Values)\s+(?:(?:are|were)\s+)?(?:(?:presented|shown|expressed|reported|given|represent)\s+)?(?:as\s+)?(?:mean|median|n\b|%|percent|number|SD\b|SEM\b|standard|range)\b', text, re.I):
        return 'footnote'
    # Measurement legends can be unmarked paragraphs, but require repeated
    # explicit definitions; generic descriptions of results remain excluded.
    if text.count(';') >= 2 and len(re.findall(r'\bmeasured\s+(?:with|by|using)\b', text, re.I)) >= 3:
        return 'footnote'
    return None


def _distance(candidate: _Box, table: _Box, kind: str):
    """Return a bounded geometric match score and location, or decline it."""
    overlap = max(0.0, min(candidate.right, table.right) - max(candidate.left, table.left))
    ratio = overlap / min(candidate.width, table.width)
    if kind == 'footnote':
        below = candidate.top - table.bottom
        if (-2 <= below <= 24 and candidate.height <= 80 and ratio >= 0.8
                and candidate.width <= table.width * 1.15 + 12
                and candidate.left >= table.left - 12
                and candidate.right <= table.right + 12):
            return max(0.0, below), 'below'
        return None
    above = table.top - candidate.bottom
    if (0 <= above <= 36 and candidate.height <= 70 and ratio >= 0.5
            and candidate.width <= table.width * 1.3 + 40):
        return above, 'above'
    # Some publishers put captions to the left, aligned to the table top.
    # Permit limited overlap because a caption can be merged with a header.
    horizontal_gap = max(0.0, table.left - candidate.right)
    if (candidate.left < table.left and candidate.right <= table.left + table.width * 0.25
            and horizontal_gap <= 60 and abs(candidate.top - table.top) <= 24
            and candidate.height <= 70):
        return horizontal_gap + abs(candidate.top - table.top), 'beside'
    return None


def _refs(table):
    return {getattr(ref, 'cref', '') for ref in [*getattr(table, 'captions', []), *getattr(table, 'footnotes', [])]}


def table_context(document, table) -> list[dict]:
    """Return unverified, source-linked candidates for missing table context.

    Missing caption and footnote groups are evaluated independently. Text linked
    to any table is excluded. A candidate must match a single nearest compatible
    table on the same page; near ties (within 3 points) are suppressed. Distances
    are PDF points, not rendered-image pixels. No input object is mutated.
    """
    tables = list(getattr(document, 'tables', []))
    target_id = table.self_ref
    linked = set().union(*(_refs(t) for t in tables)) if tables else set()
    allowed = set()
    if not getattr(table, 'captions', []):
        allowed.add('caption')
    if not getattr(table, 'footnotes', []):
        allowed.add('footnote')
    if not allowed:
        return []
    geometry = {}
    for t in tables:
        for prov in getattr(t, 'prov', []):
            page = document.pages.get(prov.page_no)
            if page is None:
                continue
            box = _box(prov.bbox, page.size.height)
            if box:
                geometry.setdefault(prov.page_no, []).append((t.self_ref, box))
    results = []
    seen = set()
    for item in getattr(document, 'texts', []):
        if item.self_ref in linked:
            continue
        label = getattr(getattr(item, 'label', ''), 'value', getattr(item, 'label', ''))
        if label in {'page_header', 'page_footer'}:
            continue
        for prov in getattr(item, 'prov', []):
            page = document.pages.get(prov.page_no)
            if page is None or not any(tid == target_id for tid, _ in geometry.get(prov.page_no, [])):
                continue
            text = _slice(item, prov)
            kind = _kind(text, label)
            if kind not in allowed:
                continue
            box = _box(prov.bbox, page.size.height)
            if box is None:
                continue
            matches = {}
            for tid, table_box in geometry.get(prov.page_no, []):
                match = _distance(box, table_box, kind)
                if match and (tid not in matches or match[0] < matches[tid][0]):
                    matches[tid] = match
            ranked = sorted(matches.items(), key=lambda item: item[1][0])
            if not ranked or ranked[0][0] != target_id:
                continue
            if len(ranked) > 1 and ranked[1][1][0] - ranked[0][1][0] <= 3:
                continue
            key = (item.self_ref, prov.page_no, text)
            if key in seen:
                continue
            seen.add(key)
            distance, position = ranked[0][1]
            provenance = prov.model_dump(mode='json')
            results.append({
                'id': item.self_ref, 'text': text, 'page': prov.page_no, 'kind': kind,
                'reason': f'Unverified {kind} candidate: explicit caption/legend markers, {distance:.1f} PDF points {position} the nearest compatible table; source provenance slice only.',
                'provenance': [provenance],
            })
    return results
