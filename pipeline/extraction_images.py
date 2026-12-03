"""Attach local exported PNG figures without changing the prompt text.

Only manifest-backed picture anchors and confined export paths are accepted.
The export manifest does not hash figure bytes: snapshot their hashes at load
time, and retain those exact bytes in each serialized API request.

Two sets of limits. The request limits (MAX_IMAGES, MAX_TOTAL_BYTES) bound what one
API request carries, and each request attaches only the figures its own packet
links. The document limits bound the inventory loaded for the whole paper, which
is larger: a paper with 22 figures is normal (Ilan 2024, 2026-10-27), and no
single routed packet carries them all.
"""
import base64
from dataclasses import asdict, dataclass
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re

from PIL import Image

MAX_IMAGES = 20
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 30 * 1024 * 1024
DOCUMENT_MAX_IMAGES = 60
DOCUMENT_MAX_TOTAL_BYTES = 120 * 1024 * 1024
IMAGE_LINK = re.compile(r'!\[[^\]\n]*\]\((?:<([^>\n]+)>|([^\s)]+))\)')
ANCHOR = re.compile(r'<a id="([^"]+)"></a>')


@dataclass(frozen=True)
class ImageEvidence:
    anchor: str
    page: int
    path: str
    sha256: str
    byte_count: int
    width: int
    height: int
    data_url: str

    def metadata(self):
        return {k: v for k, v in asdict(self).items() if k != "data_url"}


def load_images(markdown, anchors, source):
    """Read every linked exported figure once; fail instead of omitting evidence."""
    report = Path(source["report_dir"]).resolve()
    manifest_bytes = (report / "document.manifest.json").read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != source["manifest_sha256"]:
        raise ValueError("Image source manifest changed after source loading")
    manifest = json.loads(manifest_bytes)
    pictures = {
        "source-" + hashlib.sha256((str(item["page"]) + item["source_id"]).encode()).hexdigest()[:20]: item
        for item in manifest["coverage"]["items"]
        if item.get("source_id", "").startswith("#/pictures/")
    }
    links = list(IMAGE_LINK.finditer(markdown))
    if len(links) > DOCUMENT_MAX_IMAGES:
        raise ValueError("Too many exported images for one document")
    images, total = [], 0
    for link in links:
        preceding = list(ANCHOR.finditer(markdown, 0, link.start()))
        anchor = preceding[-1].group(1) if preceding else None
        if anchor not in anchors or anchor not in pictures:
            raise ValueError("Image link lacks a manifest-backed picture anchor")
        relative = link.group(1) or link.group(2)
        if not re.fullmatch(r"figures/[\w.-]+\.png", relative):
            raise ValueError("Unsafe exported image path")
        path = (report / relative).resolve()
        if path.parent != report / "figures":
            raise ValueError("Exported image escapes the report figures directory")
        if path.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError("Exported image exceeds byte limit")
        data = path.read_bytes()
        total += len(data)
        if len(data) > MAX_IMAGE_BYTES or total > DOCUMENT_MAX_TOTAL_BYTES:
            raise ValueError("Exported images exceed byte limit")
        with Image.open(BytesIO(data)) as picture:
            if picture.format != "PNG":
                raise ValueError("Exported image is not PNG")
            width, height = picture.size
            if not (0 < width <= 8192 and 0 < height <= 8192):
                raise ValueError("Exported image exceeds dimension limit")
            picture.verify()
        images.append(ImageEvidence(
            anchor, pictures[anchor]["page"], relative, hashlib.sha256(data).hexdigest(),
            len(data), width, height, "data:image/png;base64," + base64.b64encode(data).decode("ascii")))
    return images


def _links(text):
    for link in IMAGE_LINK.finditer(text):
        preceding = list(ANCHOR.finditer(text, 0, link.start()))
        yield link, (preceding[-1].group(1) if preceding else None), link.group(1) or link.group(2)


def request_images(text, images):
    """Split the figures a request links into those it attaches and those it leaves as text.

    A request attaches at most MAX_IMAGES figures and MAX_TOTAL_BYTES, in the order its
    text links them. A figure past either limit keeps its link and caption in the text
    and is reported as omitted (the request's input inventory lists it), so the model
    and the reviewer can see that its pixels were not supplied. Ilan 2024 links 22.
    """
    indexed = {(image.anchor, image.path): image for image in images}
    selected, omitted, total, seen = [], [], 0, set()
    for _link, anchor, path in _links(text):
        key = (anchor, path)
        if key in seen or key not in indexed:
            continue
        seen.add(key)
        image = indexed[key]
        if len(selected) < MAX_IMAGES and total + image.byte_count <= MAX_TOTAL_BYTES:
            selected.append(image)
            total += image.byte_count
        else:
            omitted.append(image)
    return selected, omitted


def attach_images(text, images, *, omitted=()):
    """Interleave pixels after their Markdown links; concatenated text is identical.

    ``omitted`` names figures (from request_images) whose links stay text only.
    """
    if not images:
        return text
    indexed = {(image.anchor, image.path): image for image in images}
    left_out = {(image.anchor, image.path) for image in omitted}
    parts, position, attached, total = [], 0, 0, 0
    for link in IMAGE_LINK.finditer(text):
        preceding = list(ANCHOR.finditer(text, 0, link.start()))
        anchor = preceding[-1].group(1) if preceding else None
        path = link.group(1) or link.group(2)
        if (anchor, path) in left_out:
            continue
        if (anchor, path) not in indexed:
            raise ValueError("Request image link has no verified image payload")
        attached += 1
        total += indexed[anchor, path].byte_count
        if attached > MAX_IMAGES:
            raise ValueError("Too many exported images for one extraction request")
        if total > MAX_TOTAL_BYTES:
            raise ValueError("Exported images exceed the byte limit for one extraction request")
        parts.append({"type": "input_text", "text": text[position:link.end()]})
        parts.append({"type": "input_image", "image_url": indexed[anchor, path].data_url, "detail": "high"})
        position = link.end()
    if not parts:
        return text
    if position < len(text):
        parts.append({"type": "input_text", "text": text[position:]})
    return parts


