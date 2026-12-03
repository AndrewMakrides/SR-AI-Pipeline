"""Repair characters the PDF text layer could not map (glyph-repair-v1).

Some journals set the minus sign and the equals sign from a font whose glyphs
carry no Unicode mapping. The parser then emits a NUL character for the minus
("\\x000.52") and the fraction glyph "¼" for the equals sign ("P ¼ 0.007"), in
prose and in table cells alike. Downstream text cleaning drops the NUL, so the
model is shown "0.52 (0.77 to 0.28)" with no sign anywhere and either guesses
the sign from the prose or reports the table as printed. Measured on
2026-11-03: 2 of 32 cached parses carry the NUL form, 5 carry the "¼" form.

The repair runs once per document after parsing or cache load, before any
export, and counts what it changed so the run protocol says so. It never
touches the immutable parse cache. Rules are deliberately narrow:

- a NUL immediately followed by a digit or a decimal point becomes U+2212;
- any other NUL is dropped (the text cleaner would drop it anyway);
- "¼" becomes "=" only when a letter, digit or closing parenthesis precedes it
  and a number, comparison sign or minus follows, so a genuine quarter
  ("¼ of participants", "1¼ hours") is left alone.
"""
from collections import Counter
import re

VERSION = "glyph-repair-v1"
MINUS = "−"

_EQUALS = re.compile(r"(?<=[A-Za-z0-9)²βηχ])( ?)¼( ?)(?=[0-9<>+.\-−\x00])")
_NUL_MINUS = re.compile(r"\x00(?=[0-9.])")
_NUL_OTHER = re.compile(r"\x00")
COUNTS = ("minus_repaired", "equals_repaired", "nul_dropped")


def repair_text(text):
    """Return (repaired text, counts). Counts is empty when nothing changed."""
    if not text or ("\x00" not in text and "¼" not in text):
        return text, {}
    counts = Counter()
    text, n = _EQUALS.subn(r"\1=\2", text)
    counts["equals_repaired"] += n
    text, n = _NUL_MINUS.subn(MINUS, text)
    counts["minus_repaired"] += n
    text, n = _NUL_OTHER.subn("", text)
    counts["nul_dropped"] += n
    return text, {k: v for k, v in counts.items() if v}


def _repair_attribute(obj, name, totals):
    value = getattr(obj, name, None)
    if isinstance(value, str) and value:
        repaired, counts = repair_text(value)
        if counts:
            setattr(obj, name, repaired)
            totals.update(counts)


def repair_document(document):
    """Repair every text item and table cell of a parsed document in place; return the counts."""
    totals = Counter()
    for item in getattr(document, "texts", None) or []:
        for name in ("text", "orig"):
            _repair_attribute(item, name, totals)
    for table in getattr(document, "tables", None) or []:
        data = getattr(table, "data", None)
        for cell in getattr(data, "table_cells", None) or []:
            _repair_attribute(cell, "text", totals)
    return {"version": VERSION, **{name: totals.get(name, 0) for name in COUNTS}}


def repair_document_dict(document):
    """The same repair on a DoclingDocument serialised as a dict (cache files, offline checks)."""
    totals = Counter()
    for item in document.get("texts") or []:
        for name in ("text", "orig"):
            value = item.get(name)
            if isinstance(value, str) and value:
                repaired, counts = repair_text(value)
                if counts:
                    item[name] = repaired
                    totals.update(counts)
    for table in document.get("tables") or []:
        for cell in (table.get("data") or {}).get("table_cells") or []:
            value = cell.get("text")
            if isinstance(value, str) and value:
                repaired, counts = repair_text(value)
                if counts:
                    cell["text"] = repaired
                    totals.update(counts)
    return {"version": VERSION, **{name: totals.get(name, 0) for name in COUNTS}}


def changed(counts):
    return any(counts.get(name) for name in COUNTS)
