# Phase 5.1 · BM25 versus PostgreSQL ts_rank

**2026-12-18 · Offline development experiment, pending review**

Dense + BM25 improved top-five evidence hits from 21/25 to 23/25 and context admission from 18/30 to 22/30 versus dense + `ts_rank`. Hit@10 stayed at 23/25. BM25 moved the Compiler Design row into its top 20, where fusion ranked it 29th. The Reinforcement Learning row still fell outside both candidate arms. Exact dense remains the production default.

## Experiment design

This experiment compares live dense, live `ts_rank`, experimental BM25, live dense + `ts_rank` RRF and a dense + BM25 RRF replay. All five paths use the same 30 Phase 4 development IDs and provisional labels, fixed chunks and frozen snapshot. Rank metrics use prefixes at 5 and 10 from the same 20-candidate arm rankings. Both fusions use 20 candidates per arm and RRF `C=60`. Context admits the top-five prefix through the production builder with its 6,500-unit budget and 1,024-token completion reserve. The holdout loader checks the pinned holdout bytes and parses development labels only. Semantic answer quality remains unscored. [Experiment configuration](../configs/phase5.1-bm25.json) · [Phase 5 comparison](phase5-retrieval.md)

The runner checks Phase 5 production and experiment source against the existing plan and pins the original Phase 5 primary SHA-256 `f3757509bf28abee038a2f802601994e0f16b1810bda93edcbbd0abd553dc7c8`. The live dense, lexical and `ts_rank` hybrid paths rerun the ordinary Phase 5 service. The runner compares ranked IDs, arm IDs, evidence scores, admitted IDs, exclusions and context sizes to the original trace. It also validates the frozen source anchors and the BGE and context runtime identity. The snapshot is `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9`, and the embedding configuration is `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490`. [Phase 5 plan](../configs/phase5-retrieval.json) · [Phase 4 receipt](phase4-reference.json)

## BM25 implementation

For a chunk `d` and the distinct normalized query lexemes `Q`, the scorer uses:

```text
idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
score(d, Q) = Σ idf(t) × tf(t,d) × (k1 + 1)
               / (tf(t,d) + k1 × (1 - b + b × dl(d) / avgdl))
k1 = 1.2, b = 0.75
```

`tf` counts actual dictionary emissions per chunk. `dl` sums those occurrences, including repeat lexemes and the normalized parts emitted for hyphenated terms. `N`, `df` and `avgdl` use all members of the active snapshot's fixed strategy, including any chunks with zero emitted terms. Request metadata filters affect which chunks can be scored. Global statistics stay fixed across queries and filters. Each distinct query lexeme contributes once, matching the existing OR term set. Unmatched terms contribute zero, only positive matches enter the ranking, and equal scores order by ascending chunk ID. The experiment uses the exact specified formula with natural-log positive IDF, no identifier boost and no new query operators.

At load time the code opens a read-only repeatable-read transaction, resolves the active configuration pointer, and verifies the returned membership, text, metadata and source provenance against the frozen corpus. It expands each chunk's `ts_debug` dictionary emissions and compares every TF to the stored `tsvector` position-array cardinality. A mismatch aborts setup. The request uses the same PostgreSQL `tsvector_to_array(to_tsvector(...))` query normalization as Phase 5 and the production SQL membership and scope predicates. The experiment checks the active pointer again per request and scores the eligible IDs in Python. There are no new migrations or dependencies. [PostgreSQL text search functions](https://www.postgresql.org/docs/16/functions-textsearch.html) · [PostgreSQL parser diagnostics](https://www.postgresql.org/docs/16/textsearch-debugging.html)

| Location | Responsibility |
| --- | --- |
| [BM25Index](../../scripts/evaluation/bm25.py#L55) | Builds lengths and document frequencies, computes and explains per-term contributions, and ranks the scoped IDs deterministically. |
| [SnapshotBM25.load](../../scripts/evaluation/bm25.py#L118) · [search](../../scripts/evaluation/bm25.py#L168) | Reads and verifies frozen text and normalized term occurrences, then resolves scoped candidates using bound SQL. |
| [run](../../scripts/evaluate_bm25.py#L233) · [replay_hybrid](../../scripts/evaluate_bm25.py#L83) | Reruns the three Phase 5 controls, evaluates BM25, fuses the recorded live dense and BM25 arm ranks, and uses the existing context and evidence scoring functions. |
| [candidate_coverage](../../scripts/evaluate_bm25.py#L118) · [diagnose](../../scripts/evaluate_bm25.py#L195) | Records evidence-unit presence at each stage and full-ranking term diagnostics for the two course-code cases. |

The arithmetic fixture has three documents of lengths 3, 2 and 1, so `avgdl=2`. For terms present in two and one documents respectively, the IDFs are `ln(1.6)` and `ln(8/3)`. A length-3 chunk containing two occurrences of the first term and one of the second scores `ln(1.6) × 4.4/3.65 + ln(8/3) × 2.2/2.65`. Filtering to that chunk alone leaves its score unchanged. The live audit matched the counted emissions and stored positions for all 905 fixed chunks. It measured 134,739 occurrences across 9,776 distinct lexemes, with mean length 148.882873, range 4–239 and zero empty normalized chunks. The per-chunk occurrence digest is `4d6d85e59f00da274115f88bdbf30393c0b7d1bb5317340eea20feb25d243060`. [BM25 tests](../../apps/api/tests/test_bm25.py)

## Phase 5 case-ID reconciliation

The archived Phase 5 report uses both a development suffix and the original diagnostic ID. The evaluation trace resolves the aliases as follows. The original report and trace remain intact.

| Canonical development ID | Phase 2 diagnostic alias | Pinned evidence | Dense / ts_rank / fused ranks | Dense / ts_rank / fused context |
| --- | --- | --- | --- | --- |
| `P4-DE02` | E02 | Engineering Physics `25PH3004` row, p. 3 | 1 / outside 20 / 7 | admitted / absent / absent |
| `P4-DM03` | M03 | Dual Degree grade review contact window and revision path, pp. 27–28 | 2 / 20 / 7 for both units | both admitted / absent / absent |

In Phase 5, both cases lost top-five evidence in dense + `ts_rank`. Both pinned units in `P4-DM03` had a shared supporting chunk. [Phase 5 paired regressions](phase5-retrieval.md#paired-regressions)

## Controlled development results

All five paths measured all 30 cases, and each of the three live controls matched the original Phase 5 rankings, arm membership, evidence and context checks. There were 25 cases with expected evidence and 30 expected evidence units. Strict and collective evidence matching gave identical results in this corpus. Recall is the mean fraction of expected units found per evidence-bearing case. Unit counts pool all 30 expected units.

| Metric | A · Dense | B · ts_rank | C · BM25 | D · Dense + ts_rank | E · Dense + BM25 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hit@5 | 21/25 | 19/25 | 20/25 | 21/25 | 23/25 |
| Hit@10 | 22/25 | 20/25 | 22/25 | 23/25 | 23/25 |
| Recall@5 / @10 | 84% / 88% | 76% / 80% | 80% / 88% | 84% / 92% | 92% / 92% |
| MRR@10 | 0.5963 | 0.6317 | 0.6987 | 0.6594 | 0.7100 |
| Retrieved units at top five | 26/30 | 23/30 | 24/30 | 25/30 | 28/30 |
| Admitted units | 17/30 | 17/30 | 18/30 | 18/30 | 22/30 |
| Context hit | 13/25 | 13/25 | 15/25 | 15/25 | 17/25 |
| Context recall, mean per case | 52% | 52% | 58% | 60% | 68% |
| Context recall, pooled units | 56.7% | 56.7% | 60.0% | 60.0% | 73.3% |
| Top-five chunks retrieved / admitted / excluded | 144 / 38 / 106 | 143 / 32 / 111 | 143 / 33 / 110 | 144 / 33 / 111 | 144 / 36 / 108 |
| Retrieval failures / successful empty results | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

BM25 lexical-only gained one Hit@5 case and two Hit@10 cases versus `ts_rank`. Dense + BM25 gained two Hit@5 cases and two context-hit cases versus dense + `ts_rank`, with paired MRR@10 +0.0506. It gained six admitted units and lost one versus dense alone, for a net gain of five units (17 to 22). Precision and semantic answer quality remain unscored.

### Candidate coverage and first loss

Each cell below has 30 measured units and zero unknowns. The raw `coverage` map records one boolean or unknown per stage, per unit and matching rule. `coverage_summary.paired` lists exact gained and lost units and paired denominators.

| Stage | ts_rank lane | BM25 lane | Paired change |
| --- | ---: | ---: | --- |
| Dense top 20 | 27/30 | 27/30 | Same dense arm |
| Lexical top 20 | 27/30 | 29/30 | +2, P4-DE01 and P4-DE02, zero lost |
| Dense ∪ lexical candidate union | 28/30 | 29/30 | +1, P4-DE01, zero lost |
| Fused top five | 25/30 | 28/30 | +3 units, P4-DE02 and both P4-DM03 units, zero lost |
| Fused top ten | 28/30 | 28/30 | Same units |
| Lexical-only context | 17/30 | 18/30 | +3, −2 |
| Fused context | 18/30 | 22/30 | +4, both P4-DM03 and both P4-DN05 units, zero lost |

With dense + `ts_rank`, two units first failed at candidate generation, three ranked 6–10 after fusion and seven were retrieved in the top five but excluded from context. With dense + BM25, one unit first failed candidate generation (P4-DN04), one fell below rank 10 after fusion (P4-DE01), and six were retrieved in the top five but excluded from context. This accounts for all expected units alongside the 18 and 22 admitted units.

### Paired case changes

The fields below compare each BM25 variant with its `ts_rank` counterpart. First-hit ranks use the top ten. The full paired record covers all cases, including those with unchanged ranks.

| Case | Lexical-only change | Hybrid change |
| --- | --- | --- |
| P4-DS01 | Same measured outcome | First hit 4 → 3. The external-transfer passage still missed context. |
| P4-DS02 | First hit 1 → 2. Lost the additional-semester unit at admission. | Same measured outcome. |
| P4-DS03 | Deferred-evaluation evidence entered the top five at rank 5. | First hit 4 → 2 with the same admission outcome. |
| P4-DE01 | Pinned course row entered BM25's pool at rank 18. | New union candidate ranked 29th in a replay of the full union. |
| P4-DE02 | Physics course row entered the top ten at rank 8. | Fusion 7 → 2. Dense alone admitted the row. The BM25 hybrid recovered it in the top five and excluded it during admission. |
| P4-DP01 | First hit 3 → 2 with the same admission outcome. | Same measured outcome. |
| P4-DP02 | First hit 3 → 1 and admitted the Dual Degree NSO/SSG unit. | Same measured outcome. |
| P4-DP03 | First hit 8 → 7. | Same measured outcome. |
| P4-DM03 | Grade-review chunk moved 20 → 12, outside top ten in both. | Fusion 7 → 4, admitting both grade-review units. |
| P4-DL02 | Same measured outcome. | First hit 1 → 2. The conflict evidence remained admitted. |
| P4-DN02 | First hit 2 → 1 and admitted the dance-club passage. | First hit 5 → 2. Context still excluded it. |
| P4-DN03 | First hit 2 → 1 and admitted the pinned odd-term attendance form. | First hit 3 → 2. The pinned form still missed context. |
| P4-DN04 | Course row improved from 360 → 58, outside both candidate pools. | Candidate generation missed again. |
| P4-DN05 | Same measured outcome. | First hit 2 → 1 and admitted the two committee units. |
| P4-DN07 | First hit stayed at 1. Lost the supplementary-exam unit at admission. | Same measured outcome. |

### Timing boundaries

The same process used three warm-up cases (development indices 0, 14 and 29), then rotated A–D's live call order by case. All timings exclude context construction, evidence scoring and the identifier probes. Each row summarizes 30 requests and uses nearest-rank p95.

| Path measured | Median / p95 |
| --- | ---: |
| Dense live service, including local embedding | 262.2 / 497.7 ms |
| ts_rank live service | 71.3 / 129.5 ms |
| Dense + ts_rank live service, including embedding and fusion | 280.8 / 655.3 ms |
| BM25 warm experimental request, including PostgreSQL connection, normalization and scope, plus evidence construction | 70.6 / 167.6 ms |
| BM25 Python scoring and full matching-rank sort on loaded TF data | 5.2 / 10.6 ms |
| Dense + BM25 offline RRF replay and evidence construction | 6.9 / 12.0 ms |

Loading and verifying the BM25 statistics took 3.84 seconds once. The dense + BM25 replay reused the measured dense and BM25 arm results. Its latency covers fusion and evidence construction only, so deployment latency for that path remains unmeasured.

## Identifier diagnostics

The original queries and standalone code probes used the original case filters. Each pair of full rankings had the same lexical match set. P4-DE01 required curriculum year 2025 and document type curriculum. P4-DN04 was unfiltered. The IDF still used all 905 fixed chunks.

| Normalized lexeme | Full query | Chunk DF | Positive IDF |
| --- | --- | ---: | ---: |
| `2025` | Both | 21 | 3.740986 |
| `25cs3001` | P4-DE01 | 2 | 5.892749 |
| `25cs3005` | P4-DN04 | 2 | 5.892749 |
| `ai` | P4-DN04 | 83 | 2.384193 |
| `b.tech` | Both | 381 | 0.864928 |
| `cours` | Both | 727 | 0.219425 |
| `cse` | Both | 65 | 2.626989 |
| `curriculum` | Both | 34 | 3.268080 |
| `list` | P4-DE01 | 45 | 2.991327 |

The standalone inputs each parsed to one lexeme, `25cs3001` or `25cs3005`. In the table, rank pairs are `ts_rank` / BM25. Contributions show the full query and omit zero terms. The identifier occurs once in each eligible syllabus or table chunk that contains it.

| Case and chunk | Full-query ranks | Code-only ranks | Normalized length | BM25 contributions and full score |
| --- | ---: | ---: | ---: | --- |
| P4-DE01 pinned curriculum, `0fe52664…`, CSE pp. 2–3 | 99 / 18 of 295 | 1 / 2 | 176 | code 5.4841 + `cours` 0.3600 = 5.8441 |
| P4-DE01 Compiler Design syllabus, `d7b28469…`, CSE pp. 30–31 | 2 / 1 of 295 | 2 / 1 | 172 | code 5.5408 + `b.tech` 0.8133 + `cours` 0.4052 + `cse` 3.9952 = 10.7545 |
| P4-DE01 highest code-free competitor, `2d6f08e2…`, CSE pp. 32–33 | 1 / 2 of 295 | — | 172 | `2025` 4.9286 + `b.tech` 0.8133 + `cours` 0.3616 + `cse` 3.4610 = 9.5645 |
| P4-DN04 pinned curriculum, `e75523b6…`, CSE (AI) pp. 2–3 | 360 / 58 of 745 | 2 / 2 | 177 | code 5.4701 + `cours` 0.3596 = 5.8297 |
| P4-DN04 Reinforcement Learning syllabus, `cce6c7db…`, CSE (AI) pp. 33–34 | 5 / 2 of 745 | 1 / 1 | 171 | code 5.5552 + `ai` 2.2476 + `b.tech` 0.8154 + `cours` 0.4055 + `cse` 2.4765 = 11.5001 |
| P4-DN04 highest code-free competitor, `2d6f08e2…`, CSE pp. 32–33 | 1 / 1 of 745 | — | 172 | `2025` 4.9286 + `ai` 3.1411 + `b.tech` 0.8133 + `cours` 0.3616 + `cse` 3.4610 = 12.7056 |

Both code-only probes matched two fixed chunks. For P4-DE01, `ts_rank` tied the two and broke the tie by chunk ID. BM25 slightly favored the shorter syllabus. In the full questions, the table chunks contained the rare identifier and `cours` but omitted the other query lexemes. Code-free chunks could accumulate higher scores from terms such as `2025`, `cse` and `ai`. The result distinguishes a fusion failure after BM25 candidate recovery on P4-DE01 from a candidate-generation failure on P4-DN04.

## Recommendation

Retain dense + BM25 as an experimental candidate for review. Compared with dense + `ts_rank`, it recovered two additional top-five cases and four additional admitted units with zero paired unit losses at those two stages. The equal Hit@10, the exact-code misses and the small provisional cohort limit the case for a production change.

For a separate experiment, detect identifier-shaped query tokens generically, such as atomic lexemes containing letters and digits, and add a scope-filtered exact-match arm alongside ordinary retrieval. Test reserving a candidate slot for exact matches through fusion so that a sole-arm hit can survive the production prefix. Multiple exact matches can point to a syllabus and a curriculum table, so measure both source types and whether the intended unit reaches context. Evaluate the added arm on identifier-bearing and ordinary development queries with the same labels and compute budget.

## Reproduction and verification

Use the existing frozen files, migrated PostgreSQL database, cached model and receipt-verified original Phase 5 primary trace. The default trace path is `data/processed/phase5-primary.json`. For an original trace stored elsewhere, pass `--phase5` with its path. Use fresh output paths for each run.

```powershell
docker compose ps db
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m scripts.evaluate_bm25 --output data/processed/phase51-bm25-comparison.json --diagnostics data/processed/phase51-bm25-identifiers.json
& ./.venv/Scripts/python.exe -m pytest -q
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
& ./.venv/Scripts/python.exe -m pytest -q
git diff --check
```

Docker Desktop was stopped at the beginning of the session. The existing Compose database was started with `docker compose start db`. The run used PostgreSQL 16.16, pgvector 1.0.0, Python 3.10.11 and the pinned BGE cache on CPU. The comparison started at 10:42:13 UTC on 2026-12-18 from the uncommitted Phase 5 workspace, whose HEAD was `2a88410701715bce5723f3860d289c61fb85e97c`. The evaluator ran locally without hosted generation.

| Check | Observed result |
| --- | --- |
| Isolated regression suite | 212 passed, 7 opt-in skips. |
| Live PostgreSQL and cached-model suite | 218 passed, 1 hosted-test skip. |
| Dependency and freeze checks | `pip check` passed. All 34 frozen hashes matched. |
| Reproducibility checks | The three Phase 5 controls matched all 30 archived case rows. Artifact links, normalized source hashes and prior receipts verified. `git diff --check` passed. |

The first test run exposed a hand-calculated fixture expectation that used `ln(2)` for document frequency one. The corrected expectation is `ln(8/3)` with three documents. Both suites passed after correcting the fixture. The scorer and captured rankings were unchanged during the correction. Both suites emitted a FastAPI telemetry deprecation warning.

| Artifact | SHA-256 |
| --- | --- |
| Normalized `eval/configs/phase5.1-bm25.json` | `e2f802aeffe4f9dbdf6fc237cfcdc6d2f7cba9d92cff04833f9f054cf711d93d` |
| `data/processed/phase51-bm25-comparison.json` | `3d7e4c3a8858e9f3e68b6658ee35c3ce47192b79b24ab9c7563f78a17bd01b7b` |
| `data/processed/phase51-bm25-identifiers.json` | `e3bc872381ab7d8514e8a4f1316056f5dae6ec1df9874f579da014dfd934f698` |
| `data/processed/phase51-frozen-verification.json` | `95e413840c37d734614c6b1bbf5054c025a3ce4ee4ef139613e8df19f7578fc3` |

The diagnostics artifact records the comparison digest. Both artifacts record normalized source hashes and full runtime identity. Git HEAD and the Phase 4 and Phase 5 trace receipts remained unchanged. Independent label and semantic answer review remain open, and the holdout remains unevaluated.
