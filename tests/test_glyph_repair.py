"""The unmapped minus and equals glyphs are repaired once per document (glyph-repair-v1)."""
from types import SimpleNamespace

from pipeline.glyph_repair import MINUS, VERSION, changed, repair_document, repair_document_dict, repair_text


def test_nul_before_a_digit_becomes_a_minus_sign_in_prose_and_tables():
    text, counts = repair_text("declined in the MBCT-Brief arm (\x000.52 [95% CI: \x000.77 to \x000.28])")
    assert text == f"declined in the MBCT-Brief arm ({MINUS}0.52 [95% CI: {MINUS}0.77 to {MINUS}0.28])"
    assert counts == {"minus_repaired": 3}
    cell, counts = repair_text("\x000.42 (\x000.86 to 0.02)")
    assert cell == f"{MINUS}0.42 ({MINUS}0.86 to 0.02)" and counts == {"minus_repaired": 2}


def test_quarter_glyph_between_a_statistic_and_a_number_is_an_equals_sign():
    assert repair_text("stress (r ¼ \x000.42, P ¼ 0.007).")[0] == f"stress (r = {MINUS}0.42, P = 0.007)."
    assert repair_text("quality of life (P¼0.0021), although")[0] == "quality of life (P=0.0021), although"
    assert repair_text("Control Group n¼ 27")[0] == "Control Group n= 27"
    assert repair_text("(n¼26 intervention and n¼26 wait list)")[0] == "(n=26 intervention and n=26 wait list)"
    assert repair_text("3.8 (P¼0.8) 4.2")[1] == {"equals_repaired": 1}


def test_a_genuine_quarter_and_clean_text_are_left_alone():
    for text in ("¼ of participants withdrew", "1¼ hours per week", "about ¼ cup", "no glyphs here", ""):
        assert repair_text(text) == (text, {})


def test_other_nul_characters_are_dropped_and_counted():
    text, counts = repair_text("abc\x00def \x00 1")
    assert text == "abcdef  1" and counts == {"nul_dropped": 2}


def test_repair_document_edits_text_items_and_table_cells_in_place():
    item = SimpleNamespace(text="r ¼ \x000.39", orig="r ¼ \x000.39")
    cell = SimpleNamespace(text="\x000.15 (\x000.34 to 0.02)")
    clean = SimpleNamespace(text="Baseline", orig="Baseline")
    document = SimpleNamespace(texts=[item, clean], tables=[SimpleNamespace(data=SimpleNamespace(table_cells=[cell]))])
    counts = repair_document(document)
    assert item.text == item.orig == f"r = {MINUS}0.39"
    assert cell.text == f"{MINUS}0.15 ({MINUS}0.34 to 0.02)"
    assert clean.text == "Baseline"
    assert counts == {"version": VERSION, "minus_repaired": 4, "equals_repaired": 2, "nul_dropped": 0}
    assert changed(counts)
    assert not changed(repair_document(SimpleNamespace(texts=[clean], tables=[])))


def test_repair_document_dict_matches_the_object_form():
    document = {"texts": [{"text": "P ¼ \x000.5", "orig": "x"}],
                "tables": [{"data": {"table_cells": [{"text": "\x001.07 to \x000.41"}, {"text": "ok"}]}}]}
    counts = repair_document_dict(document)
    assert document["texts"][0]["text"] == f"P = {MINUS}0.5"
    assert document["tables"][0]["data"]["table_cells"][0]["text"] == f"{MINUS}1.07 to {MINUS}0.41"
    assert counts == {"version": VERSION, "minus_repaired": 3, "equals_repaired": 1, "nul_dropped": 0}
