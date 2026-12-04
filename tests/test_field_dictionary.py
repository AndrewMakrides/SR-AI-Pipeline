"""The readers' field dictionary is generated; it must match the definitions the prompts use."""
import importlib.util
from pathlib import Path

from pipeline.field_catalog import FIELD_CATALOG

ROOT = Path(__file__).resolve().parents[1]


def _renderer():
    spec = importlib.util.spec_from_file_location("render_field_dictionary", ROOT / "scripts/render_field_dictionary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_field_dictionary_page_matches_the_catalog():
    renderer = _renderer()
    assert renderer.PAGE.read_text(encoding="utf-8") == renderer.render(), (
        "docs/FIELD_DICTIONARY.md is out of date: run python scripts/render_field_dictionary.py")


def test_every_column_appears_once_with_its_rule():
    page = _renderer().render()
    for field in FIELD_CATALOG:
        assert page.count(f"- **Field:** `{field.path}`") == 1
    assert page.count("- **Rule:** ") == len(FIELD_CATALOG) == 74
    assert page.count("**Workflow column:**") == 4
