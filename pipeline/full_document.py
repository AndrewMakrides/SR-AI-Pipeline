"""Deterministic full-paper reading exports from cached source items and bundles.

This is presentation, not a new parse or an extraction verdict. Uncertain context
stays at its source location; links expose its proposed table association.
"""
import hashlib
import html
import importlib.metadata
import json
from pathlib import Path, PurePosixPath
import re
import time

from pipeline.review_report import safe_table_html
from pipeline.evidence import reading_items
from pipeline.storage import atomic_json, atomic_text, digest, file_hash

VERSION = '1'
FILES = ('document.md', 'document.raw.md', 'document.html')


def _text(value):
    # Escape source syntax, not scientific characters or numerical punctuation.
    value = html.escape(value, quote=False)
    return re.sub(r'([\\`*_{}\[\]|])', r'\\\1', value)


def _anchor(identity):
    return 'source-'+hashlib.sha256(identity.encode()).hexdigest()[:20]


def _image_path(value):
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or len(p.parts)!=2 or p.parts[0]!='figures' or not re.fullmatch(r'[\w.-]+\.png',p.name):
        raise ValueError('Unsafe full-document image path')
    return value


def _grid(fragment):
    """Return a simple pipe grid only when the selected structure proves it."""
    primary=fragment['primary']; data=primary['data']
    if primary['representation']=='original':
        data=data['data']; cells=data['table_cells']; nrows=data['num_rows']; ncols=data['num_cols']
        if not nrows or not ncols or any(c['row_span']!=1 or c['col_span']!=1 for c in cells):return None
        headers=[c for c in cells if c.get('column_header')]
        if len(headers)!=ncols or any(c['start_row_offset_idx']!=0 for c in headers):return None
        grid=[['']*ncols for _ in range(nrows)]; occupied=set()
        for c in cells:
            r,col=c['start_row_offset_idx'],c['start_col_offset_idx']
            if not (0<=r<nrows and 0<=col<ncols) or (r,col) in occupied:return None
            grid[r][col]=c['text'];occupied.add((r,col))
        if len(occupied)!=nrows*ncols:return None
        return grid[0],grid[1:],False
    excerpts=data.get('excerpts',[])
    if len(excerpts)!=1:return None
    rows=excerpts[0].get('rows',[]); heads=fragment.get('header_context',[])
    if not rows or not heads:return None
    ncols=max(c['column'] for r in rows for c in r['cells'])+1
    if len(heads)!=ncols:return None
    grid=[['']*ncols for _ in rows];occupied=set();expanded=False
    for row in rows:
        for c in row['cells']:
            expanded |= c['row_span']>1
            for r in range(c['row'],c['row']+c['row_span']):
                col=c['column']
                if not (0<=r<len(grid) and 0<=col<ncols) or (r,col) in occupied:return None
                occupied.add((r,col));grid[r][col]=c['text']
    if len(occupied)!=len(grid)*ncols:return None
    return [h['text'] for h in heads],grid,expanded


def _table(fragment):
    simple=_grid(fragment)
    if simple:
        headers,rows,expanded=simple
        def line(values):return '| '+' | '.join(_text(v).replace('\n','<br>') for v in values)+' |'
        text='\n'.join([line(headers),line(['---']*len(headers)),*[line(r) for r in rows]])
        return text,'markdown_expanded_spans' if expanded else 'markdown'
    # Keep merged/grouped structure. Captions are emitted separately by source ID.
    safe=safe_table_html(fragment['primary']['html'])
    tables=re.findall(r'<table>.*?</table>',safe,flags=re.S)
    if not tables:raise ValueError('Selected evidence has no renderable table')
    return re.sub(r'<caption>.*?</caption>','','\n'.join(tables),flags=re.S),'html_preserving_spans'


def assemble_document(document, payload):
    items, continuations = reading_items(document)
    source_items={item.self_ref:item for item,_ in items}
    bundles=payload.get('evidence_bundles',[])
    fragments={f['fragment_id']:(b,f) for b in bundles for f in b['fragments']}
    if len(fragments)!=sum(len(b['fragments']) for b in bundles):raise ValueError('Duplicate selected table fragment')
    expected={t['id'] for t in payload['tables']}
    if set(fragments)!=expected:raise ValueError('Selected evidence does not cover the detected table fragments')
    entries=[(page['number'],item) for page in payload['pages'] for item in page['items']]
    keys=[(page,item['id']) for page,item in entries]
    if len(keys)!=len(set(keys)):raise ValueError('Duplicate source item on one page')
    entry_map={(page,item['id']):item for page,item in entries}
    for prefix, footer in continuations.items():
        page = footer.prov[0].page_no
        if (page, prefix) not in entry_map or (page, footer.self_ref) not in entry_map:
            raise ValueError('Missing retained DOI evidence: ' + footer.self_ref)
    for sid, original in source_items.items():
        values=[item.get('text','') for _,item in entries if item['id']==sid]
        if values and hasattr(original,'text'):
            if re.sub(r'\s','',''.join(values)) != re.sub(r'\s','',original.text):
                raise ValueError('Page slices lose or duplicate source text: '+sid)
    # Move only exact, uniquely linked canonical captions/notes. Proposals stay put.
    claims={}
    for bundle in bundles:
        for context in bundle['context']:
            if context.get('association_status')!='linked_by_parser':continue
            scope=context['scope']['fragment_ids']
            if len(scope)!=1:continue
            for sid in context.get('source_item_ids',[]):
                key=(context['page'],sid);item=entry_map.get(key)
                if item and item['text']==context['text']:
                    claims.setdefault(key,[]).append((scope[0],context))
    moves={k:v[0] for k,v in claims.items() if len(v)==1}
    parts=[]; coverage={'pages':[p['number'] for p in payload['pages']], 'items':[], 'fragments':[],
                        'unrepresented_items':[], 'warnings':[]}; line_no=1
    represented=set(); printed_context=set(); printed_bundles=set(); printed_fragments=set()
    def emit(text,**record):
        nonlocal line_no
        start=line_no;parts.append(text+'\n\n');line_no+=text.count('\n')+2
        if record:coverage['items'].append({**record,'line_start':start,'line_end':line_no-2})
    def source_marker(page,sid):return f'<a id="{_anchor(str(page)+sid)}"></a>'
    emit('> **Assembled paper.** Built from cached text and selected table evidence. Page boundaries and source relationships are retained; this is not human approval. Complex tables use HTML inside Markdown. Shared labels may repeat to represent explicit spans. Known source or decoding issues are preserved. The direct Docling export is [document.raw.md](document.raw.md).')
    title_seen=False
    def ordinary(page,item):
        nonlocal title_seen
        sid=item['id'];kind=item['kind'];value=item.get('text','');original=source_items.get(sid)
        if sid in continuations:
            footer = continuations[sid]
            value = value.rstrip() + footer.text.strip()
            combined = source_marker(page, sid) + '\n\n' + _text(value)
            emit(combined, source_id=sid, page=page, disposition='doi_prefix_joined',
                 text_hash=digest(item['text']), continuation_id=footer.self_ref)
            emit(source_marker(page, footer.self_ref), source_id=footer.self_ref, page=page,
                 disposition='temporary_doi_footer_retained', text_hash=digest(footer.text),
                 prefix_id=sid, provenance=[p.model_dump(mode='json') for p in footer.prov],
                 rule='temporary_doi_footer_v1')
            represented.update([sid, footer.self_ref])
            coverage['warnings'].append('Temporary DOI footer retention: ' + footer.self_ref)
            return
        if kind in {'section_header','title'}:
            prefix='# ' if not title_seen else '## ';title_seen=True
            value=prefix+_text(value)
        elif kind=='list_item':
            marker=getattr(original,'marker','')
            marker=marker if re.fullmatch(r'\d+[.)]',marker or '') else '-'
            value=marker+' '+_text(value)
        else:value=_text(value)
        if item.get('image'):
            caption_refs=[ref.cref for ref in getattr(original,'captions',[])]
            if caption_refs and all(any(entry['id']==ref for _,entry in entries) for ref in caption_refs):
                value=''  # Caption source items are rendered once in reading order.
            value=f'![Source image, PDF page {page}](<{_image_path(item["image"])}>)'+('\n\n'+value if value else '')
        emit(source_marker(page,sid)+'\n\n'+value,source_id=sid,page=page,disposition='source_position',text_hash=digest(item.get('text','')))
        represented.add(sid)
    for page in payload['pages']:
        number=page['number'];emit(f'---\n\n**PDF page {number} of {payload["page_count"]}**')
        for item in page['items']:
            sid=item['id'];key=(number,sid)
            if key in moves or (item.get('retention') and sid in represented):continue
            tid=item.get('table_id')
            if not tid:
                ordinary(number,item);continue
            bundle,fragment=fragments[tid]
            if tid in printed_fragments:
                emit(f'> Continued source location for [{_text(tid)}](#{_anchor(tid)}); selected body appears once.',source_id=sid,page=number,disposition='fragment_cross_reference')
                represented.add(sid);continue
            printed_fragments.add(tid)
            emit(f'<a id="{_anchor(tid)}"></a>\n\n<!-- logical_table={bundle["logical_table_id"]}; fragment={tid}; bundle={bundle["bundle_id"]} -->')
            captions=[c for c in bundle['context'] if c['kind']=='caption' and tid in c['scope']['fragment_ids']]
            for context in captions:
                context_key=digest(context)
                if context_key in printed_context:continue
                moved=[k for k,v in moves.items() if v[0]==tid and v[1]==context]
                if moved:
                    for k in moved:
                        emit(source_marker(*k)+'\n\n**'+_text(context['text'])+'**',source_id=k[1],page=k[0],disposition='linked_caption_at_table',context_id=context['id'])
                        represented.add(k[1])
                    printed_context.add(context_key)
            inherited=[h for h in fragment['header_context'] if h['inherited']]
            if inherited:
                origin=', '.join(str(p) for p in sorted({h['page'] for h in inherited}))
                emit(f'> Inherited headers from PDF page {origin}: '+ '; '.join(_text(h['text']) for h in inherited)+'. These headings were printed on the earlier fragment.')
            body,format_name=_table(fragment)
            emit(body,source_id=sid,page=number,disposition='selected_table',fragment_id=tid,representation=fragment['primary']['representation'],format=format_name,bundle_id=bundle['bundle_id'])
            represented.add(sid);coverage['fragments'].append(tid)
            if format_name=='markdown_expanded_spans':emit('> Presentation note: repeated measure/theme/reference labels represent shared source cells, not additional observations.')
            for context in bundle['context']:
                if tid not in context['scope']['fragment_ids']:continue
                context_key=digest(context)
                if context_key in printed_context:continue
                printed_context.add(context_key)
                matched=[(context['page'],src) for src in context.get('source_item_ids',[])
                         if (context['page'],src) in entry_map and entry_map[(context['page'],src)]['text']==context['text']]
                moved=[k for k in matched if k in moves and moves[k][0]==tid]
                if moved:
                    for k in moved:
                        emit(source_marker(*k)+'\n\n'+_text(context['text']),source_id=k[1],page=k[0],disposition='linked_note_at_table',context_id=context['id'])
                        represented.add(k[1])
                elif matched:
                    k=matched[0]
                    emit(f'> {_text(context["kind"])}: [source text on PDF page {k[0]}](#{_anchor(str(k[0])+k[1])}) — {_text(context["association_status"])} association; retained at its source position.',context_id=context['id'],page=context['page'],disposition='context_cross_reference')
                else:
                    emit(f'> Supplemental {_text(context["kind"])} · PDF page {context["page"]} · {_text(context["association_status"])} association\n>\n> '+_text(context['text']).replace('\n','\n> '),context_id=context['id'],page=context['page'],disposition='supplemental_context',source_item_ids=context.get('source_item_ids',[]),provenance=context['provenance'])
            if bundle['logical_table_id'] not in printed_bundles:
                printed_bundles.add(bundle['logical_table_id'])
                for issue in bundle['issues']:
                    emit(f'> Conversion note [{_text(issue["id"])}; {_text(issue["status"])}]: {_text(issue["description"])}')
    # Keep body items with absent/unusable provenance instead of silently losing them.
    missing=[item for sid,item in source_items.items() if sid not in represented]
    if missing:
        emit('## Parsed content without a represented page location')
        for item in missing:
            if item.self_ref.startswith('#/tables/'):
                raise ValueError('Selected table has no source-page placement')
            ordinary(None,{'id':item.self_ref,'kind':str(item.label.value),'text':getattr(item,'text','')})
            coverage['warnings'].append('Source item without page placement: '+item.self_ref)
    coverage['unrepresented_items']=sorted(set(source_items)-represented)
    if coverage['unrepresented_items'] or set(coverage['fragments'])!=expected:raise ValueError('Incomplete assembled-document coverage')
    return ''.join(parts),coverage


def _preview(markdown_text):
    import markdown
    content=markdown.markdown(markdown_text,extensions=['tables','sane_lists'])
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>Full parsed paper</title><style>body{font:16px/1.65 system-ui;max-width:1200px;margin:35px auto;padding:0 24px;color:#21372e}h1{line-height:1.25}table{border-collapse:collapse;width:100%;font-size:14px;display:block;overflow:auto}td,th{border:1px solid #bdcec4;padding:8px;text-align:left}th{background:#e8f0eb}blockquote{background:#f5f7f5;border-left:3px solid #a3b9ac;margin:16px 0;padding:4px 16px}img{max-width:100%}hr{margin:35px 0}a{color:#086b55}</style><nav><a href="report.html">Comparison report</a> · <a href="document.md">Assembled Markdown</a> · <a href="document.raw.md">Raw Markdown</a></nav>'''+content+'</html>'


def export_full_document(document, payload, report_dir):
    start=time.perf_counter();report_dir=Path(report_dir);report_dir.mkdir(parents=True,exist_ok=True)
    identity={'version':VERSION,'doc_id':payload['doc_id'],'parse_id':payload['parse_id'],
              'document_hash':digest(document.export_to_dict()),'pages_hash':digest(payload['pages']),
              'bundle_hash':digest(payload.get('evidence_bundles',[])),
              'code_hash':file_hash(Path(__file__)),
              'table_sanitizer_hash':file_hash(Path(__file__).with_name('review_report.py')),
              'markdown_version':importlib.metadata.version('Markdown')}
    for page in payload['pages']:
        for item in page['items']:
            if item.get('image') and not (report_dir/_image_path(item['image'])).is_file():raise ValueError('Missing exported figure: '+item['image'])
    key=digest(identity);manifest_path=report_dir/'document.manifest.json'
    try:
        old=json.loads(manifest_path.read_text())
        if old['identity']==identity and set(old['artifacts'])==set(FILES) and all(file_hash(report_dir/name)==value for name,value in old['artifacts'].items()):
            return {'cache_hit':True,'identity':key,'version':VERSION,'paths':dict(markdown='document.md',raw='document.raw.md',preview='document.html',manifest='document.manifest.json'),'coverage':old['coverage'],'duration_s':time.perf_counter()-start}
    except (OSError,ValueError,KeyError,TypeError):pass
    text,coverage=assemble_document(document,payload)
    raw=document.export_to_markdown(page_break_placeholder='\n\n<!-- PDF page break -->\n\n')
    for name,value in zip(FILES,[text,raw,_preview(text)]):atomic_text(report_dir/name,value)
    atomic_json(manifest_path,{'identity':identity,'identity_hash':key,'coverage':coverage,
                'artifacts':{name:file_hash(report_dir/name) for name in FILES}})
    return {'cache_hit':False,'identity':key,'version':VERSION,'paths':dict(markdown='document.md',raw='document.raw.md',preview='document.html',manifest='document.manifest.json'),'coverage':coverage,'duration_s':time.perf_counter()-start}
