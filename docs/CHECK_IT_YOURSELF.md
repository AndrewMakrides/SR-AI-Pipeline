# Check it yourself

*Status: current reference for the released code.*

This page is for a reader who wants to test what these documents say. The first part needs no API key, no papers and no money. The second follows one fictional paper through the five steps. The last part says plainly what you cannot check from this repository.

## What you can verify offline

Install as in the [quick start](../README.md#quick-start), then run these from the repository root.

**The tests.** The suite uses made-up papers and blocks the network, so it makes no paid call.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_repository_boundary.py
```

Expect 1,200 tests to pass. The second command checks four things: the files Git tracks are exactly those listed in `repository-files.json`; none of them contains text shaped like an API key or a private key; no production module imports code that is not distributed; and the frozen catalog is unchanged. It is a guard against adding a file by accident. It does not read the files for private content, so it cannot show that nothing private is in them.

**The rules the model is given.** This prints the full instructions for one category, here Other. Replace `other` with any category key from the [field dictionary](FIELD_DICTIONARY.md).

```sh
.venv/bin/python -c "from pipeline.full_schema_registry import REGISTRY; print(REGISTRY['other'].system_prompt())"
```

You will see the six recording conventions (R1–R6), the rule for each field in the category, word limits and a fictional example. The field rules are the ones in the field dictionary, word for word.

**What Jev is told to look for.** This prints the relevance description Jev receives for the same category.

```sh
.venv/bin/python -c "from pipeline.full_schema_registry import REGISTRY; print(REGISTRY['other'].jev_profile['definition'])"
```

**That the published rules are the ones the code uses.** Regenerate the two generated files and confirm that nothing changes.

```sh
.venv/bin/python scripts/render_reviewer_catalog.py
.venv/bin/python scripts/render_field_dictionary.py
git status --short
```

`git status` should print nothing.

**The settings.** Every production setting is in one file, [`pipeline/production_profile.py`](../pipeline/production_profile.py), with a comment giving the measurement behind each value.

## One fictional paper, step by step

The paper below does not exist. Its values are the fictional example that the Other category's prompt carries, so they show the length and shape the rules ask for.

1. **Parse.** Docling reads the PDF on your machine and splits it into blocks: paragraphs, tables and figures. Each block gets an ID. No request is made.
2. **Select.** For each of the 15 categories, Jev receives the paper's blocks with that category's relevance description, the text printed by the second command above. It returns a score from 0 to 1 for each block. For Other, blocks scoring .50 or more form the packet, and figures are kept whatever their score, because attrition is often reported only in a participant-flow figure.
3. **Extract.** One call sends the extraction model the category's instructions and its packet. For each field the model returns a value, the IDs of the blocks that support it and a note.
4. **Check.** Code converts and cross-checks what should not be left to a model, checks the DOI and year against the PDF and CrossRef, and one further call asks whether the paper meets the inclusion criteria.
5. **Deliver.** The answers go to **Sheet1** of `extracted_studies.xlsx`.

For this fictional paper, four of the Other columns would read:

| Column | Heading | Cell |
|---|---|---|
| BP | Adherence | Analysis required 5 of 7 sessions; actual attendance distribution unreported |
| BQ | Adherence details | Attendance logs decided analysis eligibility. More reported home practice correlated with lower symptom burden; causation was not established. |
| BR | Attrition | IG 2/28 (ill-health 1, relocation 1); CG 1/27 (reason unreported); non-completers had longer asthma duration (p = .04) |
| BT | Notes | Single-site pilot; outcomes after the wait-list group received the programme were pre-post only |

The [field dictionary](FIELD_DICTIONARY.md) gives an example for each of the other columns.

When a paper is incomplete, the **Run status** sheet carries a note built from fixed wording, never from an error message. If the Meditation group call had timed out on every attempt, the note would read:

> While extracting the meditation group, the service did not answer before the retries ended. Other answers were saved. Estimated cost so far $0.08. An additional charge is possible. Review the blank meditation group cells against the paper.

The requests, replies and block IDs behind every cell are saved in the batch folder beside the workbook. [What a batch folder holds](BATCH_EXTRACTION.md#offline-export-and-reports)

## What you cannot check from here

- **The review's numbers.** The counts in [results](RESULTS.md), [limitations](LIMITATIONS.md) and [failure handling](FAILURE_HANDLING.md) were taken from the saved records of the 13 batches. Those records contain paper text and stay private, so the counts cannot be recomputed from this repository.
- **The Golden Data Set comparisons.** The reviewer-checked workbook and the scoring tools are not public. [Why, and what the comparisons can show](GOLDEN_SET.md#limits)
- **The same answers again.** The model that extracted 425 of the 460 papers was retired by its host on 12 November 2026. A new run uses Qwen 3.8 Flash and is a new run: hosted models are not guaranteed to return the same answer twice.
- **Accuracy.** The review had no held-out set of checked papers, so accuracy on new papers was not measured. Compare a pilot's answers with your own PDFs before you rely on a larger run.
