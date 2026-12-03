"""Explicit normal-runtime code boundary for new frozen batch protocols.

Historical protocols continue verifying their original filenames and hashes.
Local experiment scripts are not dependencies of newly prepared normal runs.
"""
from pathlib import Path

PRODUCTION_MODULES = (
    'batch_pipeline',
    'cache',
    'classification',
    'comparator_gate',
    'content_review',
    'context_enrichment',
    'credentials',
    'evidence',
    'evidence_bundles',
    'excel_export',
    'extraction',
    'extraction_images',
    'extraction_models',
    'extraction_route',
    'extraction_sections',
    'extraction_source',
    'extraction_validation',
    'field_catalog',
    'full_document',
    'full_routed_extraction',
    'full_routing_cache',
    'full_schema_models',
    'full_schema_registry',
    'full_schema_requests',
    'full_schema_runtime',
    'full_schema_validation',
    'models',
    'output_contract',
    'parsing',
    'pricing',
    'progress',
    'production_profile',
    'programme_routing',
    'response_recovery',
    'review_report',
    'reviewer_output',
    'reviewer_schema',
    'routing_cache',
    'runtime_files',
    'runtime_policy',
    'source_checks',
    'source_layout',
    'storage',
    'table_anchors',
    'table_context',
    'telemetry',
    'transport',
    'validation',
)


def runtime_files(root):
    """Required code and answer-free schema resources for a normal checkout."""
    root = Path(root)
    files = [root / name for name in ("config.py", "main.py", "pyproject.toml", "requirements.lock.txt")]
    files += [root / "pipeline/__init__.py"]
    files += [root / "pipeline" / (name + ".py") for name in PRODUCTION_MODULES]
    files += [root / "pipeline/report_assets" / name for name in
              ("report.html", "report.css", "report.js")]
    files += sorted((root / "prompts").rglob("*.py"))
    files += [root / "schemas/v2/field_catalog.json", root / "schemas/v2/extraction_layout.xlsx",
              root / "schemas/v2/field_catalog_reviewer_v1.json"]
    return files
