"""Small shared contracts for the PDF-only milestone."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ParsedDocument:
    document: Any
    warnings: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    conversion_status: str = "success"


@dataclass
class RunResult:
    run_id: str
    doc_id: str
    parse_id: str
    report_path: Path
    cache_hit: bool
    timings: dict[str, float]
    warnings: list[str]
