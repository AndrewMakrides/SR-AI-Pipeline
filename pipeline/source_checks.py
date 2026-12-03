"""Checks on each source PDF at preparation: blank pages, odd files and repeat copies.

Files in the papers folder are assumed to be the intended papers. These checks only
flag what looks wrong for the reviewer (a DOI-named file whose text does not carry that DOI;
a document too long or too short to be an article) and never change an answer. The one
exception is a repeat copy: a paper whose text matches one already processed is not
prepared again, because a second run would add a second row for the same study.
Thresholds live in ``pipeline.production_profile``.
"""
import json
from pathlib import Path
import re

from pipeline.production_profile import (SOURCE_DUPLICATE_OVERLAP, SOURCE_MAX_ARTICLE_PAGES,
                                         SOURCE_MIN_EXPORT_CHARS)
from pipeline.study_identity import dois_in_text

VERSION = "source-checks-v1.1"
_FILENAME_DOI = re.compile(r"^10\.\d{4,9}_")


def blank_pages(reader):
    """Page numbers whose content stream draws nothing; such a page cannot lose any text."""
    blank = set()
    for number, page in enumerate(reader.pages, 1):
        contents = page.get_contents()
        if contents is None or not contents.get_data().strip():
            blank.add(number)
    return blank


def _key(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _filename_doi(name):
    """The DOI a filename such as ``10.1007_s12671-022-02057-5`` names, written with its first slash."""
    if not _FILENAME_DOI.match(name):
        return None
    prefix, _, rest = name.partition("_")
    return prefix + "/" + rest


def pdf_text(path):
    """The PDF's own text of its first two and last pages and its metadata, where running headers
    and footers (often the only place a journal prints the DOI) survive; read via study_identity."""
    from pipeline.study_identity import read_pdf_identity
    try:
        identity = read_pdf_identity(path)
    except Exception:  # A helper for the DOI flag only; the parsed text is still searched.
        return ""
    return "\n".join([*identity["metadata"].values(), *identity["pages"].values()])


def source_flags(name, markdown, page_count, pdf_text=""):
    """Reviewer flags for one prepared source: ``[{"code", "detail"}]``, empty when nothing looks odd.

    The DOI is looked for in the parsed text and in ``pdf_text`` (see ``pdf_text()``)."""
    flags = []
    named = _filename_doi(name)
    if named:
        found = [_key(doi) for doi in dois_in_text(markdown + "\n" + pdf_text)]
        wanted = _key(named)
        if not any(wanted.startswith(doi) or doi.startswith(wanted) for doi in found if doi):
            # A filename may carry the title after the DOI (``10.1177_1352458515576261_Distress_...``).
            flags.append({"code": "source_doi_mismatch",
                          "detail": f"The filename names DOI {named.split('_')[0]}, which does not appear in the paper's text."})
    if page_count > SOURCE_MAX_ARTICLE_PAGES or len(markdown) < SOURCE_MIN_EXPORT_CHARS:
        flags.append({"code": "source_not_article",
                      "detail": f"{page_count} pages and {len(markdown):,} characters of text; "
                                f"articles are usually under {SOURCE_MAX_ARTICLE_PAGES} pages and over "
                                f"{SOURCE_MIN_EXPORT_CHARS:,} characters."})
    return flags


def source_note(flags):
    """The plain-English reviewer note for a paper's source flags, from fixed templates."""
    sentences = []
    for flag in flags:
        if flag["code"] == "source_doi_mismatch":
            sentences.append("Source check: " + flag["detail"] + " Check this is the intended paper.")
        elif flag["code"] == "source_not_article":
            sentences.append("Source check: " + flag["detail"] + " This may be a thesis, report or supplement rather than the article.")
    return " ".join(sentences)


def signature(markdown):
    """The paper's distinct words of five letters or more, for comparing whole texts."""
    return frozenset(re.findall(r"[a-z]{5,}", markdown.lower()))


def overlap(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def duplicate_of(sig, index):
    """``(paper, doc_id, overlap)`` of the first indexed paper with the same text, or None."""
    for paper, doc_id, other in index:
        score = overlap(sig, other)
        if score >= SOURCE_DUPLICATE_OVERLAP:
            return paper, doc_id, round(score, 3)
    return None


def _markdown(report_dir):
    path = Path(report_dir) / "document.md"
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _extracted(batch, job):
    try:
        return json.loads((batch / "records" / f"{job.get('id')}.json").read_text()).get("status") in ("extracted", "partial")
    except (OSError, ValueError, AttributeError):
        return False


def processed_index(root):
    """Signatures of the papers already processed: every job a batch under Output/batches extracted
    (its record is extracted or partial). A job a stopped batch never reached, or that failed, is
    not processed. Unreadable or missing exports are left out."""
    root = Path(root)
    seen, index = set(), []
    for protocol in sorted((root / "Output/batches").glob("*/protocol.json")):
        try:
            jobs = json.loads(protocol.read_text())["jobs"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        for job in jobs:
            doc_id = job.get("doc_id")
            if doc_id in seen or not job.get("report_dir") or not _extracted(protocol.parent, job):
                continue
            markdown = _markdown(job["report_dir"])
            if markdown:
                seen.add(doc_id)
                index.append((job.get("paper"), doc_id, signature(markdown)))
    return index


NOT_PREPARED = {
    "duplicate": "This paper was not prepared: its text matches {match}, which has already been processed. "
                 "No request was sent. Remove the extra copy from the papers folder, or check whether it is a different paper.",
    "routing": "This paper was not prepared: its passage-selection (Jev) request could not be built, usually because the "
               "text is too long for the request limit (a thesis, report or very long article). No request was sent. "
               "Check it is the intended article; a long paper needs a manual extraction or a later pipeline change.",
    "parse": "This paper was not prepared: the local parser could not produce a complete, checked text of the PDF. "
             "No request was sent. Check the PDF opens and reads normally, then check the parse error in this paper's entry in the batch's protocol.json.",
}


def not_prepared_note(stage, match=None):
    return NOT_PREPARED[stage].format(match=match or "another paper")
