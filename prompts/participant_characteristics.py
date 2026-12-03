"""Editable system/user prompt pair for participant_characteristics.

Field wording comes from pipeline.field_catalog; no reference answers.
"""
from pipeline.condition_vocabulary import preferred_labels
from pipeline.field_catalog import render_fields
from prompts.full_schema_common import make_prompt, SUBSET_EVIDENCE_RULES


FIELDS = render_fields('participant_characteristics')

PARTICIPANT_RULES = """Counts: keep enrolled, randomized, baseline, analyzed and follow-up populations
distinct. total_sample_n is the sample stage the baseline characteristics table reports
(randomised or analysed, whichever it gives), or the participant flow's
randomized/enrolled count only when no baseline table reports the sample, with its
population/timepoint qualified in evidence. The group Ns are taken from that same
stage, so they sum to this total; every other stage is preserved in
n_at_each_timepoint or notes. Do not choose the largest count by default, treat a measure-specific subset as the whole study, mix
populations silently or force totals to agree. Unknown reported timepoints stay
null with an explanatory note; do not invent a stage. Preserve reported totals
and material conflicts. Prefer a reported count over calculation.

Never compute numbers yourself. The only permitted derivation is baseline_sum
for total_sample_n when a baseline total is needed and not explicitly reported:
set the model value to N/R and basis to derived; Python performs the calculation.
The total field itself and every calculation group must have timepoint='baseline'
and established compatible population context, even while N/R awaits calculation.
List all known non-overlapping groups with count, group, population, timepoint and
anchors. The total field anchors must include every calculation-input anchor;
put pixel-backed input anchors in the total field visual_anchors as well.
complete_nonoverlapping is true only when they cover the whole sample.
Do not displace another clearly identified reported sample to manufacture a sum.
If baseline inputs or sample coverage are unresolved, use not_reported and
calculation=null instead. Do not sum later analyzed samples, partial arms,
overlapping cohorts or repeated crossover observations. Do not infer counts from
allocation ratios or convert percentages to counts in this category. Broader
reported Ns do not expand these calculation permissions.
""" + SUBSET_EVIDENCE_RULES + """
## Category

Chronic conditions and sample sizes across groups and measurement timepoints.

Output style: values are concise extraction-sheet entries. Give the core answer
once, with no introductory sentence, source commentary or repeated explanation.
Use compact phrases and semicolon-separated timepoint entries. Put table-label
ambiguities, source discrepancies, explanations of missing data, calculation
details and additional descriptive context in the corresponding evidence.note.
Keep qualifiers in values when needed to distinguish which group, timepoint,
denominator or analysis a number represents. Preserve all relevant timepoints
within the per-field word limits at the end of this prompt by compressing wording,
not by dropping them.

Preferred condition labels (parent categories; stage and subtype go in details): """ + preferred_labels() + """
"""

PROMPT = make_prompt(
    'participant_characteristics', FIELDS,
    instructions=PARTICIPANT_RULES,
)
