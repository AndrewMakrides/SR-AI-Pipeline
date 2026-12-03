"""How much of each paper the extraction model reads: packet size by category and by paper size (offline).

    .venv/bin/python scripts/packet_report.py            # writes Output/dashboard/packet_report.html (+ .json)

For every paper in the master workbook's batches (Output/deliveries/master/included-batches.json), each
category's saved extraction request (papers/<id>/extraction/categories/<category>/request.json) is compared
with the paper's parsed text (document.md), both without anchors and HTML comments: a packet's share is its
text after "Selected paper evidence:" as a percentage of the paper's text. Each PDF counts once: the run whose
row the master keeps (a row replaced by a rerun is skipped), else the first batch. The report also groups papers by text length and gives, per group, the text sent across all
categories (in multiples of the paper's length), the median cost and time and the share left partial.
scripts/run_new_papers.py rebuilds it after every run.
"""
from datetime import datetime
import importlib.util
import json
import logging
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "Output/dashboard/packet_report.html"

_SPEC = importlib.util.spec_from_file_location("batch_dashboard", ROOT / "scripts/batch_dashboard.py")
dashboard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dashboard)

# Paper-size groups by parsed-text characters; a 10 to 11 page article is about 50,000 (2026-11-05 master).
SIZE_GROUPS = (("under 30k", 0, 30_000), ("30–45k", 30_000, 45_000), ("45–60k", 45_000, 60_000),
               ("60–80k", 60_000, 80_000), ("80k+", 80_000, float("inf")))
_MARKUP = re.compile(r"<!--.*?-->|<a id=\"[^\"]+\"></a>", re.S)
EVIDENCE_START = "Selected paper evidence:\n"


def text_length(markdown):
    return len(_MARKUP.sub("", markdown).strip())


def packet_text(request):
    """The paper text of one extraction request: the user message's text after its evidence heading."""
    content = request["input"][1]["content"]
    parts = [{"type": "input_text", "text": content}] if isinstance(content, str) else content
    whole = "".join(part.get("text", "") for part in parts if part.get("type") == "input_text")
    images = sum(1 for part in parts if part.get("type") == "input_image")
    return whole.split(EVIDENCE_START, 1)[-1], images


def _pages(pdf):
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf)).pages)
    except Exception:
        return None


def collect_papers(root=ROOT):
    root = Path(root)
    included = json.loads((root / "Output/deliveries/master/included-batches.json").read_text())["batches"]
    summary = root / "Output/deliveries/master/master_extracted_studies.json"
    replaced = {(i["batch"], i["paper"]) for i in (json.loads(summary.read_text()).get("left_out", []) if summary.exists() else [])
                if i.get("status") == "replaced"}
    papers, seen = [], set()
    for name in included:
        directory = root / "Output/batches" / name
        for job in json.loads((directory / "protocol.json").read_text())["jobs"]:
            requests = sorted((directory / "papers" / job["id"]).glob("extraction/categories/*/request.json"))
            document = Path(job.get("report_dir") or "") / "document.md"
            if not requests or not document.is_file() or job["doc_id"] in seen or (name, job["paper"]) in replaced:
                continue
            seen.add(job["doc_id"])
            try:
                record = json.loads((directory / "records" / f"{job['id']}.json").read_text())
            except (OSError, ValueError):
                record = {}
            categories, images = {}, {}
            for path in requests:
                text, count = packet_text(json.loads(path.read_text()))
                categories[path.parent.name], images[path.parent.name] = text_length(text), count
            papers.append({"paper": job["paper"], "batch": name, "chars": text_length(document.read_text(encoding="utf-8")),
                           "pages": _pages(job.get("source_pdf")), "categories": categories, "images": images,
                           "status": record.get("status"), "cost": (record.get("cost") or {}).get("known_cost_usd"),
                           "seconds": (record.get("timing") or {}).get("end_to_end_s")})
    return papers


def _quartiles(values):
    if len(values) < 2:
        return values[0], values[0]
    q = statistics.quantiles(values, n=4)
    return q[0], q[2]


def summarise(papers):
    papers = [p for p in papers if p["chars"]]
    categories = sorted({c for p in papers for c in p["categories"]})
    by_category = []
    for category in categories:
        shares = [100 * p["categories"][category] / p["chars"] for p in papers if category in p["categories"]]
        q1, q3 = _quartiles(shares)
        by_category.append({"category": category, "papers": len(shares), "median": round(statistics.median(shares), 1),
                            "q1": round(q1, 1), "q3": round(q3, 1),
                            "images": statistics.median([p["images"][category] for p in papers if category in p["images"]])})
    by_category.sort(key=lambda row: row["median"], reverse=True)
    by_size = []
    for label, low, high in SIZE_GROUPS:
        group = [p for p in papers if low <= p["chars"] < high]
        if not group:
            continue
        median = lambda values: round(statistics.median(values), 3) if values else None  # noqa: E731
        by_size.append({"group": label, "papers": len(group), "pages": median([p["pages"] for p in group if p["pages"]]),
                        "copies": median([sum(p["categories"].values()) / p["chars"] for p in group]),
                        "per_category_chars": median([sum(p["categories"].values()) / len(p["categories"]) for p in group]),
                        "cost": median([p["cost"] for p in group if p["cost"] is not None]),
                        "seconds": median([p["seconds"] for p in group if p["seconds"]]),
                        "partial_share": round(100 * sum(p["status"] == "partial" for p in group) / len(group), 1),
                        "categories": {c: round(100 * statistics.median([p["categories"][c] / p["chars"] for p in group if c in p["categories"]]), 1)
                                       for c in categories if any(c in p["categories"] for p in group)}})
    copies = [sum(p["categories"].values()) / p["chars"] for p in papers]
    return {"built": datetime.now().strftime("%Y-%m-%d %H:%M"), "papers": len(papers), "categories_per_paper": len(categories),
            "median_chars": statistics.median([p["chars"] for p in papers]) if papers else 0,
            "copies": round(statistics.median(copies), 2) if copies else 0, "by_category": by_category, "by_size": by_size}


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Evidence packets · Systematic Review Pipeline</title>
<style>
__STYLE__
.range{position:relative;height:30px}.range .iqr{position:absolute;top:11px;height:8px;border-radius:4px;background:var(--s1);opacity:.35}
.range .med{position:absolute;top:8px;width:14px;height:14px;margin-left:-7px;border-radius:50%;background:var(--s1);border:2px solid var(--surface-1)}
.rows .row{display:grid;grid-template-columns:200px 1fr 70px;align-items:center}
.rows .lab{text-align:right;padding-right:12px;color:var(--text-secondary);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rows .val{padding-left:10px;font-variant-numeric:tabular-nums;font-size:12.5px}
.rows .track{position:relative;border-left:1px solid var(--grid)}.rows .gl{position:absolute;top:0;bottom:0;width:1px;background:var(--grid)}
.axis{display:grid;grid-template-columns:200px 1fr 70px;color:var(--text-muted);font-size:11px}.ticks{position:relative;height:14px}.ticks span{position:absolute;transform:translateX(-50%)}
.explain{color:var(--text-secondary);font-size:13px;max-width:80ch;margin:12px 0 0}
</style></head>
<body><div class="viz-root">
<header><div><h1>Evidence packets</h1><p class="sub" id="subtitle"></p></div></header>
<section class="tiles" id="tiles"></section>
<section class="card wide"><h2>Packet size by category</h2><p class="sub">Share of the paper's parsed text sent to the model · dot = median, bar = middle half of papers</p>
  <div class="rows" id="cats"></div><div class="axis"><div></div><div class="ticks" id="ticks"></div><div></div></div>
  <p class="explain">Study characteristics keeps page 1 and the front matter, so its packet is the largest. Participant characteristics, Other and Neural measures also receive the paper's figures (flow diagrams and imaging results).</p></section>
<section class="grid">
  <div class="card"><h2>Text sent, by paper size</h2><p class="sub">All categories together, in multiples of the paper's own length</p><svg id="copies" role="img" aria-label="Text sent by paper size"></svg></div>
  <div class="card"><h2>Cost per paper, by paper size</h2><p class="sub">Median estimated USD</p><svg id="cost" role="img" aria-label="Cost by paper size"></svg></div>
</section>
<section class="card wide"><h2>Papers left partial, by paper size</h2><p class="sub">Share of papers in each group</p><svg id="partial" role="img" aria-label="Partial papers by paper size"></svg></section>
<section class="card"><h2>By paper size</h2><p class="sub">Paper size is the parsed text in characters; a 10 to 11 page article is about 50k</p><div class="table-wrap"><table id="table"></table></div></section>
<footer id="foot"></footer>
<div id="tip" role="tooltip"></div>
</div>
<script>
const DATA = __DATA__;
__HELPERS__
const name = c => c.replaceAll("_", " ").replace(/^./, m => m.toUpperCase());
function categories() {
  const box = $("#cats"); box.replaceChildren();
  for (const r of DATA.by_category) {
    const row = document.createElement("div"); row.className = "row";
    const lab = document.createElement("div"); lab.className = "lab"; lab.textContent = name(r.category) + (r.papers < DATA.papers ? ` (${r.papers})` : "");
    const track = document.createElement("div"); track.className = "track range";
    for (const v of [25, 50, 75]) { const g = document.createElement("div"); g.className = "gl"; g.style.left = v + "%"; track.appendChild(g); }
    const iqr = document.createElement("div"); iqr.className = "iqr"; iqr.style.left = r.q1 + "%"; iqr.style.width = (r.q3 - r.q1) + "%";
    const med = document.createElement("div"); med.className = "med"; med.style.left = r.median + "%"; track.append(iqr, med);
    const val = document.createElement("div"); val.className = "val"; val.textContent = r.median + "%";
    row.append(lab, track, val); box.appendChild(row);
    hover(track, med, `median ${r.median}% · middle half ${r.q1}–${r.q3}%`, name(r.category) + ` · ${r.papers} papers` + (r.images ? ` · ${r.images} figures` : ""));
  }
  const t = $("#ticks"); t.replaceChildren(); for (const v of [0, 25, 50, 75, 100]) { const s = document.createElement("span"); s.style.left = v + "%"; s.textContent = v + "%"; t.appendChild(s); }
}
function table() {
  const tbl = $("#table"); tbl.replaceChildren(); const head = tbl.createTHead().insertRow();
  ["Paper size", "Papers", "Pages", "Text sent", "Per category", "Cost per paper", "Time per paper", "Left partial"].forEach(h => { const th = document.createElement("th"); th.textContent = h; head.appendChild(th); });
  const body = tbl.createTBody();
  for (const g of DATA.by_size) { const r = body.insertRow();
    [g.group, g.papers, g.pages ?? "—", g.copies.toFixed(1) + "×", Math.round(g.per_category_chars / 1000) + "k characters", g.cost != null ? usd(g.cost) : "—", g.seconds ? dur(g.seconds) : "—", g.partial_share + "%"].forEach(v => r.insertCell().textContent = v); }
}
function render() {
  $("#subtitle").textContent = `${DATA.papers} papers in the master workbook · ${DATA.categories_per_paper} extraction categories`;
  const box = $("#tiles"); box.replaceChildren();
  for (const [cls, l, v, n] of [["hero", "Text sent per paper", DATA.copies.toFixed(1) + "×", `the paper's length, across all categories (${DATA.categories_per_paper}× without selection)`],
      ["", "Saved by selection", Math.round(100 * (1 - DATA.copies / DATA.categories_per_paper)) + "%", "of the input a full paper per category would need"],
      ["", "Typical paper", Math.round(DATA.median_chars / 1000) + "k", "characters of parsed text"]]) {
    const d = document.createElement("div"); d.className = "card tile " + cls;
    for (const [c, s] of [["label", l], ["value", v], ["note", n]]) { const x = document.createElement("div"); x.className = c; x.textContent = s; d.appendChild(x); } box.appendChild(d); }
  categories(); table();
  const groups = DATA.by_size;
  hbars($("#copies"), groups.map(g => ({ name: g.group, v: g.copies, g })), (v, axis) => v.toFixed(axis ? 0 : 1) + "×", r => `${r.name} · ${r.g.papers} papers`);
  hbars($("#cost"), groups.map(g => ({ name: g.group, v: g.cost || 0, g })), (v, axis) => axis ? "$" + v.toFixed(2) : usd(v), r => `${r.name} · ${r.g.papers} papers`);
  hbars($("#partial"), groups.map(g => ({ name: g.group, v: g.partial_share, g })), v => Math.round(v) + "%", r => `${r.name} · ${r.g.papers} papers`);
  $("#foot").textContent = `Built ${DATA.built} from the saved extraction requests. Regenerate with .venv/bin/python scripts/packet_report.py (run_new_papers.py does it after each run).`;
}
addEventListener("resize", () => { clearTimeout(window.__r); window.__r = setTimeout(render, 120); });
render();
</script></body></html>
"""


def build(out=OUT, root=ROOT):
    papers = collect_papers(root)
    data = summarise(papers)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dashboard.render_page(PAGE, data))
    out.with_suffix(".json").write_text(json.dumps({**data, "per_paper": papers}, indent=1))
    return out, data


if __name__ == "__main__":
    path, data = build()
    print(f"Packet report: {path.relative_to(ROOT)} · {data['papers']} papers · {data['copies']:.1f}× the paper's text sent per paper")
