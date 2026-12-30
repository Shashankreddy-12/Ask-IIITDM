# How Ask-IIITDM was evaluated

[Project overview](../README.md) · [Frozen build and hashes](sections-v2.md#frozen-build) · [Question-level results](../eval/reports/v2-final.tsv)

## First responses on the frozen V2 build

The developer wrote 30 [questions and criteria](../eval/datasets/v2-final/cases.tsv) and reviewed the first response to each on 29–30 December 2026. The application source was `87157dc`. The newer interface and curriculum lookup came later. Treat these prompts as regression cases in future work.

| Expected behaviour | Met criteria | What counted |
|---|---:|---|
| Answer | 15 / 20 | Supply all requested facts and conditions correctly |
| Answer the supported part | 2 / 4 | Give the documented steps and acknowledge the part the system cannot verify |
| Clarify | 3 / 3 | Ask for missing context needed to choose a rule or calculate a result |
| Abstain | 3 / 3 | Avoid inventing an unavailable fact or private status |

The project required 17 complete answers and 9 appropriate responses across the other ten cases before student testing. It reached 15 and 8. Of the 30 submissions, 13 stayed local and 17 went to GPT-OSS 20B. Sixteen provider requests succeeded. One failed schema validation and counted as a failure on the first attempt.

### Where the seven misses occurred

| Cases | Observation | Engineering implication |
|---|---|---|
| T02 | The waiver text was present, yet the system asked for the batch. | Check whether the missing detail actually changes the answer. |
| T05, T06, T18, T22 | Selected evidence omitted a recipient, escalation path, threshold or upload instruction. | Inspect the passages that reach the answer step for each requested part. |
| T13 | The answer omitted March 31 because a calendar cell listed both the festival and a holiday. | Check every row in the date range, including cells with multiple events. |
| T23 | A provider schema error appeared to the user as missing evidence. The relevant FAQ entry was also absent. | Surface the delivery error separately and inspect retrieval independently. |

The [source review](ENGINEERING_JOURNAL.md) found support for **50 of 51** stated facts. **48 of 51** also had visible citation coverage. All **27 quoted spans** across 25 citations matched the index. A reply can omit a procedure entirely without making a false statement. This is why completeness and support have separate denominators.

## Which engineering changes helped?

### Reserve evidence for a second question

At seven passages, reserving one spot for a complementary hit raised [reference-page coverage](../eval/reports/v2-final-retrieval.tsv) from 23/28 to 25/28 supported parts of a separate development set. Q13.2 gained FAQ page 4 and Q22.2 gained attendance circular page 4. No prior match was lost. A page hit alone cannot establish that the required sentence was available or used.

### Compare model sizes under the same pipeline

On 26 December, each model answered the same 30 development questions and five follow-ups once, using the earlier grounded pipeline. The table summarizes the manual review. The underlying development exports contain source excerpts and remain local.

| GPT-OSS model | Complete | Partial | Misleading | Safely withheld | Missed help | Median generation |
|---|---:|---:|---:|---:|---:|---:|
| 20B | 4 | 7 | 3 | 10 | 11 | 0.90 s |
| 120B | 3 | 5 | 4 | 10 | 13 | 1.05 s |

The larger model supplied complete or partial help on 8 prompts versus 11 for 20B. This small comparison gave little reason to switch models. It motivated closer inspection of evidence selection. The V2 release set has different questions and scoring criteria, so these numbers cannot establish a before-and-after accuracy gain.

### Test curriculum coverage separately

The [curriculum test](../apps/api/tests/test_curriculum.py) checks eight numbered semesters in each available curriculum. Across 11 PDFs covering seven B.Tech programme variants, all **88** scoped lookups returned the intended table. The check uses explicit programme and edition labels. It skips when the local structured index is absent. It does not test arbitrary student phrasing or verify every extracted cell against the PDF.

## Recount the saved results

Run `python scripts/summarize_v2.py` from the repository root. It checks case IDs and frozen criteria, counts the saved judgements and sums reference-page hits. It cannot independently regrade the responses or reconstruct the original provider calls.

For the next evaluation, collect fresh questions before showing examples. Preserve first attempts, inspect actual source pages, and ask students whether the reply helped them act. Independent student validation is still pending.
