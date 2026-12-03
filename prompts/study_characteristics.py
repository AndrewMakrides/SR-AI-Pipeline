"""Editable system/user prompt pair for study_characteristics.

Field wording comes from pipeline.field_catalog; no reference answers.
"""
from pipeline.field_catalog import render_fields
from pipeline.reviewer_vocabulary import DESIGN_TAGS
from prompts.full_schema_common import make_prompt, SUBSET_EVIDENCE_RULES


FIELDS = render_fields('study_characteristics')

STUDY_RULES = """Use this paper's publication metadata, not metadata from cited references. No
numerical calculations are permitted for this category; calculation must be null.
Accepted nonnumeric interpretations use basis=interpreted, never derived.
""" + SUBSET_EVIDENCE_RULES + """
## Category

Publication identity, study setting and design.

Output style: values are compact extraction-sheet entries, not explanations.
Return only the information asked for by each field. Put source interpretation,
uncertainty, alternative descriptions and reasons for decisions in that field's
evidence.note. Do not repeat methods, source quotations or table caveats in values.
Conciseness must not remove part of a published title or change a supported fact.
No per-field word limits are listed for this category: values are identifiers,
names and design labels.

Approved journal mapping: the full journal title
"Multiple Sclerosis Journal - Experimental, Translational and Clinical" maps to
"Multiple Sclerosis Journal". The same title with a dash, colon, or the export's
missing separator between "Journal" and "Experimental" uses this mapping; retain
the exact source wording in notes. This is an explicit title mapping, not a rule
to remove all subtitles. No other journal shortening is authorized.

Preferred design labels: """ + "; ".join(DESIGN_TAGS) + "\n"

PROMPT = make_prompt(
    'study_characteristics', FIELDS,
    instructions=STUDY_RULES,
)
