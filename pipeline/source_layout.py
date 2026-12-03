"""Cached native-PDF layout evidence independent of predicted table cells.

This is a positional transcript, not a repaired semantic table. It deliberately
retains source glyphs and physical line breaks; scanned PDFs have no native text.
"""
import hashlib
import importlib.metadata
import json
import math
import time
from pathlib import Path

from pipeline.storage import atomic_json, file_hash

LAYOUT_VERSION = "2"
LAYOUT_WARNING = (
    "Native PDF text positioned by source coordinates; no cell/header associations "
    "are inferred. Compare with the original page. This does not repair or approve "
    "the canonical Docling table. Native font-decoding errors may remain."
)


def _requests(document):
    return {t.self_ref.removeprefix("#/").replace("/", "-"): [
        {"page": p.page_no, "bbox": p.bbox.model_dump(mode="json"),
         "page_size": document.pages[p.page_no].size.model_dump()}
        for p in t.prov if p.page_no in document.pages] for t in document.tables}


def _extract(source, requests):
    import pdfplumber
    from docling_core.types.doc import BoundingBox
    layouts = {}
    with pdfplumber.open(source) as pdf:
        for table_id, regions in requests.items():
            excerpts, warnings = [], []
            for region in regions:
                number = region["page"]
                if not 1 <= number <= len(pdf.pages):
                    warnings.append(f"Invalid source page {number}")
                    continue
                page = pdf.pages[number - 1]
                size = region["page_size"]
                if abs(size["width"] - page.width) > 1 or abs(size["height"] - page.height) > 1:
                    warnings.append(f"Page {number}: coordinate dimensions disagree; layout omitted")
                    continue
                box = BoundingBox.model_validate(region["bbox"]).to_top_left_origin(page_height=page.height)
                if not all(math.isfinite(v) for v in (box.l, box.t, box.r, box.b)):
                    warnings.append(f"Page {number}: invalid table coordinates")
                    continue
                crop_box = (max(0, box.l - 2), max(0, box.t - 2),
                            min(page.width, box.r + 2), min(page.height, box.b + 2))
                if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
                    warnings.append(f"Page {number}: empty table region")
                    continue
                crop = page.crop(crop_box)
                words = crop.extract_words(x_tolerance_ratio=0.15)
                if not words:
                    warnings.append(f"Page {number}: no embedded text in table region; use image/OCR evidence")
                    continue
                text = crop.extract_text(layout=True, x_density=5, y_density=10,
                                         x_tolerance_ratio=0.15) or ""
                if not text.strip():
                    warnings.append(f"Page {number}: native text layout unavailable")
                    continue
                if "P¼" in text or "p¼" in text or "\ufffd" in text or "(cid:" in text:
                    warnings.append(f"Page {number}: possible font-decoding error; glyphs retained without correction")
                excerpts.append({"page": number, "bbox": list(crop_box), "coord_origin": "TOPLEFT",
                    "text": "\n".join(line.rstrip() for line in text.splitlines()),
                    "words": [{"id": f"{table_id}:p{number}:w{i}", "text": word["text"],
                               "bbox": [word["x0"], word["top"], word["x1"], word["bottom"]]}
                              for i, word in enumerate(words)]})
            layouts[table_id] = {"version": LAYOUT_VERSION,
                                "status": "available" if excerpts else "unavailable",
                                "warning": LAYOUT_WARNING + (" " + " ".join(warnings) if warnings else ""),
                                "excerpts": excerpts}
    return layouts


def source_layouts(source: Path, document, cache_root: Path):
    """Reuse checksummed native evidence; missing/corrupt derivatives rebuild only here."""
    start = time.perf_counter()
    requests = _requests(document)
    identity = {"version": LAYOUT_VERSION, "doc_id": file_hash(source), "regions": requests,
                "versions": {name: importlib.metadata.version(name) for name in ("pdfplumber", "pdfminer.six")},
                "settings": {"padding_pt": 2, "x_density": 5, "y_density": 10,
                             "x_tolerance_ratio": 0.15}}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    directory = cache_root / identity["doc_id"] / key
    artifact, manifest_path = directory / "layouts.json", directory / "manifest.json"
    reason = "missing_entry"
    try:
        manifest = json.loads(manifest_path.read_text())
        if manifest["identity"] != identity or manifest["checksum"] != file_hash(artifact):
            raise ValueError("incompatible identity or checksum")
        layouts = json.loads(artifact.read_text())
        if not isinstance(layouts, dict) or set(layouts) != set(requests):
            raise ValueError("incomplete table evidence")
        return layouts, {"hit": True, "reason": "verified_native_layout", "key": key,
                         "duration_s": time.perf_counter() - start}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if manifest_path.exists():
            reason = f"invalid_entry: {exc}"
    layouts = _extract(source, requests)
    atomic_json(artifact, layouts)
    atomic_json(manifest_path, {"identity": identity, "checksum": file_hash(artifact)})
    return layouts, {"hit": False, "reason": reason, "key": key,
                     "duration_s": time.perf_counter() - start}
