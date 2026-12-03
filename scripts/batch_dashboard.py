"""An HTML dashboard of the batch runs: cost, time, tokens and calls (offline; reads saved records).

    .venv/bin/python scripts/batch_dashboard.py            # writes Output/dashboard/batch_dashboard.html

New-paper runs are the batches in the master workbook's list (Output/deliveries/master/
included-batches.json); every other batch under Output/batches is a test run.
Costs are the per-call estimates the pipeline recorded (catalog rates, not invoices).
"""
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "Output/dashboard/batch_dashboard.html"


def _usage(attempt):
    usage = attempt.get("usage") or {}
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
    reasoning = (usage.get("output_tokens_details") or {}).get("reasoning_tokens") or 0
    return usage.get("input_tokens") or 0, cached, usage.get("output_tokens") or 0, reasoning


def _cost(attempt):
    return ((attempt.get("cost_estimate") or {}).get("known_cost_usd")) or 0.0


def _spans(log):
    """Wall time of each invocation: batch_started to delivered (or the last event)."""
    total, start, last = 0.0, None, None
    for line in log.read_text().splitlines() if log.exists() else []:
        try:
            event = json.loads(line)
            when = datetime.fromisoformat(event["utc"])
        except (ValueError, KeyError):
            continue
        if event.get("event") == "batch_started":
            if start and last:
                total += (last - start).total_seconds()
            start = when
        last = when
        if event.get("event") == "delivered" and start:
            total += (when - start).total_seconds()
            start = None
    if start and last:
        total += (last - start).total_seconds()
    return total


def batch_summary(directory, *, kind):
    """One batch's figures from its protocol, records and log."""
    directory = Path(directory)
    protocol = json.loads((directory / "protocol.json").read_text())
    statuses, categories, models = Counter(), defaultdict(lambda: defaultdict(float)), Counter()
    paper_seconds, calls, retries, unpriced = [], 0, 0, 0
    for path in sorted((directory / "records").glob("*.json")):
        record = json.loads(path.read_text())
        statuses[record.get("status") or "unknown"] += 1
        attempts = record.get("attempts") or {}
        groups = [(a.get("category") or "unknown", a) for a in attempts.get("extraction") or []]
        groups += [("inclusion check", a) for a in attempts.get("eligibility") or []]
        groups += [("Jev routing", a) for a in attempts.get("routing") or []]
        per_category = Counter()
        for category, attempt in groups:
            stat = categories[category]
            stat["calls"] += 1
            stat["cost"] += _cost(attempt)
            estimate = attempt.get("cost_estimate") or {}
            if attempt.get("status") in ("received", "completed") and not estimate.get("complete"):
                unpriced += 1
            stat["seconds"] += attempt.get("duration_s") or 0.0
            if category == "Jev routing":
                stat["jev_input"] += ((attempt.get("cost_estimate") or {}).get("components") or {}).get("input", {}).get("tokens", 0)
            else:
                total_in, cached, total_out, reasoning = _usage(attempt)
                for key, value in (("input", total_in), ("cached", cached), ("output", total_out), ("reasoning", reasoning)):
                    stat[key] += value
                if attempt.get("returned_model"):
                    models[attempt["returned_model"]] += 1
            per_category[category] += 1
        calls += sum(per_category.values())
        retries += sum(n - 1 for c, n in per_category.items() if c != "Jev routing" and n > 1)
        seconds = (record.get("timing") or {}).get("end_to_end_s")
        if seconds:
            paper_seconds.append(round(seconds, 1))
    created = protocol.get("created_utc", "")[:10]
    # Papers a run started (one record each); a targeted run (--only) prepares more than it runs.
    return {"name": directory.name, "kind": kind, "date": created, "papers": sum(statuses.values()), "unpriced": unpriced,
            "statuses": dict(statuses), "model": models.most_common(1)[0][0] if models else (protocol.get("settings") or {}).get("model"),
            "calls": calls, "retries": retries, "wall_seconds": round(_spans(directory / "batch.jsonl")),
            "paper_seconds": paper_seconds,
            "categories": {c: {k: round(v, 5) if k == "cost" else round(v) for k, v in stat.items()} for c, stat in categories.items()}}


def collect(root=ROOT):
    included_path = root / "Output/deliveries/master/included-batches.json"
    new = set(json.loads(included_path.read_text())["batches"]) if included_path.exists() else set()
    batches = []
    for directory in sorted((root / "Output/batches").glob("*/")):
        if (directory / "protocol.json").exists() and any((directory / "records").glob("*.json")):
            batches.append(batch_summary(directory, kind="new" if directory.name in new else "test"))
    return sorted(batches, key=lambda b: (b["date"], b["name"]))


STYLE = r""".viz-root{color-scheme:light;--surface-0:#f5f5f3;--surface-1:#fcfcfb;--grid:#e6e5e1;--text-primary:#0b0b0b;--text-secondary:#52514e;--text-muted:#7a7974;
  --s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100;--hover:rgba(0,0,0,.04)}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--surface-0:#121211;--surface-1:#1a1a19;--grid:#2c2c2a;
  --text-primary:#f0efec;--text-secondary:#c3c2b7;--text-muted:#8f8e86;--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500;--hover:rgba(255,255,255,.05)}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--surface-0:#121211;--surface-1:#1a1a19;--grid:#2c2c2a;--text-primary:#f0efec;--text-secondary:#c3c2b7;
  --text-muted:#8f8e86;--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500;--hover:rgba(255,255,255,.05)}
*{box-sizing:border-box}body{margin:0}
.viz-root{min-height:100vh;background:var(--surface-0);color:var(--text-primary);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,system-ui,sans-serif;padding:40px clamp(16px,4vw,56px)}
header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:24px}
h1{font-size:22px;font-weight:600;margin:0}.sub{color:var(--text-secondary);margin:4px 0 0}
.filters{display:flex;gap:4px;background:var(--surface-1);border:1px solid var(--grid);border-radius:10px;padding:3px}
.filters button{font:inherit;border:0;background:none;color:var(--text-secondary);padding:6px 14px;border-radius:7px;cursor:pointer}
.filters button[aria-pressed="true"]{background:var(--surface-0);color:var(--text-primary);font-weight:600}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:12px}
.card{background:var(--surface-1);border:1px solid var(--grid);border-radius:12px;padding:18px 20px}
.tile .label{color:var(--text-secondary);font-size:13px}.tile .value{font-size:26px;font-weight:600;margin-top:4px}
.tile .note{color:var(--text-muted);font-size:12px;margin-top:2px}
.tile.hero{grid-column:span 2}.tile.hero .value{font-size:48px;line-height:1.1}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:12px;margin-bottom:12px;align-items:start}
.wide{margin-bottom:12px}
h2{font-size:14px;font-weight:600;margin:0}.card .sub{font-size:12.5px;margin-bottom:14px}
svg{display:block;width:100%;overflow:visible}svg text{fill:var(--text-secondary);font-size:11.5px;font-variant-numeric:tabular-nums}
.gridline{stroke:var(--grid);stroke-width:1}.bar{fill:var(--s1)}.bar.hl{fill:var(--s1);opacity:.75}.hit{fill:transparent;cursor:default}
.seg{display:flex;gap:2px;height:28px;margin:6px 0 16px}.seg div{border-radius:4px;min-width:0}
.legend{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px 16px;font-size:13px}
.legend .key{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:8px;vertical-align:-1px}
.legend .amt{color:var(--text-secondary);font-variant-numeric:tabular-nums}
table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:8px 7px;border-bottom:1px solid var(--grid);white-space:nowrap}th{color:var(--text-secondary);font-weight:500}
th:first-child,td:first-child{text-align:left}tbody tr:hover{background:var(--hover)}.tag{color:var(--text-muted);font-size:12px}
.table-wrap{overflow-x:auto}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--grid);border-radius:8px;padding:8px 10px;font-size:12.5px;
  box-shadow:0 4px 16px rgba(0,0,0,.08);display:none;z-index:5;max-width:280px}#tip b{display:block;font-size:14px;font-variant-numeric:tabular-nums}
#tip span{color:var(--text-secondary)}footer{color:var(--text-muted);font-size:12px;margin-top:20px}
"""

# Shared with scripts/team_summary.py: formatting, tooltip, horizontal bars and the time histogram.
HELPERS = r"""const $ = s => document.querySelector(s), NS = "http://www.w3.org/2000/svg";
const usd = v => v >= 100 ? "$" + Math.round(v).toLocaleString() : v >= 1 ? "$" + v.toFixed(2) : "$" + v.toFixed(3);
const compact = v => v >= 1e9 ? (v / 1e9).toFixed(1) + "B" : v >= 1e6 ? (v / 1e6).toFixed(1) + "M" : v >= 1e4 ? (v / 1e3).toFixed(0) + "K" : Math.round(v).toLocaleString();
const dur = s => s >= 3600 ? (s / 3600).toFixed(1) + " h" : s >= 100 ? Math.round(s / 60) + " min" : Math.round(s) + " s";
const median = a => { if (!a.length) return 0; const b = [...a].sort((x, y) => x - y), m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; };
const el = (tag, attrs = {}, parent) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (parent) parent.appendChild(n); return n; };
const txt = (parent, x, y, s, anchor = "start", extra = {}) => { const t = el("text", { x, y, "text-anchor": anchor, ...extra }, parent); t.textContent = s; return t; };
const tip = $("#tip");
function showTip(e, value, label) { tip.replaceChildren(); const b = document.createElement("b"); b.textContent = value; const s = document.createElement("span"); s.textContent = label; tip.append(b, s);
  tip.style.display = "block"; const r = tip.getBoundingClientRect(); const x = e.clientX ?? e.target.getBoundingClientRect().right, y = e.clientY ?? e.target.getBoundingClientRect().top;
  tip.style.left = Math.min(x + 14, innerWidth - r.width - 8) + "px"; tip.style.top = Math.max(8, y - r.height - 10) + "px"; }
const hideTip = () => tip.style.display = "none";
function hover(node, mark, value, label) { node.setAttribute("tabindex", "0"); node.setAttribute("aria-label", label + ": " + value);
  const on = e => { mark.classList.add("hl"); showTip(e, value, label); }, off = () => { mark.classList.remove("hl"); hideTip(); };
  node.addEventListener("pointermove", on); node.addEventListener("focus", on); node.addEventListener("pointerleave", off); node.addEventListener("blur", off); }
const ticks = (max, n = 4) => { const step = Math.pow(10, Math.floor(Math.log10(max / n))); const nice = [1, 2, 2.5, 5, 10].map(m => m * step).find(s => max / s <= n) || step * 10; const out = []; for (let v = 0; v <= max + 1e-9; v += nice) out.push(v); if (out[out.length - 1] < max) out.push(out[out.length - 1] + nice); return out; };
function sum(batches, f) { return batches.reduce((a, b) => a + f(b), 0); }
function catTotals(batches) { const t = {}; for (const b of batches) for (const [c, s] of Object.entries(b.categories)) { const x = t[c] ??= { cost: 0, calls: 0, input: 0, cached: 0, output: 0, reasoning: 0, jev_input: 0, seconds: 0 }; for (const k in x) x[k] += s[k] || 0; } return t; }
const label = c => c === "Jev routing" || c === "inclusion check" ? c[0].toUpperCase() + c.slice(1) : c.replaceAll("_", " ").replace(/^./, m => m.toUpperCase());

function hbars(svg, rows, fmt, tipLabel) {
  svg.replaceChildren(); const W = svg.clientWidth || 520, labelW = Math.min(220, W * 0.42), row = 30, bar = 14, H = rows.length * row + 24;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.style.height = H + "px";
  const max = Math.max(...rows.map(r => r.v), 1e-9), tk = ticks(max), top = tk[tk.length - 1], x = v => labelW + (W - labelW - 56) * v / top;
  for (const t of tk) { el("line", { x1: x(t), x2: x(t), y1: 0, y2: H - 20, class: "gridline" }, svg); txt(svg, x(t), H - 6, fmt(t, true), "middle"); }
  rows.forEach((r, i) => { const y = i * row + (row - bar) / 2, w = Math.max(1, x(r.v) - labelW);
    txt(svg, labelW - 10, y + bar - 3, r.name.length > 30 ? r.name.slice(0, 29) + "…" : r.name, "end");
    const g = el("g", {}, svg), path = el("path", { class: "bar", d: `M${labelW},${y}h${w - 4}a4,4 0 0 1 4,4v${bar - 8}a4,4 0 0 1 -4,4h${-(w - 4)}z` }, g);
    txt(svg, labelW + w + 6, y + bar - 3, fmt(r.v));
    el("rect", { x: 0, y: i * row, width: W, height: row, class: "hit" }, g); hover(g, path, fmt(r.v), tipLabel(r)); });
}

function histogram(svg, seconds) {
  svg.replaceChildren(); const W = svg.clientWidth || 520, H = 230, left = 34, bottom = 26;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.style.height = H + "px";
  if (!seconds.length) { txt(svg, W / 2, H / 2, "No paper timings", "middle"); return; }
  const binW = 30, cap = 600, maxS = Math.min(Math.max(...seconds), cap), nb = Math.max(1, Math.ceil((maxS + 1) / binW)), bins = Array(nb).fill(0);
  seconds.forEach(s => bins[Math.min(nb - 1, Math.floor(s / binW))]++);
  const maxC = Math.max(...bins), tk = ticks(maxC, 4), top = tk[tk.length - 1], slot = (W - left) / nb, bw = Math.min(24, slot - 2), y = c => (H - bottom) * (1 - c / top);
  for (const t of tk) { el("line", { x1: left, x2: W, y1: y(t), y2: y(t), class: "gridline" }, svg); txt(svg, left - 8, y(t) + 4, String(t), "end"); }
  bins.forEach((c, i) => { const bx = left + i * slot + (slot - bw) / 2, h = (H - bottom) - y(c), g = el("g", {}, svg);
    const path = el("path", { class: "bar", d: c ? `M${bx},${H - bottom}v${-(h - 4)}a4,4 0 0 1 4,-4h${bw - 8}a4,4 0 0 1 4,4v${h - 4}z` : "" }, g);
    if (i % Math.ceil(nb / 8) === 0) txt(svg, left + i * slot + slot / 2, H - 8, dur(i * binW), "middle");
    el("rect", { x: left + i * slot, y: 0, width: slot, height: H - bottom, class: "hit" }, g);
    const last = i === nb - 1 && Math.max(...seconds) > cap;
    hover(g, path, c + (c === 1 ? " paper" : " papers"), last ? `${dur(i * binW)} or longer` : `${dur(i * binW)} to ${dur((i + 1) * binW)}`); });
  if (Math.max(...seconds) > cap) txt(svg, W - 4, 12, "last bar: 10 min or longer", "end");
  const m = median(seconds), mx = left + (W - left) * (m / (nb * binW));
  el("line", { x1: mx, x2: mx, y1: 0, y2: H - bottom, stroke: "var(--text-muted)", "stroke-width": 1 }, svg);
  txt(svg, mx + 6, 12, "median " + dur(m));
}

"""

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Batch runs · Systematic Review Pipeline</title>
<style>
__STYLE__</style></head>
<body><div class="viz-root">
<header><div><h1>Batch runs</h1><p class="sub" id="subtitle"></p></div>
<div class="filters" role="group" aria-label="Runs shown"><button data-scope="new" aria-pressed="true">New-paper runs</button><button data-scope="all" aria-pressed="false">All runs</button></div></header>
<section class="tiles" id="tiles"></section>
<section class="grid">
  <div class="card"><h2>Cost per batch</h2><p class="sub">Estimated USD, all model calls (extraction, inclusion check, Jev routing)</p><svg id="costChart" role="img" aria-label="Cost per batch"></svg></div>
  <div class="card"><h2>Where the tokens go</h2><p class="sub" id="tokenSub"></p><div class="seg" id="tokenBar" role="img"></div><div class="legend" id="tokenLegend"></div></div>
</section>
<section class="card wide"><h2>Cost by category</h2><p class="sub">Estimated USD across the selected runs</p><svg id="catChart" role="img" aria-label="Cost by category"></svg></section>
<section class="card wide"><h2>Time per paper</h2><p class="sub">Papers by end-to-end time, from routing to sealed record</p><svg id="timeChart" role="img" aria-label="Time per paper"></svg></section>
<section class="card"><h2>Batches</h2><p class="sub">Every figure on this page, per batch</p><div class="table-wrap"><table id="table"></table></div></section>
<footer id="foot"></footer>
<div id="tip" role="tooltip"></div>
</div>
<script>
const DATA = __DATA__;
__HELPERS__function tokens(batches) {
  const t = catTotals(batches); let input = 0, cached = 0, output = 0, reasoning = 0, jev = 0;
  for (const [c, s] of Object.entries(t)) { if (c === "Jev routing") { jev += s.jev_input; continue; } input += s.input; cached += s.cached; output += s.output; reasoning += s.reasoning; }
  const parts = [["Uncached input", input - cached, "--s1"], ["Cached input", cached, "--s2"], ["Visible output", output - reasoning, "--s3"], ["Reasoning", reasoning, "--s4"]];
  const total = parts.reduce((a, p) => a + p[1], 0) || 1;
  $("#tokenSub").textContent = `${compact(input + output)} tokens to and from the extraction model, plus ${compact(jev)} read by Jev routing`;
  const bar = $("#tokenBar"), leg = $("#tokenLegend"); bar.replaceChildren(); leg.replaceChildren();
  bar.setAttribute("aria-label", parts.map(p => `${p[0]} ${compact(p[1])}`).join(", "));
  for (const [name, v, color] of parts) {
    const d = document.createElement("div"); d.style.flex = String(Math.max(v, 0)); d.style.background = `var(${color})`; d.tabIndex = 0;
    const share = (100 * v / total).toFixed(0) + "%"; d.setAttribute("aria-label", `${name}: ${compact(v)} (${share})`);
    d.addEventListener("pointermove", e => showTip(e, `${compact(v)} · ${share}`, name)); d.addEventListener("pointerleave", hideTip);
    d.addEventListener("focus", e => showTip(e, `${compact(v)} · ${share}`, name)); d.addEventListener("blur", hideTip); bar.appendChild(d);
    const item = document.createElement("div"), key = document.createElement("span"), nm = document.createElement("span"), amt = document.createElement("span");
    key.className = "key"; key.style.background = `var(${color})`; nm.textContent = name + " "; amt.className = "amt"; amt.textContent = `${compact(v)} · ${share}`;
    item.append(key, nm, amt); leg.appendChild(item); }
}

function tiles(batches) {
  const cost = sum(batches, b => Object.values(b.categories).reduce((a, s) => a + (s.cost || 0), 0));
  const done = sum(batches, b => (b.statuses.extracted || 0) + (b.statuses.partial || 0));
  const secs = batches.flatMap(b => b.paper_seconds), calls = sum(batches, b => b.calls), retries = sum(batches, b => b.retries);
  const t = catTotals(batches), tok = Object.entries(t).reduce((a, [c, s]) => a + (c === "Jev routing" ? s.jev_input : s.input + s.output), 0);
  const unpriced = sum(batches, b => b.unpriced || 0);
  const items = [["hero", "Total cost", usd(cost), `${batches.length} batches · estimate, not invoice` + (unpriced ? ` · ${unpriced} calls unpriced` : "")],
    ["", "Papers extracted", done.toLocaleString(), `${sum(batches, b => b.statuses.partial || 0)} partial`],
    ["", "Cost per paper", usd(done ? cost / done : 0), "all calls included"],
    ["", "Median time per paper", dur(median(secs)), `${dur(sum(batches, b => b.wall_seconds))} of logged run time`],
    ["", "Tokens", compact(tok), "model and Jev, in and out"],
    ["", "Model calls", calls.toLocaleString(), `${retries} retries`]];
  const box = $("#tiles"); box.replaceChildren();
  for (const [cls, l, v, n] of items) { const d = document.createElement("div"); d.className = "card tile " + cls;
    for (const [c, s] of [["label", l], ["value", v], ["note", n]]) { const x = document.createElement("div"); x.className = c; x.textContent = s; d.appendChild(x); } box.appendChild(d); }
}

function table(batches) {
  const head = ["Batch", "Date", "Model", "Papers", "Extracted", "Partial", "Failed", "Calls", "Retries", "Tokens", "Cost", "Per paper", "Run time"];
  const tbl = $("#table"); tbl.replaceChildren(); const thead = tbl.createTHead().insertRow(); head.forEach(h => { const th = document.createElement("th"); th.textContent = h; thead.appendChild(th); });
  const body = tbl.createTBody();
  for (const b of [...batches].reverse()) { const cost = Object.values(b.categories).reduce((a, s) => a + (s.cost || 0), 0), done = (b.statuses.extracted || 0) + (b.statuses.partial || 0);
    const tok = Object.entries(b.categories).reduce((a, [c, s]) => a + (c === "Jev routing" ? s.jev_input : s.input + s.output), 0);
    const r = body.insertRow(), first = r.insertCell(); first.textContent = b.name + " "; const tag = document.createElement("span"); tag.className = "tag"; tag.textContent = b.kind === "new" ? "new papers" : "test"; first.appendChild(tag);
    for (const v of [b.date, (b.model || "").split("/").pop(), b.papers, b.statuses.extracted || 0, b.statuses.partial || 0, b.statuses.failed || 0, b.calls, b.retries, compact(tok), usd(cost) + (b.unpriced ? ` + ${b.unpriced} unpriced` : ""), usd(done ? cost / done : 0), b.wall_seconds ? dur(b.wall_seconds) : "—"]) r.insertCell().textContent = v; }
}

let scope = "new";
function render() {
  const batches = DATA.batches.filter(b => scope === "all" || b.kind === "new");
  $("#subtitle").textContent = scope === "new" ? "Papers new to the review, run through the full pipeline" : "New-paper runs and test runs";
  tiles(batches);
  hbars($("#costChart"), batches.map(b => ({ name: b.name, v: Object.values(b.categories).reduce((a, s) => a + (s.cost || 0), 0), b })), (v, axis) => axis ? "$" + (v < 1 ? v.toFixed(2) : v.toFixed(v < 10 ? 1 : 0)) : usd(v),
        r => `${r.name} · ${(r.b.statuses.extracted || 0) + (r.b.statuses.partial || 0)} papers`);
  histogram($("#timeChart"), batches.flatMap(b => b.paper_seconds));
  tokens(batches);
  const cats = Object.entries(catTotals(batches)).map(([c, s]) => ({ name: label(c), v: s.cost, s })).sort((a, b) => b.v - a.v);
  hbars($("#catChart"), cats, (v, axis) => axis ? "$" + v.toFixed(v < 1 ? 2 : 1) : usd(v), r => `${r.name} · ${Math.round(r.s.calls)} calls`);
  table(batches);
  $("#foot").textContent = `Built ${DATA.built} from the saved batch records. Costs are the pipeline's per-call estimates at catalog rates. Regenerate with .venv/bin/python scripts/batch_dashboard.py`;
}
document.querySelectorAll(".filters button").forEach(btn => btn.addEventListener("click", () => { scope = btn.dataset.scope;
  document.querySelectorAll(".filters button").forEach(b => b.setAttribute("aria-pressed", String(b === btn))); render(); }));
addEventListener("resize", () => { clearTimeout(window.__r); window.__r = setTimeout(render, 120); });
render();
</script></body></html>
"""


def render_page(page, data):
    """The page with the shared style and helpers and the data (safe inside a script tag) filled in."""
    return (page.replace("__STYLE__", STYLE).replace("__HELPERS__", HELPERS)
            .replace("__DATA__", json.dumps(data).replace("</", "<\\/")))


def build(out=OUT, root=ROOT):
    data = {"built": datetime.now().strftime("%Y-%m-%d %H:%M"), "batches": collect(root)}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_page(PAGE, data))
    return out, data


if __name__ == "__main__":
    path, data = build()
    new = [b for b in data["batches"] if b["kind"] == "new"]
    print(f"Dashboard: {path.relative_to(ROOT)} · {len(data['batches'])} batches ({len(new)} new-paper runs)")
