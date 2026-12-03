"""Editable v2 system/user prompt pair for meditation_intervention.

Field wording follows the accepted source dictionary; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt


FIELDS = render_fields('meditation_intervention')

PROMPT = make_prompt(
    'meditation_intervention', FIELDS,
)
