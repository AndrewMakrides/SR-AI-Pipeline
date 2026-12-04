# Field dictionary

*Status: current reference. This page is generated from `pipeline/field_catalog.py` by `scripts/render_field_dictionary.py`, and a test checks that it matches. Do not edit it by hand.*

The workbook has 74 columns in 15 sections (the code calls a section a *category*). The extraction model answers 70 of them. The other 4 are workflow columns, filled by code or by the review team, and are marked below. Each entry gives the rule the extraction prompt carries, word for word, and what to record when the information is missing or does not apply. Every field also follows the six [recording conventions (R1–R6)](../PROJECT_PLAN.md#recording-conventions).

Definition version: `reviewer-guidance-v1`. `N/R` means not reported and `N/A` means not applicable. Examples are fictional or illustrative, never an answer from a reviewed paper. [The same definitions as JSON](../schemas/v2/field_catalog_reviewer_v1.json) · [How a rule is changed](RULE_CHANGES.md) · [Glossary](GLOSSARY.md)

## Sections

- [Study characteristics](#study-characteristics): columns A to I
- [Participant characteristics](#participant-characteristics): columns J to M
- [Meditation group](#meditation-group): columns N to Q
- [Control group](#control-group): columns R to U
- [Comparator group 1](#comparator-group-1): columns V to Y
- [Comparator group 2](#comparator-group-2): columns Z to AC
- [Meditation intervention](#meditation-intervention): columns AD to AF
- [Control condition](#control-condition): columns AG to AI
- [Comparator condition](#comparator-condition): columns AJ to AN
- [Baseline moderator measures](#baseline-moderator-measures): columns AO to AP
- [Psychological measures](#psychological-measures): columns AQ to AV
- [Biological measures](#biological-measures): columns AW to BB
- [Neural measures](#neural-measures): columns BC to BH
- [Phenomenological assessment](#phenomenological-assessment): columns BI to BN
- [Other](#other): columns BO to BV
- [Dropdown lists](#dropdown-lists)

## Study characteristics

Category key: `study_characteristics`.

### A · Study ID

- **Field:** `study_characteristics.study_id` · **Type:** ID · **Workflow column:** not answered by the extraction model
- **Rule:** Explicit review identifier in the selected PDF filename; preserve leading zeros. Never substitute author/year, DOI, page number, content hash or Golden reference ID.
- **When missing:** null if absent or ambiguous; retain the reason in Notes.
- **Example:** "004536" from study_id_004536_paper.pdf

### B · First Author

- **Field:** `study_characteristics.first_author` · **Type:** Text
- **Rule:** First author in Last name, First name(s) order; flag missing identification in notes.
- **When missing:** N/R if missing; flag an unresolved publication identity.
- **Example:** Example, Researcher

### C · Publication Year

- **Field:** `study_characteristics.publication_year` · **Type:** Year
- **Rule:** Paper publication year, integer 1900–2035 or N/R; do not confuse received/accepted/cited years. When the paper reports both an online-first and a journal issue/volume year, use the issue year and note the online year; use the online year only when no issue year is given.
- **When missing:** N/R if absent; null while unfilled.
- **Example:** 2024

### D · Title

- **Field:** `study_characteristics.paper_title` · **Type:** Text
- **Rule:** Complete published title of this paper; flag missing identification.
- **When missing:** N/R if absent; flag an unresolved publication identity.
- **Example:** Fictional meditation study

### E · Journal

- **Field:** `study_characteristics.journal` · **Type:** Text
- **Rule:** Use an approved standardized journal label only when the explicit mapping below applies; otherwise use the published journal name written in full as printed on the paper (Behavioral Sleep Medicine, never Behav Sleep Med.). Keep the full reported name, complete source wording and applied mapping in evidence.note. Omit publisher, issue, volume and pages. Do not truncate unrecognized titles or invent abbreviations. Applying an approved mapping uses basis=interpreted with source anchors and the mapping identified in notes. If the journal name is not printed in the supplied text but a cited running head, journal abbreviation or DOI that unambiguously encodes the journal identifies it (for example 10.1007/s12671 for Mindfulness, 10.1590/2175-8239-JBN for Brazilian Journal of Nephrology), record the full journal name with basis=interpreted and cite the identifier in notes; use N/R when the identifier is ambiguous.
- **When missing:** N/R if absent; do not invent a journal or an unapproved short label.
- **Example:** Multiple Sclerosis Journal (approved mapping example)

### F · DOI

- **Field:** `study_characteristics.doi` · **Type:** Text
- **Rule:** Bare DOI identifier, not a URL; N/R if absent. Flag conflicting identifiers.
- **When missing:** N/R if absent; do not silently select a conflicting DOI.
- **Example:** N/R

### G · Country

- **Field:** `study_characteristics.country` · **Type:** Text
- **Rule:** Use the explicitly reported study/recruitment country or countries first. An explicit study location takes precedence over a different oversight-institution country. If no explicit location establishes country, the established country of an institution genuinely overseeing this study, including study-specific ethics oversight, is sufficient. Do not require a separate recruitment-country statement or multiple converging clues. A mere author affiliation or cited study's location is insufficient. For the oversight route use basis=interpreted and record the institution, oversight role, country evidence and accepted rule in notes with anchors. Do not invent an institution's country from familiarity. Preserve unresolved competing oversight countries for review rather than silently selecting one.
- **When missing:** N/R when location cannot be established; preserve competing oversight evidence for case review.
- **Example:** Australia

### H · Study Design

- **Field:** `study_characteristics.study_design` · **Type:** Text; vocabulary H
- **Rule:** Concise, comma-separated design labels, starting with the primary design, using the preferred design labels listed in this prompt whenever one fits (a design they do not cover keeps its own short label). Blinding of assessors, analysts or one other role alone is Single-blinded; participants and clinicians or assessors both blinded is Double-blinded; say Unblinded only when the paper states that nobody was blinded. Preserve experimental/observational status, comparison, established random allocation and relevant timing features. Random recruitment does not establish random allocation; do not infer blinding from silence. Prospective is the label for any interventional study that enrols participants and then follows them (every trial, pilot or single-arm programme with a post-baseline assessment), whether or not the authors use the word; Longitudinal is reserved for an observational cohort followed over time with no assigned intervention; a study never carries both. Mixed-methods is not a design label: a study with both quantitative and qualitative components carries its quantitative design labels here and records the qualitative work under the phenomenological columns; Qualitative is a design label only for a study whose primary design is qualitative. Add any other qualifier only where the methods report that feature itself or the authors use the word (Acceptability and feasibility study when feasibility or acceptability is a stated aim; Pilot study when they call it a pilot; Single-blinded only when a blinded role is described); never add a label because the design could carry it. Do not force a universal qualifier ranking. When the methods support a label that conflicts with the authors' label (authors say unblinded but analysts were blinded), the methods win: record the methods-supported label and note the label the authors use in Notes; use interpreted and explain the rule. If the design remains unresolved, use supported partial wording or N/R with source_conflict, as appropriate. Distinguish multiple experiments in notes without silently choosing one or rescreening. Keep recruitment, arms, instruments and visit-schedule explanations in evidence.note.
- **When missing:** N/R if design cannot be established after review; preserve defensible partial wording and flag unresolved conflict. R6 governs unreviewed or incomplete source coverage.
- **Example:** Illustrative (fictional): Nonrandomized controlled study, prospective; authors' conflicting 'randomized' label and allocation concern retained in Notes.

### I · Meets critieria for inclusion?

- **Field:** `study_characteristics.meets_inclusion_criteria` · **Type:** Eligibility · **Workflow column:** not answered by the extraction model
- **Rule:** Confirmation for an already-screened study, not a new screening decision. The pipeline's inclusion check writes it after extraction from the extracted fields and the review's criteria (pipeline/eligibility_criteria.py: study type, meditation-centred intervention, chronic physical condition, majority rules): Yes when no extracted field points to an exclusion concern; Yes\* when any check raises a potential exclusion; No when the check is certain of a clear exclusion (the whole sample in an excluded condition class, an excluded design or record type, an excluded practice as the intervention itself, a retracted article); in both cases the brief reason is appended to Notes as 'Inclusion: reason (column)'. A fact that is merely not reported is not a concern on its own. For several experiments, follow the existing screening decision and identify the extracted experiment in Notes; do not silently rescreen (R1, R6). Target values are Yes, Yes\* or No (reviewer rule, 2026-10-25, Inclusion_Exclusion.docx and the reviewer's answers, 2026-10-27); null only while the check has not run, never Unclear, N/R or N/A.
- **When missing:** Target values are Yes, Yes\* or No. Null only while the inclusion check has not run; it is not Unclear, N/R or N/A.
- **Example:** Illustrative (fictional): Yes after confirmation; null with Notes stating the explicit exclusion concern and its source.

## Participant characteristics

Category key: `participant_characteristics`.

### J · Chronic Condition(s) (type)

- **Field:** `participant_characteristics.chronic_conditions` · **Type:** Text; vocabulary J
- **Rule:** List recruitment-defining chronic condition names only, using consistent supported names and no parenthetical qualifiers. Name the parent condition category, not its stage, subtype or treatment, using the preferred condition labels listed in this prompt when one fits (a dialysis or end-stage renal disease sample is Chronic kidney disease; a Crohn disease or ulcerative colitis sample is IBD); a condition not on the list takes its usual clinical name for review. Put stage, subtype (ESRD on haemodialysis, Crohn disease), severity and comorbidity context in Chronic condition details. Distinguish a mixed sample from co-occurring conditions; do not promote incidental symptoms or outcome constructs into recruitment conditions (R1). List only chronic physical conditions the review includes; a co-occurring condition from an excluded class (depression or another psychiatric condition, chronic pain, insomnia, cancer) goes in Chronic condition details, even when it was an eligibility requirement (an HIV sample with comorbid chronic pain is HIV). Two included conditions are both listed (HIV, CVD), with Details saying whether they are comorbid or separate populations. A sample recruited for a cardiac diagnosis or event or under cardiac care (patients after a myocardial infarction, heart failure, coronary disease) is CVD, with the event in Details; Post-MI is the label only when the paper defines the sample by the past event alone and reports no cardiovascular disease.
- **When missing:** N/R if the defining condition cannot be established after review. Retain supported names and flag ambiguity over mixed versus co-occurring conditions in Notes; R6 applies.
- **Example:** Asthma

### K · Chronic condition details

- **Field:** `participant_characteristics.chronic_condition_details` · **Type:** Text
- **Rule:** Briefly describe the clinical population: materially relevant stage, subtype, severity/activity, duration, diagnosis, treatment status and comorbidity/exclusion context. Name the subtype or stage behind the parent category in Type (end-stage renal disease on thrice-weekly haemodialysis; earlier stages included or not) and give the percentage of the sample in each subtype when reported (70% Crohn disease, 30% ulcerative colitis). Name co-occurring conditions here (comorbid depression, comorbid chronic pain) and, when Type lists two conditions, say whether they are comorbid in the same participants or separate populations. Distinguish eligibility restrictions from observed characteristics and eligible from represented subtypes; use all types only if explicit. Exclusion criteria do not prove observed absence. Omit age/language requirements and full inclusion/exclusion checklists from both this value and routine evidence notes; retain only a restriction or conflict essential to clinical meaning. Do not invent an umbrella diagnosis or broaden subtypes (R1).
- **When missing:** Retain supported details and identify missing subtype/restriction information or conflicts in Notes. Use N/R when no relevant detail is reported after review; do not invent a clinically convenient summary (R6).
- **Example:** Persistent asthma on stable inhaled treatment, no other significant medical or psychiatric illness

### L · Total (N)

- **Field:** `participant_characteristics.total_sample_n` · **Type:** Count
- **Rule:** Overall number of participants in the study sample being described, using the reported sample definition. Use the sample stage the baseline characteristics table reports (randomised or analysed, whichever it gives), or the participant flow's randomized/enrolled count only when no baseline table reports the sample. The total N and every group N describe that one stage, so the group Ns sum to the total N; counts from any other stage belong in n_at_each_timepoint. Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the answer is settled and other stages are not reconsidered. Qualify population/timepoint in evidence, preserve alternative counts in n_at_each_timepoint or notes, and retain conflicts. Missing baseline alone does not require N/R. Use N/R only when no defensible reported count or permitted complete baseline sum is established.
- **When missing:** Do not force N/R solely because a preferred starting count is absent. Use N/R when no defensible count can be established after review; retain unresolved populations/conflicting counts and their sources in Notes. R6 governs coverage and review state.
- **Example:** Illustrative (fictional): 38, qualified in Notes as the reported analyzed study sample; 40 allocated retained in N at each timepoint.

### M · N at each time point

- **Field:** `participant_characteristics.n_at_each_timepoint` · **Type:** Text
- **Rule:** Use compact chronological sample-size entries: timepoint, group and count, with the counted population/entity only where needed. Label the meditation arm IG and the control arm CG; when the other arm is an active programme rather than a control (two treatments compared), label both arms by their short programme names (BMT, BBTI) so the labels cannot be swapped; a further arm takes its short programme name (CBT); never G1, G2 or group numbers. Preserve relevant reported timepoints and distinguish attendance, questionnaire/complete-data samples, valid specimens and analyzed samples. Omit screening/allocation-flow narratives and loss reasons, which belong in Attrition. Use n/N only when both numbers and their relationship are supported. Preserve reported percentages without new conversion, never carry a count to an unsupported visit, and never infer withdrawal from missing visits/specimens or analysis exclusions. Retain unresolved attribution and conflicts in evidence (R2).
- **When missing:** Keep known counts/percentages and identify unreported counts, unclear populations or conflicts in Notes. Distinguish an unreported count from a visit that did not occur. N/R when no relevant counts are reported after review; R6 applies.
- **Example:** Baseline: 28 (IG) and 27 (CG). 9 weeks: 26 (IG) and 25 (CG). 4 months: 22 (IG) and 24 (CG)

## Meditation group

Category key: `meditation_group`.

### N · N

- **Field:** `meditation_group.participant_n` · **Type:** Count
- **Rule:** Number of participants in the meditation group, using its reported population/sample definition. Use the stage the baseline characteristics table reports for this group (randomised or analysed, whichever it gives), or the participant flow's allocated count only when no baseline table reports the sample; the total N and every group N describe that one stage, so the group Ns sum to the total N. Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the answer is settled and other stages are not reconsidered. Retain other stages and alternative counts in evidence or N at each timepoint. N/A only for confirmed group absence; missing baseline alone does not require N/R.
- **When missing:** N/A for a confirmed absent group; N/R when the group exists but no defensible count is established after review. Missing preferred starting N alone does not force N/R. Retain uncertain assignment/timepoint and conflicting counts in Notes; R6 applies.
- **Example:** Illustrative (fictional): 19 for the meditation group, identified in Notes as analyzed participants; allocated N=20 retained separately.

### O · Mean Age (SD)

- **Field:** `meditation_group.mean_age_sd` · **Type:** Text
- **Rule:** Report age for the correct meditation group and population as Mean (SD) only when both are reported, preferring the baseline sample used for participant_n over completer or analysed-subset ages; normalize Mean ± SD to Mean (SD); the cell then holds those two numbers and nothing else (no median, IQR, range, units or comment, even when the paper reports them as well; they go in evidence). Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope.
- **When missing:** N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6).
- **Example:** 48.2 (6.4)

### P · Female (N)

- **Field:** `meditation_group.female_n` · **Type:** Count
- **Rule:** Explicitly reported female count (women when the paper reports gender, female sex when it reports sex; counted as the women or female category the paper reports, without adding other gender categories), preserving source terminology and population/timepoint, or source inputs for the permitted conversions, which Python computes: a reported percentage that refers to the N of this group (rounded to the nearest whole number), the group N minus a reported male count, or the group N itself when the source states that all participants or all of this group were women/female (percentage 100). Preserve percentages with unknown denominators and conflicts in notes; N/R if no permitted conversion applies, N/A if the group is confirmed absent.
- **When missing:** N/A for a confirmed absent group; N/R if no permitted conversion applies (for example a percentage stated only for the whole sample while group sizes differ). Keep the source statement, ambiguity or conflicting values in Notes; R6 applies.
- **Example:** Illustrative (fictional): 12 explicitly reported female participants in the meditation group.

### Q · Prior meditation experience

- **Field:** `meditation_group.prior_meditation_experience` · **Type:** Text
- **Rule:** Reported prior exposure or relevant eligibility restriction for this group, retaining practice type, definition and timeframe. Apply a clearly study-wide restriction across all groups its wording covers; use interpreted with its scope/rule in notes when applying shared criteria to this group. Distinguish an eligibility restriction from observed experience. No recent regular practice or classes does not mean lifetime inexperience. Explicit inexperience is substantive content, not N/R; when the source counts who had and who lacked experience, keep both counts. Retain conflicting scope for review.
- **When missing:** N/A for a confirmed absent group; N/R when prior exposure or a relevant restriction is not reported after review. Explicit absence of experience is substantive content, not a missing marker; flag conflicting scope (R6).
- **Example:** No regular meditation practice in the past year (eligibility)

## Control group

Category key: `control_group`.

### R · N

- **Field:** `control_group.participant_n` · **Type:** Count
- **Rule:** Number of participants in the control group, using its reported population/sample definition. A control group that exists only in a cited earlier study or protocol is not a group of this study: N/A. Use the stage the baseline characteristics table reports for this group (randomised or analysed, whichever it gives), or the participant flow's allocated count only when no baseline table reports the sample; the total N and every group N describe that one stage, so the group Ns sum to the total N. Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the answer is settled and other stages are not reconsidered. Retain other stages and alternative counts in evidence or N at each timepoint. N/A only for confirmed group absence; missing baseline alone does not require N/R. When the control arm is the meditation arm itself (meditation used as the active control for another treatment), its participants are reported once, under Meditation group: every Control group field is N/A, while Control condition still names the meditation control.
- **When missing:** N/A for a confirmed absent group; N/R when the group exists but no defensible count is established after review. Missing preferred starting N alone does not force N/R. Retain uncertain assignment/timepoint and conflicting counts in Notes; R6 applies.
- **Example:** Illustrative (fictional): 19 for the control group, identified in Notes as analyzed participants; allocated N=20 retained separately.

### S · Mean Age (SD)

- **Field:** `control_group.mean_age_sd` · **Type:** Text
- **Rule:** Report age for the correct control group and population as Mean (SD) only when both are reported, preferring the baseline sample used for participant_n over completer or analysed-subset ages; normalize Mean ± SD to Mean (SD); the cell then holds those two numbers and nothing else (no median, IQR, range, units or comment, even when the paper reports them as well; they go in evidence). Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope.
- **When missing:** N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6).
- **Example:** 49.1 (7.2)

### T · Female (N)

- **Field:** `control_group.female_n` · **Type:** Count
- **Rule:** Explicitly reported female count (women when the paper reports gender, female sex when it reports sex; counted as the women or female category the paper reports, without adding other gender categories), preserving source terminology and population/timepoint, or source inputs for the permitted conversions, which Python computes: a reported percentage that refers to the N of this group (rounded to the nearest whole number), the group N minus a reported male count, or the group N itself when the source states that all participants or all of this group were women/female (percentage 100). Preserve percentages with unknown denominators and conflicts in notes; N/R if no permitted conversion applies, N/A if the group is confirmed absent.
- **When missing:** N/A for a confirmed absent group; N/R if no permitted conversion applies (for example a percentage stated only for the whole sample while group sizes differ). Keep the source statement, ambiguity or conflicting values in Notes; R6 applies.
- **Example:** Illustrative (fictional): 12 explicitly reported female participants in the control group.

### U · Prior meditation experience

- **Field:** `control_group.prior_meditation_experience` · **Type:** Text
- **Rule:** Reported prior exposure or relevant eligibility restriction for this group, retaining practice type, definition and timeframe. Apply a clearly study-wide restriction across all groups its wording covers; use interpreted with its scope/rule in notes when applying shared criteria to this group. Distinguish an eligibility restriction from observed experience. No recent regular practice or classes does not mean lifetime inexperience. Explicit inexperience is substantive content, not N/R; when the source counts who had and who lacked experience, keep both counts. Retain conflicting scope for review.
- **When missing:** N/A for a confirmed absent group; N/R when prior exposure or a relevant restriction is not reported after review. Explicit absence of experience is substantive content, not a missing marker; flag conflicting scope (R6).
- **Example:** No regular meditation practice in the past year (eligibility)

## Comparator group 1

Category key: `comparator_group_1`.

### V · N

- **Field:** `comparator_group_1.participant_n` · **Type:** Count
- **Rule:** Number of participants in the first additional comparator group. Use the paper's reported group sample definition and identify its population/timepoint in N at each timepoint or Notes; retain alternative counts there. Use the stage the baseline characteristics table reports for this group (randomised or analysed, whichever it gives), or the participant flow's allocated count only when no baseline table reports the sample; the total N and every group N describe that one stage, so the group Ns sum to the total N. Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the answer is settled and other stages are not reconsidered. Retain other stages and alternative counts in evidence or N at each timepoint. Do not substitute overall N without evidence that it represents this group, silently pool/select arms, infer allocation or apply unapproved percentage arithmetic. If established relevant group labels are ambiguous, a count invariant across all supported assignments may be used; this does not establish unequal demographics or an unknown stage. Preserve group/condition identity under the common slot contract (R2).
- **When missing:** N/A for a confirmed absent group; N/R when the group exists but no defensible count is established after review. Missing preferred starting N alone does not force N/R. Retain uncertain assignment/timepoint and conflicting counts in Notes; R6 applies.
- **Example:** Illustrative (fictional): 19 for the first additional comparator group, identified in Notes as analyzed participants; allocated N=20 retained separately.

### W · Mean Age (SD)

- **Field:** `comparator_group_1.mean_age_sd` · **Type:** Text
- **Rule:** Report age for the correct first additional comparator group and population as Mean (SD) only when both are reported, preferring the baseline sample used for participant_n over completer or analysed-subset ages; normalize Mean ± SD to Mean (SD); the cell then holds those two numbers and nothing else (no median, IQR, range, units or comment, even when the paper reports them as well; they go in evidence). Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope.
- **When missing:** N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6).
- **Example:** 47.6 (6.1)

### X · Female (N)

- **Field:** `comparator_group_1.female_n` · **Type:** Count
- **Rule:** Explicitly reported female count (women when the paper reports gender, female sex when it reports sex; counted as the women or female category the paper reports, without adding other gender categories), preserving source terminology and population/timepoint, or source inputs for the permitted conversions, which Python computes: a reported percentage that refers to the N of this group (rounded to the nearest whole number), the group N minus a reported male count, or the group N itself when the source states that all participants or all of this group were women/female (percentage 100). Preserve percentages with unknown denominators and conflicts in notes; N/R if no permitted conversion applies, N/A if the group is confirmed absent.
- **When missing:** N/A for a confirmed absent group; N/R if no permitted conversion applies (for example a percentage stated only for the whole sample while group sizes differ). Keep the source statement, ambiguity or conflicting values in Notes; R6 applies.
- **Example:** Illustrative (fictional): 12 explicitly reported female participants in the first additional comparator group.

### Y · Prior meditation experience

- **Field:** `comparator_group_1.prior_meditation_experience` · **Type:** Text
- **Rule:** Reported prior exposure or relevant eligibility restriction for this group, retaining practice type, definition and timeframe. Apply a clearly study-wide restriction across all groups its wording covers; use interpreted with its scope/rule in notes when applying shared criteria to this group. Distinguish an eligibility restriction from observed experience. No recent regular practice or classes does not mean lifetime inexperience. Explicit inexperience is substantive content, not N/R; when the source counts who had and who lacked experience, keep both counts. Retain conflicting scope for review.
- **When missing:** N/A for a confirmed absent group; N/R when prior exposure or a relevant restriction is not reported after review. Explicit absence of experience is substantive content, not a missing marker; flag conflicting scope (R6).
- **Example:** Illustrative (fictional): Eligibility excluded regular meditation in the preceding 6 months; lifetime experience was not reported.

## Comparator group 2

Category key: `comparator_group_2`.

### Z · N

- **Field:** `comparator_group_2.participant_n` · **Type:** Count
- **Rule:** Number of participants in the second additional comparator group. Use the paper's reported group sample definition and identify its population/timepoint in N at each timepoint or Notes; retain alternative counts there. Use the stage the baseline characteristics table reports for this group (randomised or analysed, whichever it gives), or the participant flow's allocated count only when no baseline table reports the sample; the total N and every group N describe that one stage, so the group Ns sum to the total N. Reading a group n from the counts or percentages a baseline table prints is reading, not calculating; once the baseline-table numbers sum, the answer is settled and other stages are not reconsidered. Retain other stages and alternative counts in evidence or N at each timepoint. Do not substitute overall N without evidence that it represents this group, silently pool/select arms, infer allocation or apply unapproved percentage arithmetic. If established relevant group labels are ambiguous, a count invariant across all supported assignments may be used; this does not establish unequal demographics or an unknown stage. Preserve group/condition identity under the common slot contract (R2).
- **When missing:** N/A for a confirmed absent group; N/R when the group exists but no defensible count is established after review. Missing preferred starting N alone does not force N/R. Retain uncertain assignment/timepoint and conflicting counts in Notes; R6 applies.
- **Example:** Illustrative (fictional): 19 for the second additional comparator group, identified in Notes as analyzed participants; allocated N=20 retained separately.

### AA · Mean Age (SD)

- **Field:** `comparator_group_2.mean_age_sd` · **Type:** Text
- **Rule:** Report age for the correct second additional comparator group and population as Mean (SD) only when both are reported, preferring the baseline sample used for participant_n over completer or analysed-subset ages; normalize Mean ± SD to Mean (SD); the cell then holds those two numbers and nothing else (no median, IQR, range, units or comment, even when the paper reports them as well; they go in evidence). Keep necessary attribution/conflicts in evidence. If mean/SD is unavailable, preserve a labeled reported alternative (mean without SD, median or range) and its limitation; do not invent missing SD, estimate a mean, convert statistics, copy overall age to a group, or assign unequal unlabeled ages without support (R1, R2). Unattributable supplied ages use N/R with unresolved_attribution and the ambiguous source anchors; no age passage uses not_found_in_supplied_evidence and empty anchors/visual_anchors; omitted relevant age evidence uses incomplete_scope.
- **When missing:** N/A for a confirmed absent group; N/R when no defensible group-specific age summary is reported or attributable after review. A supported labeled alternative is not N/R merely because mean/SD is unavailable. Note conflicts or assignment gaps (R6).
- **Example:** Median 46; range 32–61 (mean/SD unreported)

### AB · Female (N)

- **Field:** `comparator_group_2.female_n` · **Type:** Count
- **Rule:** Explicitly reported female count (women when the paper reports gender, female sex when it reports sex; counted as the women or female category the paper reports, without adding other gender categories), preserving source terminology and population/timepoint, or source inputs for the permitted conversions, which Python computes: a reported percentage that refers to the N of this group (rounded to the nearest whole number), the group N minus a reported male count, or the group N itself when the source states that all participants or all of this group were women/female (percentage 100). Preserve percentages with unknown denominators and conflicts in notes; N/R if no permitted conversion applies, N/A if the group is confirmed absent.
- **When missing:** N/A for a confirmed absent group; N/R if no permitted conversion applies (for example a percentage stated only for the whole sample while group sizes differ). Keep the source statement, ambiguity or conflicting values in Notes; R6 applies.
- **Example:** Illustrative (fictional): 12 explicitly reported female participants in the second additional comparator group.

### AC · Prior meditation experience

- **Field:** `comparator_group_2.prior_meditation_experience` · **Type:** Text
- **Rule:** Reported prior exposure or relevant eligibility restriction for this group, retaining practice type, definition and timeframe. Apply a clearly study-wide restriction across all groups its wording covers; use interpreted with its scope/rule in notes when applying shared criteria to this group. Distinguish an eligibility restriction from observed experience. No recent regular practice or classes does not mean lifetime inexperience. Explicit inexperience is substantive content, not N/R; when the source counts who had and who lacked experience, keep both counts. Retain conflicting scope for review.
- **When missing:** N/A for a confirmed absent group; N/R when prior exposure or a relevant restriction is not reported after review. Explicit absence of experience is substantive content, not a missing marker; flag conflicting scope (R6).
- **Example:** Illustrative (fictional): Eligibility excluded regular meditation in the preceding 6 months; lifetime experience was not reported.

## Meditation intervention

Category key: `meditation_intervention`.

### AD · Type (e.g., MBSR, MBCT)

- **Field:** `meditation_intervention.intervention_type` · **Type:** Text; vocabulary AD
- **Rule:** Use a short, consistent programme name: MBSR, MBCT, CBT and other widely known programmes by their usual abbreviation; MBSR/MBCT for a supported combined programme; Smith's mindfulness meditation protocol when identified as that protocol. A minimally adapted version of a common programme takes the common name (MBCT-Brief, online MBSR or a shortened MBCT is MBCT or MBSR), with the adaptation in Description. A programme with its own coined name or acronym that the authors use as its name (eMBI, e-SMART/EST, MindDEC, COBMINDEX) keeps that name exactly as the authors write it, with the expansion in Description. A generic approach that the control-type list already names (Brief mindfulness training, Health Enhancement Program (HEP)) is written as that list term when it is the meditation arm too, even when the authors abbreviate it (BMT), because an abbreviation of a plain description is not a coined name. A true combination, a substantially altered programme or any less familiar programme that the authors refer to only by a descriptive name takes that full name followed by its acronym in parentheses when one is reported (Cognitive Remediation Group Therapy (CRGT)); when unsure, use the name the authors themselves use for the programme. No other explanatory parentheticals. If unnamed, use a concise source-supported name; never infer a standard protocol from familiarity. Preserve actual arm identity and name/content conflicts in evidence (R1, R5).
- **When missing:** N/A only for a confirmed absent condition; use a supported descriptive label when no formal name is given, and N/R only when neither a name nor defensible content-based type is established after review. R6 applies.
- **Example:** MBSR

### AE · Dose (e.g., minutes per day, days per week, total length of time)

- **Field:** `meditation_intervention.intervention_dose` · **Type:** Text
- **Rule:** Give only prescribed meditation intervention exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Do not write that a dose component was not reported; a missing part is simply absent from the cell and flagged in Notes only when material. Preserve the condition identity (R5).
- **When missing:** N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6).
- **Example:** 7 weekly 90-minute sessions plus 15 min/day home practice

### AF · Description

- **Field:** `meditation_intervention.intervention_description` · **Type:** Text
- **Rule:** Concisely describe the meditation intervention's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. When the paper gives the structure of a session or of an initial orientation session, give its parts in order with their minutes (check-in (15 min), meditation practice (30 min), discussion (30 min)) so the time spent on meditation practice is visible; never estimate minutes the paper does not give, and when the paper gives no breakdown say nothing about it (never write that timings or components were not reported). Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5).
- **When missing:** N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6).
- **Example:** Group MBSR led by a trained instructor: body scan, sitting and walking meditation, mindful movement and discussion. Chair-based movement replaced standing exercises and breath awareness was adapted to asthma symptoms. Sessions: check-in (10 min), guided meditation (40 min), mindful movement (20 min), discussion and home-practice planning (20 min).

## Control condition

Category key: `control_condition`.

### AG · Type

- **Field:** `control_condition.intervention_type` · **Type:** Text; vocabulary AG
- **Rule:** The control is an arm of this study: a comparison group described only in a cited study, protocol or earlier pilot by the same authors is not the control of this study, and a single-arm, qualitative or focus-group study has none (Type, Dose and Description are N/A). Use one term from this list whenever one fits: TAU (usual, routine or standard care, treatment as usual, medication only), Enhanced TAU (usual care plus a one-off information session, check-in forms or support materials), Wait-listed (any wait-list control), Educational control (an education programme that is the main activity of the arm across the study period, such as repeated education sessions or nurse-led education calls), Active/attention control (a matched non-meditation activity), Health Enhancement Program (HEP), Brief mindfulness training, Mind-wandering; another control takes its short name, written in full with its acronym in parentheses when it has one. The line between the two education terms is how much of the arm is education: a single session or materials beside usual care is Enhanced TAU; education delivered repeatedly through the programme is Educational control, even when the authors also call it usual care. The source wording and any difference between such controls go in Description. Preserve its comparison role; wait-list does not mean treatment as usual unless routine care is reported. Put what the control received, matching, and planned later treatment in Description; never imply permanently untreated controls or unsupported matching. Keep source arm identity and name/content conflicts in evidence (R1, R5).
- **When missing:** N/A for a confirmed absent control condition; N/R if neither a reported name nor supported content-based label is established after review. Unclear condition existence is not confirmed absence; retain uncertainty under R6.
- **Example:** Wait-listed

### AH · Dose (e.g., minutes per day, days per week, total length of time)

- **Field:** `control_condition.intervention_dose` · **Type:** Text
- **Rule:** Give only prescribed control condition exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Do not write that a dose component was not reported; a missing part is simply absent from the cell and flagged in Notes only when material. Preserve the condition identity (R5). Use N/A when the control is not an intervention during the comparison period; describe later offered treatment in Description rather than assigning it as control dose.
- **When missing:** N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6).
- **Example:** N/A

### AI · Description

- **Field:** `control_condition.intervention_description` · **Type:** Text
- **Rule:** Concisely describe the control condition's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5). Describe the comparison period and any later intervention separately; a wait-list is not permanently untreated. When the label the authors use for the control differs from Type (they call it an active control and Type is Enhanced TAU), start with their name for it and how they describe it.
- **When missing:** N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6).
- **Example:** Wait-list; offered the programme after the 4-month follow-up

## Comparator condition

Category key: `comparator_condition`.

### AJ · Type

- **Field:** `comparator_condition.intervention_type` · **Type:** ComparatorTypes; vocabulary AJ
- **Rule:** Keep an ordered internal array of concise comparator condition names, one per approved slot, such as CBT. A non-meditation comparator takes the same terms as the control condition (TAU, Wait-listed), with the source wording in its Description; any other comparator follows the programme-naming rule: a coined name the authors use for the programme stays exactly as written, a generic approach that the control-type list names (Brief mindfulness training) takes the list term even when the authors abbreviate it, and a descriptively named programme takes its full name followed by its acronym in parentheses (Brief Behavioral Treatment for Insomnia (BBTI), Cognitive Rehabilitation Therapy (CRT)) unless it is as widely known as CBT or MBSR; when in doubt, use the name the authors themselves use. Use no other explanatory parentheticals; adaptations and programme content belong in the matching Description. Slot order links each type to its participant group, dose and description. Preserve duplicate labels, absent/unknown placeholders and compound programmes; never deduplicate, reorder, pool or split arms. A comparator may include meditation. Preserve source arm names and material name/content conflicts in evidence. Reviewer-facing display renders plain labels while internal associations remain intact (R1, R5).
- **When missing:** Per-slot N/R means an existing condition's type remains unreported after review; N/A means confirmed absence; null means unfilled/unresolved review state. ['N/A'] is the all-absent sentinel only when both slots are confirmed absent. A one-element array requires confirmed absence of slot 2; do not truncate an unknown second slot. Apply the common structural contract and R6.
- **Example:** ['CBT', 'CBT']

### AK · Dose (e.g., minutes per day, days per week, total length of time) - 1

- **Field:** `comparator_condition.intervention_dose_1` · **Type:** Text
- **Rule:** Give only prescribed first comparator condition exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Do not write that a dose component was not reported; a missing part is simply absent from the cell and flagged in Notes only when material. Preserve the condition identity (R5).
- **When missing:** N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6).
- **Example:** 5 weekly 50-minute sessions plus 10 min/day home exercises

### AL · Description - 1

- **Field:** `comparator_condition.intervention_description_1` · **Type:** Text
- **Rule:** Concisely describe the first comparator condition's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5).
- **When missing:** N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6).
- **Example:** Individual cognitive restructuring and behavioural exercises with a clinical psychologist

### AM · Dose (e.g., minutes per day, days per week, total length of time) - 2

- **Field:** `comparator_condition.intervention_dose_2` · **Type:** Text
- **Rule:** Give only prescribed second comparator condition exposure: session count, length/frequency, programme duration where relevant, component timings (meditation versus other activities), and prescribed home/independent practice. Distinguish optional, encouraged and required practice and material subgroup schedules. Do not calculate unsupported totals. Attendance, completed practice and adherence thresholds belong in Adherence/Adherence details; non-dose programme content belongs in Description. Do not write that a dose component was not reported; a missing part is simply absent from the cell and flagged in Notes only when material. Preserve the condition identity (R5).
- **When missing:** N/A for a confirmed absent condition or genuinely inapplicable dose; N/R when exposure/dose applies but is unspecified after review. Keep reported components and flag missing parts, flexible schedules or conflicting reports in Notes (R6).
- **Example:** 5 weekly 50-minute sessions plus 10 min/day home exercises

### AN · Description - 2

- **Field:** `comparator_condition.intervention_description_2` · **Type:** Text
- **Rule:** Concisely describe the second comparator condition's core practices and other essential components, purpose, delivery format, facilitator role, relevant setting, adaptations and co-interventions. Put adaptations here even when Type remains MBSR. Distinguish planned from delivered content; retain material care/support differences without inventing matching. Do not import standard procedures from a familiar programme name. Avoid repeating the schedule, participant characteristics, attendance or detailed materials/administration unless essential to interpretation; preserve substantive source conflicts in evidence (R5).
- **When missing:** N/A for a confirmed absent condition; otherwise retain the supported description and identify missing details. N/R if no description is available after review. Preserve discrepancies and actual-versus-planned uncertainty in Notes (R6).
- **Example:** Group cognitive restructuring and behavioural exercises with a clinical psychologist

## Baseline moderator measures

Category key: `baseline_moderator_measures`.

### AO · Characteristics / moderators (type) (e.g. ethnicity, socioeconomic status, pre-intervention meditation frequency)

- **Field:** `baseline_moderator_measures.characteristics_measures` · **Type:** Text; vocabulary AO
- **Rule:** Return a bare list of measured baseline characteristic/moderator types, with short consistent names only. Never include gender/sex already covered by group fields, lead-in text, parenthetical subtype lists, results, correlations or explanations of analytical use. Include a characteristic explicitly measured even when its values are absent, and clinical or physiological measures recorded at baseline or screening only (for example lung function or BMI taken once), which the outcome categories mark Present = No. A procedure performed on the participants at screening to characterise or select them (medical history, physical examination, a diagnostic interview such as the MINI) is a measured characteristic, named by the procedure; an eligibility threshold alone (an age range, a required score) is not. Do not call a correlate a moderator without the reported analysis; place meaningful analytical role and findings in Measures (R1, R4).
- **When missing:** Retain named measured characteristics when their results are unavailable; lack of table values is not N/A. N/R when measurement is not established after review; flag conflicting Methods/Results/table accounts in Notes. R6 applies.
- **Example:** Education, Marital status, Smoking status, Asthma duration, Inhaled steroid dose

### AP · Measures

- **Field:** `baseline_moderator_measures.characteristics` · **Type:** Text
- **Rule:** Write a short sentence-style summary of reported significant baseline group differences, or reported lack of such differences, and the overall population composition, overrepresented subgroups and source-supported generalizability limits. Quantify the description: put the percentage beside words like mostly or predominantly (mostly Black (80%)), give the mean (SD) of a continuous trait that marks the sample (predominantly obese, mean BMI 32 (SD 5)), the percentage in each condition subtype, and the numbers behind any reported between-group difference (IG 54% vs CG 38% women). When the paper reports gender categories beyond men and women, give their percentages and say whether Female (N) counts women or female sex (44.4% cis women, 4.4% trans men, 4.4% non-binary; Female (N) counts cis women). Do not copy whole baseline tables or every descriptive value; absence of a reported test is not proof of no differences, and nonsignificance is not equivalence. Include material moderator/predictor roles when supported without promoting correlation to moderation. Generalizability belongs here rather than duplicated in Notes; do not invent limits from demographics alone (R1, R4).
- **When missing:** Retain supported characteristic/role information and identify absent results; N/R if none can be established after review. Note measurement/role uncertainty and source conflicts rather than inventing a baseline or moderation finding (R6).
- **Example:** No significant baseline differences between groups. Mostly female (78%) and highly educated (62% degree or higher), mean age 46 (SD 11), limiting generalizability as the authors note.

## Psychological measures

Category key: `psychological_measures`.

### AQ · Present? (Yes/No)

- **Field:** `psychological_measures.psychological_outcome_present` · **Type:** Presence
- **Rule:** Whether psychological outcomes were assessed in this study, independently of whether usable or significant results were reported. Yes when Methods or other study evidence describe the measure being administered at least once after baseline (mid-intervention, post-intervention or follow-up), whether or not its results are reported in this paper. No when the measure was taken at baseline or screening only, or not at all; a baseline-only measure is listed under Baseline/Moderator characteristics instead, and Presence No makes every other field in this category N/A. A paper with no such measure at all is No, not unresolved (R3). Psychological measures include patient-reported questionnaires of mental health, stress, mindfulness, quality of life, disease-specific symptom control or impact (for example AQLQ, ACQ), pain perception, medication adherence and health behaviours; interview or focus-group themes and programme-satisfaction ratings belong to Phenomenological assessment. Who rates it decides the home: a patient-reported questionnaire or rating is psychological; a clinician-rated or performance-based clinical scale (mMRC dyspnea grade, NYHA class, six-minute walk test, grip strength, EDSS) is a biological measure even when it grades a symptom. A cognitive or neuropsychological test battery or performance task (MACFIMS, Symbol Digit Modalities Test, Stroop) is a psychological measure, never a biological one, although it is performance-based. The post-baseline administration must be described for the measure itself: items of a baseline demographic, clinical or lifestyle questionnaire (general health, coping, sleep, exercise, disease history) are Baseline/Moderator characteristics, not outcomes, even when that questionnaire is given again later; Presence Yes needs a named psychological instrument or construct administered after baseline. When such items are the only candidates, the answer is No with assessment_role not_assessed and the note "demographic and behavioural questionnaire items only"; do not reopen the choice.
- **When missing:** Exactly Yes or No once assessed. JSON null is reserved for a genuinely unclear post-baseline administration, with an explanatory note; the absence of any such measure in the assessed scope is No, not null. Missing results alone do not mean No. Apply R3 and R6, including source-coverage limits.
- **Example:** Yes — stress was assessed at baseline and follow-up, although results were not reported.

### AR · Type (e.g. QOL, symptom severity, mental health questionaire)

- **Field:** `psychological_measures.psychological_measure_type` · **Type:** Text; vocabulary AR
- **Rule:** List the psychological instruments actually used, each by its full official name followed by its acronym in parentheses when one is reported (Hospital Anxiety and Depression Scale (HADS)); never an acronym alone. List each parent instrument once, separated by commas only (never "and" or semicolons; "and" inside an name of one instrument is fine); put subscales, constructs, adaptations and explanation in Details. Every quality-of-life, health-related quality-of-life (HRQOL) or symptom questionnaire belongs here only, even when it asks about physical symptoms (Leicester Cough Questionnaire (LCQ)); it is never also listed under Biological measures; a clinician-rated or performance-based clinical scale (mMRC dyspnea grade, NYHA class, six-minute walk test) is biological, not psychological. A cognitive or neuropsychological test battery or performance task (MACFIMS, Symbol Digit Modalities Test, Stroop) is a psychological measure, never a biological one, although it is performance-based. Standardised implementation questionnaires (FIM, AIM, IAM) belong here. Include every instrument administered after baseline, including cognitive test batteries and performance tasks (Minimal Assessment of Cognitive Function in MS (MACFIMS)) and measures used only as predictors, moderators or covariates of an outcome; the analysis role goes in Details. Never substitute a construct for an instrument name unless no name is reported.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** Example Symptom Inventory (ESI-12), Perceived Stress Scale (PSS-10)

### AS · Details

- **Field:** `psychological_measures.psychological_measure_details` · **Type:** Text
- **Rule:** One entry per administered instrument/subscale in the form "Instrument: measures &lt;construct>; &lt;item count>; &lt;scoring/range/direction>", adding adaptations essential to interpretation. The construct clause is required for every instrument, even when its name implies it; say "health-related quality of life (HRQOL) questionnaire" in it when the instrument is one. Keep this brief; omit questionnaire administration logistics and unadministered subscales. Do not invent missing item counts, score direction, validation or measurement detail; results belong in Outcomes.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** ESI-12: measures symptom burden; 12 items scored 0–3; higher totals indicate greater burden. PSS-10: measures perceived stress over the past month; 10 items scored 0–4.

### AT · Timepoints

- **Field:** `psychological_measures.psychological_timepoints` · **Type:** Text
- **Rule:** Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. When a visit applies to only some of the instruments, say which in parentheses (1-month follow-up (ISI only)). Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. Timepoints come only from text that schedules the measures of this category; never borrow the schedule of another category (questionnaire visits for a biomarker, biomarker sampling visits for a questionnaire).
- **When missing:** N/A whenever Presence is No. When Presence is Yes, N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors (R3, R6).
- **Example:** Baseline, 9 weeks post-intervention, 4 months post-intervention

### AU · Outcomes

- **Field:** `psychological_measures.psychological_outcomes` · **Type:** Text
- **Rule:** Report concise psychological outcomes with the measure/construct, group/comparison, timepoint and relevant population. Label what each result number represents in parentheses, such as (M diff. = value), (M = value; SD = value) or a source-named estimate, retaining units. Give the group means (SD) at the compared timepoints when the paper reports them, keep every reported effect size (Cohen d, Hedges g, r, eta squared, odds or hazard ratio) labelled next to its finding, and give the p-value as the paper reports it (exact or an inequality) together with the 95% confidence interval when the paper prints one beside the estimate; a result reported with an interval and no p-value keeps the interval; omit test statistics. End every result with the verdict the paper gives in words, "significant" or "not significant", or "significance not reported" when no test is reported, and say whether it is a between-group or within-group result. Name the outcome the paper designates as primary with the words "primary outcome". When a result depends on a group or term the paper defines (responders, completers, high practice), define it once, either here in a short clause or in Notes (responders: decrease of at least 50 points in IBS-SSS). Report every tested subscale: a significant subscale gets the same statistics as the totals, and the non-significant subscales of one instrument may be grouped as "other subscales not significant" without statistics. Label the compared timepoints as the table in the paper defines them (before and after each session is not baseline to end of programme). Read each value against both the table and the text, keep the sign as printed and check it against the direction the authors state (a negative change in an anxiety score is anxiety improving); copy every estimate and interval bound with its minus sign exactly as printed, because a dropped minus sign changes the verdict; when table and text, or sign and statement, disagree, give both and note the conflict in Notes. When the paper tests separate predictors or practice types (formal practice, informal practice, total practice), attribute each result to the one the paper tested and never merge them into one practice measure. A result in which a measure of this category predicts or moderates another outcome is a result too; report it with its statistics. Make a subscale or timepoint claim only for the subscales and timepoints the paper tested; a comparison the paper did not test (such as one active arm against another) is reported as an interpretation by the authors with the words "not tested statistically", not as a result. When the verdict the authors give disagrees with the statistic they report (a confidence interval excluding zero called not significant), give both and note the conflict. Preserve direction, material null/mixed findings and uncertainty in words. Distinguish within-group change from between-group differences and preserve conflicting sources in evidence/Notes. Only permitted comparable reported-mean differences may be requested under R4; do not derive effect sizes or discard a finding because no numerical estimate is reported. Standardised implementation questionnaires (Feasibility of Intervention Measure (FIM), Acceptability of Intervention Measure (AIM), Intervention Appropriateness Measure (IAM)) are psychological measures: report their mean (SD) scores and any reported cutoff percentage here. Ad hoc programme-satisfaction ratings and interview or open-ended themes are Phenomenological assessment material, not psychological outcomes.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Symptom burden (ESI-12), the primary outcome, at 9 weeks, meditation (M = 14.2; SD = 5.1) vs control (M = 16.6; SD = 5.4): between-group (M diff. = −2.4 points; 95% CI −4.6 to −0.2); (Cohen's d = −0.3); p = 0.03, significant. Perceived stress (PSS-10) at 9 weeks, between-group (M diff. = −1.1 points); p = 0.21, not significant. Neither difference was maintained at 4 months (p > 0.05, not significant).

### AV · Key results

- **Field:** `psychological_measures.psychological_key_results` · **Type:** Text
- **Rule:** Summarize principal psychological findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings, naming the primary outcome of the paper as primary, without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). State which findings were significant and which were not; a between-group difference the paper did not test is an interpretation by the authors and is labelled as such. Satisfaction ratings and qualitative themes belong to Phenomenological assessment, not here.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Symptom burden (ESI-12) and perceived stress (PSS-10) improved more with meditation than control at 9 weeks; the differences were not sustained at 4 months.

## Biological measures

Category key: `biological_measures`.

### AW · Present? (Yes/No)

- **Field:** `biological_measures.biological_outcome_present` · **Type:** Presence
- **Rule:** Whether biological or physiological outcomes were assessed in this study, independently of whether usable or significant results were reported. Brain or central nervous system recording or imaging is a neural measure, not a biological one, and patient-reported questionnaires are psychological, so a paper whose only post-baseline measures are neural or questionnaires is No here; a clinician-rated or performance-based clinical scale (mMRC dyspnea grade, NYHA class, six-minute walk test, grip strength, EDSS) is a biological measure and makes this Yes. A cognitive or neuropsychological test battery or performance task (MACFIMS, Symbol Digit Modalities Test, Stroop) is a psychological measure, never a biological one, although it is performance-based. Yes when Methods or other study evidence describe the measure being administered at least once after baseline (mid-intervention, post-intervention or follow-up), whether or not its results are reported in this paper. No when the measure was taken at baseline or screening only, or not at all; a baseline-only measure is listed under Baseline/Moderator characteristics instead, and Presence No makes every other field in this category N/A. A paper with no such measure at all is No, not unresolved (R3).
- **When missing:** Exactly Yes or No once assessed. JSON null is reserved for a genuinely unclear post-baseline administration, with an explanatory note; the absence of any such measure in the assessed scope is No, not null. Missing results alone do not mean No. Apply R3 and R6, including source-coverage limits.
- **Example:** Yes — a biological marker was collected as an outcome, but results were not reported.

### AX · Type (e.g. cortisol levels, immune markers)

- **Field:** `biological_measures.biological_measure_type` · **Type:** Text; vocabulary AX
- **Rule:** Use a short comma-separated list of names only, with no explanatory parentheticals (the acronym after a full name is not one); never join items with "and" or semicolons. Put subscales, procedures and qualifications in Details. List the specific biological markers, physiological measurements or clinical observation instruments/assays assessed, each by its full name with its acronym in parentheses when one is reported (C-reactive protein (CRP)); standard abbreviations used as names (HbA1c, BMI) may stand alone. Quality-of-life and symptom questionnaires belong only under Psychological measures; a clinician-rated or performance-based clinical scale (Modified Medical Research Council dyspnea scale (mMRC), NYHA class, six-minute walk test, grip strength, EDSS) belongs here, whoever scores the symptom. A cognitive or neuropsychological test battery or performance task (MACFIMS, Symbol Digit Modalities Test, Stroop) is a psychological measure, never a biological one, although it is performance-based. Brain or central nervous system recording or imaging (EEG, intracranial EEG, MEG, fMRI, MRI, PET) belongs only under Neural measures. Prefer specific reported names; retain a general term such as inflammatory biomarkers when it is the only supported identifier and flag the ambiguity. Put assay/collection procedures in Details and exclude background-only mentions.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** Resting heart rate

### AY · Details

- **Field:** `biological_measures.biological_measure_details` · **Type:** Text
- **Rule:** One entry per measurement in the form "Measure: measures &lt;construct>; &lt;units/scoring>", adding specimen/assay or sampling conditions only where needed to interpret it; when several measures come from one device, assay or recording (three actigraphy indices, two cytokines from one panel), keep one entry per measure and name the device or assay once at the end. The construct clause is required for every measure. Do not invent item counts for biomarkers, unreported validation, unstated constructs or acquisition detail. Keep results in Outcomes.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** Resting heart rate: measures cardiac autonomic arousal; beats/minute after five minutes of seated rest.

### AZ · Timepoints

- **Field:** `biological_measures.biological_timepoints` · **Type:** Text
- **Rule:** Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. When a visit applies to only some of the instruments, say which in parentheses (1-month follow-up (ISI only)). Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. Timepoints come only from text that schedules the measures of this category; never borrow the schedule of another category (questionnaire visits for a biomarker, biomarker sampling visits for a questionnaire).
- **When missing:** N/A whenever Presence is No. When Presence is Yes, N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors (R3, R6).
- **Example:** Baseline, 9 weeks post-intervention

### BA · Outcomes

- **Field:** `biological_measures.biological_outcomes` · **Type:** Text
- **Rule:** Report concise biological outcomes with the measure/construct, group/comparison, timepoint and relevant population. Label what each result number represents in parentheses, such as (M diff. = value), (M = value; SD = value) or a source-named estimate, retaining units. Give the group means (SD) at the compared timepoints when the paper reports them, keep every reported effect size (Cohen d, Hedges g, r, eta squared, odds or hazard ratio) labelled next to its finding, and give the p-value as the paper reports it (exact or an inequality) together with the 95% confidence interval when the paper prints one beside the estimate; a result reported with an interval and no p-value keeps the interval; omit test statistics. End every result with the verdict the paper gives in words, "significant" or "not significant", or "significance not reported" when no test is reported, and say whether it is a between-group or within-group result. Name the outcome the paper designates as primary with the words "primary outcome". When a result depends on a group or term the paper defines (responders, completers, high practice), define it once, either here in a short clause or in Notes (responders: decrease of at least 50 points in IBS-SSS). Report every tested subscale: a significant subscale gets the same statistics as the totals, and the non-significant subscales of one instrument may be grouped as "other subscales not significant" without statistics. Label the compared timepoints as the table in the paper defines them (before and after each session is not baseline to end of programme). Read each value against both the table and the text, keep the sign as printed and check it against the direction the authors state (a negative change in an anxiety score is anxiety improving); copy every estimate and interval bound with its minus sign exactly as printed, because a dropped minus sign changes the verdict; when table and text, or sign and statement, disagree, give both and note the conflict in Notes. When the paper tests separate predictors or practice types (formal practice, informal practice, total practice), attribute each result to the one the paper tested and never merge them into one practice measure. A result in which a measure of this category predicts or moderates another outcome is a result too; report it with its statistics. Make a subscale or timepoint claim only for the subscales and timepoints the paper tested; a comparison the paper did not test (such as one active arm against another) is reported as an interpretation by the authors with the words "not tested statistically", not as a result. When the verdict the authors give disagrees with the statistic they report (a confidence interval excluding zero called not significant), give both and note the conflict. Preserve direction, material null/mixed findings and uncertainty in words. Distinguish within-group change from between-group differences and preserve conflicting sources in evidence/Notes. Only permitted comparable reported-mean differences may be requested under R4; do not derive effect sizes or discard a finding because no numerical estimate is reported.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Resting heart rate at 9 weeks, meditation (M = 64; SD = 8 beats/minute) vs control (M = 67; SD = 9): between-group (M diff. = −3 beats/minute); (Hedges' g = −0.4); p = 0.04, significant.

### BB · Key results

- **Field:** `biological_measures.biological_key_results` · **Type:** Text
- **Rule:** Summarize principal biological findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings, naming the primary outcome of the paper as primary, without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). State which findings were significant and which were not; a between-group difference the paper did not test is an interpretation by the authors and is labelled as such.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Resting heart rate was lower with meditation than control at 9 weeks; clinical importance was not established.

## Neural measures

Category key: `neural_measures`.

### BC · Present? (Yes/No)

- **Field:** `neural_measures.neuroimaging_outcome_present` · **Type:** Presence
- **Rule:** Whether a neural signal or imaging feature was assessed as a study outcome, independently of whether usable or significant results were reported. Neural means brain or central nervous system recording or imaging (for example EEG, MEG, fMRI, structural MRI, PET, fNIRS). Peripheral nerve recordings such as muscle sympathetic nerve activity (MSNA) or microneurography, heart rate variability, baroreflex sensitivity and other autonomic measures are not neural outcomes here; they establish No unless a brain/CNS measure is also assessed. Yes when Methods or other study evidence describe the measure being administered at least once after baseline (mid-intervention, post-intervention or follow-up), whether or not its results are reported in this paper. No when the measure was taken at baseline or screening only, or not at all; a baseline-only measure is listed under Baseline/Moderator characteristics instead, and Presence No makes every other field in this category N/A. A paper with no such measure at all is No, not unresolved (R3). Distinguish recording/acquisition from post-baseline outcome assessment; if data were collected but their role remains unclear, flag the case rather than assuming an intervention outcome.
- **When missing:** Exactly Yes or No once assessed. JSON null is reserved for a genuinely unclear post-baseline administration, with an explanatory note; the absence of any such measure in the assessed scope is No, not null. Missing results alone do not mean No. Apply R3 and R6, including source-coverage limits.
- **Example:** Yes — EEG was assessed as an outcome at baseline and follow-up, although results were not reported.

### BD · Type (e.g. fMRI, EEG))

- **Field:** `neural_measures.neuroimaging_measure_type` · **Type:** Text; vocabulary BD
- **Rule:** Use a short comma-separated list of names only, without parenthetical explanations (instrument abbreviations alone are permitted); never join items with "and" or semicolons. Put subscales, procedures and qualifications in Details. List actual neural recording or imaging methods used for outcome assessment, such as EEG, fMRI, structural MRI or PET, including every acquisition the analysis uses (a structural MRI used for volumetric or morphometric results is listed beside the functional scan). Distinguish an outcome modality from diagnostic/screening scans or acquisition with an unclear outcome role; preserve the uncertainty for review. Put task, regions, preprocessing and analytic procedures in Details.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** EEG

### BE · Details

- **Field:** `neural_measures.neuroimaging_measure_details` · **Type:** Text
- **Rule:** One entry per modality in the form "Modality: measures &lt;neural construct or signal>; &lt;task or resting condition>; &lt;regions and scoring/analysis>" as needed to interpret it. The construct clause is required. Keep only essential acquisition/preprocessing context; do not invent item counts, a mechanism, unreported procedure or scoring. Results belong in Outcomes.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** EEG: measures resting alpha-band power; eyes-closed recording.

### BF · Timepoints

- **Field:** `neural_measures.neuroimaging_timepoints` · **Type:** Text
- **Rule:** Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. When a visit applies to only some of the instruments, say which in parentheses (1-month follow-up (ISI only)). Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. Timepoints come only from text that schedules the measures of this category; never borrow the schedule of another category (questionnaire visits for a biomarker, biomarker sampling visits for a questionnaire).
- **When missing:** N/A whenever Presence is No. When Presence is Yes, N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors (R3, R6).
- **Example:** Baseline, post-programme

### BG · Outcomes

- **Field:** `neural_measures.neuroimaging_outcomes` · **Type:** Text
- **Rule:** Report concise neural outcomes with the measure/construct, group/comparison, timepoint and relevant population. Label what each result number represents in parentheses, such as (M diff. = value), (M = value; SD = value) or a source-named estimate, retaining units. Give the group means (SD) at the compared timepoints when the paper reports them, keep every reported effect size (Cohen d, Hedges g, r, eta squared, odds or hazard ratio) labelled next to its finding, and give the p-value as the paper reports it (exact or an inequality) together with the 95% confidence interval when the paper prints one beside the estimate; a result reported with an interval and no p-value keeps the interval; omit test statistics. End every result with the verdict the paper gives in words, "significant" or "not significant", or "significance not reported" when no test is reported, and say whether it is a between-group or within-group result. Name the outcome the paper designates as primary with the words "primary outcome". When a result depends on a group or term the paper defines (responders, completers, high practice), define it once, either here in a short clause or in Notes (responders: decrease of at least 50 points in IBS-SSS). Report every tested subscale: a significant subscale gets the same statistics as the totals, and the non-significant subscales of one instrument may be grouped as "other subscales not significant" without statistics. Label the compared timepoints as the table in the paper defines them (before and after each session is not baseline to end of programme). Read each value against both the table and the text, keep the sign as printed and check it against the direction the authors state (a negative change in an anxiety score is anxiety improving); copy every estimate and interval bound with its minus sign exactly as printed, because a dropped minus sign changes the verdict; when table and text, or sign and statement, disagree, give both and note the conflict in Notes. When the paper tests separate predictors or practice types (formal practice, informal practice, total practice), attribute each result to the one the paper tested and never merge them into one practice measure. A result in which a measure of this category predicts or moderates another outcome is a result too; report it with its statistics. Make a subscale or timepoint claim only for the subscales and timepoints the paper tested; a comparison the paper did not test (such as one active arm against another) is reported as an interpretation by the authors with the words "not tested statistically", not as a result. When the verdict the authors give disagrees with the statistic they report (a confidence interval excluding zero called not significant), give both and note the conflict. Preserve direction, material null/mixed findings and uncertainty in words. Distinguish within-group change from between-group differences and preserve conflicting sources in evidence/Notes. Only permitted comparable reported-mean differences may be requested under R4; do not derive effect sizes or discard a finding because no numerical estimate is reported.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Alpha power post-programme, between-group (M diff. = 0.6 microvolt-squared); p &lt; 0.05, significant.

### BH · Key results

- **Field:** `neural_measures.neuroimaging_key_results` · **Type:** Text
- **Rule:** Summarize principal neural findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings, naming the primary outcome of the paper as primary, without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4). State which findings were significant and which were not; a between-group difference the paper did not test is an interpretation by the authors and is labelled as such.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Resting alpha activity (EEG) increased more with meditation than control; a functional mechanism was not established.

## Phenomenological assessment

Category key: `phenomenological_assessment`.

### BI · Present? (Yes/No)

- **Field:** `phenomenological_assessment.qualitative_outcome_present` · **Type:** Presence
- **Rule:** Whether participants’ experiences were systematically assessed as a study outcome, independently of whether usable findings were reported. Interviews or open-ended questionnaires may establish Yes; isolated quotations alone may be insufficient. Yes when Methods or other study evidence describe the measure being administered at least once after baseline (mid-intervention, post-intervention or follow-up), whether or not its results are reported in this paper. No when the measure was taken at baseline or screening only, or not at all; a baseline-only measure is listed under Baseline/Moderator characteristics instead, and Presence No makes every other field in this category N/A. A paper with no such measure at all is No, not unresolved (R3). Qualitative data collected after baseline but reported only in a separate publication still establish Yes: fill type, details and timepoints from what this paper describes, set outcomes and key results to N/R and name the other publication in the note. When this paper describes no method (no interview guide, open-ended questionnaire, observation procedure or analysis) and only says a qualitative component or its data existed, type, details and timepoints are N/R, not a description of the component; naming a data source is not describing a method. Preserve unclear systematic-assessment status for review.
- **When missing:** Exactly Yes or No once assessed. JSON null is reserved for a genuinely unclear post-baseline administration, with an explanatory note; the absence of any such measure in the assessed scope is No, not null. Missing results alone do not mean No. Apply R3 and R6, including source-coverage limits.
- **Example:** Yes — participants completed open-ended interviews after the intervention, although findings were not reported.

### BJ · Type (e.g. IPA, interviews)

- **Field:** `phenomenological_assessment.qualitative_method_type` · **Type:** Text; vocabulary BJ
- **Rule:** Use a short comma-separated list of names only, without parenthetical explanations (instrument abbreviations alone are permitted); never join items with "and" or semicolons. Put subscales, procedures and qualifications in Details. List the phenomenological instruments, interviews, assessments or qualitative data sources actually used, using a descriptive term when no official name is reported; a bare mention that a qualitative component existed, with no method described, is N/R; a named data source alone (observations, field notes, session recordings, "qualitative data") with no collection procedure or analysis described counts as a bare mention. Name the way the data were collected (Focus group, Semi-structured qualitative individual interviews), not the instrument used to run it: an interview guide or topic guide is not a method. A feedback or evaluation survey that mixes open-ended answers with ratings is a qualitative method whether the authors analyse the answers thematically or only summarise them, and is listed here beside the interviews (Semi-structured interviews, Mixed-methods feedback survey); never drop it because the interviews are the main method. Data gathered before the programme was delivered, in its design or adaptation phase (theatre testing, pre-design focus groups, stakeholder consultation), is formative work: mention it in Notes and do not list it here or in the qualitative columns. Distinguish collection methods from analytic approaches such as IPA. An interview consisting only of scaled psychological instruments is not a qualitative assessment; a phenomenological tool combining open-ended and discrete measures belongs primarily here, with its reported purpose preserved.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** Focus group, Semi-structured interviews

### BK · Details

- **Field:** `phenomenological_assessment.qualitative_method_details` · **Type:** Text
- **Rule:** One entry per method in the form "Method: measures &lt;experience or construct>; &lt;collection and analytic approach>". Include reported item counts or scoring only for instruments that actually have them; open-ended themes need no numerical scoring. Preserve essential respondent/sample and method limitations without administrative detail. Do not invent validation, methods or findings.
- **When missing:** N/A whenever Presence is No (baseline-only or no measure), with a baseline-only measure named under Baseline/Moderator characteristics instead. When Presence is Yes, N/R for applicable information not reported after available sources are checked; retain known information and identify missing parts (R3, R6).
- **Example:** Focus groups and interviews: measure experiences of coping with symptoms after the programme; thematic analysis.

### BL · Timepoints

- **Field:** `phenomenological_assessment.qualitative_timepoints` · **Type:** Text
- **Rule:** Use a short chronological list of reported assessment visits/timepoints with their anchors, such as baseline; post-programme; follow-up. When a visit applies to only some of the instruments, say which in parentheses (1-month follow-up (ISI only)). Keep within-visit repeated sampling distinct from follow-up when interpretation requires it. Retain necessary group/phase distinctions and conflicting timing labels in evidence; never invent timing or carry observations across unreported visits. Timepoints come only from text that schedules the measures of this category; never borrow the schedule of another category (questionnaire visits for a biomarker, biomarker sampling visits for a questionnaire).
- **When missing:** N/A whenever Presence is No. When Presence is Yes, N/R when applicable timing is not reported after available sources are checked; retain known labels and flag incompatible anchors (R3, R6).
- **Example:** Post-programme, 3-month follow-up

### BM · Outcomes

- **Field:** `phenomenological_assessment.qualitative_outcomes` · **Type:** Text
- **Rule:** Report author-supported qualitative themes and participant accounts, including important negative/minority experiences, barriers and facilitators, one concise sentence per theme or barrier with the concrete detail the paper gives about what participants valued, experienced or recommended; never a bare list of theme names, and nothing the paper does not state. Retain respondent/group, timepoint and sample context needed for interpretation; do not infer prevalence from selected quotations or turn perceived benefit into efficacy. Qualitative themes stay qualitative: no invented numbers or required statistic labels. For actual reported numerical ratings/counts, label the statistic and denominator where supported, retain every reported effect size, and omit p-values/CIs/test statistics. Preserve mixed/conflicting findings; numerical calculations remain limited by R4.
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Acceptance: participants described noticing symptoms without fighting them and valued the body scan for this. Calmer flares: several said breathing practice helped them respond to flares without panic. Barrier: practice was hard to sustain during flares, and participants recommended shorter recordings for those days.

### BN · Key results

- **Field:** `phenomenological_assessment.qualitative_key_results` · **Type:** Text
- **Rule:** Summarize principal experiential findings qualitatively in terms of the measured construct, with the instrument/method name in parentheses when identified. No numerical results or statistical values; numerical characters within instrument names or necessary timepoint labels are allowed. Preserve comparison, direction, timeframe and essential uncertainty; prioritize primary findings without dropping material null, negative, minority or conflicting findings. Keep numerical findings in Outcomes; do not infer mechanisms, clinical importance, efficacy from experience, comparative benefit from within-group change or equivalence from nonsignificance (R4).
- **When missing:** N/R when Presence is Yes but results are unavailable here, including results reported only in a separate publication (name it in the note); do not substitute no effect. N/A whenever Presence is No. Preserve actual null findings as results (R3, R6).
- **Example:** Participants described accepting their symptoms more and responding to flares more calmly, while flares remained a barrier to regular practice.

## Other

Category key: `other`.

### BO · Adverse effects

- **Field:** `other.adverse_effects` · **Type:** Text
- **Rule:** Record reported harms, adverse events and negative experiences potentially associated with the intervention, preserving symptoms, counts, seriousness/severity, persistence, author/participant attribution and related withdrawals when reported. An explicit statement that no adverse events occurred or were reported is itself the value (No adverse events reported), never N/R, and any negative experiences the authors report follow it. When the paper makes no statement about adverse events but reports negative experiences of the programme (difficulty, distress during practice, dislike of the exercises, from interviews, feedback surveys or open responses), the value is No adverse events reported followed by those experiences, which also stay in Qualitative outcomes. Distinguish explicit absence of all adverse events from absence of serious events only; occurrence during the study does not prove treatment causation. A death, hospitalisation or disease progression is recorded here, with the arm and the attribution the authors give it, only when the authors present it as a safety matter (in an adverse-events or safety passage, or with a cause or an attribution to the intervention); one that appears only in the participant flow or the attrition counts stays in Attrition. A worse score or category on an outcome measure is a result, not an adverse event, unless the authors call it one. Preserve contradictions and retain broader qualitative experiences in the relevant domain as well.
- **When missing:** N/R only when the paper neither discusses harms nor reports negative experiences of the programme; silence alone is not no harms. Use not assessed only when stated or established by methods. Retain an explicit absence statement or reported zero as evidence; apply N/A only if genuinely inapplicable under R6.
- **Example:** No serious events reported; one participant described a transient headache during practice.

### BP · Adherence

- **Field:** `other.adherence` · **Type:** Text
- **Rule:** Briefly report the supported adherence/engagement result or design requirement. When session attendance or practice thresholds determine analysis eligibility, describe that requirement instead of N/R alone, and say when actual adherence was unreported. A requirement does not prove participants complied or establish adherence for all assigned participants. Keep every reported threshold count here (for example >= 3 sessions: 9/17; >= 1 session: 14/17). Distinguish attendance, practice and analysis subsets with the relevant group/denominator; put attendance detail, measurement methods and adherence-outcome relationships in Adherence details. Prescribed exposure belongs in Dose.
- **When missing:** N/R only when neither adherence results nor a relevant design/analysis requirement is reported. If only a requirement is known, retain it and qualify actual adherence as unreported. Completion alone does not establish adherence. Preserve explicit zero and partial/subset reporting; N/A only when genuinely inapplicable (R6).
- **Example:** Analysis required 5 of 7 sessions; actual attendance distribution unreported

### BQ · Adherence details

- **Field:** `other.adherence_details` · **Type:** Text
- **Rule:** Briefly report attendance/practice detail, how adherence was measured and whether it related to outcomes, preserving the direction and construct of a supported relationship. Prioritize the relationship over descriptions of a graph or administrative procedure. Distinguish a design threshold from observed compliance and assigned participants from responders/analysis subsets; correlation does not establish causation. Keep important completeness limits and contradictions, without duplicating prescribed dose or the headline adherence answer.
- **When missing:** Retain known measurement details and mark unreported parts N/R. If home practice was prescribed but actual practice was not measured/reported, state that distinction; do not fabricate completed dose. N/A only if genuinely inapplicable (R6).
- **Example:** Attendance logs decided analysis eligibility. More reported home practice correlated with lower symptom burden; causation was not established.

### BR · Attrition

- **Field:** `other.attrition` · **Type:** Text
- **Rule:** Use concise group-specific attrition entries: supported n/N at the relevant timepoint (reason), omitting the full screening/flow-diagram narrative. Label the meditation arm IG and the control arm CG; when the other arm is an active programme rather than a control (two treatments compared), label both arms by their short programme names (BMT, BBTI) so the labels cannot be swapped; a further arm takes its short programme name (CBT); never G1, G2 or group numbers. If a denominator is unreported or incompatible, retain a labeled reported count/proportion without inventing n/N. Do not calculate attrition by subtracting samples or sum events. Distinguish established withdrawal/loss from missed assessments, missing specimens and analysis exclusions; these alone never establish permanent withdrawal. Put measure-specific availability in N at each timepoint. Preserve essential source qualifications and unknown reasons without treating an unexplained smaller N as attrition. When the paper compares completers with non-completers, add how non-completers differed, with the p-values (non-completers at 6 months were younger (p = .013) and had higher baseline anxiety (p = .013)).
- **When missing:** N/R when attrition information is not reported; an unexplained smaller analysis N does not establish attrition. Use reason not reported only when attrition itself is established. Preserve an explicit no-attrition statement and apply N/A only when genuinely inapplicable (R6).
- **Example:** IG 2/28 (ill-health 1, relocation 1); CG 1/27 (reason unreported); non-completers had longer asthma duration (p = .04)

### BS · Risk of bias

- **Field:** `other.risk_of_bias` · **Type:** Text
- **Rule:** Conflict-of-interest disclosure: the literal text No when the authors declare no competing interests or no conflict; otherwise state the declared conflict in one clause: a financial stake in the programme itself (industry or product-owner funding of the programme, honoraria or consultancy from the company that owns the programme, authorship or ownership of the programme being evaluated). Honoraria or advisory roles with unrelated companies and free access to the programme supplied for the trial are not conflicts; when they are the only interests declared, or the authors declare none, the answer is No. Do not list neutral funders, grants or sponsors that are not conflicts. This field records disclosure facts, not a formal methodological risk-of-bias rating; do not infer bias or misconduct from a funding source.
- **When missing:** No requires an explicit no-conflict or no-competing-interests declaration; silence is N/R. Preserve a declared conflict and flag conflicting statements. N/A only if genuinely inapplicable (R6).
- **Example:** University grant funded the study; authors declared no conflicts; one author developed the intervention programme.

### BT · Notes

- **Field:** `other.notes` · **Type:** Text
- **Rule:** Keep design limitations a reviewer needs (for example a non-randomized or pre-post comparison, a pilot, or no control arm), a design label the methods contradict, a table value that disagrees with the text, a sign that disagrees with the direction the authors state, and only material source conflicts, ambiguous arm assignments, unavailable-source limitations and unresolved scientific/extraction decisions not adequately captured elsewhere; routine source-conflict and packet-coverage audits belong in evidence.note. Qualify defensible answers without repeating main values, full eligibility lists, table dumps, routine source commentary or internal validator messages. Put population composition and generalizability in baseline Measures. Preserve a limitation here only when it needs independent explanation; Notes do not replace main fields or establish reviewer verification.
- **When missing:** Use the literal text None after review finds no material note; JSON null is permitted only while unfilled under R6. Do not disguise unresolved/source-coverage problems as None or N/R.
- **Example:** Single-site pilot; outcomes after the wait-list group received the programme were pre-post only

### BU · Extracted by

- **Field:** `other.extracted_by` · **Type:** Admin · **Workflow column:** not answered by the extraction model
- **Rule:** Name or initials of the person or system that actually performed this extraction, supplied by the workflow. Do not inherit attribution from another record or infer it from the paper.
- **When missing:** JSON null while extraction attribution is genuinely unfilled; never invent a name or use another record’s attribution.
- **Example:** AI

### BV · Verification

- **Field:** `other.verification` · **Type:** Admin · **Workflow column:** not answered by the extraction model
- **Rule:** Reviewer verification status or comments actually supplied by the review workflow. Record the supplied review result; extraction completion, validation success or agreement with a workbook does not itself establish reviewer verification.
- **When missing:** JSON null until reviewer verification is supplied; do not invent a verified status or infer one from technical checks.
- **Example:** null until reviewer verification is supplied

## Dropdown lists

The lists the reviewers use in the workbook. The prompts and the code read the same lists (`pipeline/reviewer_vocabulary.py`, `pipeline/condition_vocabulary.py`).

### H · Study design tags

- Randomized controlled trial
- Acceptability and feasibility study
- Pilot study
- Observational
- Longitudinal
- Cross-sectional
- Prospective
- Exploratory
- Uncontrolled/Single-arm
- Unblinded
- Single-blinded
- Double-blinded
- Non-randomized controlled trial (quasi-experimental)
- Multicentre
- Qualitative

### AG · Control types

- Active/attention control
- Brief mindfulness training
- Educational control
- Health Enhancement Program (HEP)
- Mind-wandering
- N/A
- N/R
- TAU
- Wait-listed
- Enhanced TAU

### BJ · Qualitative assessment types

- Semi-structured qualitative individual interviews
- Semi-structured phone interviews
- Focus group
- Mixed-methods feedback survey
- N/A

### J · Chronic conditions (`condition-vocabulary-v1.3`)

Column J records the parent condition; the subtype, stage or treatment goes in column K.

**Included:** Asthma, COPD, Chronic kidney disease, Diabetes, HIV, IBD, Multiple Sclerosis, Parkinson's, Rheumatoid arthritis, CVD, IBS, Lupus erythematosus, Alzheimer's, PCOS, POTS, Endometriosis, Epilepsy, Psoriasis, Long COVID, Huntington's, Dementia, Chronic fatigue syndrome, Osteoarthritis, Arthritis, Cystic fibrosis, Chronic hepatitis, Interstitial lung disease, Autoimmune disease, Coeliac disease, Cushing's syndrome, Addison's disease, Thyroid disease, Sleep apnoea, Osteoporosis, GERD, Liver disease, Ankylosing spondylitis, Sjögren's syndrome, Motor neurone disease, Sickle cell disease, Post-treatment Lyme disease, Tinnitus, Chronic pancreatitis, Chronic prostatitis, Haemophilia, Muscular dystrophy, Myasthenia gravis, Myositis, Thalassaemia, Scleroderma, Chronic illness.

**Included only in some circumstances:** Post-MI.

**Excluded classes:** Cancer, Chronic pain, Fibromyalgia, Migraine, Stroke, Brain injury, Transplant, Depression, Anxiety, Schizophrenia, Sleep disorder.
