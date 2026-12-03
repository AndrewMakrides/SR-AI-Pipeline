"""Run new papers from a folder of PDFs through the whole pipeline, with one command.

    .venv/bin/python scripts/run_new_papers.py [--pdfs Input] [--count 50] [--yes] [--dry-run]
    .venv/bin/python scripts/run_new_papers.py --rerun 836 --rerun 335     # run papers again, from step 3
    .venv/bin/python scripts/run_new_papers.py --extraction-config my-host.toml   # your own extraction host

AI_GATEWAY_API_KEY must be set in the environment; every model call needs it. With --extraction-config,
extraction and inclusion go to the Responses API endpoint the file names, with the key in its key_env
variable; AI_GATEWAY_API_KEY is then used for Jev passage routing only. The file (TOML):

    [provider]
    endpoint = "https://api.example.com/v1"   # or the full .../v1/responses URL
    model = "example-model-id"
    key_env = "EXAMPLE_API_KEY"

1. Read the PDFs in the --pdfs folder (default Input/; not its subfolders).
2. Select: the first --count PDFs by name that no batch has processed or set aside, skipping a
   second copy of the same paper within the selection (whole-text word overlap, as source_checks);
   copy them to Input/<batch name>/.
3. Prepare the batch (local parsing, Jev requests frozen; free). Unparseable PDFs and repeat copies
   are set aside with a reviewer note; odd files are flagged.
4. Write the automated source-readiness review (labelled automated, human_verified false).
5. Show the plan and the estimated cost, and wait for "RUN" (skipped with --yes).
6. Run live, printing progress; then one resume pass if any category is unresolved.
7. Print where the workbook and report are, add the batch to the master workbook
   (Output/deliveries/master/master_extracted_studies.xlsx: every included batch) and rebuild it,
   then rebuild the reports in Output/dashboard (batch dashboard, team summary, packet report).

Step 6 is paid; nothing paid happens before the confirmation.
--dry-run stops after step 2 and only lists the papers it would select.

--rerun PAPER (repeatable) runs again a paper a master batch left partial or incomplete: its PDF is
found by name in the master's batches and replaces steps 1 and 2. Being the same PDF, it is not set
aside as a repeat copy, and the master keeps the better of its rows (master_workbook._best_runs).
"""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import extraction_route, source_checks  # noqa: E402
from pipeline.production_profile import JEV_MODEL, NEW_BATCHES_USE, QWEN_BACKUP  # noqa: E402
from pipeline.runtime_policy import CredentialError  # noqa: E402
from pipeline.storage import atomic_json, file_hash  # noqa: E402

# Measured per paper, inclusion and first-time Jev routing included: 36 Qwen runs, 2026-11-12 to 2026-11-20,
# mean $0.047 and median 102 s. Qwen on the Vercel gateway only: a custom extraction route has no measured figure.
COST_PER_PAPER = 0.05
# Selection compares raw PDF text (pypdf) with raw text and with processed papers' parsed exports.
# 2026-11-04 pool: the same paper scored 0.80 to 0.84 raw against parsed and 1.0 raw against raw;
# different papers at most 0.22. prepare repeats the check on parsed text (SOURCE_DUPLICATE_OVERLAP).
SELECT_OVERLAP = 0.6
MINUTES_PER_PAPER = 1.7


def load_gateway_key():
    """Whether AI_GATEWAY_API_KEY (Jev, extraction and inclusion) is set in the environment; nothing else is read."""
    return bool(os.environ.get("AI_GATEWAY_API_KEY"))


def route_lines(route):
    """Where each kind of call goes and which key it uses; never a key value."""
    if route is None:
        return f"Model: {QWEN_BACKUP.model} on Vercel AI Gateway (key from AI_GATEWAY_API_KEY)"
    return (f"Extraction and inclusion: {extraction_route.describe(route)} (custom extraction config)\n"
            f"Jev passage routing: {JEV_MODEL} on Vercel AI Gateway /v1/evaluate (key from AI_GATEWAY_API_KEY)")


def unpriced_phrase(route):
    """A custom route's cost line: no configured rates and no measured per-paper figure."""
    return (f"cost not estimated for {route['model']}: a custom route has no configured rates or measured per-paper "
            f"cost (the ${COST_PER_PAPER:.2f} Qwen figure does not apply); its host bills extraction and inclusion, "
            "Vercel bills Jev routing")


def processed_doc_ids(root=ROOT):
    """Every PDF a batch has extracted (fully or partly) or set aside. A paper a batch never reached, or
    that failed, is still to run (the 50-paper batch of 2026-11-04 stopped after three)."""
    found = set()
    for protocol in Path(root).glob("Output/batches/*/protocol.json"):
        try:
            value = json.loads(protocol.read_text())
        except (OSError, ValueError):
            continue
        for job in value.get("jobs", []):
            try:
                status = json.loads((protocol.parent / "records" / f"{job.get('id')}.json").read_text()).get("status")
            except (OSError, ValueError):
                continue
            if status in ("extracted", "partial"):
                found.add(job.get("doc_id"))
        found |= {j.get("doc_id") for j in value.get("not_prepared") or []}
    return found - {None}


def pdf_text(path):
    """The whole PDF's text for comparing papers; empty when the file cannot be read."""
    import logging
    import warnings
    logging.getLogger("pypdf").setLevel(logging.ERROR)   # font-encoding notices, not errors
    try:
        from pypdf import PdfReader
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return " ".join((page.extract_text() or "") for page in PdfReader(str(path)).pages)
    except Exception:
        return ""


def pdfs_in(folder):
    """The PDFs directly in ``folder``, whatever the case of the extension (.pdf or .PDF), by name."""
    return sorted((p for p in Path(folder).glob("*") if not p.name.startswith(".") and p.is_file() and p.suffix.lower() == ".pdf"), key=lambda p: p.name.lower())


def select_new(candidates, processed, count, *, text=pdf_text, index=()):
    """The first ``count`` PDFs by name not yet processed (by bytes, or by text against ``index``,
    ``source_checks.processed_index``), one copy per paper."""
    chosen, chosen_signatures = [], []
    seen_doc_ids = set(processed)
    for path in candidates:
        if len(chosen) == count:
            break
        doc_id = file_hash(path)
        if doc_id in seen_doc_ids:
            continue
        seen_doc_ids.add(doc_id)
        signature = source_checks.signature(text(path))
        # Never against its own entry: the same file prepared in a batch that did not finish it.
        others = [entry[2] for entry in index if entry[1] != doc_id] + chosen_signatures
        if signature and any(source_checks.overlap(signature, other) >= SELECT_OVERLAP for other in others):
            continue
        chosen.append(path)
        if signature:
            chosen_signatures.append(signature)
    return chosen


def rerun_sources(names, root=ROOT):
    """The source PDF of each named paper in the master's batches; an error names any not found."""
    from pipeline.master_workbook import included
    found = {}
    for batch in included(root=root):
        try:
            jobs = json.loads((Path(root) / "Output/batches" / batch / "protocol.json").read_text())["jobs"]
        except (OSError, ValueError, KeyError):
            continue
        for job in jobs:
            if job.get("paper") in names and Path(job.get("source_pdf") or "").is_file():
                found[job["paper"]] = Path(job["source_pdf"])
    missing = [name for name in names if name not in found]
    if missing:
        raise SystemExit(f"Not found in the master's batches: {', '.join(missing)}")
    return [found[name] for name in names]


def _fresh(path):
    candidate, suffix = Path(path), "b"
    while candidate.exists() or Path(str(candidate).replace("/Input/", "/Output/batches/")).exists():
        candidate, suffix = Path(f"{path}-{suffix}"), chr(ord(suffix) + 1)
    return candidate


def readiness_review(batch):
    """The automated source-readiness review, as for batch 3: presence checks only, labelled as such."""
    from pypdf import PdfReader
    protocol = json.loads((batch / "protocol.json").read_text())
    template = json.loads((batch / "source-readiness-template.json").read_text())
    jobs, rows = {j["doc_id"]: j for j in protocol["jobs"]}, []
    for row in template["papers"]:
        job = jobs[row["doc_id"]]
        markdown = (Path(job["report_dir"]) / "document.md").read_text(encoding="utf-8")
        pages = len(PdfReader(job["source_pdf"]).pages)
        tables = markdown.count("<table") + len(re.findall(r"^\|[\s:|-]*---", markdown, flags=re.M))
        images = len(job["source_identity"].get("images", []))
        notes = [f"Automated parse check {date.today().isoformat()}: {pages} pages, document.md {len(markdown)} chars, "
                 f"{tables} tables, {images} exported figures. Table pages and figure exports were checked for presence "
                 "only; content was not verified by a human."] + row["notes"]
        if images > 20:
            notes.append(f"{images} figures: each request attaches the first 20 (MAX_IMAGES).")
        rows.append({**row, "status": "ready_with_limitations", "table_pages_checked": True, "images_checked": True,
                     "reviewer": "Automated source-readiness check (scripts/run_new_papers.py)", "notes": notes,
                     "human_verified": False})
    atomic_json(batch / "source-readiness.json", {**template, "papers": rows})


def update_master(name):
    """Add the finished batch to the master workbook (every included batch) and rebuild it."""
    from pipeline import master_workbook
    try:
        master_workbook.include(name)
        summary = master_workbook.build()
    except Exception as exc:
        print(f"Master workbook not rebuilt ({type(exc).__name__}: {exc}). Rebuild it with:\n"
              f"  .venv/bin/python -m pipeline.master_workbook --add {name}")
        return False
    print(f"Master:   {Path(summary['path']).relative_to(ROOT)} ({summary['total_rows']} rows from every included batch); "
          f"{master_workbook.left_out_line(summary['left_out'])}")
    return True


REPORTS = ("batch_dashboard", "team_summary", "packet_report")


def refresh_reports():
    """Rebuild the HTML reports under Output/dashboard from the saved records (offline, free); a report
    that fails is named and the run still counts."""
    import importlib.util
    built = []
    for name in REPORTS:
        try:
            spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            built.append(Path(module.build()[0]).name)
        except Exception as exc:
            print(f"Report {name} not rebuilt ({type(exc).__name__}: {exc}); run .venv/bin/python scripts/{name}.py")
    if built:
        print("Reports:  Output/dashboard/ " + ", ".join(built))
    return built


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdfs", type=lambda value: Path(os.path.expanduser(value)), default=ROOT / "Input", metavar="FOLDER",
                        help="the folder holding the PDFs to select from (default: Input/)")
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--yes", action="store_true", help="start the paid run without asking")
    parser.add_argument("--dry-run", action="store_true", help="list the papers that would be selected; copy, prepare and spend nothing")
    parser.add_argument("--rerun", action="append", default=[], metavar="PAPER",
                        help="run again a paper from the master's batches (repeatable); skips the folder and selection")
    parser.add_argument("--extraction-config", type=Path, metavar="PATH",
                        help="a TOML file naming your own Responses API endpoint, model and key variable for extraction "
                             "and inclusion ([provider] endpoint, model, key_env); Jev routing stays on the Vercel gateway")
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count must be a positive integer")
    route = None
    if args.extraction_config:
        try:
            route = extraction_route.load(args.extraction_config)
        except extraction_route.ExtractionRouteError as exc:
            parser.error(str(exc))
    from pipeline import batch_pipeline

    print(route_lines(route))
    if not load_gateway_key():
        sys.exit("AI_GATEWAY_API_KEY is not set in the environment; "
                 + ("Jev passage routing needs it." if route else "every model call needs it."))
    if route is not None:
        try:
            extraction_route.api_key(route)
        except CredentialError as exc:
            sys.exit(str(exc))
    if args.rerun:
        selection = rerun_sources(args.rerun)
    else:
        candidates = pdfs_in(args.pdfs)
        if not candidates:
            sys.exit(f"No PDFs found in {args.pdfs}.")
        selection = select_new(candidates, processed_doc_ids(), args.count, index=source_checks.processed_index(ROOT))
    if not selection:
        sys.exit(f"No new papers in {args.pdfs}.")
    if args.dry_run:
        print(f"Would {'rerun' if args.rerun else 'select'} {len(selection)} {'' if args.rerun else 'new '}papers "
              f"({'about $%.2f' % (COST_PER_PAPER * len(selection)) if route is None else unpriced_phrase(route)}):")
        for path in selection:
            print("  " + path.name)
        return
    name = f"batch-{date.today().strftime('%Y%m%d')}-{'rerun-' if args.rerun else ''}{len(selection)}papers"
    inputs = _fresh(ROOT / "Input" / name)
    batch = ROOT / "Output/batches" / inputs.name
    inputs.mkdir(parents=True)
    for path in selection:
        shutil.copy2(path, inputs / path.name)
    print(f"Selected {len(selection)} {'papers to rerun' if args.rerun else 'new papers'} into {inputs.relative_to(ROOT)}. Preparing (local, free)...")

    protocol = batch_pipeline.prepare_batch(batch, input_dir=inputs, backup=NEW_BATCHES_USE, extraction_route=route)
    readiness_review(batch)
    batch_pipeline.verify_batch(batch, execution=True)
    jobs, set_aside = protocol["jobs"], protocol.get("not_prepared") or []
    flagged = [j["paper"] for j in jobs if j.get("source_flags")]
    print(f"\nPrepared {len(jobs)} papers in {batch.relative_to(ROOT)}; set aside {len(set_aside)}"
          + (": " + ", ".join(f"{e['paper']} ({e['stage']})" for e in set_aside) if set_aside else "") + ".")
    if flagged:
        print(f"Source flags on {len(flagged)}: {', '.join(flagged)}")
    if not jobs:
        sys.exit("Nothing to run.")
    print(route_lines(route))
    if route is None:
        estimate = COST_PER_PAPER * len(jobs)
        print(f"Estimated cost ${estimate:.2f} and about {MINUTES_PER_PAPER * len(jobs):.0f} minutes "
              f"(at most {protocol['nominal_llm_calls_maximum']} extraction calls and {protocol['new_jev_calls_maximum']} Jev calls).")
    else:
        print(f"{unpriced_phrase(route)[0].upper()}{unpriced_phrase(route)[1:]} "
              f"(at most {protocol['nominal_llm_calls_maximum']} extraction calls, one inclusion call a paper "
              f"and {protocol['new_jev_calls_maximum']} Jev calls).")
    if not args.yes and input('Type RUN to start the paid run: ').strip() != "RUN":
        sys.exit(f"Not started. The batch is prepared; run it later with:\n  .venv/bin/python -m pipeline.batch_pipeline run {batch.relative_to(ROOT)} --live")

    report = batch_pipeline.run_batch(batch, live=True)
    if not report.get("stop") and any(p.get("unresolved_categories") for p in report["papers"]):
        print("\nOne further pass over the unresolved categories...")
        report = batch_pipeline.run_batch(batch, live=True, resume=True)
    totals = report["totals"]
    unpriced = totals["cost"].get("unpriced_attempts") or 0
    print(f"\nDone: {totals['extracted_papers']} extracted, {totals['partial_papers']} partial, {totals['failed_papers']} failed, "
          f"{totals.get('not_prepared', 0)} set aside · ${totals['cost']['known_cost_usd']:.2f}"
          + (f" known, plus {unpriced} unpriced calls" if unpriced else "")
          + (f" · stopped: {report['stop']['reason']}" if report.get("stop") else ""))
    print(f"Workbook: {(batch / 'extracted_studies.xlsx').relative_to(ROOT)}\nReport:   {(batch / 'report.md').relative_to(ROOT)}")
    # Also after a stop: the master copies only extracted and partial papers, so finished work is kept.
    update_master(batch.name)
    refresh_reports()


if __name__ == "__main__":
    main()
