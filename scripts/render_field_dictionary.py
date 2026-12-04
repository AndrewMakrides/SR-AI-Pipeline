"""Regenerate docs/FIELD_DICTIONARY.md from the definitions the prompts are built from.

The page is for readers: every workbook column with its current rule, taken from
pipeline.field_catalog (the one place a rule is written), the reviewer examples and
the dropdown lists. Run it after editing a definition, an example or a list; the test
suite checks that the page matches.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import condition_vocabulary, reviewer_vocabulary  # noqa: E402
from pipeline.field_catalog import (  # noqa: E402
    EXTRACTION_DEFINITION_VERSION, FIELD_CATALOG, reviewer_catalog)

PAGE = ROOT / "docs" / "FIELD_DICTIONARY.md"

# The three lists the reviewers use as dropdowns, with the column each belongs to.
DROPDOWNS = (
    ("H", "Study design tags", reviewer_vocabulary.DESIGN_TAGS),
    ("AG", "Control types", reviewer_vocabulary.CONTROL_TYPES),
    ("BJ", "Qualitative assessment types", reviewer_vocabulary.QUALITATIVE_TYPES),
)


def _text(value):
    """Rule text as Markdown that reads the same as the source string."""
    return str(value).replace("\\", "\\\\").replace("*", "\\*").replace("<", "&lt;").replace("\n", " ").strip()


def _title(category):
    return category.replace("_", " ").capitalize()


def _anchor(category):
    return _title(category).lower().replace(" ", "-")


def render():
    examples = {row["path"]: row.get("example") for row in reviewer_catalog()["fields"]}
    categories = list(dict.fromkeys(field.category for field in FIELD_CATALOG))
    model_fields = sum(1 for field in FIELD_CATALOG if not field.workflow)
    out = [
        "# Field dictionary",
        "",
        "*Status: current reference. This page is generated from `pipeline/field_catalog.py` by "
        "`scripts/render_field_dictionary.py`, and a test checks that it matches. Do not edit it by hand.*",
        "",
        f"The workbook has {len(FIELD_CATALOG)} columns in {len(categories)} sections (the code calls a section a "
        f"*category*). The extraction model answers {model_fields} of them. The other "
        f"{len(FIELD_CATALOG) - model_fields} are workflow columns, filled by code or by the review team, and are "
        "marked below. Each entry gives the rule the extraction prompt carries, word for word, and what to record "
        "when the information is missing or does not apply. Every field also follows the six "
        "[recording conventions (R1–R6)](../PROJECT_PLAN.md#recording-conventions).",
        "",
        f"Definition version: `{EXTRACTION_DEFINITION_VERSION}`. `N/R` means not reported and `N/A` means not "
        "applicable. Examples are fictional or illustrative, never an answer from a reviewed paper. "
        "[The same definitions as JSON](../schemas/v2/field_catalog_reviewer_v1.json) · "
        "[How a rule is changed](RULE_CHANGES.md) · [Glossary](GLOSSARY.md)",
        "",
        "## Sections",
        "",
    ]
    for category in categories:
        fields = [field for field in FIELD_CATALOG if field.category == category]
        out.append(f"- [{_title(category)}](#{_anchor(category)}): columns {fields[0].column} to {fields[-1].column}")
    out.append("- [Dropdown lists](#dropdown-lists)")
    for category in categories:
        out += ["", f"## {_title(category)}", "", f"Category key: `{category}`."]
        for field in FIELD_CATALOG:
            if field.category != category:
                continue
            out += ["", f"### {field.column} · {_text(field.header)}", ""]
            kind = f"- **Field:** `{field.path}` · **Type:** {_text(field.type)}"
            if field.workflow:
                kind += " · **Workflow column:** not answered by the extraction model"
            out.append(kind)
            out.append(f"- **Rule:** {_text(field.definition)}")
            out.append(f"- **When missing:** {_text(field.missingness)}")
            if examples.get(field.path) not in (None, ""):
                out.append(f"- **Example:** {_text(examples[field.path])}")
    out += ["", "## Dropdown lists", "",
            "The lists the reviewers use in the workbook. The prompts and the code read the same lists "
            "(`pipeline/reviewer_vocabulary.py`, `pipeline/condition_vocabulary.py`)."]
    for column, label, values in DROPDOWNS:
        out += ["", f"### {column} · {label}", ""] + [f"- {_text(value)}" for value in values]
    out += ["", f"### J · Chronic conditions (`{condition_vocabulary.VERSION}`)", "",
            "Column J records the parent condition; the subtype, stage or treatment goes in column K.", "",
            "**Included:** " + ", ".join(_text(value) for value in condition_vocabulary.INCLUDED) + ".", "",
            "**Included only in some circumstances:** " + ", ".join(_text(value) for value in condition_vocabulary.CONDITIONAL) + ".", "",
            "**Excluded classes:** " + ", ".join(_text(value) for value in condition_vocabulary.EXCLUDED) + "."]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    PAGE.write_text(render(), encoding="utf-8")
    print("wrote", PAGE)
