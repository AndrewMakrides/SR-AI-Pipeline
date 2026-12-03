"""Shared structure for independently editable category prompts."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CategoryPrompt:
    """System instructions and an unrendered user prompt template."""

    system_prompt: str
    prompt: str
