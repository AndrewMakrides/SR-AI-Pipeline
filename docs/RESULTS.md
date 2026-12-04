# Results from the meditation review

*Status: record of the review as it stood on 1 December 2026.*

The pipeline extracted **460 papers in 13 batches** and returned **32,024 of 32,200 expected fields (99.5%)**. Every figure on this page describes pipeline output as of 1 December 2026, before reviewer verification. The 99.5% is coverage, how often an answer came back; accuracy on new papers was not measured. [What the Golden Data Set can and cannot show](GOLDEN_SET.md#limits)

## What the pipeline delivered

| Measure | Result |
|---|---:|
| Complete papers | 425 |
| Partial papers with at least 75% of expected fields available | 33 |
| Partial papers below that threshold | 2 |
| Model fields available | 32,024 / 32,200 (99.5%) |
| Recorded model cost across the 13 batches | $51.37 |

Each paper had 70 model fields. Coverage includes valid “not reported” and “not applicable” answers. It also includes three permitted empty answers, in three papers: Presence fields (two neural, one phenomenological) that the model returned as null. Their cells were blank, but Run status counted them as available. They are the three null Presence answers [filled later](FAILURE_HANDLING.md#how-claude-filled-the-gaps). The cost estimate includes attempts later superseded by reruns. [Observed limitations](LIMITATIONS.md)

## What the papers studied

Psychological assessments were the most common outcome category (403 papers). Diabetes was the most frequent recruitment condition (72 papers), and mindfulness-based stress reduction was the most frequent meditation programme (123 papers).

The tables use all 460 pipeline papers as of 1 December 2026, including those flagged for possible exclusion or judged ineligible. These answers awaited reviewer verification and predate Claude’s gap filling.

| Field | Most frequent extracted labels (papers) | Missing or inapplicable |
|---|---|---|
| Study design | Prospective (403), randomized controlled trial (279), pilot study (131), single-blinded (119), uncontrolled/single-arm (104) | 2 not reported, 1 blank |
| Recruitment condition | Diabetes (72), multiple sclerosis (54), cardiovascular disease (45), HIV (35), chronic kidney disease (28) | 2 not reported, 1 blank |
| Meditation intervention | Mindfulness-based stress reduction (MBSR, 123), mindfulness-based cognitive therapy (MBCT, 61), Project UPLIFT (8) | 8 not applicable, 1 not reported, 0 blank |

A paper can have several design tags or parent conditions and counts once under each. Intervention counts use the recorded programme label. Combined programmes such as MBSR/MBCT have their own label.

| Outcome category assessed | Yes | No | Blank |
|---|---:|---:|---:|
| Psychological | 403 | 54 | 3 |
| Biological | 198 | 261 | 1 |
| Neural | 22 | 435 | 3 |
| Phenomenological (qualitative participant experiences) | 143 | 315 | 2 |

Each row totals 460. “Yes” means the extractor identified an assessment under the review’s definition. A paper can contribute to several rows. Measuring treatment effects would require the outcomes themselves.

## Why extraction moved from DeepSeek to Qwen

**DeepSeek V4.1 Flash on Nebius Token Factory produced 425 of the 460 retained extractions.** The team used medium reasoning effort. When a call exhausted its 16,000 output tokens without a usable answer, the pipeline retried once on the same evidence at low effort. Repeating the call at medium had reproduced the failure. [Production settings](../pipeline/production_profile.py)

Ahead of the announced retirement, the team ran the same seven papers on different hosts. At medium effort, DeepSeek on Nebius matched all 105 structured reference answers and took 303 seconds. DeepSeek’s own host treated the same setting as high, used a median of 4,497 reasoning tokens per call against 1,029 on Nebius, and took 1,014 seconds. Lower effort on that host was faster but dropped more details from narrative answers. The team kept using Nebius while the original model was available. [Provider and reasoning-effort benchmark](reviews/2026-11-04-provider-and-effort-benchmark.md)

On **12 November 2026**, the Nebius endpoint returned HTTP 404 for the original model. Its proposed replacement, Flash-1017, had matched 78 of 90 structured answers on six papers where the original matched all 90. Only two of four papers finished in a follow-up test. Qwen 3.8 Flash had already completed a ten-paper trial against reviewer-checked answers on 4 November: in 142 extraction calls and ten inclusion calls it matched 146 of 149 comparable structured reference answers and nine of ten inclusion labels. The team adopted it for the remaining **35 papers**. Like the DeepSeek comparisons above, the trial used Golden Data Set papers that the rules were developed on, so it shows agreement there and not accuracy on new papers. Qwen ran on Alibaba through Vercel AI Gateway, at low effort for extraction and medium for inclusion. Jev continued to select passages in both periods.

The production logs include reruns. The 428 DeepSeek runs averaged $0.116 each and took a median of 56 seconds per paper. The 36 Qwen runs averaged $0.047 each and took a median of 102 seconds. The two periods covered different papers.

## How much text Jev passed to extraction

Across 6,543 saved category requests for the 460 papers, the median evidence packet contained **40.9%** of its paper’s parsed text, measured in characters. The median ranged from 23.7% for phenomenological assessment to 69.8% for study characteristics. Across each paper’s requested categories together, selection reduced text by a median **59.6%** relative to sending the full text to those same categories.

The calculation uses one saved request per paper and category and strips source anchors and HTML comments from the text. Images, instructions and repeat attempts are outside this comparison. The runs provide no measured dollar saving against a full-text run. [Packet measurement method](../scripts/packet_report.py)

<details>
<summary>Median share of the paper by extraction category</summary>

| Category | Papers with a saved request | Median share |
|---|---:|---:|
| Study characteristics | 460 | 69.8% |
| Participant characteristics | 460 | 41.0% |
| Meditation group | 460 | 52.6% |
| Control group | 460 | 41.8% |
| Comparator group 1 | 460 | 31.6% |
| Comparator group 2 | 103 | 30.5% |
| Meditation intervention | 460 | 37.9% |
| Control condition | 460 | 24.9% |
| Comparator condition | 460 | 32.4% |
| Baseline and moderator measures | 460 | 31.8% |
| Psychological measures | 460 | 45.6% |
| Biological measures | 460 | 41.5% |
| Neural measures | 460 | 49.4% |
| Phenomenological assessment | 460 | 23.7% |
| Other study information | 460 | 43.4% |

Comparator group 2 had a saved request for 103 papers. Its share is calculated over those 103. [Conditional comparator rule](CONDITIONAL_COMPARATORS.md)

</details>

## How the final study count was reached

| Step in the private review | Count |
|---|---:|
| Papers with a retained pipeline extraction | 460 |
| Add the 36 Golden rows to the private master | 496 rows |
| Add six papers that had no row before Claude’s extraction | 502 rows |
| Reconcile five studies represented twice | **497 distinct studies** |

Claude extracted nine papers in full. Six added rows and three published versions replaced their preprint rows. Claude also filled or corrected cells in 35 existing pipeline rows. The descriptive tables above use the original pipeline rows throughout. [Claude-assisted recovery](CLAUDE_ASSISTANCE.md) · [Golden Data Set](GOLDEN_SET.md)
