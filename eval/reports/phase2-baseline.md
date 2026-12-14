# Phase 2 exact dense retrieval diagnostic

**2026-12-13 · Local CPU · Three paired repetitions.** The run used four inference threads on an Intel Core i5-13450HX, Windows and Python 3.10.11. Each strategy got one untimed warm-up query. The 120 timed retrievals returned 1,122 hits with stable ranks across repetitions. Raw per-question ranks, scores, timing samples and corpus hashes are regenerated to `data/processed/retrieval_diagnostics.json`. The 20 labels were source-checked before retrieval and remain provisional pending developer and mentor review. [Runner](../../scripts/retrieval_diagnostics.py) · [Definitions](../phase2_diagnostics.json) · [Matching and timing methodology](../../docs/phase2-retrieval.md#diagnostic-design)

| Record | Identity |
| --- | --- |
| Diagnostic JSON SHA-256 | `7be264015535696080b37e7bdba5278baaad7f2ce032c2646a1ebd3861a86bc2` |
| Corpus snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Embedding configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| Fixed JSONL SHA-256 | `14762dc8260a0ed2312e70a469628726a1aa1a1c64879f8ec38496480fa8f975` |
| Structured JSONL SHA-256 | `ac0ceb9b755b9e0cd004b3c6396d11bf3335bb62d52f28564576f2cdced846d7` |

## Answerable questions

| Metric | Fixed | Structured |
| --- | ---: | ---: |
| Evidence hit rate @1 | 58.8% | 52.9% |
| Evidence hit rate @3 | 70.6% | 70.6% |
| Evidence hit rate @5 | 88.2% | 70.6% |
| Evidence hit rate @10 | 94.1% | 76.5% |
| Mean evidence recall @1 | 58.8% | 52.9% |
| Mean evidence recall @3 | 70.6% | 70.6% |
| Mean evidence recall @5 | 88.2% | 70.6% |
| Mean evidence recall @10 | 94.1% | 76.5% |
| MRR @10 | 0.686 | 0.624 |

| Category | Fixed hits @10 | Structured hits @10 |
| --- | ---: | ---: |
| Direct | 4/4 | 4/4 |
| Paraphrase | 4/4 | 3/4 |
| Exact term or code | 2/3 | 1/3 |
| Programme-filtered | 3/3 | 2/3 |
| Multi-page | 3/3 | 3/3 |

In these 17 answerable questions, fixed windows recovered three more labeled evidence cases by rank 10. Both strategies reached the same hit rate at rank 3. Structured retrieval placed the external credit-transfer evidence at rank 1, compared with rank 8 for fixed. Both strategies recovered all labeled units of the three multi-page questions by rank 10. Results are specific to this small diagnostic and its source labels.

| Question | Evidence topic | Fixed first hit / recall @10 | Structured first hit / recall @10 |
| --- | --- | ---: | ---: |
| D01 | Registration closing date | 1 / 100% | 1 / 100% |
| D02 | Standard assessment weights | 1 / 100% | 1 / 100% |
| D03 | Usual attendance requirement | 1 / 100% | 1 / 100% |
| D04 | B.Tech duration bounds | 1 / 100% | 1 / 100% |
| S01 | External credit transfer | 8 / 100% | 1 / 100% |
| S02 | Credit shortfall after year four | 1 / 100% | 1 / 100% |
| S03 | Script evaluation during a misconduct case | 1 / 100% | 1 / 100% |
| S04 | Course planning and the Faculty Adviser | 5 / 100% | — / 0% |
| E01 | 25CS3001 course row | — / 0% | — / 0% |
| E02 | 25PH3004 course row | 1 / 100% | — / 0% |
| E03 | B.Tech R.25.2 denominator | 4 / 100% | 10 / 100% |
| P01 | B.Tech FAQ degree-credit minimum | 4 / 100% | 2 / 100% |
| P02 | Dual Degree NSO/SSG timing | 1 / 100% | 1 / 100% |
| P03 | Mechanical Engineering Thermodynamics course row | 3 / 100% | — / 0% |
| M01 | Repeat malpractice sanction and severity factors | 1 / 100% | 1 / 100% |
| M02 | B.Tech R.7.1 load and dropping conditions | 1 / 100% | 2 / 100% |
| M03 | Dual Degree grade appeal window and route | 2 / 100% | 2 / 100% |

## Limitations and integrity

| Question | Fixed | Structured | Registry |
| --- | --- | --- | --- |
| L01 · Withheld B.Tech branch-transfer eligibility and timing | The p. 20 context linked the warning at rank 3 | The p. 20 context linked the warning at rank 4 | Present |
| L02 · Conflicting B.Tech NSS makeup rates | Both statements and pp. 27–28 appeared at rank 4 | Both statements and pp. 27–28 appeared at rank 5 | Present |
| L03 · Withheld handbook technical-club mapping | Other handbook pages retrieved, p. 14 withheld | Other handbook pages retrieved, p. 14 withheld | Present |

The runner observed zero scope-filter violations, zero mismatches against frozen provenance and warnings, and zero mismatches in the full snapshot registry. The branch-transfer context and the other handbook pages provide no evidence unit for the withheld questions. The retrieval layer returns those limitations for downstream interpretation.

## Examples and misses

- D01 returned the closing-date statement from `registration-jul-nov-2025`, physical p. 1, at rank 1 with cosine similarity 0.8337 fixed and 0.8358 structured. The matched span states closure after 29 July 2025. [Registration circular](https://old.iiitdm.ac.in/docs/e-notice-board/Course%20Registration%20July-Nov%20%202025.pdf)
- M01 returned both the continued repeat-offence row and the severity factors on physical pp. 3–4 of `academic-misconduct`. Both strategies ranked the complete evidence first at similarity 0.7781.
- E01 missed the p. 3 CSE Semester 5 row in both top-ten lists. The row exists in one eligible chunk per strategy. The first fixed hit was `bt-cse-ai-2025` pp. 1–2 and the first structured hit was `bt-me-2025` p. 9. Both met the requested curriculum-year filter. [CSE 2025 curriculum](https://old.iiitdm.ac.in/img/academics/curriculum/2025/BT-CSE-2025_.pdf)
- E02 fixed retrieved the Nuclear and Particle Physics row from `bt-ep-2025` p. 3 at rank 1. Structured's first hit was the same document on p. 6, outside the labeled course row.
- P03 shows the effect of requiring the exact source span. Structured reached the correct Mechanical Engineering document and p. 2 at rank 3, with the Thermodynamics row outside that chunk. Fixed reached the complete row at rank 3. [Mechanical Engineering 2025 curriculum](https://old.iiitdm.ac.in/img/academics/curriculum/2025/BT-ME-2025_.pdf)

## Latency

| Stage | Fixed median / p95 | Structured median / p95 |
| --- | ---: | ---: |
| Query embedding | 15.03 / 17.47 ms | 14.83 / 17.75 ms |
| SQL search and fetch | 5.39 / 12.22 ms | 5.67 / 15.40 ms |
| End-to-end | 46.78 / 58.81 ms | 47.51 / 57.73 ms |
