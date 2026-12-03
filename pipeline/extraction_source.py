"""Availability of supplied text and pixels, separate from factual support.

These inventories describe the checked export and each request. They do not
certify PDF detection completeness or that a model inspected any evidence.
"""
import hashlib
import html
import json
from pathlib import Path
import re

from pipeline.extraction_images import ANCHOR, IMAGE_LINK
from pipeline.extraction_sections import split_sections

SOURCE_INVENTORY_VERSION = "supplied-evidence-v2.0"


def _has_text(text):
    text = IMAGE_LINK.sub("", ANCHOR.sub("", text))
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"^\*\*PDF page \d+ of \d+\*\*\s*$", "", text, flags=re.M)
    text = re.sub(r"<[^>]*>", " ", text)
    return any(char.isalnum() for char in html.unescape(text))


def source_capabilities(markdown, anchors, source):
    """Inventory manifest-backed anchors without opening image files."""
    data = (Path(source["report_dir"]) / "document.manifest.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != source["manifest_sha256"]:
        raise ValueError("Source manifest changed while building evidence inventory")
    manifest = json.loads(data)
    # Atomic table units keep outer/inner anchors attached to their table text.
    available = {a: _has_text(unit["text"])
                 for unit in split_sections(markdown) for a in unit["anchors"]}
    result = {a: {"text_available": available.get(a, False), "picture": False}
              for a in sorted(anchors)}
    lines = markdown.splitlines()
    for item in manifest["coverage"]["items"]:
        if not item.get("source_id", "").startswith("#/pictures/"):
            continue
        a = "source-" + hashlib.sha256((str(item["page"]) + item["source_id"]).encode()).hexdigest()[:20]
        if a not in result:
            continue
        result[a]["picture"] = True
        # A picture can have a caption in the same emitted block. Exact source
        # lines exclude an adjacent page heading from that caption capability.
        start, end = item.get("line_start"), item.get("line_end")
        if type(start) is int and type(end) is int:
            if not 1 <= start <= end <= len(lines):
                raise ValueError("Invalid picture source line range")
            result[a]["text_available"] = _has_text("\n".join(lines[start-1:end]))
    return result


def input_inventory(markdown, supplied_anchors, capabilities, images, context_scope):
    """Describe actual category evidence; never include omitted pixel payloads."""
    present = set(ANCHOR.findall(markdown)) & set(supplied_anchors) & set(capabilities)
    text = {a: _has_text(unit["text"])
            for unit in split_sections(markdown) for a in unit["anchors"]}
    linked = set()
    for link in IMAGE_LINK.finditer(markdown):
        preceding = list(ANCHOR.finditer(markdown, 0, link.start()))
        if preceding:
            linked.add((preceding[-1].group(1), link.group(1) or link.group(2)))
    attached = {image.anchor for image in images
                if (image.anchor, image.path) in linked and image.anchor in present}
    pictures = {a for a, cap in capabilities.items() if cap["picture"]}
    actual = {a: {"text_available": capabilities[a]["text_available"] and text.get(a, False),
                  "pixels_attached": a in attached, "picture": capabilities[a]["picture"]}
              for a in sorted(present)}
    return {
        "version": SOURCE_INVENTORY_VERSION, "context_scope": context_scope,
        "supplied_anchors": sorted(present),
        "omitted_anchors": sorted(set(capabilities) - present),
        "attached_image_anchors": sorted(attached),
        "omitted_image_anchors": sorted(pictures - attached),
        "anchor_capabilities": actual,
        "coverage_note": "Availability in the supplied export/request only; not proof of inspection, factual support, or complete original-PDF/supplement coverage.",
    }
