"""Regenerate schemas/v2/field_catalog_reviewer_v1.json from pipeline.field_catalog.

Run after editing a definition in pipeline/field_catalog.py or an example in
prompts/reviewer_examples.py; the test suite checks the file matches.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.field_catalog import write_reviewer_catalog  # noqa: E402

if __name__ == "__main__":
    print("wrote", write_reviewer_catalog())
