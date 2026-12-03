# Changing a rule

How a reviewer decision becomes a pipeline rule, from the edit to the measured result. This records the private review procedure. The public copy has no Golden workbook or scoring tools; see [Golden](GOLDEN_SET.md).

## Ground rules

- **Golden wins.** When a rule and `golden_reviewed_v4` disagree, the Golden value is right and the rule changes. A Golden cell that is itself wrong becomes a question for the reviewers and, once answered, a new Golden version, never an edit to an existing one.
- **One rule, one place.** A field rule is written once in `pipeline/field_catalog.py` and reaches the prompts, the request JSON and the reviewer catalog from there. Never retype a rule in a prompt file, a test or a doc; cite it.
- **Rules must generalise.** The review will run about 500 papers. A rule that only fixes one Golden paper is not a rule; write the general case and name the paper in the change log as the example.
- **Jev is relevance only.** The Jev definitions say which passages count as evidence. Output choices (which number to report, formatting, N/A versus N/R) stay in the extraction prompts.
- **No answers in prompts, no reviewer wording in cells.** Examples are fictional. Golden values, paper-specific adjudications and reviewer comments never enter a request or a cell value.
- **Structured and narrative fields are measured differently.** Counts, years, presence flags and comparator types are scored by code against Golden. Narrative cells are read against Golden and the paper and graded (equivalent, better, worse, missing); exact match on text is a floor, not a score.

## Where each kind of rule lives

| Kind of rule | File | Version to bump |
|---|---|---|
| What a field means, how its value is formatted, when it is N/A or N/R | `pipeline/field_catalog.py` (`FieldSpec.definition` / `missingness`) | `PROMPT_VERSION` in `pipeline/full_schema_models.py`; `COMPARATOR_PROMPT_VERSION` too when a comparator category's text changes; `VERSION` in `pipeline/full_schema_runtime.py` |
| A rule shared by every category (evidence scope, N/R and N/A, list cells) | `prompts/full_schema_common.py` (`COMMON`, `OUTCOME_RULES`, `GROUP_RULES`, `COMPARATOR_RULES`, `STUDY_RULES`, `PARTICIPANT_RULES`) | the same prompt versions |
| The recording conventions R1 to R6 | `PROJECT_PLAN.md` "Recording conventions" **and** `prompts/recording_rules.py`, word for word | `VERSION` in `prompts/recording_rules.py` |
| Word limits, shapes and fictional examples | `prompts/reviewer_examples.py` (`WORD_LIMITS`, `SHAPES`, `CATEGORY_EXAMPLES`) | `LENGTH_VERSION` (`golden-length-vN`) when a limit changes |
| Which passages are relevant to a category (Jev) | `prompts/jev_prompts.py` (`ROUTING_CLAUSES` plus a dated `CLAUSES_...` set) | the category's `-jev-vN` suffix in `_profile`, then re-pin `ROUTING_SIGNATURES` |
| A dropdown list the reviewers use (control types, design tags, qualitative types) | `pipeline/reviewer_vocabulary.py` | none; prompts and code read the same tuple and a test checks the prompt shows it |
| A synonym the code maps to the reviewer's term, or a cross-column flag | `pipeline/reviewer_conventions.py` | `VERSION` (`reviewer-conventions-vN`) |
| A chronic-condition parent or subtype | `pipeline/condition_vocabulary.py` | its `VERSION` |
| An inclusion criterion or a reviewer's answer about inclusion | `pipeline/eligibility_criteria.py` | its `VERSION` |
| A run setting (workers, output cap, retries, packet policy) | `pipeline/production_profile.py` | `PROFILE_ID` |

**A change of criteria applies to papers run from then on.** Existing rows keep their saved decision, and no command runs the check on its own. If a code rule changes, column I can be decided again from today's rules and the saved model verdicts without a call (simulated on the 460 rows on 2026-12-01: none changed). If the wording of the criteria changes, the saved verdicts answer an older question, and each paper needs a new one (about $0.0008). Neither is built; ask the owner first.

Every version above is collected by `component_versions()` in `pipeline/production_profile.py` and written into each run protocol, so a saved run always says which rules produced it. Bumping the version is what makes two runs comparable; a text change without a bump is invisible later.

Never edit `schemas/v2/field_catalog.json`. It is the frozen pre-review catalog that Jev routing identities and historical comparisons hash against; the test suite refuses a changed hash.

## The procedure for a field rule

1. **Write the decision down first.** One sentence: the general rule, the Golden evidence for it (which cells) and the paper that showed the problem. This becomes the change-log line.
2. **Edit the definition in `pipeline/field_catalog.py`.** Keep the house style: an imperative sentence of what the cell holds, then the exceptions, then what it must not contain. Where a value is ambiguous, add one line saying which value wins in doubt; most runaway responses came from a rule that left a choice open.
3. **Edit every copy of a parallel family together.** The same rule is repeated across groups and categories, and drift between copies is the commonest consistency fault. The families:
   - the four group copies: Female (N) P, T, X, AB; Prior meditation experience Q, U, Y, AC; participant N and age likewise;
   - the four measure categories: Presence, Measures, Details, Timepoints (AT, AZ, BF, BL), Outcomes (AU, BA, BG) and Key results;
   - the three dose and description pairs (AE/AF, AK/AL, AM/AN) and the two comparator slots.
   After editing, diff the copies (a few lines of Python with `difflib` over `FIELD_CATALOG`) and confirm they differ only in the group or category name. Also check that no sentence appears twice in one definition.
4. **Regenerate the reviewer catalog:** `python scripts/render_reviewer_catalog.py` rewrites `schemas/v2/field_catalog_reviewer_v1.json`; a test fails if it is stale.
5. **Bump the versions.** Any change that alters what a run produces also bumps `CODE_VERSION` in `pipeline/production_profile.py` (dated; add a letter for a second release on one day); it is recorded in every protocol and run summary as `components["code"]`. Then the prompt versions (table above) and update the pins in `tests/test_reviewer_rules.py` (`prompt_version`) and `tests/test_explicit_prompt_rules.py` (comparator prompt version).
6. **Make the examples agree.** If the rule changes a value's shape, update `SHAPES` and the fictional example for that category in `prompts/reviewer_examples.py`. If the rule changes how long a good answer is, set the word limit to about 1.5 times the Golden median for that column and bump `LENGTH_VERSION`.
7. **Keep R1 to R6 in step.** If the rule contradicts a recording convention, change the convention in `PROJECT_PLAN.md` and `prompts/recording_rules.py` identically and bump its version; a test compares the two texts verbatim.
8. **Decide whether Jev needs the rule.** Ask one question: does the rule change which passages count as evidence? If yes, add or edit the category's clause in `ROUTING_CLAUSES`, add the category to a new dated `CLAUSES_<date>` set, give it the next `-jev-vN` suffix in `_profile`, run the suite once to read the new signature and re-pin it in `ROUTING_SIGNATURES`. That category's Jev decisions re-score once per paper on the next run; every other category keeps its cache. If no, leave Jev alone; formatting and output rules do not belong there.
9. **Pin the rule in a test.** Add the key phrase to `RULES` in `tests/test_reviewer_rules.py` or to the parametrised list in `test_golden_aligned_decisions_reach_the_prompt` in `tests/test_explicit_prompt_rules.py`, so a later edit cannot drop it silently.
10. **Record it.** Add a row to the second-batch table in `docs/REVIEWER_GUIDANCE.md` (rule, columns, where) and an entry in `CHANGELOG.md` with the reason and, once measured, the effect.
11. **Run the offline checks:**

    ```sh
    .venv/bin/python -m pytest -q
    .venv/bin/python scripts/check_repository_boundary.py
    ```

    The offline tests use synthetic inputs.

## Measuring the change

During the review, code-only changes were replayed offline against saved records. Prompt changes received a targeted check and then a full check on seven papers when shared text changed. Structured agreement was scored by code; narrative answers were read and graded against Golden and the paper. Changes that cost more than they gained were reverted. See [Golden](GOLDEN_SET.md).

## Changing Golden

A reviewer answer made a new frozen version, with a cell-by-cell change list kept beside the private workbook. Earlier versions were never edited. This workflow and its scoring tools are not part of the public copy.

## Checklist for the pull request

- [ ] The rule is general and names its Golden evidence.
- [ ] Every parallel copy carries the same text; no sentence is duplicated.
- [ ] `schemas/v2/field_catalog_reviewer_v1.json` regenerated.
- [ ] Prompt, comparator and runtime versions bumped and test pins updated.
- [ ] Examples, shapes and word limits agree with the rule.
- [ ] R1 to R6 identical in `PROJECT_PLAN.md` and `prompts/recording_rules.py`.
- [ ] Jev touched only if relevance changed; signature re-pinned; other categories' caches untouched.
- [ ] Phrase pinned in a test; `REVIEWER_GUIDANCE.md` row and `CHANGELOG.md` entry written.
- [ ] Offline suite and boundary check pass.
- [ ] Measurement recorded: the private project used offline replay for code and the standing check set for prompts, reading structured and text results separately; see [Golden](GOLDEN_SET.md).
