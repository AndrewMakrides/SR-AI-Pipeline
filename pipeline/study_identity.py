"""Resolve a paper's DOI, publication year and first-author family name from sources
outside the parsed text: the PDF's own metadata and page text, then CrossRef.

Reviewer rule (2026-10-25): "Find DOI from any source even when not included in
parsed text." The model keeps reporting only what the supplied text shows; this
step runs after extraction, fills a missing DOI, prefers the journal issue year
over the online-first year, and flags a first-author order that disagrees with
the registry. Every change is a finding the reviewer sees; a conflict never
silently replaces the model's answer.
"""
from difflib import SequenceMatcher
import html
import json
import re
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, build_opener, HTTPSHandler

import certifi

VERSION = "study-identity-v1.6"
CROSSREF_ENDPOINT = "https://api.crossref.org/works"
CROSSREF_TIMEOUT_SECONDS = 20
USER_AGENT = "systematic-review-pipeline/1"
TITLE_MATCH_THRESHOLD = 0.9
MAX_RESPONSE_BYTES = 2_000_000

# A DOI never contains "|"; PDF metadata joins fields with it ("10.62641/aep.v52i2.1600|issn:1578-2735").
_DOI = re.compile(r"10\.\d{4,9}/[^\s\"'<>|]+", re.IGNORECASE)
_TRAILING = ".,;:)]}>"


def clean_doi(text):
    """Return the bare DOI inside ``text`` (a URL, a 'doi:' prefix or a sentence), or None."""
    if not isinstance(text, str):
        return None
    match = _DOI.search(text)
    if not match:
        return None
    doi = match.group(0).rstrip(_TRAILING)
    return doi.lower() if doi else None


def dois_in_text(text):
    """Every distinct DOI in ``text`` in order of appearance."""
    found = []
    for match in _DOI.finditer(text or ""):
        doi = match.group(0).rstrip(_TRAILING).lower()
        if doi and doi not in found:
            found.append(doi)
    return found


def _normalised_title(title):
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def title_similarity(a, b):
    a, b = _normalised_title(a), _normalised_title(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def read_pdf_identity(path):
    """PDF metadata and the text of the first two and last pages, via pdfplumber."""
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        pages = pdf.pages
        picks = list(range(min(2, len(pages)))) + ([len(pages) - 1] if len(pages) > 2 else [])
        return {"metadata": {str(k): str(v) for k, v in (pdf.metadata or {}).items()},
                "pages": {i + 1: (pages[i].extract_text() or "") for i in picks}}


def same_title(extracted, registry):
    """The registry title names the same paper: close (TITLE_MATCH_THRESHOLD), or one is the other
    without its subtitle (Spruill 2025: CrossRef omits ": Results of a Multicenter ... Trial")."""
    a, b = _normalised_title(extracted), _normalised_title(registry)
    if not a or not b:
        return False
    shorter, longer = sorted((a, b), key=len)
    return title_similarity(a, b) >= TITLE_MATCH_THRESHOLD or (len(shorter) >= 20 and longer.startswith(shorter))


def _late_page(candidate):
    """A DOI read from a page after the second, which ``read_pdf_identity`` takes only as the last page:
    usually the reference list, so it names the paper only when CrossRef confirms the title."""
    where = candidate["where"]
    return candidate["source"] == "pdf_text" and where.startswith("page ") and int(where.split()[1]) > 2


def pdf_candidates(identity):
    """DOI candidates from a ``read_pdf_identity`` result, metadata first."""
    found = []
    for key, value in (identity.get("metadata") or {}).items():
        for doi in dois_in_text(value):
            if doi not in [f["doi"] for f in found]:
                found.append({"doi": doi, "source": "pdf_metadata", "where": key})
    for page, text in sorted((identity.get("pages") or {}).items()):
        for doi in dois_in_text(text):
            if doi not in [f["doi"] for f in found]:
                found.append({"doi": doi, "source": "pdf_text", "where": f"page {page}"})
    return found


class CrossrefClient:
    """Polite, read-only CrossRef lookups; failures are reported, never raised."""

    def __init__(self, endpoint=CROSSREF_ENDPOINT, timeout=CROSSREF_TIMEOUT_SECONDS):
        self.endpoint, self.timeout = endpoint, timeout

    def _get(self, url):
        opener = build_opener(HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
        call = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with opener.open(call, timeout=self.timeout) as response:
            return json.loads(response.read(MAX_RESPONSE_BYTES).decode("utf-8", errors="replace"))

    def by_doi(self, doi):
        return self._get(f"{self.endpoint}/{quote(doi, safe='/')}").get("message")

    def search(self, title, author=None, rows=5):
        url = f"{self.endpoint}?rows={rows}&query.bibliographic={quote(title)}"
        if author:
            url += "&query.author=" + quote(author)
        return (self._get(url).get("message") or {}).get("items", [])


def default_client():
    return CrossrefClient()


def _year(item, key):
    parts = ((item or {}).get(key) or {}).get("date-parts") or []
    try:
        return int(parts[0][0])
    except (IndexError, TypeError, ValueError):
        return None


def summarise_item(item):
    """The few CrossRef fields the pipeline uses, flattened."""
    authors = item.get("author") or []
    first = next((a for a in authors if a.get("sequence") == "first"), authors[0] if authors else {})
    titles = item.get("title") or []
    return {"doi": clean_doi(item.get("DOI")), "title": titles[0] if titles else None,
            "print_year": _year(item, "published-print"), "online_year": _year(item, "published-online"),
            "issued_year": _year(item, "issued"), "issue": item.get("issue"), "volume": item.get("volume"),
            "first_author_family": first.get("family"), "first_author_given": first.get("given"),
            "container": (item.get("container-title") or [None])[0], "type": item.get("type"),
            "retracted": _retracted(item), "update_type": _update_type(item)}


_WITHDRAWN = ("retraction", "partial_retraction", "withdrawal", "removal")


def _retracted(item):
    """Whether CrossRef lists a retraction, withdrawal or removal notice against this record."""
    updates = item.get("updated-by") or []
    return any(str((u or {}).get("type") or "").lower() in _WITHDRAWN for u in updates)


def _update_type(item):
    """The type of notice this record itself is (a retraction notice carries update-to), else None."""
    updates = item.get("update-to") or []
    types = [str((u or {}).get("type") or "").lower() for u in updates if (u or {}).get("type")]
    return types[0] if types else None


def issue_year(summary):
    """The journal publication year: print year, else the issued year when a volume or issue exists, else None."""
    if summary.get("print_year"):
        return summary["print_year"]
    if summary.get("issued_year") and (summary.get("volume") or summary.get("issue")):
        return summary["issued_year"]
    return None


_JOURNAL_STOPWORDS = {"the", "of", "and", "for", "in", "on", "de", "la", "der", "des", "du", "et"}


def _journal_tokens(name):
    text = html.unescape(name or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return [t for t in text.split() if t not in _JOURNAL_STOPWORDS]


def same_journal(extracted, registry):
    """True when two journal names agree, allowing a printed abbreviation (J Asthma, Behav Sleep Med) or a subtitle."""
    a, b = _journal_tokens(extracted), _journal_tokens(registry)
    if not a or not b:
        return True
    if a == b or " ".join(a) in " ".join(b) or " ".join(b) in " ".join(a):
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    position = 0
    for token in short:
        while position < len(long) and not long[position].startswith(token):
            position += 1
        if position == len(long):
            return False
        position += 1
    return True


def _family(first_author):
    if not isinstance(first_author, str) or "," not in first_author:
        return None
    return first_author.split(",", 1)[0].strip().lower()


def resolve_identity(values, *, pdf_identity=None, client=None):
    """Combine the model's study_characteristics values with the PDF and CrossRef.

    Returns {"doi", "doi_source", "publication_year", "year_source", "pdf_candidates",
    "crossref", "findings", "lookup"}. The caller applies the values and findings.
    """
    values = values or {}
    model_doi = clean_doi(values.get("doi")) if values.get("doi") not in (None, "N/R") else None
    candidates = pdf_candidates(pdf_identity) if pdf_identity else []
    findings = []
    doi, source = model_doi, "model" if model_doi else None
    # A DOI read from the PDF is checked against CrossRef's title for it: the first DOI in a file that
    # prints none of its own is a cited paper's (the sleep-apnoea manuscript, batch 3, 2026-11-04).
    chosen = None
    if not doi and candidates:
        usable = candidates if client is not None else [c for c in candidates if not _late_page(c)]
        if usable:
            chosen = usable[0]
            doi, source = chosen["doi"], chosen["source"]
    crossref, lookup = None, "not_performed"
    if client is not None:
        try:
            item = None
            if doi:
                item = client.by_doi(doi)
            if chosen and values.get("paper_title"):
                registry_title = ((item or {}).get("title") or [""])[0]
                if item is not None and not same_title(values["paper_title"], registry_title):
                    findings.append({"code": "doi_rejected_title_mismatch", "message": f"DOI {doi} found in the PDF ({chosen['source']}, {chosen['where']}) belongs to {registry_title!r} on CrossRef, not this paper; it was not used."})
                    doi, source, item, chosen = None, None, None, None
                elif item is None and _late_page(chosen):
                    doi, source, chosen = None, None, None
            if item is None and values.get("paper_title"):
                best, score = None, 0.0
                for candidate in client.search(values["paper_title"], author=_family(values.get("first_author"))):
                    s = title_similarity(values["paper_title"], (candidate.get("title") or [""])[0])
                    if s > score:
                        best, score = candidate, s
                if best is not None and score >= TITLE_MATCH_THRESHOLD:
                    item = best
            crossref = summarise_item(item) if item else None
            lookup = "matched" if crossref else "no_match"
        except (HTTPError, URLError, OSError, ValueError, TimeoutError) as exc:
            lookup = "failed"
            if chosen and _late_page(chosen):
                doi, source, chosen = None, None, None
            findings.append({"code": "identity_lookup_failed", "message": f"CrossRef lookup failed ({type(exc).__name__}); the DOI and year stay as extracted."})
    if chosen:
        findings.insert(0, {"code": "doi_resolved_from_pdf", "message": f"DOI {doi} taken from the PDF ({chosen['source']}, {chosen['where']}); the extraction reported {values.get('doi')!r}."})
    if crossref and crossref.get("doi"):
        if not doi:
            doi, source = crossref["doi"], "crossref"
            findings.append({"code": "doi_resolved_from_crossref", "message": f"DOI {doi} found on CrossRef by title match; the extraction reported {values.get('doi')!r}."})
        elif crossref["doi"] != doi:
            findings.append({"code": "doi_conflict", "message": f"The DOI {doi} ({source}) differs from the CrossRef record {crossref['doi']}; the extracted DOI is kept."})
    year, year_source = values.get("publication_year"), "model"
    registry_year = issue_year(crossref) if crossref else None
    if registry_year and registry_year != year:
        # Online-first versus issue year is unsettled with the reviewer, so the registry year is a check, never a rewrite.
        findings.append({"code": "publication_year_check", "message": f"CrossRef gives the journal issue year as {registry_year} (online {crossref.get('online_year')}); the extraction reported {year!r} and is kept."})
    if crossref:
        family = _family(values.get("first_author"))
        registry_family = (crossref.get("first_author_family") or "").lower()
        if family and registry_family and family != registry_family:
            findings.append({"code": "first_author_family_check", "message": f"CrossRef lists the first author's family name as {crossref['first_author_family']!r}; the extraction has {values.get('first_author')!r}. Check the name order."})
    if crossref and crossref.get("container"):
        journal = values.get("journal")
        registry_journal = html.unescape(crossref["container"]).strip()
        if isinstance(journal, str) and not _missing(journal) and not same_journal(journal, registry_journal):
            findings.append({"code": "journal_check", "message": f"CrossRef lists the journal as {registry_journal!r}; the extraction has {journal!r} and is kept. Check the journal name."})
    return {"version": VERSION, "doi": doi, "doi_source": source, "publication_year": year, "year_source": year_source,
            "crossref_issue_year": registry_year, "pdf_candidates": candidates, "crossref": crossref, "lookup": lookup, "findings": findings}


def apply_identity(values, availability, identity):
    """Write the resolved DOI, and a year or journal the extraction left N/R, into the values; returns the changed keys.

    A year the extraction did report is only checked against the registry (publication_year_check).
    """
    changed = []
    if identity.get("doi") and identity.get("doi_source") != "model":
        values["doi"], availability["doi"] = identity["doi"], True
        changed.append("doi")
    for key, finding in registry_fill(values, identity):
        availability[key] = True
        changed.append(key)
        identity.setdefault("findings", []).append(finding)
    return changed


def _missing(value):
    return value is None or (isinstance(value, str) and value.strip() in ("", "N/R"))


def registry_fill(values, identity):
    """Fill an N/R publication year or journal from the matched CrossRef record (reviewer, 2026-10-30).

    Alex: "year available in pdf, not sure why it initially didnt find it" and the same for the
    journal. Only an answer the extraction returned as N/R is filled (an unextracted field stays unextracted); the year is the journal issue year (answer 6,
    2026-10-25), else the issued year. Returns [(key, finding)] for what it wrote.
    """
    crossref = identity.get("crossref") or {}
    if not crossref:
        return []
    written = []
    year = issue_year(crossref) or crossref.get("issued_year")
    if "publication_year" in values and _missing(values["publication_year"]) and isinstance(year, int) and 1900 <= year <= 2035:
        values["publication_year"] = year
        written.append(("publication_year", {"code": "publication_year_from_crossref", "field": "publication_year",
            "message": f"Publication year {year} taken from CrossRef ({crossref.get('doi')}); the extraction reported N/R."}))
    journal = html.unescape(crossref.get("container") or "").strip()
    if "journal" in values and _missing(values["journal"]) and journal:
        values["journal"] = journal
        written.append(("journal", {"code": "journal_from_crossref", "field": "journal",
            "message": f"Journal '{journal}' taken from CrossRef ({crossref.get('doi')}); the extraction reported N/R."}))
    return written
