"""Fictional formatting examples and per-field length limits.

The examples are fictional by design: no evaluated-paper or Golden Dataset
answer appears here. They show the shape and length of a Golden-style cell, not
evidence or complete model responses. The word limits (``golden-length-v3``)
are about 1.5x the Golden Dataset's median cell length per field, so a value
that respects them reads like a reviewer's spreadsheet entry.
"""
import json

RULE_VERSION = "reviewer-guidance-v1"
LENGTH_VERSION = "golden-length-v3"

# Hard word limits per field. Fields not listed (numbers, short labels,
# presence flags) have no limit beyond their definition.
WORD_LIMITS = {
    "participant_characteristics": {
        "chronic_condition_details": 35,
        "n_at_each_timepoint": 40,
    },
    "meditation_group": {"prior_meditation_experience": 20},
    "control_group": {"prior_meditation_experience": 20},
    "comparator_group_1": {"prior_meditation_experience": 20},
    "comparator_group_2": {"prior_meditation_experience": 20},
    "meditation_intervention": {
        "intervention_type": 5,
        "intervention_dose": 15,
        "intervention_description": 120,
    },
    "control_condition": {
        "intervention_type": 5,
        "intervention_dose": 15,
        "intervention_description": 35,
    },
    "comparator_condition": {
        "intervention_dose_1": 15,
        "intervention_description_1": 40,
        "intervention_dose_2": 15,
        "intervention_description_2": 40,
    },
    "baseline_moderator_measures": {
        "characteristics_measures": 20,
        "characteristics": 80,
    },
    "psychological_measures": {
        "psychological_measure_type": 45,
        "psychological_measure_details": 80,
        "psychological_timepoints": 12,
        "psychological_outcomes": 250,
        "psychological_key_results": 55,
    },
    "biological_measures": {
        "biological_measure_type": 25,
        "biological_measure_details": 80,
        "biological_timepoints": 12,
        "biological_outcomes": 200,
        "biological_key_results": 50,
    },
    "neural_measures": {
        "neuroimaging_measure_type": 25,
        "neuroimaging_measure_details": 80,
        "neuroimaging_timepoints": 12,
        "neuroimaging_outcomes": 200,
        "neuroimaging_key_results": 55,
    },
    "phenomenological_assessment": {
        "qualitative_method_type": 10,
        "qualitative_method_details": 80,
        "qualitative_timepoints": 12,
        "qualitative_outcomes": 160,
        "qualitative_key_results": 45,
    },
    "other": {
        "adherence": 20,
        "adherence_details": 40,
        "attrition": 40,
        "notes": 40,
    },
}

# The shape a Golden-style cell takes, per category. One line per rule.
SHAPES = {
    "participant_characteristics": [
        "chronic_condition_details: one clause giving stage/severity and the one or two "
        "eligibility facts that define the clinical population; no criteria lists.",
        "n_at_each_timepoint: one entry per visit in the form 'Timepoint: n (IG) and n (CG)', "
        "using the source arm labels; no recruitment flow and no per-measure denominators "
        "unless a measure's sample differs materially.",
    ],
    "meditation_group": ["prior_meditation_experience: one clause (eligibility rule or reported experience)."],
    "control_group": ["prior_meditation_experience: one clause (eligibility rule or reported experience)."],
    "comparator_group_1": ["prior_meditation_experience: one clause (eligibility rule or reported experience)."],
    "comparator_group_2": ["prior_meditation_experience: one clause (eligibility rule or reported experience)."],
    "meditation_intervention": [
        "intervention_dose: 'N weekly M-minute sessions' plus retreat/home practice if prescribed; nothing else.",
        "intervention_description: core practices, format, facilitator and adaptations in two or three sentences, "
        "then the parts of a session with their minutes when the paper gives them (and nothing about parts it does not give); no materials or participant details.",
    ],
    "control_condition": [
        "intervention_description: one clause naming what the control arm received (and when it was offered the programme), "
        "starting with the authors' own label when it differs from Type.",
    ],
    "comparator_condition": [
        "dose: 'N weekly M-minute sessions' plus home practice if prescribed; description: one or two clauses.",
    ],
    "baseline_moderator_measures": [
        "characteristics_measures: a comma-separated list of trait names only, excluding age, sex and outcome instruments, "
        "but including clinical measures taken at baseline only (for example lung function, BMI).",
        "characteristics: one or two sentences on reported differences and notable sample traits, each quantified (percentage beside mostly/predominantly, mean (SD) of a marking trait, subtype percentages, the numbers behind a difference); no test statistics.",
    ],
    "psychological_measures": [
        "measure type: 'Full name (ABBR)' per instrument, comma-separated.",
        "details: 'Instrument: measures <construct>; items; scoring' per instrument.",
        "timepoints: comma-separated visit labels only.",
        "outcomes: one clause per finding with its M (SD), every reported effect size labelled, the p-value as "
        "reported (with its 95% CI when the paper gives one) and the verdict in words (significant / not significant). key results: a few sentences without numbers.",
    ],
    "biological_measures": [
        "measure type: 'Full name (ABBR)' per marker, comma-separated; timepoints: comma-separated visit labels only.",
        "details: 'Measure: measures <construct>; units' per marker.",
        "outcomes: one clause per finding with its M (SD), every reported effect size labelled, the p-value as "
        "reported (with its 95% CI when the paper gives one) and the verdict in words (significant / not significant). key results: a few sentences without numbers.",
    ],
    "neural_measures": [
        "measure type: modality names, comma-separated; timepoints: comma-separated visit labels only.",
        "details: 'Modality: measures <construct or signal>; condition; analysis' per modality.",
        "outcomes: one clause per finding with its M (SD), every reported effect size labelled, the p-value as "
        "reported (with its 95% CI when the paper gives one) and the verdict in words (significant / not significant). key results: a few sentences without numbers.",
    ],
    "phenomenological_assessment": [
        "method type: method names, comma-separated, never joined with 'and'; timepoints: comma-separated visit labels only.",
        "outcomes: one concise sentence per theme or barrier with what participants valued, experienced or recommended; "
        "key results: a few sentences on what participants reported.",
    ],
    "other": [
        "adherence: the threshold and the count that met it (or that it was unreported).",
        "attrition: per-arm losses with reasons, e.g. 'IG 2/28 (reason, reason); CG 1/27 (reason unreported)'.",
        "notes: design limitations a reviewer needs (non-randomized, pilot, no control, wait-list comparison "
        "only), not source-conflict or packet-coverage audits, which belong in evidence.note.",
    ],
}

CATEGORY_EXAMPLES = {
    "participant_characteristics": {
        "chronic_conditions": "Asthma",
        "chronic_condition_details": "Persistent asthma on stable inhaled treatment, no other significant medical or psychiatric illness",
        "n_at_each_timepoint": "Baseline: 28 (IG) and 27 (CG). 9 weeks: 26 (IG) and 25 (CG). 4 months: 22 (IG) and 24 (CG)",
    },
    "meditation_group": {
        "mean_age_sd": "48.2 (6.4)",
        "prior_meditation_experience": "No regular meditation practice in the past year (eligibility)",
    },
    "control_group": {
        "mean_age_sd": "49.1 (7.2)",
        "prior_meditation_experience": "No regular meditation practice in the past year (eligibility)",
    },
    "comparator_group_1": {"mean_age_sd": "47.6 (6.1)"},
    "comparator_group_2": {"mean_age_sd": "Median 46; range 32–61 (mean/SD unreported)"},
    "meditation_intervention": {
        "intervention_type": "MBSR",
        "intervention_dose": "7 weekly 90-minute sessions plus 15 min/day home practice",
        "intervention_description": "Group MBSR led by a trained instructor: body scan, sitting and walking meditation, mindful movement and discussion. Chair-based movement replaced standing exercises and breath awareness was adapted to asthma symptoms. Sessions: check-in (10 min), guided meditation (40 min), mindful movement (20 min), discussion and home-practice planning (20 min).",
    },
    "control_condition": {
        "intervention_type": "Wait-listed",
        "intervention_dose": "N/A",
        "intervention_description": "Wait-list; offered the programme after the 4-month follow-up",
    },
    "comparator_condition": {
        "intervention_type": ["CBT", "CBT"],
        "intervention_dose_1": "5 weekly 50-minute sessions plus 10 min/day home exercises",
        "intervention_description_1": "Individual cognitive restructuring and behavioural exercises with a clinical psychologist",
        "intervention_dose_2": "5 weekly 50-minute sessions plus 10 min/day home exercises",
        "intervention_description_2": "Group cognitive restructuring and behavioural exercises with a clinical psychologist",
    },
    "baseline_moderator_measures": {
        "characteristics_measures": "Education, Marital status, Smoking status, Asthma duration, Inhaled steroid dose",
        "characteristics": "No significant baseline differences between groups. Mostly female (78%) and highly educated (62% degree or higher), mean age 46 (SD 11), limiting generalizability as the authors note.",
    },
    "psychological_measures": {
        "psychological_measure_type": "Example Symptom Inventory (ESI-12), Perceived Stress Scale (PSS-10)",
        "psychological_measure_details": "ESI-12: measures symptom burden; 12 items scored 0–3; higher totals indicate greater burden. PSS-10: measures perceived stress over the past month; 10 items scored 0–4.",
        "psychological_timepoints": "Baseline, 9 weeks post-intervention, 4 months post-intervention",
        "psychological_outcomes": "Symptom burden (ESI-12), the primary outcome, at 9 weeks, meditation (M = 14.2; SD = 5.1) vs control (M = 16.6; SD = 5.4): between-group (M diff. = −2.4 points; 95% CI −4.6 to −0.2); (Cohen's d = −0.3); p = 0.03, significant. Perceived stress (PSS-10) at 9 weeks, between-group (M diff. = −1.1 points); p = 0.21, not significant. Neither difference was maintained at 4 months (p > 0.05, not significant).",
        "psychological_key_results": "Symptom burden (ESI-12) and perceived stress (PSS-10) improved more with meditation than control at 9 weeks; the differences were not sustained at 4 months.",
    },
    "biological_measures": {
        "biological_measure_type": "Resting heart rate",
        "biological_measure_details": "Resting heart rate: measures cardiac autonomic arousal; beats/minute after five minutes of seated rest.",
        "biological_timepoints": "Baseline, 9 weeks post-intervention",
        "biological_outcomes": "Resting heart rate at 9 weeks, meditation (M = 64; SD = 8 beats/minute) vs control (M = 67; SD = 9): between-group (M diff. = −3 beats/minute); (Hedges' g = −0.4); p = 0.04, significant.",
        "biological_key_results": "Resting heart rate was lower with meditation than control at 9 weeks; clinical importance was not established.",
    },
    "neural_measures": {
        "neuroimaging_measure_type": "EEG",
        "neuroimaging_measure_details": "EEG: measures resting alpha-band power; eyes-closed recording.",
        "neuroimaging_timepoints": "Baseline, post-programme",
        "neuroimaging_outcomes": "Alpha power post-programme, between-group (M diff. = 0.6 microvolt-squared); p < 0.05, significant.",
        "neuroimaging_key_results": "Resting alpha activity (EEG) increased more with meditation than control; a functional mechanism was not established.",
    },
    "phenomenological_assessment": {
        "qualitative_method_type": "Focus group, Semi-structured interviews",
        "qualitative_method_details": "Focus groups and interviews: measure experiences of coping with symptoms after the programme; thematic analysis.",
        "qualitative_timepoints": "Post-programme, 3-month follow-up",
        "qualitative_outcomes": "Acceptance: participants described noticing symptoms without fighting them and valued the body scan for this. Calmer flares: several said breathing practice helped them respond to flares without panic. Barrier: practice was hard to sustain during flares, and participants recommended shorter recordings for those days.",
        "qualitative_key_results": "Participants described accepting their symptoms more and responding to flares more calmly, while flares remained a barrier to regular practice.",
    },
    "other": {
        "adherence": "Analysis required 5 of 7 sessions; actual attendance distribution unreported",
        "adherence_details": "Attendance logs decided analysis eligibility. More reported home practice correlated with lower symptom burden; causation was not established.",
        "attrition": "IG 2/28 (ill-health 1, relocation 1); CG 1/27 (reason unreported); non-completers had longer asthma duration (p = .04)",
        "notes": "Single-site pilot; outcomes after the wait-list group received the programme were pre-post only",
    },
}


def length_block(category: str) -> str:
    """Render the word limits and cell shapes for a category (empty if none)."""
    limits = WORD_LIMITS.get(category)
    shapes = SHAPES.get(category, [])
    if not limits and not shapes:
        return ""
    lines = ["\n\n## Length and shape (" + LENGTH_VERSION + ")",
             "Values are spreadsheet cells. Hard word limits, shorter preferred; compress "
             "wording rather than drop a timepoint, group or finding. Never repeat rule "
             "wording, instructions or caveats inside a value; explanations go in evidence.note."]
    if limits:
        lines.append("Limits: " + "; ".join(f"{field} <= {limit} words" for field, limit in limits.items()) + ".")
    lines.extend("- " + shape for shape in shapes)
    return "\n".join(lines) + "\n"


def example_block(category: str) -> str:
    """Use fictional source-supported fragments only in affected categories."""
    example = CATEGORY_EXAMPLES.get(category)
    if example is None:
        return ""
    extra = (
        " For this example the source explicitly identifies two distinct CBT arms; "
        "the ordered array preserves their association, while reviewer display uses plain labels."
        if category == "comparator_condition" else ""
    )
    return (
        length_block(category)
        + "\n## Fictional formatting example (" + RULE_VERSION + ")\n"
        "Assume the fictional source explicitly supports these facts. These are value "
        "fragments, not source evidence or a full response. Use the actual supplied "
        "paper for all answers and evidence; never copy the example's facts. Match their "
        "length and shape."
        + extra + "\n" + json.dumps(example, ensure_ascii=False, indent=2) + "\n"
    )
