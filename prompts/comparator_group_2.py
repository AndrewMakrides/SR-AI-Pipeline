"""Editable v2 system/user prompt pair for comparator_group_2.

Field wording follows the accepted source dictionary; no reference answers.
"""
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt, COMPARATOR_RULES, GROUP_RULES

ARM_ACCOUNTING_RULES = """Operational arm accounting (comparator-arm-handoff-v1):
Return the category-level arm_accounting property in addition to values/evidence.
Use complete_explicit only when supplied source passages explicitly account for
the relevant study arms, distinguish Meditation and Control from additional
comparators, and establish the ordered comparator assignments. Cite those original
passages in both comparator_slots on each evidence record. A complete explicit
two-arm description can establish no additional comparators even in selected scope;
a search that did not find another arm cannot establish that absence.
Use incomplete when source coverage or an assignment remains uncertain, and
conflicting when supplied arm accounts disagree. Retain unresolved slots and all
extra_source_arms. A present group with unreported demographics stays present.
Use the original source arm names and source-supported order. Distinct arms can
share a condition type; never deduplicate or reorder by type. Absence of slot 1
does not establish absence of slot 2. Do not let another category's demographic
answer determine this category's arm structure or values.
If a verified identity handoff accompanies the source, treat its arm identity as
a proposed association to check against the supplied original passages and pixels.
Extract your own demographic values. Previous model conclusions never replace
source evidence. If the source contradicts the proposed identity, retain the
conflict through arm_accounting and comparator_slots rather than silently copying
the handoff or shifting slots.
"""

FIELDS = render_fields('comparator_group_2')

PROMPT = make_prompt(
    'comparator_group_2', FIELDS,
    instructions=COMPARATOR_RULES + "\n" + GROUP_RULES + "\n" + ARM_ACCOUNTING_RULES,
)

# Only these comparator prompts request the new operational metadata.
PROMPT = type(PROMPT)(
    system_prompt=PROMPT.system_prompt.replace("Prompt version: full-schema-v2.22",
        "Prompt version: comparator-arm-handoff-v1.22"),
    prompt=PROMPT.prompt.replace("one JSON object with values and evidence",
        "one JSON object with values, evidence and arm_accounting"),
)
