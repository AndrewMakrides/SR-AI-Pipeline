"""Editable v2 system/user prompt pair for neural_measures.

Field wording follows the accepted source dictionary; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt, OUTCOME_RULES


FIELDS = render_fields('neural_measures')

PROMPT = make_prompt(
    'neural_measures', FIELDS,
    instructions=OUTCOME_RULES,
)
