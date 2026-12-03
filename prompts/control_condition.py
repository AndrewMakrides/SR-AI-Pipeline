"""Editable v2 system/user prompt pair for control_condition.

Field wording follows the accepted source dictionary; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt


FIELDS = render_fields('control_condition')

PROMPT = make_prompt(
    'control_condition', FIELDS,
)
