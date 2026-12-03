"""Editable system/user prompt pair for control_group.

Field wording comes from pipeline.field_catalog; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt, ORIGINAL_GROUP_RULES


FIELDS = render_fields('control_group')

PROMPT = make_prompt(
    'control_group', FIELDS,
    instructions=ORIGINAL_GROUP_RULES.format(
        group="Participant characteristics of the control group, when one exists."),
)
