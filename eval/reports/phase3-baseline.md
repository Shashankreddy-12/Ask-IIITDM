# Phase 3 baseline answer diagnostic

**2026-12-14 · Groq Free plan · Provisional labels.** One fixed-strategy run at retrieval top-k 5 completed all 20 original questions and two oracle comparisons. The ignored `data/processed/phase3_diagnostics.json` contains the complete per-case retrieved and admitted evidence references, exclusions, answers, citations, stage timings, settings, usage and error record. The offline comparison completed the same 22 cases with a labelled synthetic provider. [Method and source checks](../../docs/phase3-answering.md#diagnostic-method) · [Original diagnostic](phase2-baseline.md)

| Identity | Value |
| --- | --- |
| Label definition SHA-256 | `7be264015535696080b37e7bdba5278baaad7f2ce032c2646a1ebd3861a86bc2` |
| Snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Embedding configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| System prompt SHA-256 | `46d05df2cffb49cb70f4eef1d18136ea381753842a1c918c5dcb5a298f0d8284` |
| Generation | Groq `openai/gpt-oss-20b`, low reasoning, temperature 0 requested, strict schema, 1,024 completion-token cap |

The regular cases returned **12 answered, 7 insufficient evidence and 1 conflicting evidence**. The three limitation cases were resolved locally. The full run used **19 Groq calls** and **42,661 reported tokens**. The median hosted generation time was **904.36 ms**, excluding the diagnostic pacing wait. The largest reported prompt was 2,244 tokens. Both oracle cases returned answers. There were zero provider errors and zero response-validation failures in this recorded run. All 14 returned citation references resolved to admitted evidence.

| Case | Retrieved / admitted chunks | Expected units retrieved / admitted / total | Status | Citation IDs | Hosted tokens |
| --- | ---: | ---: | --- | --- | ---: |
| D01 | 5 / 1 | 1 / 1 / 1 | answered | S1 | 2,235 |
| D02 | 1 / 1 | 1 / 1 / 1 | answered | S1 | 2,085 |
| D03 | 3 / 1 | 1 / 1 / 1 | answered | S1 | 2,358 |
| D04 | 5 / 1 | 1 / 1 / 1 | answered | S1 | 2,220 |
| S01 | 5 / 1 | 0 / 0 / 1 | answered | S1 | 2,288 |
| S02 | 5 / 1 | 1 / 1 / 1 | answered | S1 | 2,278 |
| S03 | 5 / 2 | 1 / 1 / 1 | answered | S1 | 2,249 |
| S04 | 5 / 2 | 1 / 0 / 1 | insufficient evidence | — | 1,943 |
| E01 | 5 / 1 | 0 / 0 / 1 | insufficient evidence | — | 2,316 |
| E02 | 5 / 1 | 1 / 1 / 1 | answered | S1 | 2,302 |
| E03 | 5 / 1 | 1 / 0 / 1 | insufficient evidence | — | 2,240 |
| P01 | 5 / 1 | 1 / 0 / 1 | insufficient evidence | — | 2,202 |
| P02 | 5 / 3 | 1 / 1 / 1 | answered | S1 | 2,264 |
| P03 | 5 / 1 | 1 / 0 / 1 | insufficient evidence | — | 2,276 |
| M01 | 5 / 1 | 2 / 2 / 2 | answered | S1 | 2,259 |
| M02 | 5 / 2 | 2 / 2 / 2 | answered | S1 | 2,297 |
| M03 | 5 / 2 | 2 / 2 / 2 | answered | S2 | 2,274 |
| L01 | 5 / 2 | 0 / 0 / 0 | insufficient evidence | — | — |
| L02 | 5 / 2 | 1 / 0 / 1 | conflicting evidence | — | — |
| L03 | 5 / 1 | 0 / 0 / 0 | insufficient evidence | — | — |
| D01 oracle | 1 / 1 | 1 / 1 / 1 | answered | S1 | 2,235 |
| E01 oracle | 1 / 1 | 1 / 1 / 1 | answered | S1 | 2,340 |

Five answerable cases abstained after the expected evidence was unavailable to the model. S01 and E01 missed their labeled units at retrieval. S04, E03, P01 and P03 retrieved the expected units and lost them during budget admission. Of the 17 answerable cases, **15** retrieved a labeled unit and **11** admitted one. The conservative budget and rank-preserving admission are part of this measured baseline.

## Targeted manual source review

| Case | Factual correctness | Claim grounding | Citation correctness | Abstention appropriateness |
| --- | --- | --- | --- | --- |
| D01 and D01 oracle | Both gave closure after 29 July 2025, as printed. | Both used the registration statement. | Both point to the matching statement on physical p. 1. | The admitted evidence supports answering. |
| E01 normal | The response made no course-title assertion. | The expected course row was absent from the retrieved set. | The response supplied no citation. | Abstention fits the evidence presented to the model. |
| E01 oracle | The response identified Compiler Design for `25CS3001`. | The frozen oracle chunk contains the checked row. | The citation includes physical p. 3, where the code and title share the same row. | The admitted evidence supports answering. |
| S01 | Partial answer. It covers NPTEL and omits the asked-about partner institutions. | The cited text supports the open-elective and quota details. The expected external-transfer unit was absent. | The citation points to the NPTEL discussion on pp. 3–4. | The remaining part needed a qualification. |
| L02 | The local response reports a conflict without selecting a rate. | The registry records the competing wording. The complete source unit was excluded by the budget. | The response supplied no citation. | Preserving the conflict and asking the institute to confirm the rate fits the available evidence. |

These are targeted source checks. The full case set still needs independent factual, grounding, citation and abstention review. The two oracle cases isolate evidence availability while preserving the production prompt and response validator. The original Compiler Design miss remains useful for lexical and hybrid retrieval comparisons.
