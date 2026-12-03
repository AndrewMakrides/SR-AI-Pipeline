"""Prepare one PDF, or one paper's extraction requests. No model calls: papers are extracted in batches."""
import json
import time
from uuid import uuid4

from config import EXPORT_VERSION, PROJECT_ROOT, Settings
from pipeline.cache import ParseCache
from pipeline.models import RunResult
from pipeline.storage import Storage, atomic_json, file_hash
from pipeline.telemetry import Telemetry
from pipeline.validation import inspect_document, validate_input

FORCE_REPARSE = False
# The private project's table policy file pinned table choices for five papers; those choices are
# not published. Keeping its version preserves table bundle identities for every paper it did not list.
TABLE_POLICY = {"version": "1"}


def process_pdf(value, *, project_root=PROJECT_ROOT, settings=None, force_reparse=False,
                parser=None) -> RunResult:
    start = time.perf_counter()
    settings = settings or Settings()
    source = validate_input(value, project_root)
    from pypdf import PdfReader
    reader = PdfReader(source)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported in this pilot.")
    page_count = len(reader.pages)
    from pipeline.source_checks import blank_pages
    blank = blank_pages(reader)
    if not page_count:
        raise ValueError("The PDF has no pages.")
    doc_id = file_hash(source)
    run_id = uuid4().hex
    output = project_root / "Output"
    storage = Storage(output / "operations.sqlite3")
    storage.start(run_id, doc_id, source)
    log = Telemetry(output, storage, run_id)
    timings = {"intake_s": time.perf_counter() - start}
    try:
        from pipeline.parsing import PdfParser, load_document
        from pipeline.evidence import export_evidence
        from pipeline.review_report import write_report
        from pipeline.source_layout import source_layouts
        from pipeline.table_anchors import anchor_candidates
        from pipeline.evidence_bundles import build_evidence_bundles, export_bundles
        from pipeline.full_document import export_full_document
        parser = parser or PdfParser(settings, output)
        log.emit("model_preparation", message="Checking local parsing models; first run may download weights")
        fingerprint, preparation = parser.prepare()
        timings.update(preparation)
        cache = ParseCache(output / "cache", doc_id, fingerprint)
        lookup_start = time.perf_counter()
        cached, reason = (None, "force_reparse") if force_reparse else cache.lookup()
        if cached:
            directory, manifest = cached
            try:
                document = load_document(directory / "document.json")
            except (ValueError, OSError) as exc:
                cached, reason = None, f"invalid_document: {exc}"
        timings["cache_lookup_load_s"] = time.perf_counter() - lookup_start
        cache_hit = cached is not None
        log.emit("cache", hit=cache_hit, reason=reason)
        if cached:
            diagnostics = json.loads((directory / "diagnostics.json").read_text())
            warnings = diagnostics["warnings"]
            timings.update({"model_initialization_s": 0.0, "conversion_s": 0.0,
                            "original_conversion_s": diagnostics["timings"].get("conversion_s", 0.0)})
        else:
            log.emit("conversion_started", source=source.name, pages=page_count)
            parsed = parser.parse(source)
            document = parsed.document
            integrity = inspect_document(document, page_count, blank_pages=blank)
            warnings = parsed.warnings + integrity
            timings.update(parsed.timings)
            diagnostics = {"warnings": warnings, "timings": parsed.timings,
                           "conversion_status": parsed.conversion_status, "source_page_count": page_count}
            directory, manifest = cache.save(document.export_to_dict(), diagnostics,
                reusable=parsed.conversion_status == "success" and not integrity)
            log.emit("conversion_finished", parse_id=manifest["parse_id"],
                     tables=len(document.tables), warnings=warnings, timings=parsed.timings)
        from pipeline.glyph_repair import changed as glyph_changed, repair_document
        # Unmapped minus and equals glyphs (NUL, "\u00bc") are repaired after the raw parse is cached, never inside it.
        glyph_repair = repair_document(document)
        if glyph_changed(glyph_repair):
            warnings = warnings + [f"Glyph repair: {glyph_repair['minus_repaired']} minus and {glyph_repair['equals_repaired']} equals signs restored from unmapped glyphs; {glyph_repair['nul_dropped']} unmapped characters dropped"]
        log.emit("glyph_repair", **glyph_repair)
        storage.parse(manifest, directory / "manifest.json")
        # No per-paper source inventory is supplied, so every paper's tables are inventoried by hand.
        inventory = {}
        warnings = warnings + ["No independent source inventory; inventory all source tables manually"]
        report_dir = output / "reports" / f"{source.stem}-{doc_id[:10]}" / manifest["parse_id"]
        layouts, layout_cache = source_layouts(source, document, output / "source_layout_cache")
        timings["source_layout_s"] = layout_cache["duration_s"]
        log.emit("source_layout", **layout_cache)
        anchors, anchor_cache = anchor_candidates(source, document, output / "anchor_cache")
        timings["anchor_candidate_s"] = anchor_cache["duration_s"]
        log.emit("anchor_candidate", **anchor_cache)
        export_start = time.perf_counter()
        payload = export_evidence(document, source, report_dir, manifest, inventory, settings, layouts, anchors)
        bundles, bundle_cache = build_evidence_bundles(
            document, source, payload["tables"], doc_id, manifest["parse_id"],
            inventory, TABLE_POLICY, output / "bundle_cache")
        payload["evidence_bundles"] = bundles
        export_bundles(bundles, report_dir)
        timings["evidence_bundle_s"] = bundle_cache["duration_s"]
        log.emit("evidence_bundle", **bundle_cache,
                 bundle_ids=[b["bundle_id"] for b in bundles])
        assembled = export_full_document(document, payload, report_dir)
        timings["full_document_s"] = assembled["duration_s"]
        full_document = {k: v for k, v in assembled.items() if k != "coverage"}
        full_document["source_item_count"] = len(assembled["coverage"]["items"])
        full_document["table_fragments"] = len(assembled["coverage"]["fragments"])
        payload["full_document"] = full_document
        warnings = warnings + assembled["coverage"]["warnings"]
        log.emit("full_document", **full_document)
        assessment_path = output / "preliminary_quality_review.json"
        assessment = {}
        if assessment_path.exists():
            assessments = json.loads(assessment_path.read_text())
            candidate = assessments.get(doc_id, {})
            if candidate.get("parse_id") == manifest["parse_id"]:
                assessment = candidate
                payload["initial_assessment"] = assessment
            elif candidate:
                warnings = warnings + ["Earlier preliminary assessment belongs to another parse; review again"]
        has_quality_failures = any(item.get("status") == "fail"
                                  for item in assessment.get("tables", []) + assessment.get("narrative", []))
        if has_quality_failures:
            warnings = warnings + ["Preliminary source comparison found errors. See per-item findings; affected evidence is not approved for extraction."]
        payload["warnings"] = warnings
        timings["report_export_s"] = time.perf_counter() - export_start
        timings["total_s"] = time.perf_counter() - start
        payload["timings"] = dict(timings)
        payload["timing_note"] = "Displayed totals end at report assembly; exact completed-run timings are in latest_run.json."
        payload["cache_hit"] = cache_hit
        payload["glyph_repair"] = glyph_repair
        payload["parse_status"] = manifest["status"]
        atomic_json(report_dir / "review_data.json", payload)
        report = write_report(report_dir, payload)
        timings["report_export_s"] = time.perf_counter() - export_start
        timings["total_s"] = time.perf_counter() - start
        result = {"run_id": run_id, "doc_id": doc_id, "parse_id": manifest["parse_id"],
                  "report": str(report), "cache_hit": cache_hit, "cache_reason": reason,
                  "timings": timings, "warnings": warnings, "page_count": page_count,
                  "table_fragments": len(document.tables), "parse_status": manifest["status"],
                  "human_review_status": "not_reviewed", "export_version": EXPORT_VERSION,
                  "preliminary_quality_blockers": has_quality_failures,
                  "source_layout_cache": layout_cache,
                  "anchor_candidate_cache": anchor_cache,
                  "evidence_bundle_cache": bundle_cache,
                  "bundle_ids": [b["bundle_id"] for b in bundles],
                  "full_document": full_document,
                  "glyph_repair": glyph_repair,
                  "api_calls": 0, "api_tokens": 0, "api_spend_usd": 0.0,
                  "cost_scope": "No paid APIs in this PDF-only stage; local compute cost not estimated"}
        atomic_json(output / "runs" / f"{run_id}.json", result)
        atomic_json(report_dir / "latest_run.json", result)
        # Exports are regenerable; canonical parse generations are immutable.
        atomic_json(report_dir / "export_manifest.json", {
            "parse_id": manifest["parse_id"], "export_version": EXPORT_VERSION,
            "image_scale": settings.image_scale,
            "artifacts": {str(p.relative_to(report_dir)): file_hash(p)
                          for p in sorted(report_dir.rglob("*")) if p.is_file()
                          and p.name != "export_manifest.json"}})
        status = "ready_for_review" if manifest["status"] == "complete" and not has_quality_failures else "needs_attention"
        storage.finish(run_id, status, result)
        log.emit("finished", status=status, report=str(report), timings=timings)
        return RunResult(run_id, doc_id, manifest["parse_id"], report, cache_hit, timings, warnings)
    except Exception as exc:
        timings["total_s"] = time.perf_counter() - start
        failure = {"error": str(exc), "type": type(exc).__name__, "timings": timings}
        storage.finish(run_id, "failed", failure)
        atomic_json(output / "runs" / f"{run_id}.json", {"run_id": run_id, "status": "failed", **failure})
        log.emit("failed", **failure)
        raise


def main(argv=None):
    import argparse
    from pathlib import Path
    arguments = argparse.ArgumentParser(description="PDF processing, or preparing one paper's extraction requests (no model calls)")
    arguments.add_argument("--mode", choices=("pdf", "prepare-extraction"), default="pdf")
    arguments.add_argument("--pdf", required=True, help="Path to a PDF inside Input/")
    arguments.add_argument("--report-dir", help="Existing assembled report directory")
    arguments.add_argument("--workers", type=int, choices=range(1, 5), default=None,
                           help="Concurrent category jobs (1–4); default 4")
    arguments.add_argument("--routing-imports", help="JSON category-to-routing-directory map for verified import into the normal routing cache")
    args = arguments.parse_args(argv)
    if args.mode == "pdf" and (args.routing_imports or args.report_dir or args.workers):
        arguments.error("--report-dir, --workers and --routing-imports apply to --mode prepare-extraction.")
    if args.mode != "pdf":
        try:
            imports = None
            if args.routing_imports:
                from pipeline.full_schema_registry import REGISTRY
                import_path = Path(args.routing_imports)
                if not import_path.is_absolute():
                    import_path = PROJECT_ROOT / import_path
                imports = json.loads(import_path.read_text())
                if not isinstance(imports, dict) or any(
                    category not in REGISTRY or not isinstance(path, str) or not path.strip()
                    for category, path in imports.items()
                ):
                    raise ValueError("Routing imports must map supported category names to directory paths.")
                imports = {category: str(Path(path) if Path(path).is_absolute() else PROJECT_ROOT / path)
                           for category, path in imports.items()}
            report_dir = args.report_dir
            if not report_dir:
                report_dir = process_pdf(args.pdf, force_reparse=FORCE_REPARSE).report_path.parent
            from pipeline.full_routed_extraction import run_full_routed_extraction
            from config import GATEWAY_API_PRICING
            from pipeline.production_profile import PRODUCTION, QWEN_BACKUP
            directory, summary = run_full_routed_extraction(
                report_dir=report_dir, source_pdf=args.pdf, live=False,
                max_workers=args.workers if args.workers is not None else PRODUCTION.workers,
                routing_sources=imports, model=QWEN_BACKUP.model, provider=QWEN_BACKUP.provider, host=QWEN_BACKUP.host,
                reasoning=QWEN_BACKUP.reasoning, pricing_snapshot=GATEWAY_API_PRICING)
        except Exception as exc:
            print(f"Preparation failed: {type(exc).__name__}: {exc}")
            raise SystemExit(1) from exc
        print(f"Preparation status: {summary['status']}; artifacts: {directory}")
        if summary["status"] == "failed":
            raise SystemExit(1)
        return
    try:
        result = process_pdf(args.pdf, force_reparse=FORCE_REPARSE)
    except Exception as exc:
        print(f"PDF processing failed: {exc}")
        raise SystemExit(1) from exc
    print(f"\nOpen the comparison report: {result.report_path}")
    print(f"Full paper Markdown: {result.report_path.parent / 'document.md'}")
    print(f"Direct Docling export: {result.report_path.parent / 'document.raw.md'}")
    print("PDF-only stage finished. No Jev, LLM, or Excel extraction was run.")


if __name__ == "__main__":
    main()
