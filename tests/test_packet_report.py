"""The packet report measures each category's evidence packet against the paper's parsed text (offline)."""
import importlib.util
import json
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location("packet_report", Path(__file__).resolve().parents[1] / "scripts/packet_report.py")
report = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(report)


def _request(text, images=0):
    content = [{"type": "input_text", "text": "INPUT SCOPE: header\nSelected paper evidence:\n" + text}]
    content += [{"type": "input_image", "image_url": "x"}] * images
    return {"input": [{"role": "system", "content": "rules"}, {"role": "user", "content": content}]}


def test_a_packet_is_its_evidence_text_without_anchors_against_the_paper(tmp_path):
    (tmp_path / "Output/deliveries/master").mkdir(parents=True)
    (tmp_path / "Output/deliveries/master/included-batches.json").write_text(json.dumps({"batches": ["b"]}))
    (tmp_path / "Output/deliveries/master/master_extracted_studies.json").write_text(json.dumps(
        {"left_out": [{"batch": "b", "paper": "OLD", "status": "replaced"}]}))
    batch = tmp_path / "Output/batches/b"
    jobs = []
    for paper, size in (("P1", 1000), ("P2", 40000), ("OLD", 1000)):
        export = tmp_path / "reports" / paper
        export.mkdir(parents=True)
        (export / "document.md").write_text('<a id="source-1"></a>\n' + "x" * size + "\n<!-- note -->")
        for category, share, images in (("study_characteristics", 0.7, 1), ("other", 0.3, 0)):
            path = batch / "papers" / paper / "extraction/categories" / category / "request.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(_request('<a id="source-2"></a>' + "y" * int(size * share), images)))
        jobs.append({"paper": paper, "id": paper, "doc_id": paper.lower(), "report_dir": str(export), "source_pdf": "missing.pdf"})
    (batch / "records").mkdir(parents=True)
    (batch / "records/P1.json").write_text(json.dumps({"status": "partial", "cost": {"known_cost_usd": 0.05}, "timing": {"end_to_end_s": 30}}))
    (batch / "protocol.json").write_text(json.dumps({"jobs": jobs}))
    papers = report.collect_papers(tmp_path)
    assert [p["paper"] for p in papers] == ["P1", "P2"]
    assert papers[0]["chars"] == 1000 and papers[0]["categories"] == {"other": 300, "study_characteristics": 700}
    assert papers[0]["images"]["study_characteristics"] == 1
    summary = report.summarise(papers)
    assert summary["copies"] == 1.0
    assert [(c["category"], c["median"]) for c in summary["by_category"]] == [("study_characteristics", 70.0), ("other", 30.0)]
    assert [(g["group"], g["papers"], g["partial_share"]) for g in summary["by_size"]] == [("under 30k", 1, 100.0), ("30–45k", 1, 0.0)]
