# Phase 5 checkpoint verification

**2026-12-18 · Engineering verification completed.** The subsequent mentor and developer checkpoint approval for continued development into Phase 6 is recorded in the [project state](../../docs/PROJECT_STATE.md).

Fresh runs reproduced the Phase 5 primary comparison, the Phase 5.1 BM25 comparison, and the exact-identifier candidate diagnostic. The worktree remains on `main` at `2a88410701715bce5723f3860d289c61fb85e97c`. Internal and live verification used the existing PostgreSQL database and cached BGE model. Exact dense remains the production default. BM25 and exact-identifier augmentation remain offline experiments.

## Implementation review

| Area | Verified behavior |
| --- | --- |
| PostgreSQL full-text search | Migration 2 generates and stores a `tsvector` from frozen chunk text with `pg_catalog.english` and indexes it with GIN. `LEXICAL_SQL` binds the query as text, normalizes it to distinct lexemes, quotes the operands and combines them with the application's OR operator. The live corpus had zero stored vector mismatches. The punctuation-only API smoke returned an empty list. Actual plans are saved separately. [Migration](../../apps/api/app/db/migrations/002_lexical_retrieval.sql) · [Lexical SQL](../../apps/api/app/retrieval/service.py#L146) |
| Snapshot and scope | The query resolves a configuration-specific active pointer and binds membership, strategy, document ID/type, programme, cohort, curriculum year, version and term. Hybrid uses one read-only repeatable-read view for both arms. The live fixtures cover filtering, inactive membership, and publication between the two arms. Source spans and document metadata remain bound to the selected snapshot. [Retrieval service](../../apps/api/app/retrieval/service.py#L196) · [Live fixtures](../../apps/api/tests/test_retrieval_live.py) |
| RRF | `unique_ranks` keeps the first occurrence of each stable chunk ID. `fuse` adds the one-based contributions `1/(60 + rank)`, gives a missing arm zero, and breaks exact fractional ties by ascending chunk ID. The independent verification rebuilt 60 fused rows from the recorded arm IDs and matched their output order and contributions. An unavailable arm fails the hybrid request. [Fusion](../../apps/api/app/retrieval/fusion.py#L36) · [Tests](../../apps/api/tests/test_hybrid_retrieval.py) |
| BM25 | `SnapshotBM25.load` verifies text and scope against the frozen membership and checks normalized parser occurrences against stored position counts. All 905 fixed chunks, 134,739 occurrences and 9,776 lexemes reproduced. Mean normalized length was 148.882873. `BM25Index.rank` uses global snapshot-and-strategy DF and lengths, positive IDF, `k1=1.2` and `b=0.75`, then scores only eligible IDs. An independent calculation matched 104 term contributions in the identifier probes. [BM25 implementation](../../scripts/evaluation/bm25.py#L55) · [Tests](../../apps/api/tests/test_bm25.py) |
| Exact identifiers | `course_codes` full-matches normalized compact course-code shapes. `exact_matches` binds exact lexemes to the existing GIN predicate and verifies resulting scope and provenance. `select_additions` excludes existing and repeated chunk IDs and admits at most four additions. The diagnostics end at the candidate union. [Identifier implementation](../../scripts/evaluate_exact_identifiers.py#L27) · [Tests](../../apps/api/tests/test_exact_identifiers.py) · [Mentor source excerpts](phase5-exact-identifiers.md#phase-5-and-51-excerpts-for-mentor-review) |
| Compatibility | The retrieval and answer request models retain dense for omitted mode. The live API and CLI returned identical ranking IDs for dense, lexical and hybrid. The experimental mode names returned HTTP 422. The guarded answer path returned `insufficient_evidence` through both entry points with zero generation attempts and zero provider calls. [Answer service](../../apps/api/app/answering/service.py#L34) · [Retrieval CLI](../../scripts/retrieval.py) · [Answer CLI](../../scripts/answer.py) |

## Rankings and evidence

The new primary run matched all 30 archived Phase 5 dense top-20 lists and their top-ten Phase 4 prefixes. Lexical and hybrid top-20 IDs, fusion inputs, evidence scores, context admission, exclusions and estimates matched the original primary capture. In the new Phase 5.1 run, all five modes matched their archived ranking rows, including scores, source evidence and context outcomes. Timings were measured anew. The exact diagnostic matched the archived candidate IDs, per-case outcomes and provenance.

The evaluation has 30 regular development cases, of which 25 carry 30 expected evidence units. Hit rates and macro Recall and MRR use the 25 evidence-bearing cases. Unit counts use 30 as their denominator. All retrieval modes measured all cases with zero retrieval failures. Strict and collective source matching agreed. Precision and semantic answer quality remain unscored.

| Configuration | Hit@5 / @10 | Recall@5 / @10 | MRR@10 | Retrieved units at 5 | Admitted units | Context hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense | 21/25 · 22/25 | 84% · 88% | 0.5963 | 26/30 | 17/30 | 13/25 |
| `ts_rank` | 19/25 · 20/25 | 76% · 80% | 0.6317 | 23/30 | 17/30 | 13/25 |
| Dense + `ts_rank` RRF | 21/25 · 23/25 | 84% · 92% | 0.6594 | 25/30 | 18/30 | 15/25 |
| BM25 | 20/25 · 22/25 | 80% · 88% | 0.6987 | 24/30 | 18/30 | 15/25 |
| Dense + BM25 RRF | 23/25 · 23/25 | 92% · 92% | 0.7100 | 28/30 | 22/30 | 17/25 |

The Phase 5 primary replay recorded median/p95 retrieval times of 233.1/553.3 ms for dense, 66.6/110.9 ms for `ts_rank`, and 245.7/540.5 ms for live hybrid. Phase 5.1 BM25 took 80.1/181.5 ms per warmed experimental request, including PostgreSQL and scoring. Its Python scoring took 5.9/11.5 ms and its one-time verified statistics load took 3.03 s. Dense + BM25 took 6.6/13.4 ms for offline fusion and evidence construction using already captured arms. Dense + BM25 serving latency remains unmeasured.

The archived Phase 5 sensitivity receipts also matched. Candidate depths 10/20/40 at `C=60` recorded Hit@5 of 22/21/21 and Hit@10 of 23/23/22, each out of 25. At depth 20, `C=10/30/60` all recorded 21/25 and 23/25. Every setting admitted 18/30 units. These are the earlier exploratory measurements. [Phase 5 sensitivity results](phase5-retrieval.md#sensitivity-experiments)

## Why the experiments followed one another

The original full questions put the Compiler Design row (`25CS3001`) at lexical rank 99 and the Reinforcement Learning row (`25CS3005`) at rank 360. Code-only requests found the rows at ranks 1 and 2. BM25 tested whether positive IDF and length normalization could improve ranking under the same tokenizer and scoped vocabulary. The full-query ranks improved to 18 and 58. The Compiler Design row entered the union and fell to fused rank 29. Reinforcement Learning stayed outside both candidate pools. [BM25 term-level diagnostics](phase5.1-bm25.md#identifier-diagnostics)

The exact-token follow-up addressed the remaining candidate miss. It raised dense + BM25 union coverage from **29/30 to 30/30**, adding just the pinned Reinforcement Learning chunk. Twenty-seven ordinary queries kept their pools. The three single-identifier cases gained one candidate total. The cohort contained zero multi-identifier queries. The separate unlabeled multi-code probe found six matches and retained four across three identifiers, omitting two chunks, including the Reinforcement Learning row under that probe's empty starting pool. That result bounds what can be claimed from the fixed cap. [Exact-identifier results](phase5-exact-identifiers.md)

| First bottleneck, by expected unit | Dense + `ts_rank` | Dense + BM25 |
| --- | ---: | ---: |
| Absent from both top-20 arms | 2 | 1 |
| In union, fused below rank 5 and within 10 | 3 | 0 |
| In union, fused below rank 10 | 0 | 1 |
| Fused top-five unit excluded from context | 7 | 6 |
| Admitted by the existing budget | 18 | 22 |

The original hybrid dropped P4-DE02's course row and both P4-DM03 grade-review units out of the top five. BM25 fusion restored all three units. It admitted the grade-review units and still lost the Physics row at context admission. The gained candidate in the exact diagnostic has no fused rank or context outcome. The existing corpus coverage limits, provisional labels, and pending independent review also constrain interpretation. [Per-case analysis and canonical IDs](phase5.1-bm25.md#phase-5-case-id-reconciliation) · [Coverage and admission changes](phase5.1-bm25.md#candidate-coverage-and-first-loss)

## Decisions and outstanding review

The developer directed this checkpoint to preserve the old captures, retain dense as default, keep BM25 and identifier augmentation experimental, and hold Phase 6 until approval. The developer reported attempting the exercises. Independent completion remains unverified. The reported mentor teach-back review corrected BM25's collection statistics and length normalization, zero contributions for missing RRF arms, the 25-case and 30-unit denominators, the distinction between candidate and downstream evidence, and the dense production default. Personal mastery remains unverified. [Engineering journal](../../docs/ENGINEERING_JOURNAL.md#phase-5-checkpoint-verification--2026-12-18)

All 50 labels remain provisional, with 30 development and 20 holdout. The audit checked the holdout digest and review-status fields. Holdout queries were excluded from all fresh runs. The 32 Phase 4 reference responses still await independent semantic review. The S01 multipart and DN03 term-scope answer regressions remain open. The checkpoint exercised guarded answers and made zero hosted generation calls.

## Phase 6 handoff

After approval, compare a cross-encoder against the original order on each pinned candidate input. Include dense-only, dense + lexical or BM25, and the identifier-augmented dense + BM25 union as an experimental input. Report each input's candidate count, pre-rerank coverage, changed ranks, evidence at final k, context admission under the existing budget and the added reranking latency. When comparing rerankers, hold the candidate list fixed. Keep the original evidence denominators and inspect the paired losses alongside gains.

Run context-budget work separately with fixed retrieval and reranking outputs so recovered context evidence can be attributed to the budget change. Carry forward P4-DE01, P4-DN04, P4-DE02, P4-DM03, the remaining budget exclusions, and the multi-code cap behavior. Preserve the Phase 4, 5 and 5.1 baselines and holdout gate. No Phase 6 implementation has started.

## System verification

| Check | Observed result |
| --- | --- |
| Frozen corpus | All 34 hashes passed, comprising 12 non-PDF inputs/outputs and 24 PDFs. Provenance and freeze counts of 905 fixed and 1,417 structured chunks verified. |
| Snapshot and vector inventory | The active snapshot and configuration match the baseline IDs below. The live database had 2,322 stored vectors and every snapshot member had its vector. All vectors had 384 dimensions, with norms between 0.99999987 and 1.00000014. All 2,322 generated search vectors matched fresh English normalization. |
| Cached model | `check-model` loaded the pinned offline model, produced a 384-dimensional query vector and verified the actual runtime token IDs for all 2,322 chunks. |
| Database | PostgreSQL 16.16, pgvector 1.0.0, migration versions 1 and 2. The generated column was stored and the GIN index valid. The exact-code, scoped-code and broad-OR lexical probes, and the multi-identifier diagnostic, selected the GIN index on this snapshot. |
| Dependencies | `pip check` reported no broken requirements. |
| Isolated tests | **216 passed, 8 skipped**. |
| Live PostgreSQL and cached-model tests | **223 passed, 1 skipped**. The hosted test remained opt-in. Both suites emitted the existing FastAPI telemetry deprecation warning. |
| API and CLI | `/health` and `/ready` returned 200. The live retrieval and guarded answering smokes matched both entry points as described above. |
| Artifacts | All 29 pre-existing Phase 4/5 files in the receipt inventory retained their pre-run hashes. Published Phase 4, 5, 5.1, sensitivity and selected diagnostic receipts matched. The audit checked the two dataset digests, provisional label counts, mode and configuration identities, 30 case IDs, and all saved source hashes referenced by the experiments. |
| Git hygiene | `git diff --check` and the untracked text whitespace scan passed. The Git-visible file list contains the example environment and two data directory placeholders. Secrets, PDFs, model caches and raw captures remained ignored. A common provider-token and private-key scan across 112 tracked or visible files found no matches. |

## Reproduction and artifacts

Use the existing migrated database, frozen artifacts and cached model from the workspace root. The evaluator commands take fresh output paths and read the old baseline captures by receipt. The local smoke and audit helpers are ignored execution artifacts and reserve their output names, so use fresh names or a separate workspace for a repeat.

```powershell
$env:HF_HUB_OFFLINE = '1'
docker compose ps db
& ./.venv/Scripts/python.exe -m scripts.evaluate_hybrid primary --output data/processed/phase5-checkpoint-primary.json
& ./.venv/Scripts/python.exe -m scripts.evaluate_bm25 --output data/processed/phase5-checkpoint-bm25.json --diagnostics data/processed/phase5-checkpoint-bm25-identifiers.json
& ./.venv/Scripts/python.exe -m scripts.evaluate_exact_identifiers --output data/processed/phase5-checkpoint-exact.json
& ./.venv/Scripts/python.exe -m scripts.retrieval_lexical_probe --output data/processed/phase5-checkpoint-postgres-probe.json
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus | Set-Content -Encoding utf8 data/processed/phase5-checkpoint-frozen.json
& ./.venv/Scripts/python.exe -m scripts.retrieval check-model | Set-Content -Encoding utf8 data/processed/phase5-checkpoint-model.json
& ./.venv/Scripts/python.exe -c "import runpy; runpy.run_path('data/processed/phase5-checkpoint-smoke.py', run_name='__main__')"
& ./.venv/Scripts/python.exe -m pytest -q
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
& ./.venv/Scripts/python.exe -m pytest -q
& ./.venv/Scripts/python.exe -c "import runpy; runpy.run_path('data/processed/phase5-checkpoint-audit.py', run_name='__main__')"
git diff --check
git status --short --branch
```

| Pinned identity | Value |
| --- | --- |
| Active corpus snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Embedding configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| Development labels | `9b88bbb56b30255da179292f371a3ee778872e0c2e362dc500770b7b3ad95370` |
| Holdout checksum | `c208dc93453f64f93ad786dc1bb193c8c86eb43bd91cb49e28ff78b9625e59b7` |
| Phase 3 context and retrieval baseline config | `68b4663667047b6878af2ebb4c8c3a33730a586ed9bb5c1e532a803027ef2354` |
| Phase 5 plan | `75122d3f837dde7a6722410770f67f3a54b8f73e94cae986ac04f318c88c7a59` |
| Phase 5.1 plan | `e2f802aeffe4f9dbdf6fc237cfcdc6d2f7cba9d92cff04833f9f054cf711d93d` |

The comparison used fixed chunks, 20 candidates per arm, `C=60`, evaluation prefixes 5 and 10 and the unchanged 6,500-unit context budget. The PostgreSQL mode used English OR matching with `ts_rank` normalization 0 and default weights. New captures are under ignored `data/processed`. The audit JSON contains the other support-artifact hashes and the 30 measured case IDs. [Phase 4 receipt](phase4-reference.json) · [Phase 5 plan](../configs/phase5-retrieval.json) · [Phase 5.1 plan](../configs/phase5.1-bm25.json)

| Checkpoint capture | Started UTC on 2026-12-18 | SHA-256 |
| --- | --- | --- |
| `phase5-checkpoint-primary.json` | 12:19:44 | `c5385fccc2be25aa4bb038bc46f6980b4ef18caa2c84a7552b2a203730a12f1e` |
| `phase5-checkpoint-bm25.json` | 12:21:15 | `ec5eb6e919834841709e6d05f373e6bc9c314d6f06af587587f44dc7cdfe3b5e` |
| `phase5-checkpoint-bm25-identifiers.json` | Same BM25 run | `cfe8c3554841eddf49c13315a6a063ace80496e1c976ec514c457ba631ec0ca0` |
| `phase5-checkpoint-exact.json` | 12:23:23 | `38ab8d0848a18f291a0268bde0083a1ae0108e2d44ff3fa1f980e104b20d34e3` |
| `phase5-checkpoint-audit.json` | After verification | `f92992ab86b94ff91f67160aa14b858dccc2d2a1a914430ebff5e573911d5a14` |

## Changed files and Git status

This verification updated `docs/PROJECT_STATE.md` and `docs/ENGINEERING_JOURNAL.md`, and added this report. It created ignored checkpoint captures and the local smoke and audit helpers. Implementation files were reviewed and exercised in place. At verification time, before the approved commit was staged, the Phase 5 worktree had 11 modified tracked files, 16 new untracked files visible to Git, and an empty staging area at `2a88410701715bce5723f3860d289c61fb85e97c` on `main`.

| Worktree status | Paths |
| --- | --- |
| Modified retrieval and CLI | `apps/api/app/retrieval/database.py`, `ingestion.py`, `service.py`, `scripts/retrieval.py`, `scripts/answer.py` |
| Modified evaluation and tests | `scripts/evaluation/dataset.py`, `scripts/evaluation/run.py`, `apps/api/tests/test_retrieval_live.py` |
| Modified documentation | `docs/architecture.md`, `docs/PROJECT_STATE.md`, `docs/ENGINEERING_JOURNAL.md` |
| New retrieval and evaluation | `apps/api/app/db/migrations/002_lexical_retrieval.sql`, `apps/api/app/retrieval/fusion.py`, `scripts/evaluate_hybrid.py`, `scripts/evaluate_bm25.py`, `scripts/evaluate_exact_identifiers.py`, `scripts/evaluation/bm25.py`, `scripts/retrieval_lexical_probe.py` |
| New tests | `apps/api/tests/test_hybrid_retrieval.py`, `apps/api/tests/test_bm25.py`, `apps/api/tests/test_exact_identifiers.py` |
| New plans and reports | `eval/configs/phase5-retrieval.json`, `eval/configs/phase5.1-bm25.json`, `eval/reports/phase5-retrieval.md`, `eval/reports/phase5.1-bm25.md`, `eval/reports/phase5-exact-identifiers.md`, `eval/reports/phase5-checkpoint-verification.md` |
