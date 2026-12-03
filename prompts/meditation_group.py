"""Editable system/user prompt pair for meditation_group.

Field wording comes from pipeline.field_catalog; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt, ORIGINAL_GROUP_RULES


FIELDS = render_fields('meditation_group')

PROMPT = make_prompt(
    'meditation_group', FIELDS,
    instructions=ORIGINAL_GROUP_RULES.format(
        group="Participant characteristics of the group receiving meditation."),
)
