# Glossary

*Status: current reference. Settings quoted here are in [`pipeline/production_profile.py`](../pipeline/production_profile.py).*

These pages grew with the pipeline and use its working words. The [paper](https://github.com/AndrewMakrides/review-pipeline/blob/main/paper/pipeline_paper.ipynb) uses plainer ones. Where the two differ, the paper's word is given in brackets.

## The pipeline's parts

- **Jev.** A hosted relevance-scoring model (`typesafe-ai/jev-1.14.0`), reached through Vercel AI Gateway. For each category it scores every block of a parsed paper from 0 to 1. Jev decides which text the extraction model sees. It does not write answers, and its score is not a probability or a measure of confidence in an answer.
- **Extraction model.** The model that reads the selected text and fills the fields. DeepSeek V4.1 Flash on Nebius Token Factory ran 425 of the review's papers. Qwen 3.8 Flash on Alibaba, through Vercel AI Gateway, ran the other 35 and is the default now.
- **Host, gateway.** The host is the company whose servers run a model, which is not always the company that made it. A gateway passes requests on to hosts.
- **Routing** (*passage selection*). The code's word for Jev's step: scoring blocks and building each category's packet.

## The form

- **Category** (*section*). One of the 15 groups of related fields, such as Study characteristics or Other. Never a part of a research paper, such as its Methods.
- **Field, column, cell.** A field is one question on the form. Its column in the workbook holds one cell per paper. There are 74.
- **Model field, workflow field.** The extraction model answers 70 fields. The other four are workflow fields, filled by code or by the review team: Study ID (A), the inclusion decision (I), Extracted by (BU) and Verification (BV).
- **Field dictionary.** The [generated page](FIELD_DICTIONARY.md) with the current rule for every column.
- **Frozen catalog, reviewer catalog.** Two JSON files for the same 74 fields. The frozen catalog keeps the original field wording that Jev's relevance descriptions were built from, so saved scores stay valid. The reviewer catalog holds the current rules. [Why there are two](../schemas/v2/README.md#why-there-are-two-catalogs)
- **R1–R6.** The six [recording conventions](../PROJECT_PLAN.md#recording-conventions) that every extraction prompt carries.
- **N/R, N/A, blank.** `N/R` means the information was not reported. `N/A` means the field does not apply, for example a control-group field in a single-arm study. A blank cell has no value. Almost always a call failed and no usable answer came back. Rarely the model returned an empty answer where the field's format permits one. Run status says which.
- **Inclusion check** (*eligibility* in the code). One request per paper asks whether it meets the review's criteria. Column I holds Yes, Yes* (a possible concern for a reviewer to check) or No.

## Text and selection

- **Block** (*passage*). One paragraph, table or figure from the parsed PDF, with an ID so an answer can point back to it.
- **Packet** (*evidence packet*). What one category's extraction request carries for one paper: the blocks Jev selected, plus any pins. A *lean packet* holds only those blocks, with their headings and linked tables.
- **Threshold.** The lowest Jev score that gets a block into a packet. The default is .40. The two main group categories use .25, and Study characteristics and Other use .50, because Jev's scores run higher or lower by category.
- **Pin.** Content included whatever its score: the first page for Study characteristics, and figures for Participant characteristics and Other.
- **Fallback.** When nothing clears a category's threshold, or its selected blocks total under 1,500 bytes, the pipeline selects again at a threshold of .20, so the model is not asked to judge absence from a heading or two.

## Running

- **Call** (*request*). One message to a hosted model and its reply. A retry is another call.
- **Category call** (*section extraction*). One category of one paper run, however many calls it took.
- **Paper run.** One pass of one paper through the pipeline. Four papers were run twice, so 460 papers took 464 runs.
- **Batch.** Papers started with one command and processed one after another. The review used 13. Not a provider's delayed “batch” service.
- **Worker.** A slot that handles one call at a time, not a person. Four workers send four of a paper's category calls at once.
- **Resume pass.** A second pass over a finished batch that retries categories left without an answer, within the batch's approved number of calls.
- **Reasoning effort.** A setting for how much the model reasons before it answers. The same label can behave differently on another host.
- **Output limit.** The most tokens one reply may use, reasoning included: 16,000 for extraction.
- **Runaway** (*output-limit failure*). A reply that spends the whole output limit reasoning and returns no usable answer. The pipeline retries once at low reasoning effort.

## Results

- **Coverage.** The share of model fields that Run status counts as available. That includes `N/R` and `N/A` answers and the rare permitted empty answer (3 of the review's 32,024). Not accuracy.
- **Available.** Run status calls a field available when the reply held a valid answer for it. A permitted empty answer is valid, so it counts as available even though its cell is blank. It does not show that the paper lacks the information.
- **Golden Data Set.** The reviewer-checked rows the model was tested against while the rules were written: 36 rows, 29 of them scored. Also called the Golden workbook, reference answers or, for the cells compared by code, structured reference answers. It is not public. [How it was used](GOLDEN_SET.md)
- **Master workbook.** One workbook holding the rows of every included batch.
- **Run status.** The second sheet of a workbook: which fields were available, which checks raised a flag, and a plain-English note for each incomplete paper.
- **Private archive** (*local archive* in older pages). The team's working files that are not distributed: the papers, the Golden workbook, run outputs, the change log and early experiments.
