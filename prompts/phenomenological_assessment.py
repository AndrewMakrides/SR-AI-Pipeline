"""Editable v2 system/user prompt pair for phenomenological_assessment.

Field wording follows the accepted source dictionary; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt, OUTCOME_RULES


FIELDS = render_fields('phenomenological_assessment')

PROMPT = make_prompt(
    'phenomenological_assessment', FIELDS,
    instructions=OUTCOME_RULES,
)
