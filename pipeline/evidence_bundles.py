"""Versioned table evidence assembled without altering immutable parser output.

Pilot selection is an explicit, content-pinned policy, not a general quality
classifier. New or changed evidence defaults to the original and needs review.
"""
from copy import deepcopy
import html
import importlib.metadata
import json
from pathlib import Path
import time

from pipeline import context_enrichment
from pipeline.storage import atomic_json, digest, file_hash

VERSION = '1'
NORMALIZATION_VERSION = '1'


def _clean(value):
    removed = [{'offset': i, 'codepoint': ord(c)} for i, c in enumerate(value)
               if ord(c) < 32 and c not in '\n\r\t']
    return ''.join(c for c in value if ord(c) >= 32 or c in '\n\r\t'), removed


def _headers(entry, table, by_id, valid):
    source_id = entry.get('header_source_fragment', table['id'])
    if source_id not in valid:
        return []
    source = by_id[source_id]
    cells = source['json']['data']['table_cells']
    result = []
    for index in entry.get('header_cell_indices', []):
        cell = cells[index]
        page = source['pages'][0]
        result.append({'id': f'{source_id}:cell:{index}', 'text': cell['text'],
                       'page': page, 'source_fragment_id': source_id,
                       'provenance': [{'page_no': page, 'bbox': cell.get('bbox'),
                                       'source_cell_index': index}],
                       'inherited': source_id != table['id']})
    return result


def _linked_context(document, table):
    records = []
    for field, kind in [('captions', 'caption'), ('footnotes', 'footnote')]:
        for ref in table['json'].get(field, []):
            pointer = ref.get('$ref', ref.get('cref'))
            collection, index = pointer.removeprefix('#/').split('/')
            item = getattr(document, collection)[int(index)]
            for prov in item.prov:
                text = item.text[prov.charspan[0]:prov.charspan[1]]
                records.append({'id': f'{pointer}:p{prov.page_no}', 'kind': kind,
                    'text': text, 'page': prov.page_no,
                    'provenance': [prov.model_dump(mode='json')],
                    'source_item_ids': [pointer], 'source_word_ids': [],
                    'scope': {'fragment_ids': [table['id']]},
                    'association_status': 'linked_by_parser',
                    'reason': 'Explicit canonical parser reference; not human approval.'})
    return records


def _anchor_context(table):
    records = []
    for excerpt in (table.get('anchor_candidate') or {}).get('excerpts', []):
        words = excerpt.get('context_words', [])
        if not words:
            continue
        records.append({'id': f"{table['id']}:anchor-context:p{excerpt['page']}",
            'kind': 'header_context', 'text': excerpt.get('context_text', ''),
            'page': excerpt['page'],
            'provenance': [{'page_no': excerpt['page'], 'bbox': dict(zip(('l','t','r','b'), w['bbox']), coord_origin='TOPLEFT'),
                            'source_word_id': w['id'], 'text': w['text']} for w in words],
            'source_item_ids': [], 'source_word_ids': [w['id'] for w in words],
            'scope': {'fragment_ids': [table['id']]}, 'association_status': 'proposed',
            'reason': 'Native context preceding this fragment only; local themes are not inherited.'})
    return records


def _assemble(document, source, tables, doc_id, parse_id, inventory, policy, identity):
    enriched = context_enrichment.enrich_document_context(document, source, tables)
    doc_policy = policy.get('documents', {}).get(doc_id, {})
    pins = doc_policy.get('fragments', {})
    by_id = {t['id']: t for t in tables}
    valid = {t['id'] for t in tables if doc_policy.get('parse_id') == parse_id
             and pins.get(t['id'], {}).get('canonical_hash') == digest(t['json'])}
    labels = {t['id']: t.get('label', t['id']) for t in inventory.get('tables', [])}
    grouped = {}
    for table in tables:
        tid = table['id']; pinned = tid in valid
        entry = pins.get(tid, {}) if pinned else {}
        logical_id = entry.get('logical_table_id', 'unmapped-'+tid)
        bundle = grouped.setdefault(logical_id, {'logical_table_id': logical_id,
            'title': labels.get(logical_id, table.get('caption') or logical_id),
            'doc_id': doc_id, 'parse_id': parse_id, 'version': VERSION,
            'identity': identity, 'fragments': [], 'context': [], 'issues': [],
            'case_ids': [], 'human_review_status': 'not_reviewed',
            'selection_status': 'pilot_selected' if pinned else ('stale_policy_fallback' if doc_policy else 'unreviewed_default')})
        anchor = table.get('anchor_candidate') or {}
        selected = entry.get('representation', 'original')
        stale = bool(doc_policy and not pinned)
        if selected == 'anchor' and (anchor.get('status') != 'candidate' or not anchor.get('html')
                                     or digest(anchor) != entry.get('anchor_hash')):
            selected = 'original'; stale = True
        if entry.get('header_cell_indices') and entry.get('header_source_fragment') not in valid:
            selected = 'original'; stale = True
        if stale:
            bundle['selection_status'] = 'stale_policy_fallback'
            bundle['issues'].append({'id': tid+':stale-policy', 'type': 'stale_policy', 'status': 'open',
                'description': 'Evidence changed since pilot selection; original retained without approval. Recheck grouping and representation.'})
        raw_html = anchor['html'] if selected == 'anchor' else table['html']
        cleaned, removals = _clean(raw_html)
        bundle['fragments'].append({'fragment_id': tid, 'pages': table['pages'],
            'primary': {'representation': selected, 'html': cleaned, 'raw_html': raw_html,
                        'data': deepcopy(anchor if selected == 'anchor' else table['json']),
                        'reason': entry.get('reason', 'No matching source-compared policy; retain original for review.') if not stale else 'Stale selection policy; retain original for review.',
                        'verification_basis': 'source_compared_pilot_policy' if pinned and not stale else 'not_evaluated',
                        'availability': 'present', 'hash': digest(anchor if selected == 'anchor' else table['json']),
                        'transformations': [{'rule': 'remove_control_characters', 'version': NORMALIZATION_VERSION,
                                             'removed': removals}] if removals else []},
            'alternatives': [{'representation': 'original', 'availability': 'present', 'hash': digest(table['json'])},
                             {'representation': 'anchor', 'availability': anchor.get('status', 'unavailable'), 'hash': digest(anchor)}],
            'header_context': _headers(entry, table, by_id, valid)})
        bundle['case_ids'].extend(entry.get('case_ids', []))
        bundle['issues'].extend(deepcopy(entry.get('issues', [])))
        records = _linked_context(document, table) + deepcopy(enriched.get(tid, []))
        if selected == 'anchor':
            records += _anchor_context(table)
        for record in records:
            raw = record['text']; cleaned, removals = _clean(raw)
            record.update(raw_text=raw, text=cleaned)
            if removals:
                record.setdefault('transformations', []).append({'rule': 'remove_control_characters',
                    'version': NORMALIZATION_VERSION, 'removed': removals})
            bundle['context'].append(record)
    result = []
    for bundle in grouped.values():
        # Deduplicate exact source records, retaining the union of fragment scopes.
        contexts = {}
        for record in bundle['context']:
            key = digest({k: v for k,v in record.items() if k != 'scope'})
            if key in contexts:
                old = contexts[key]['scope']['fragment_ids']
                contexts[key]['scope']['fragment_ids'] = sorted(set(old + record['scope']['fragment_ids']))
            else:
                contexts[key] = record
        bundle['context'] = list(contexts.values())
        bundle['case_ids'] = sorted(set(bundle['case_ids']))
        bundle['issues'] = list({digest(i): i for i in bundle['issues']}.values())
        bundle['bundle_id'] = digest(bundle)
        result.append(bundle)
    return result


def build_evidence_bundles(document, source, tables, doc_id, parse_id, inventory, policy, cache_root):
    start = time.perf_counter()
    if file_hash(source) != doc_id:
        raise ValueError('Bundle source does not match document content hash')
    identity = {'version': VERSION, 'normalization_version': NORMALIZATION_VERSION,
        'context_version': context_enrichment.VERSION,
        'code_hashes': {p.name: file_hash(p) for p in [Path(__file__), Path(context_enrichment.__file__),
                                                        Path(__file__).with_name('table_context.py')]},
        'pdfplumber': importlib.metadata.version('pdfplumber'),
        'doc_id': doc_id, 'parse_id': parse_id, 'tables_hash': digest(tables),
        'inventory_hash': digest(inventory), 'policy_version': policy.get('version'),
        'policy_hash': digest(policy.get('documents', {}).get(doc_id, {}))}
    key = digest(identity)
    directory = Path(cache_root) / doc_id / key
    artifact = directory / 'bundles.json'; manifest = directory / 'manifest.json'
    reason = 'missing_entry'
    try:
        saved = json.loads(manifest.read_text())
        bundles = json.loads(artifact.read_text())
        if (saved['identity'] == identity and saved['checksum'] == file_hash(artifact)
                and isinstance(bundles, list) and all(b['bundle_id'] == digest({k:v for k,v in b.items() if k != 'bundle_id'}) for b in bundles)):
            return bundles, {'hit': True, 'reason': 'valid', 'cache_key': key,
                             'duration_s': time.perf_counter()-start, 'version': VERSION}
        reason = 'invalid_entry'
    except (OSError, ValueError, KeyError, TypeError):
        reason = 'missing_or_corrupt_entry'
    bundles = _assemble(document, source, tables, doc_id, parse_id, inventory, policy, identity)
    atomic_json(artifact, bundles)
    atomic_json(manifest, {'identity': identity, 'checksum': file_hash(artifact)})
    return bundles, {'hit': False, 'reason': reason, 'cache_key': key,
                     'duration_s': time.perf_counter()-start, 'version': VERSION}


def export_bundles(bundles, report_dir):
    from pipeline.review_report import safe_table_html
    directory = report_dir / 'bundles'
    for bundle in bundles:
        stem = bundle['logical_table_id']
        atomic_json(directory / (stem+'.json'), bundle)
        body = '<!doctype html><meta charset="utf-8"><title>Table evidence</title><style>td,th{border:1px solid #aaa;padding:.4em}table{border-collapse:collapse}pre{white-space:pre-wrap}</style>'
        body += '<h1>'+html.escape(bundle['title'])+'</h1><p>Not human approved · '+html.escape(bundle['bundle_id'])+'</p>'
        for fragment in bundle['fragments']:
            body += '<h2>'+html.escape(fragment['fragment_id'])+' · pages '+str(fragment['pages'])+'</h2>'
            body += '<p>Selected: '+html.escape(fragment['primary']['representation'])+'</p>'
            for header in fragment['header_context']:
                body += '<p>Header context (page '+str(header['page'])+'): '+html.escape(header['text'])+'</p>'
            body += safe_table_html(fragment['primary']['html'])
        for context in bundle['context']:
            body += '<h3>'+html.escape(context['kind'])+' · page '+str(context['page'])+'</h3><p>'+html.escape(context['association_status'])+'</p><pre>'+html.escape(context['text'])+'</pre>'
        for issue in bundle['issues']:
            body += '<p>'+html.escape(issue['id']+': '+issue['status']+' — '+issue['description'])+'</p>'
        (directory/(stem+'.html')).write_text(body)
