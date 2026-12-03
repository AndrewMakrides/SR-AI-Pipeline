"""A plain summary page for the review team: cost, time and failure rate of the papers in the master workbook.

    .venv/bin/python scripts/team_summary.py            # writes Output/dashboard/team_summary.html

It covers only the new-paper batches in the master workbook's list (Output/deliveries/master/
included-batches.json) and counts each paper once, by its best result. A paper the pipeline set aside
at preparation counts as not processed unless another copy of it was extracted later (same PDF bytes, or
the DOI its filename names). Costs are the pipeline's per-call estimates (catalog rates, not invoices),
including calls for runs that stopped and were rerun. Offline; reads saved records only.
"""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "Output/dashboard/team_summary.html"

_SPEC = importlib.util.spec_from_file_location("batch_dashboard", ROOT / "scripts/batch_dashboard.py")
dashboard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dashboard)

# A partial paper with at least this share of its fields filled reads as nearly complete.
NEARLY_COMPLETE = 0.75
OUTCOMES = ("Complete", "Nearly complete", "Incomplete", "Not processed")
STAGE_REASON = {"parse": "The PDF could not be read into checked text (locked, damaged or unusual layout).",
                "routing": "Too long for the passage-selection step (a very long manuscript or report).",
                "duplicate": "A repeat download of a paper already processed."}


def _count(value):
    return len(value) if isinstance(value, (list, tuple, set, dict)) else int(value or 0)


def _doi(record):
    from pipeline.study_identity import clean_doi
    for source in (record.get("values") or {}, record.get("identity") or {}):
        doi = clean_doi(source.get("doi"))
        if doi:
            return doi
    return None


def collect(root=ROOT):
    from pipeline.source_checks import _filename_doi
    root = Path(root)
    included = json.loads((root / "Output/deliveries/master/included-batches.json").read_text())["batches"]
    best, cost, stops, set_aside, models = {}, 0.0, 0, [], []
    for name in included:
        directory = root / "Output/batches" / name
        protocol = json.loads((directory / "protocol.json").read_text())
        set_aside += [dict(item, batch=name) for item in protocol.get("not_prepared") or []]
        if protocol.get("backup") == "custom":
            model = (protocol.get("extraction_route") or {}).get("model") or "custom route"
        elif protocol.get("backup") == "qwen":
            model = "Qwen 3.8 Flash"
        else:
            model = "DeepSeek V4.1 Flash"
        models += [] if model in models else [model]
        for path in sorted((directory / "records").glob("*.json")):
            record = json.loads(path.read_text())
            cost += (record.get("cost") or {}).get("known_cost_usd") or 0.0
            status = record.get("status")
            if status not in ("extracted", "partial"):
                stops += 1
                continue
            filled, expected = _count(record.get("available_model_fields")), _count(record.get("expected_model_fields"))
            paper = {"paper": record.get("paper"), "batch": name, "status": status, "filled": filled, "expected": expected,
                     "seconds": round(((record.get("timing") or {}).get("end_to_end_s")) or 0), "doi": _doi(record),
                     "inclusion": (record.get("eligibility") or {}).get("value")}
            current = best.get(record["doc_id"])
            if not current or (current["status"] == "extracted", current["filled"]) < (status == "extracted", filled):
                best[record["doc_id"]] = paper
    papers = list(best.values())
    dois = {p["doi"] for p in papers if p["doi"]}
    outstanding = {}
    for item in set_aside:
        named = _filename_doi(item["paper"])
        if item["doc_id"] in best or (named and named.lower() in dois):
            continue
        outstanding.setdefault(item["doc_id"], {"paper": item["paper"], "batch": item["batch"], "stage": item["stage"],
                                                "reason": STAGE_REASON.get(item["stage"], item["stage"])})
    for paper in papers:
        share = paper["filled"] / paper["expected"] if paper["expected"] else 1
        paper["outcome"] = ("Complete" if paper["status"] == "extracted"
                            else "Nearly complete" if share >= NEARLY_COMPLETE else "Incomplete")
    batches = [b for b in dashboard.collect(root) if b["kind"] == "new"]
    by_batch = {}
    for paper in papers:
        by_batch.setdefault(paper["batch"], []).append(paper)
    rows = [{"name": b["name"], "date": b["date"], "in_master": len(by_batch.get(b["name"], [])),
             "cost": round(sum(s.get("cost", 0) for s in b["categories"].values()), 4),
             "median_s": round(statistics.median([p["seconds"] for p in by_batch.get(b["name"], [])] or [0])),
             "run_s": b["wall_seconds"]} for b in batches]
    return {"built": datetime.now().strftime("%Y-%m-%d %H:%M"), "cost": round(cost, 4), "stops": stops,
            "model": " and ".join(models), "papers": sorted(papers, key=lambda p: (OUTCOMES.index(p["outcome"]), p["filled"])),
            "outstanding": list(outstanding.values()), "batches": rows,
            "filled": sum(p["filled"] for p in papers), "expected": sum(p["expected"] for p in papers)}


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pipeline run summary · for the review team</title>
<style>
__STYLE__
.explain{color:var(--text-secondary);font-size:13.5px;max-width:78ch;margin:0 0 14px}
.explain p{margin:0 0 8px}.explain b{color:var(--text-primary);font-weight:600}
h3{font-size:13px;font-weight:600;margin:18px 0 6px}
td.wrap{white-space:normal;text-align:left;min-width:260px}
#problems th,#problems td{text-align:left}
@media print{.viz-root{padding:0;min-height:0}.card,tr{break-inside:avoid}.table-wrap{overflow:visible}th,td{white-space:normal}td.wrap{min-width:0}}
</style></head>
<body><div class="viz-root">
<header><div><h1>Pipeline run summary</h1><p class="sub" id="subtitle"></p></div></header>
<section class="tiles" id="tiles"></section>
<section class="card wide"><h2>What happened to each paper</h2><p class="sub" id="outcomeSub"></p>
  <div class="seg" id="outcomeBar" role="img"></div><div class="legend" id="outcomeLegend"></div>
  <div class="explain" style="margin-top:16px">
    <p><b>Complete</b>: every field the paper needed was answered. Blank-looking cells such as N/R mean the paper does not report it, not that the pipeline failed.</p>
    <p><b>Nearly complete</b>: a few fields stayed empty because one part of the extraction did not finish; the rest of the row is usable. The reviewer note in the workbook says which part.</p>
    <p><b>Incomplete</b>: most of the row is empty. These papers need a rerun before review; until then, treat the row as not extracted.</p>
    <p><b>Not processed</b>: the paper never reached the model, so there is no row and no charge. The reasons are listed below.</p>
  </div>
  <div id="problems"></div>
</section>
<section class="grid">
  <div class="card"><h2>Cost per batch</h2><p class="sub">Estimated USD per batch of papers</p><svg id="costChart" role="img" aria-label="Cost per batch"></svg>
    <div class="explain" style="margin-top:12px"><p>Costs are the pipeline's own estimates at the providers' listed prices, not invoices. They include every model call: reading the paper, the inclusion check and the passage-selection step, and the calls for runs that stopped and were restarted.</p></div></div>
  <div class="card"><h2>Time per paper</h2><p class="sub">Papers by time from start to a finished row</p><svg id="timeChart" role="img" aria-label="Time per paper"></svg>
    <div class="explain" style="margin-top:12px"><p>Papers run one at a time. A long time usually means the model provider was slow and the pipeline retried, not that the paper is harder.</p></div></div>
</section>
<section class="card"><h2>Batches</h2><p class="sub">The figures above, per batch</p><div class="table-wrap"><table id="table"></table></div></section>
<footer id="foot"></footer>
<div id="tip" role="tooltip"></div>
</div>
<script>
const DATA = __DATA__;
__HELPERS__
const COLORS = {"Complete": "--s1", "Nearly complete": "--s2", "Incomplete": "--s3", "Not processed": "--s4"};
const pct = (a, b) => (100 * a / b).toFixed(a === b || 100 * a / b >= 99.95 ? 0 : 1) + "%";
const cell = (row, v, cls) => { const c = row.insertCell(); c.textContent = v; if (cls) c.className = cls; return c; };

function counts() { const c = {}; for (const o of Object.keys(COLORS)) c[o] = 0; for (const p of DATA.papers) c[p.outcome]++; c["Not processed"] = DATA.outstanding.length; return c; }

function tiles() {
  const c = counts(), total = DATA.papers.length + DATA.outstanding.length, inMaster = DATA.papers.length;
  const secs = DATA.papers.map(p => p.seconds).filter(Boolean);
  const items = [["hero", "Papers in the master workbook", inMaster.toLocaleString(), `of ${total} papers sent to the pipeline (${pct(inMaster, total)})`],
    ["", "Fields filled", pct(DATA.filled, DATA.expected), `${DATA.filled.toLocaleString()} of ${DATA.expected.toLocaleString()} across those papers`],
    ["", "Total cost", usd(DATA.cost), "estimate, all model calls"],
    ["", "Cost per paper", usd(DATA.cost / inMaster), "per paper in the master"],
    ["", "Median time per paper", dur(median(secs)), "papers run one at a time"],
    ["", "Needing follow-up", String(c["Incomplete"] + c["Not processed"]), `${c["Incomplete"]} to rerun · ${c["Not processed"]} not processed`]];
  const box = $("#tiles"); box.replaceChildren();
  for (const [cls, l, v, n] of items) { const d = document.createElement("div"); d.className = "card tile " + cls;
    for (const [k, s] of [["label", l], ["value", v], ["note", n]]) { const x = document.createElement("div"); x.className = k; x.textContent = s; d.appendChild(x); } box.appendChild(d); }
}

function outcomes() {
  const c = counts(), total = Object.values(c).reduce((a, b) => a + b, 0);
  $("#outcomeSub").textContent = `${total} papers, each counted once by its best result`;
  const bar = $("#outcomeBar"), leg = $("#outcomeLegend"); bar.replaceChildren(); leg.replaceChildren();
  bar.setAttribute("aria-label", Object.entries(c).map(([k, v]) => `${k} ${v}`).join(", "));
  for (const [name, v] of Object.entries(c)) {
    const share = pct(v, total), d = document.createElement("div"); d.style.flex = String(v); d.style.background = `var(${COLORS[name]})`; d.tabIndex = 0;
    d.setAttribute("aria-label", `${name}: ${v} papers (${share})`);
    for (const ev of ["pointermove", "focus"]) d.addEventListener(ev, e => showTip(e, `${v} papers · ${share}`, name));
    for (const ev of ["pointerleave", "blur"]) d.addEventListener(ev, hideTip);
    if (v) bar.appendChild(d);
    const item = document.createElement("div"), key = document.createElement("span"), nm = document.createElement("span"), amt = document.createElement("span");
    key.className = "key"; key.style.background = `var(${COLORS[name]})`; nm.textContent = name + " "; amt.className = "amt"; amt.textContent = `${v} · ${share}`;
    item.append(key, nm, amt); leg.appendChild(item); }
}

function problems() {
  const box = $("#problems"); box.replaceChildren();
  const add = (title, head, rows) => { if (!rows.length) return; const h = document.createElement("h3"); h.textContent = title; box.appendChild(h);
    const wrap = document.createElement("div"); wrap.className = "table-wrap"; const t = document.createElement("table"); wrap.appendChild(t); box.appendChild(wrap);
    const hr = t.createTHead().insertRow(); head.forEach(x => { const th = document.createElement("th"); th.textContent = x; hr.appendChild(th); });
    const body = t.createTBody(); for (const r of rows) { const row = body.insertRow(); r.forEach((v, i) => cell(row, v, i === r.length - 1 ? "wrap" : "")); } };
  add("Incomplete papers (to be rerun)", ["Paper", "Batch", "Fields filled", "What happened"],
      DATA.papers.filter(p => p.outcome === "Incomplete").map(p => [p.paper.slice(0, 60), p.batch, `${p.filled} of ${p.expected}`, "Several parts of the extraction did not finish; a rerun fills the rest."]));
  add("Papers not processed", ["Paper", "Batch", "Step", "Why"],
      DATA.outstanding.map(o => [o.paper.slice(0, 60), o.batch, o.stage === "parse" ? "reading the PDF" : o.stage === "routing" ? "selecting passages" : o.stage, o.reason]));
}

function table() {
  const tbl = $("#table"); tbl.replaceChildren(); const head = tbl.createTHead().insertRow();
  ["Batch", "Date", "Papers in master", "Cost", "Per paper", "Median time per paper", "Run time"].forEach(h => { const th = document.createElement("th"); th.textContent = h; head.appendChild(th); });
  const body = tbl.createTBody();
  for (const b of DATA.batches) { const r = body.insertRow();
    [b.name, b.date, b.in_master, usd(b.cost), b.in_master ? usd(b.cost / b.in_master) : "—", b.median_s ? dur(b.median_s) : "—", b.run_s ? dur(b.run_s) : "—"].forEach(v => cell(r, v)); }
}

function render() {
  $("#subtitle").textContent = `New papers run through the extraction pipeline (${DATA.model}) for the master workbook`;
  tiles(); outcomes(); problems(); table();
  hbars($("#costChart"), DATA.batches.map(b => ({ name: b.name, v: b.cost, b })), (v, axis) => axis ? "$" + v.toFixed(v < 10 ? 1 : 0) : usd(v),
        r => `${r.name} · ${r.b.in_master} papers in the master`);
  histogram($("#timeChart"), DATA.papers.map(p => p.seconds).filter(Boolean));
  $("#foot").textContent = `Built ${DATA.built} from the saved batch records. ${DATA.stops ? DATA.stops + " run stop" + (DATA.stops > 1 ? "s were" : " was") + " restarted without losing papers; the cost of the stopped run is included. " : ""}Regenerate with .venv/bin/python scripts/team_summary.py`;
}
addEventListener("resize", () => { clearTimeout(window.__r); window.__r = setTimeout(render, 120); });
render();
</script></body></html>
"""


def build(out=OUT, root=ROOT):
    data = collect(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dashboard.render_page(PAGE, data))
    return out, data


if __name__ == "__main__":
    path, data = build()
    print(f"Team summary: {path.relative_to(ROOT)} · {len(data['papers'])} papers in the master, "
          f"{len(data['outstanding'])} not processed, ${data['cost']:.2f}")
