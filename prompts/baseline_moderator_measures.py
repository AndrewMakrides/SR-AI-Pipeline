"""Editable v2 system/user prompt pair for baseline_moderator_measures.

Field wording follows the accepted source dictionary; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt


FIELDS = render_fields('baseline_moderator_measures')

PROMPT = make_prompt(
    'baseline_moderator_measures', FIELDS,
)
