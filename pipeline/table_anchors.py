"""Experimental source-geometry table candidates; never amend canonical cells.

All associations are provisional. Unsupported layouts retain their source words
without inventing a grid. The cached result is independent of parsing/OCR.
"""
from collections import Counter
import hashlib
import html
import importlib.metadata
import json
import re
from statistics import median
import time

from pipeline.storage import atomic_json, file_hash

VERSION = '2'
WARNING = ('Experimental geometry candidate, not approved extraction. Rules and anchors propose '
           'relationships; original Docling cells and human decisions are unchanged. '
           'Source glyph errors are preserved. Column-header ancestry is not validated.')


def _groups(values, tolerance=2):
    groups = []
    for value in sorted(values):
        if not groups or value - median(groups[-1]) > tolerance:
            groups.append([value])
        else:
            groups[-1].append(value)
    return [median(g) for g in groups]


def _lines(words):
    lines = []
    for w in sorted(words, key=lambda w: (w['bbox'][1], w['bbox'][0])):
        target = next((line for line in reversed(lines[-3:])
                       if abs(median(x['bbox'][1] for x in line) - w['bbox'][1]) <= 3), None)
        if target is None:
            lines.append([w])
        else:
            target.append(w)
    return [sorted(line, key=lambda w: w['bbox'][0]) for line in lines]


def _text(words):
    return '\n'.join(' '.join(w['text'] for w in line) for line in _lines(words))


def _box(words):
    return [min(w['bbox'][0] for w in words), min(w['bbox'][1] for w in words),
            max(w['bbox'][2] for w in words), max(w['bbox'][3] for w in words)]


def _cell(words, col, row, span=1, role='cell'):
    return {'column': col, 'row': row, 'row_span': span, 'role': role,
            'text': _text(words), 'word_ids': [w['id'] for w in words],
            'bbox': _box(words) if words else None}


def _columns(words, edges, cells, count, box):
    # Adjacent rule segments repeat true column endpoints in otherwise borderless tables.
    endpoints = []
    for e in edges:
        if e['end'] - e['start'] > 25:
            endpoints += [e['start'], e['end']]
    clusters = _groups(endpoints, 2)
    strong = [x for x in clusters if sum(abs(v-x) <= 2 for v in endpoints) >= 3]
    if len(strong) == count + 1 and abs(strong[0]-box[0]) < 12 and abs(strong[-1]-box[2]) < 15:
        return strong, 'Repeated endpoints of source horizontal-rule segments'
    # Existing column geometry is a hypothesis only; do not reuse its row assignments.
    starts, ends = [], []
    for col in range(count):
        group = [c for c in cells if c.get('bbox') and c.get('col_span') == 1
                 and c['start_col_offset_idx'] == col]
        if not group:
            return None, 'Insufficient independent column evidence'
        starts.append(median(c['bbox']['l'] for c in group))
        ends.append(median(c['bbox']['r'] for c in group))
    if any(b-a < 15 for a,b in zip(starts, starts[1:])):
        return None, 'Ambiguous or overlapping column hints'
    cuts = [box[0]]
    for i in range(1,count):
        # Use native word extents to avoid cutting the last word of a label.
        gap_end = max((w['bbox'][2] for w in words
                       if starts[i-1]-4 <= w['bbox'][0] < starts[i]-4
                       and w['bbox'][2] <= starts[i]-1), default=ends[i-1])
        if gap_end >= starts[i]:
            return None, 'No clear column gutter'
        cuts.append((gap_end+starts[i])/2)
    cuts.append(box[2])
    return cuts, 'Docling column hints checked against native word gutters; provisional'


def _build(words, edges, cells, count, box):
    diagnostics = []
    columns, reason = _columns(words, edges, cells, count, box)
    if columns is None or count > 6:
        return [], [], [], [], [reason if columns is None else 'Complex multi-level headers deferred'], words
    colwords = [[w for w in words if columns[c] <= (w['bbox'][0]+w['bbox'][2])/2 < columns[c+1]] for c in range(count)]
    lin = [_lines(ws) for ws in colwords]
    rules = _groups([e['position'] for e in edges], 2)
    mode, starts, anchor_col = None, [], 0
    # Numbered labels in a non-leading column establish session rows; a sparse
    # leading paragraph is a spanning-theme candidate, not its nearest row label.
    if count >= 3:
        numbered = [line for line in lin[1] if re.fullmatch(r'\d+[.)]',line[0]['text'])]
        numbers = [int(re.match(r'\d+',line[0]['text'])[0]) for line in numbered]
        if len(numbers) >= 2 and numbers == list(range(numbers[0], numbers[0]+len(numbers))):
            mode, starts, anchor_col = 'numbered_rows', numbered, 1
    if mode is None and count >= 3:
        labels = [' '.join(w['text'] for w in line) for line in lin[1]]
        repeated = {s for s,n in Counter(labels).items() if n >= 2 and re.search('[A-Za-z]{3}',s)
                    and not re.search(r'\d',s)}
        chosen = [line for line,s in zip(lin[1],labels) if s in repeated]
        if 2 <= len(repeated) <= 3 and len(chosen) >= 4:
            mode, starts, anchor_col = 'group_subrows', chosen, 1
    if mode is None and count == 2:
        # Partial rules count only when a fresh left label begins just below them.
        anchors = []
        for y in rules:
            nearby = [line for line in lin[0] if 0 <= min(w['bbox'][1] for w in line)-y <= 7]
            long_right = [w for w in colwords[1] if y < w['bbox'][1] < min([r for r in rules if r>y+3],default=box[3])]
            if nearby and len(long_right) > 12:
                anchors.append((y,nearby[0]))
        if len(anchors) >= 2:
            mode, starts = 'ruled_blocks', [a[1] for a in anchors]
    if mode is None and count >= 3:
        # Numeric rows require a label aligned with data in at least two columns.
        matches=[]
        for line in lin[0]:
            y=min(w['bbox'][1] for w in line)
            nearby=[[w for w in ws if abs(w['bbox'][1]-y)<3] for ws in colwords[1:]]
            data_cols=sum(bool(ws) and any(re.search(r'\d',w['text']) for w in ws)
                          and not any(re.search('[A-Za-z]',w['text']) for w in ws) for ws in nearby)
            if data_cols >= 2:
                matches.append(line)
        if len(matches)>=5:
            first=min(w['bbox'][1] for w in matches[0])
            mode, starts = 'aligned_numeric_rows', []
            previous=None
            for line in lin[0]:
                y=min(w['bbox'][1] for w in line)
                if y<first-1:continue
                bold=all(any('bold' in f.lower() for f in w['fonts']) for w in line)
                if line in matches or bold:
                    starts.append(line)
                elif previous and y-max(w['bbox'][3] for w in previous) <= median(w['size'] for w in line):
                    pass  # Wrapped label or subscript, retained in its existing row.
                else:
                    return [], [], [], columns, ['Unresolved label-only row or shared statistic; candidate withheld'], words
                previous=line
    if mode is None:
        return [], [], [], columns, ['No supported anchor pattern; source content retained without inferred cells'], words
    starts=sorted(starts,key=lambda line:min(w['bbox'][1] for w in line))
    tops=[min(w['bbox'][1] for w in line) for line in starts]
    # Starts are immediately above the anchor line, never midpoints between tall blocks.
    cuts=[]
    for y in tops:
        before=[r for r in rules if 0 <= y-r <= 8]
        cuts.append(max(before) if before else y-2.5)
    def covers_table(y):
        intervals=sorted((e['start'],e['end']) for e in edges if abs(e['position']-y)<2)
        covered=0;end=box[0]
        for a,b in intervals:
            covered+=max(0,b-max(a,end));end=max(end,b)
        return covered >= .8*(columns[-1]-columns[0])
    bottom=min([r for r in rules if r>max(w['bbox'][3] for w in starts[-1])+1 and covers_table(r)],default=box[3])
    cuts.append(bottom)
    body=[w for w in words if cuts[0] <= (w['bbox'][1]+w['bbox'][3])/2 < cuts[-1]]
    spans=[]
    if mode=='numbered_rows':
        theme=[w for w in colwords[0] if w in body]
        paragraphs=[]
        for line in _lines(theme):
            if not paragraphs or min(w['bbox'][1] for w in line)-max(w['bbox'][3] for w in paragraphs[-1])>8:
                paragraphs.append(list(line))
            else:
                paragraphs[-1].extend(line)
        if len(paragraphs)==1 and len(starts)>=2:
            spans=[(0,0,len(starts),theme)]
            diagnostics.append('Single theme paragraph spanning numbered rows is an inference; confirm against source. Continuation headers are not imported.')
        else:
            return [], [], [], columns, ['Multiple theme blocks; scope ambiguous, candidate withheld'], words
    if mode=='group_subrows':
        left_lines=_lines([w for w in colwords[0] if w in body])
        if not left_lines:
            return [], [], [], columns, ['Group rows found but parent measure labels missing'], words
        left_edge=min(w['bbox'][0] for line in left_lines for w in line)
        parents=[line for line in left_lines if abs(line[0]['bbox'][0]-left_edge)<=3]
        parent_rows=[]
        for line in parents:
            y=min(w['bbox'][1] for w in line)
            row=min(range(len(tops)), key=lambda i:abs(tops[i]-y))
            if abs(tops[row]-y)>12 or row in parent_rows:
                return [], [], [], columns, ['Parent label cannot be associated unambiguously with a group start'], words
            parent_rows.append(row)
        if not parent_rows or parent_rows[0]!=0:
            return [], [], [], columns, ['Missing initial parent label'], words
        # Repeated groups must recur in the same order inside every parent.
        groups=[' '.join(w['text'] for w in line) for line in starts]
        blocks=list(zip(parent_rows,parent_rows[1:]+[len(starts)]))
        patterns=[groups[a:b] for a,b in blocks]
        if any(p!=patterns[0] for p in patterns) or len(patterns[0])<2:
            return [], [], [], columns, ['Inconsistent group sequences; no automatic parent spans'], words
        reference_cols={c['start_col_offset_idx'] for c in cells if c.get('column_header') and re.search(r'reference\s+range',c['text'],re.I)}
        for a,b in blocks:
            for col in {0,*reference_cols}:
                ws=[w for w in colwords[col] if w in body and cuts[a] <= (w['bbox'][1]+w['bbox'][3])/2 < cuts[b]]
                spans.append((col,a,b-a,ws))
        diagnostics.append('Repeated group order proposes parent spans. Reference-range spans use the source header; all other blanks remain blank.')
    rows=[];used=set();boundaries=[];anchors=[]
    for i,line in enumerate(starts):
        anchors.append({'bbox':_box(line),'text':_text(line),'role':mode+' anchor'})
        row={'index':i,'top':cuts[i],'bottom':cuts[i+1],'cells':[]}
        for col in range(count):
            span=next((s for s in spans if s[0]==col and s[1]<=i<s[1]+s[2]),None)
            if span and span[1]!=i:
                continue
            ws=span[3] if span else [w for w in colwords[col] if w in body and cuts[i] <= (w['bbox'][1]+w['bbox'][3])/2 < cuts[i+1]]
            role='inferred_shared_label' if span else 'cell'
            row['cells'].append(_cell(ws,col,i,span[2] if span else 1,role))
            used.update(w['id'] for w in ws)
        rows.append(row)
        boundaries.append({'axis':'horizontal','position':cuts[i],'start':columns[0],'end':columns[-1],
                           'reason':f'Proposed row start: {mode}; source partial rules remain separate'})
    for x in columns:
        boundaries.append({'axis':'vertical','position':x,'start':cuts[0],'end':cuts[-1],'reason':reason})
    diagnostics += [f'Pattern: {mode}. {reason}',
                    'Bold/font changes retained as supporting cues; no font name is treated as a guaranteed section label.',
                    'Headers and other out-of-grid words are retained separately, not silently assigned to data rows.']
    context=[w for w in words if w['id'] not in used]
    return rows,boundaries,anchors,columns,diagnostics,context


def _render(excerpts):
    parts=[]
    for ex in excerpts:
        parts.append(f"<p>PDF page {ex['page']} · experimental candidate</p>")
        if ex.get('context_text'):
            parts.append('<p>Unassigned source context / headers: '+html.escape(ex['context_text']).replace('\n','<br>')+'</p>')
        if not ex['rows']:
            continue
        parts.append('<table><tbody>')
        for row in ex['rows']:
            parts.append('<tr>')
            for cell in row['cells']:
                parts.append(f'<td rowspan="{cell["row_span"]}">'+html.escape(cell['text']).replace('\n','<br>')+'</td>')
            parts.append('</tr>')
        parts.append('</tbody></table>')
    return ''.join(parts)


def _extract(source, requests):
    import pdfplumber
    results={}
    with pdfplumber.open(source) as pdf:
        for tid,req in requests.items():
            excerpts=[];diagnostics=[]
            for region in req['regions']:
                page=pdf.pages[region['page']-1];box=region['bbox']
                if abs(page.width-region['size'][0])>1 or abs(page.height-region['size'][1])>1:
                    diagnostics.append('Page coordinate mismatch; candidate withheld');continue
                crop=page.crop(tuple(box));words=[]
                for i,w in enumerate(crop.extract_words(x_tolerance_ratio=.15,return_chars=True)):
                    words.append({'id':f'{tid}:p{region["page"]}:w{i}','text':w['text'],
                                  'bbox':[w['x0'],w['top'],w['x1'],w['bottom']],
                                  'fonts':sorted({c['fontname'] for c in w['chars']}),
                                  'size':median(c['size'] for c in w['chars'])})
                edges=[{'axis':'horizontal','position':e['top'],'start':e['x0'],'end':e['x1'],
                        'reason':'Observed PDF rule (length preserved)'} for e in crop.edges
                       if abs(e['top']-e['bottom'])<1 and e['x1']-e['x0']>20]
                rows,bounds,anchors,cols,notes,context=_build(words,edges,req['cells'],req['cols'],box) if words else ([],[],[],[],['No native text; image-only tables deferred'],[])
                ids=[wid for r in rows for c in r['cells'] for wid in c['word_ids']]+[w['id'] for w in context]
                exact=len(ids)==len(words) and len(set(ids))==len(ids) and set(ids)=={w['id'] for w in words}
                if not exact:
                    rows,bounds,anchors=[],[],[];context=words
                    notes.append('Assignment integrity failed; all inferred cells withheld')
                if any('¼' in w['text'] or '\ufffd' in w['text'] for w in words):
                    notes.append('Possible source font-decoding error preserved; compare glyphs with image')
                excerpts.append({'page':region['page'],'page_size':[page.width,page.height],
                    'bbox':box,'words':words,'rows':rows,'columns':cols,
                    'boundaries':edges+bounds,'anchors':anchors,'context_words':context,
                    'context_text':_text(context),'diagnostics':notes,
                    'integrity':{'source_words':len(words),'assigned_once':exact}})
                diagnostics.extend(notes)
            status='candidate' if excerpts and all(e['rows'] for e in excerpts) else ('unresolved' if any(e['words'] for e in excerpts) else 'unavailable')
            results[tid]={'version':VERSION,'status':status,'warning':WARNING,'excerpts':excerpts,
                          'diagnostics':list(dict.fromkeys(diagnostics)),
                          'integrity':{'all_words_accounted_for':all(e['integrity']['assigned_once'] for e in excerpts)},
                          'html':_render(excerpts)}
    return results


def anchor_candidates(source, document, cache_root):
    start=time.perf_counter();requests={}
    for table in document.tables:
        tid=table.self_ref.removeprefix('#/').replace('/','-');regions=[]
        for p in table.prov:
            size=document.pages[p.page_no].size
            b=p.bbox.to_top_left_origin(page_height=size.height)
            regions.append({'page':p.page_no,'size':[size.width,size.height],
                            'bbox':[max(0,b.l-2),max(0,b.t-2),min(size.width,b.r+2),min(size.height,b.b+2)]})
        cells=[]
        for c in table.data.table_cells:
            value=c.model_dump(mode='json')
            if c.bbox and table.prov:
                value['bbox']=c.bbox.to_top_left_origin(page_height=document.pages[table.prov[0].page_no].size.height).model_dump(mode='json')
            cells.append(value)
        requests[tid]={'regions':regions,'cols':table.data.num_cols,'cells':cells}
    identity={'version':VERSION,'doc_id':file_hash(source),'requests':requests,
              'dependencies':{n:importlib.metadata.version(n) for n in ['pdfplumber','pdfminer.six']}}
    key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    directory=cache_root/identity['doc_id']/key;artifact=directory/'candidates.json';manifest=directory/'manifest.json'
    reason='missing_entry'
    try:
        m=json.loads(manifest.read_text())
        if m['identity']!=identity or m['checksum']!=file_hash(artifact):raise ValueError('identity/checksum mismatch')
        result=json.loads(artifact.read_text())
        if set(result)!=set(requests):raise ValueError('table identities mismatch')
        return result,{'hit':True,'key':key,'reason':'verified_anchor_candidate','duration_s':time.perf_counter()-start}
    except (OSError,ValueError,KeyError,TypeError) as exc:
        if manifest.exists():reason=f'invalid_entry: {exc}'
    result=_extract(source,requests)
    atomic_json(artifact,result);atomic_json(manifest,{'identity':identity,'checksum':file_hash(artifact)})
    return result,{'hit':False,'key':key,'reason':reason,'duration_s':time.perf_counter()-start}
