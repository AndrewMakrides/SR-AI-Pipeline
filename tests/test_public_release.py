"""The public copy: no reviewed answer set, its paper list or the code that scored against it."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from openpyxl import load_workbook
from pypdf import PdfWriter

from pipeline import batch_pipeline, evidence_bundles, master_workbook
from tests.test_batch_resilience import dispatch, multi_batch  # noqa: F401
from tests.test_master_workbook import _batch
from tests.test_processing import LocalParser

ROOT = Path(__file__).resolve().parents[1]
TRACKED = json.loads((ROOT / "repository-files.json").read_text())["files"]


def _master_with_one_batch(tmp_path):
    """A master built from one batch with one extracted paper."""
    _batch(tmp_path, "batch-a", [("P1", "1" * 64, "extracted", "Kwok, J")])
    return master_workbook.build(tmp_path / "master.xlsx", ["batch-a"], root=tmp_path)


def _as_prepared_by_v1_2(directory):
    """Reshape the batch as the private pipeline left it: a v1.2 protocol with its reference block
    (the frozen workbook is absent from this copy), a comparisons folder and a report that mentions Golden."""
    protocol = batch_pipeline._sealed(directory / "protocol.json")
    workbook = str(Path(protocol["project_root"]) / "Golden Dataset/reference.xlsx")
    batch_pipeline._seal(directory / "protocol.json", {
        **protocol, "version": "batch-extraction-v1.2",
        "reference_profile": {"version": "batch-reference-v1", "crosswalk": {}},
        "reference_status": {"available_at_preparation": True, "path": workbook, "reason": None},
        "source_files": {**protocol["source_files"], workbook: "0" * 64}})
    stale = directory / "comparisons" / protocol["jobs"][0]["id"]
    stale.mkdir(parents=True)
    (stale / "status.json").write_text(json.dumps({"status": "unavailable"}))
    (directory / "report.md").write_text("| Paper | Raw Golden agreement |\n")


def test_no_golden_code_or_paper_list_is_tracked():
    gone = ("pipeline/golden_benchmark.py", "pipeline/batch_reference.py", "pipeline/programme_reference.py",
            "pipeline/category_eval.py", "pipeline/drive_intake.py", "scripts/score_benchmark.py")
    assert not [f for f in gone if f in TRACKED or (ROOT / f).exists()]
    assert [f for f in TRACKED if f.startswith("fixtures/")] == ["fixtures/README.md"]
    assert [p.name for p in (ROOT / "fixtures").iterdir() if not p.name.startswith(".")] == ["README.md"]


def test_a_batch_prepares_runs_and_reports_with_no_reference(multi_batch):
    directory, protocol, runners = multi_batch(["Alpha"])
    assert "reference_status" not in protocol
    report = batch_pipeline.run_batch(directory, runner=dispatch(runners))
    text = (directory / "report.md").read_text()
    assert "Golden" not in text and "golden" not in json.dumps(report)


def test_the_master_starts_from_the_layout_and_holds_only_batch_rows(tmp_path):
    summary = _master_with_one_batch(tmp_path)
    sheet = load_workbook(summary["path"])["Sheet1"]
    assert sheet.max_column == 77 and summary["total_rows"] == 1
    assert [sheet.cell(2, c).value for c in (75, 76, 77)] == ["Row source", "Duplicate of", "Review status"]
    assert sheet.cell(3, 75).value == "Pipeline batch batch-a" and sheet.cell(3, 76).value is None
    assert sheet.cell(3, 77).value == "Pipeline: not reviewed"
    assert not [k for k in summary if "golden" in k]


def test_a_batch_from_the_private_pipeline_still_exports_and_reports(multi_batch):
    directory, protocol, runners = multi_batch(["Alpha"])
    batch_pipeline.run_batch(directory, runner=dispatch(runners))
    _as_prepared_by_v1_2(directory)
    assert batch_pipeline.export_batch(directory)["totals"]["extracted_papers"] == 1
    assert "Golden" not in (directory / "report.md").read_text()
    report = batch_pipeline.export_batch(directory, report_only=True)
    assert "golden" not in json.dumps(report).lower()


def test_table_identities_stay_as_the_private_project_ran_them(tmp_path, monkeypatch):
    """The private policy file pinned table choices for listed papers only; for any other paper only its
    version entered the bundle identity, which is hashed into the bundle ids written into document.md."""
    (tmp_path / "Input").mkdir()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=400)
    writer.write(tmp_path / "Input/made_up.pdf")
    real, calls = evidence_bundles.build_evidence_bundles, []
    def capture(*args):
        calls.append(args)
        return real(*args)
    monkeypatch.setattr(evidence_bundles, "build_evidence_bundles", capture)
    from main import process_pdf
    process_pdf("Input/made_up.pdf", project_root=tmp_path, parser=LocalParser())
    (args,) = calls
    *inputs, used, _ = args

    def bundle_ids(policy, name):
        bundles, _ = real(*inputs, policy, tmp_path / name)
        return [b["bundle_id"] for b in bundles]

    private = {"version": "1", "basis": "Source-compared table choices for listed papers.",
               "documents": {"f" * 64: {"parse_id": "other", "fragments": {}}}}
    assert bundle_ids(used, "used") == bundle_ids(private, "private") != bundle_ids({}, "empty")
    assert bundle_ids(used, "used")   # the made-up paper has a table


def test_public_recovery_messages_omit_the_former_contact_and_private_drive():
    from pipeline import failure_notes, source_checks

    # Retain the original contact-name regression without publishing the name in this test.
    former_contact = "d979885447a413abb6d606a5d0f45c3b7809e6fde2c83f0df3426f1fc9bfed97"
    for module in (failure_notes, source_checks):
        words = re.findall(r"[A-Z]?[a-z]+|[A-Z]+", Path(module.__file__).read_text())
        assert all(hashlib.sha256(word.lower().encode()).hexdigest() != former_contact for word in words)
    assert "Drive" not in Path(source_checks.__file__).read_text()


def test_tracked_text_has_no_local_paths_and_the_user_agent_names_no_account():
    from pipeline.study_identity import USER_AGENT
    assert USER_AGENT == "systematic-review-pipeline/1"
    hits = [f for f in TRACKED if f.endswith((".py", ".md", ".json", ".toml")) and "/Users/" in (ROOT / f).read_text()]
    assert hits == ["tests/test_public_release.py"]


def test_the_public_documents_exist_and_name_no_removed_command():
    readme = (ROOT / "README.md").read_text()
    assert "## Differences from the pipeline as run" in readme and "--pdfs" in readme
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")
    golden = (ROOT / "docs/GOLDEN_SET.md").read_text()
    for heading in ("## What it is", "## How ours was built", "## How it was used", "## Limits"):
        assert heading in golden
    current = [f for f in TRACKED if f.endswith(".md") and not f.startswith("docs/history/") and f != "CHANGELOG.md"]
    for f in current:
        text = (ROOT / f).read_text()
        if f == "README.md":
            before, section = text.split("## Differences from the pipeline as run", 1)
            following = section.split("\n## ", 1)
            text = before + ("\n## " + following[1] if len(following) == 2 else "")
        assert not [c for c in ("score_benchmark.py", "pipeline.category_eval", "pipeline.drive_intake", "--no-pull") if c in text], f


def test_relative_markdown_links_point_to_distributed_files():
    parser = MarkdownIt("commonmark").enable("table")
    files = {(ROOT / name).resolve() for name in TRACKED}
    targets = files | {parent for path in files for parent in path.parents if parent.is_relative_to(ROOT)}
    for document in sorted(files):
        if document.suffix != ".md":
            continue
        for token in parser.parse(document.read_text()):
            for child in token.children or []:
                if child.type != "link_open":
                    continue
                url = urlsplit(child.attrGet("href"))
                if url.path and not url.scheme and not url.netloc:
                    target = (document.parent / unquote(url.path)).resolve()
                    assert target in targets, f"{document.name} links to missing {url.path}"
