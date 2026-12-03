"""Input and parsed-document integrity checks, not research extraction validation."""
from pathlib import Path


def validate_input(value, project_root: Path) -> Path:
    if not value or not str(value).strip():
        raise ValueError("Select a PDF inside Input/.")
    path = Path(value)
    path = (project_root / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to((project_root / "Input").resolve()):
        raise ValueError("The selected PDF must be inside the project's Input/ directory.")
    if not path.exists():
        raise ValueError(f"PDF does not exist: {path}")
    if not path.is_file():
        raise ValueError(f"Select a file, not a directory: {path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError("The selected file must have a .pdf extension.")
    with path.open("rb") as stream:
        if b"%PDF-" not in stream.read(1024):
            raise ValueError("The selected file does not have a PDF header.")
    return path


def inspect_document(document, page_count, blank_pages=()):
    """Integrity failures of a parse; a page the PDF draws nothing on cannot lose content."""
    warnings = []
    if len(document.pages) != page_count:
        warnings.append(f"Page count mismatch: source={page_count}, parsed={len(document.pages)}")
    populated = set()
    for item, _ in document.iterate_items():
        for prov in getattr(item, "prov", []):
            if prov.page_no not in range(1, page_count + 1):
                warnings.append(f"Invalid page reference on {item.self_ref}: {prov.page_no}")
            else:
                populated.add(prov.page_no)
    for number in range(1, page_count + 1):
        if number not in populated and number not in blank_pages:
            warnings.append(f"No extracted content on PDF page {number}; inspect source")
    return warnings
