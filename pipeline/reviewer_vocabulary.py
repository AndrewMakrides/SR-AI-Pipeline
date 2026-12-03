"""The reviewers' dropdown lists (golden_reviewed_v1/v2), kept import-free so prompts and code share them."""

# Column AG dropdown in golden_reviewed_v1 (the reviewers rewrote it on 2026-10-30).
CONTROL_TYPES = ("Active/attention control", "Brief mindfulness training", "Educational control",
                 "Health Enhancement Program (HEP)", "Mind-wandering", "N/A", "N/R", "TAU",
                 "Wait-listed", "Enhanced TAU")

# Column H dropdown, plus "Qualitative", which a reviewer requested on H27 ("Just 'qualitative'
# not 'qualitative study'").
DESIGN_TAGS = ("Randomized controlled trial", "Acceptability and feasibility study", "Pilot study",
               "Observational", "Longitudinal", "Cross-sectional", "Prospective", "Exploratory",
               "Uncontrolled/Single-arm", "Unblinded", "Single-blinded", "Double-blinded",
               "Non-randomized controlled trial (quasi-experimental)", "Multicentre", "Qualitative")
# "Mixed-methods feedback survey": reviewer feedback, 2026-11-02 (Breslow), both methods in the Type column.
QUALITATIVE_TYPES = ("Semi-structured qualitative individual interviews", "Semi-structured phone interviews", "Focus group",
                     "Mixed-methods feedback survey", "N/A")
