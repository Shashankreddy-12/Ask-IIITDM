# Phase 5 hybrid retrieval and reciprocal rank fusion

**2026-12-17 · Implementation and offline development experiments recorded. Mentor and developer review pending.**

Hybrid matched dense at Hit@5 (21/25), reached 23/25 at Hit@10 versus 22/25 for dense, and admitted 18/30 expected evidence units versus 17/30. It recovered the handbook dance-club evidence in the top five and moved S04 and E03 into context. It lost top-five evidence on DE02 and DM03. Dense remains the default. The primary comparison is provisional and uses the fixed strategy and 30 development cases.

## Frozen inputs and baseline reproduction

The starting checkout was clean `main` at `2a88410701715bce5723f3860d289c61fb85e97c`, with one worktree. Before edits, the unmodified Phase 4 evaluator ran with the approved Phase 3 source and configuration. The sandboxed attempt reported 30/30 retrieval failures while the two oracle contexts still ran. Docker access also returned permission denied from that sandbox. With loopback access, the existing PostgreSQL service was healthy and the unchanged live rerun measured all 30 regular cases plus the two original oracles. Hit@5 was 21/25, Hit@10 22/25, MRR@10 0.5963, production retrieval 26/30 units and admission 17/30. The Phase 4 comparison reported 30 jointly measured regular cases and zero evidence deltas. The two oracle contexts are outside ordinary aggregates. [Phase 4 reference](phase4-baseline.md) · [Phase 3 production configuration](../configs/phase3-baseline.json)

The Phase 5 dense run additionally matched all 30 original top-ten chunk ID lists, admitted IDs, exclusions, context estimates and evidence scores. Its hybrid dense and lexical candidate lists matched the standalone lists at the common depth for all cases, including those with no labeled evidence.

| Identity | Value |
| --- | --- |
| Frozen snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| BGE configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| Provisional development labels | `9b88bbb56b30255da179292f371a3ee778872e0c2e362dc500770b7b3ad95370` |
| Holdout integrity digest | `c208dc93453f64f93ad786dc1bb193c8c86eb43bd91cb49e28ff78b9625e59b7` |
| Approved configuration | `68b4663667047b6878af2ebb4c8c3a33730a586ed9bb5c1e532a803027ef2354` |
| Original offline Phase 4 trace | `a6db089bc107c4411bf129ba8d502fc1d13cd23401a4c1de1932fa5bc7dd2b57` |
| Archived hosted Phase 4 trace | `8542cfcd808133cfabd25b2f6ee64063e6aad9023012b00961fc437892c27e35` |
| Unchanged Phase 4 live rerun | `2ce6d3302c9c0eb9bd7481a058c8acebec2c850692888ae8ad52acb253979e1c` |

The freeze verifier checked all 34 hashes, provenance and counts of 905 fixed and 1,417 structured chunks. The original PDFs, coverage registry, dataset, evaluation configuration, prompt, answer implementation and prior traces retain their historical identities. The experimental loader hashes the holdout as opaque bytes. It parses and scores only the 30 development cases. The Phase 4 holdout gate still requires explicit final access and independent approval. All 50 labels and the review status of the 32 earlier responses remain provisional. [Frozen manifest](../../data/preprocessing_baseline.json) · [Trace receipt](phase4-reference.json) · [Dataset](../datasets/v1/manifest.json)

## Implementation

| Files | Functions and responsibilities |
| --- | --- |
| [Retrieval service](../../apps/api/app/retrieval/service.py#L196) | `RetrievalRequest` selects the mode, strategy, top-k, optional embedding configuration ID and literal metadata filters. `RetrievalService.retrieve` resolves one active snapshot, executes the requested arms and returns evidence, provenance, limitations, timing and mode-specific diagnostics. `SEARCH_SQL` and `LEXICAL_SQL` share the scope joins and predicates. |
| [Fusion](../../apps/api/app/retrieval/fusion.py#L36) | `unique_ranks` keeps the first occurrence per stable chunk ID and its original one-based arm rank. `fuse` sums one contribution per arm with exact fractions and resolves equal scores by chunk ID. |
| [Migration 2](../../apps/api/app/db/migrations/002_lexical_retrieval.sql) · [Database helpers](../../apps/api/app/retrieval/database.py#L53) · [Ingestion](../../apps/api/app/retrieval/ingestion.py#L99) | `migrate` records pending versions under the existing transaction lock. PostgreSQL backfills the stored vector and builds the GIN index. `publish_snapshot` uses explicit chunk insert columns and keeps membership publication atomic. |
| [Retrieval CLI](../../scripts/retrieval.py) · [Answer CLI](../../scripts/answer.py) | Both expose `--mode` and `--academic-term`. Retrieval CLI text output identifies the score type. FastAPI `POST /retrieve` and `POST /answer` use the shared request model. Existing callers can omit both options. |
| [Phase 5 runner](../../scripts/evaluate_hybrid.py#L218) · [Plan](../configs/phase5-retrieval.json) · [Dataset loader](../../scripts/evaluation/dataset.py#L125) · [Baseline verification](../../scripts/evaluation/run.py#L84) | `read_development` protects both split digests. The plan pins modified production and experiment source files, checks all other production files against the approved Phase 3 tree, and requires the receipt-verified offline reference. The historical evaluator still rejects production source differences. |
| [PostgreSQL probe](../../scripts/retrieval_lexical_probe.py) · [Isolated tests](../../apps/api/tests/test_hybrid_retrieval.py) · [Live tests](../../apps/api/tests/test_retrieval_live.py) | The probe captures parser output, schema/index details and actual execution plans. Tests exercise mode selection, SQL binding, fusion, admission, error handling, migration, filtering, snapshot publication and holdout isolation. |
| [Architecture](../../docs/architecture.md) · [Project state](../../docs/PROJECT_STATE.md) · [Journal](../../docs/ENGINEERING_JOURNAL.md) · this report | Record the implemented behavior, measured scope and review status. |

The stored `tsvector` uses `to_tsvector('pg_catalog.english', embedding_text)`. Existing chunk text and source offsets supply the evidence exactly as before. PostgreSQL automatically updates the vector and its GIN index on chunk writes. Only chunks inside the configuration-specific active snapshot can rank, and snapshot documents supply their metadata. Both arms constrain strategy, document ID and type, programme, cohort, curriculum year, version and academic term before limiting. Hybrid runs from one read-only repeatable-read database view. A retired chunk can remain indexed and still be excluded by membership. Held evidence never enters published membership. [PostgreSQL indexed text search](https://www.postgresql.org/docs/16/textsearch-tables.html)

The original query goes into a bound SQL parameter. PostgreSQL parses and normalizes the text to distinct lexemes. Its single-lexeme `tsvector` serialization quotes and escapes each operand before the application-defined OR separator forms a `tsquery`. Query punctuation supplies no operators. A punctuation-only or stop-word-only input produces no lexical candidates. Lexical-only uses the default configuration ID or the explicitly supplied ID to resolve the active pointer without registering vector types or running BGE. Lexical rank uses `ts_rank`, normalization 0 and PostgreSQL's default weights (D/C/B/A = 0.1/0.2/0.4/1.0). All occurrences use the default D weight, with no field weighting. Repeated matches and broad query vocabulary can favor other chunks over a specific identifier match. [PostgreSQL parsing and ranking controls](https://www.postgresql.org/docs/16/textsearch-controls.html)

Exact cosine and lexical arms tie-break by ascending chunk ID in C collation. The production default remains dense at top five. Hybrid defaults to 20 dense and 20 lexical candidates, and an unweighted sum of `1 / (60 + rank)`. A missing arm contributes zero. Hybrid returns ordered arm candidate IDs and gives each fused hit its arm ranks, available cosine and lexical scores, separate contributions and final RRF score. Standalone results use their own arm rank. Lexical scores and RRF scores have their own fields. A missing configuration snapshot, database or schema problem, or inference failure surfaces as a typed retrieval error. A successful empty result remains measurable, and a successful hybrid query can fuse a single nonempty arm. An arm failure fails the request.

## Primary comparison

Each measured request returns up to 20 evidence items. Dense and lexical retrieve 20 candidates per request. Hybrid retrieves both 20-candidate pools and returns up to 20 fused items. Metrics use top-five and top-ten prefixes of that single live ranking. The production context builder uses the top five with the same 6,500-unit cap and 1,024-token completion reserve. The run calls no hosted generator. Coverage guards and generation configuration stay pinned. Scoring uses the existing source spans. Strict matching requires one complete chunk per unit. Collective matching can assemble continuous source coverage across chunks. Both produced the same reported metrics in this run.

| Metric | Dense | Lexical | Hybrid |
| --- | ---: | ---: | ---: |
| Regular cases measured / selected | 30/30 | 30/30 | 30/30 |
| Cases with expected units | 25 | 25 | 25 |
| Hit@5 | 21/25 | 19/25 | 21/25 |
| Hit@10 | 22/25 | 20/25 | 23/25 |
| Recall@5 / @10, mean per case | 84% / 88% | 76% / 80% | 84% / 92% |
| MRR@5 / @10 | 0.5913 / 0.5963 | 0.6267 / 0.6317 | 0.6480 / 0.6594 |
| Top-five retrieved evidence units | 26/30 | 23/30 | 25/30 |
| Admitted evidence units | 17/30 | 17/30 | 18/30 |
| Context hit | 13/25 | 13/25 | 15/25 |
| Context evidence recall, mean per case | 52% | 52% | 60% |
| Context evidence recall, pooled units | 56.7% | 56.7% | 60.0% |
| Top-five chunks retrieved / admitted / excluded | 144 / 38 / 106 | 143 / 32 / 111 | 144 / 33 / 111 |
| Retrieval failures / genuine empty runs | 0 / 0 | 0 / 0 | 0 / 0 |
| End-to-end retrieval median / p95 | 262.5 / 529.2 ms | 66.3 / 113.9 ms | 311.0 / 694.2 ms |

All chunk exclusions were due to the context budget. The hybrid candidate sets shared a mean of 8.73 chunks per case with mean Jaccard overlap 0.3862 across 30 cases. The artifact records overlap and ranking IDs per case. Evidence metrics average over the 25 cases with expected evidence, and counts pool all 30 expected units. The evaluator reports measured denominators, failure types and latency separately. Its full-cohort operational metrics count failed positive cases as zero, and the paired comparison shows unmatched cases explicitly. All pairs were measured in the primary run. Precision and semantic answer quality are unscored.

Timing spans the actual shared service call, from configuration handling through local query inference where used, database connection and search, fusion and result construction. It excludes evidence scoring and context construction. All modes received three warm-up requests on development indices 0, 14 and 29, using a shared in-process model and a fresh database connection per request. The measured order rotated by case. The p95 uses nearest rank over 30 successful calls per mode. These are local warmed measurements at probe depth 20. Sensitivity also uses actual retrieval. Offline context replay has no bearing on the timings.

## Named cases

Each rank refers to a chunk that completely covers the pinned source span. A dash means it was outside the corresponding primary candidate pool. Top-five and context columns use dense / lexical / hybrid order.

| Case and expected evidence | Dense rank | Lexical rank | Fused rank | Top five | Admitted | What happened |
| --- | ---: | ---: | ---: | --- | --- | --- |
| E01 · `25CS3001` Compiler Design course row, CSE 2025 physical p. 3 | — | — | — | no / no / no | no / no / no | Course-description chunks outranked the row, which was 99th of 295 lexical matches for the original query. Neither 20-candidate arm supplied it to fusion. |
| DN04 · `25CS3005` Reinforcement Learning course row, CSE (AI) 2025 physical p. 3 | — | — | — | no / no / no | no / no / no | A syllabus chunk on pp. 33–34 carried the code and title and reached lexical rank 5. The pinned row was 360th of 745 lexical matches, outside both pools. |
| DN02 · Footlights — Dance Club, 2024 freshers handbook p. 15 | — | 2 | 5 | no / yes / yes | no / no / no | The literal club language supplied a lexical-only match. A higher-ranked chunk used the available budget before the evidence was considered in both modes. |
| S04 · Planning and guidance by a Faculty Adviser, historical B.Tech ordinance p. 20 | 5 | 2 | 1 | yes / yes / yes | no / no / yes | Both arm ranks boosted the expected chunk to first, allowing it to fit before higher-ranked distractors could use the budget. |
| E03 · U and W included in the GPA denominator under R.25.2, historical B.Tech ordinance p. 27 | 4 | 1 | 1 | yes / yes / yes | no / yes / yes | Lexical placed the short matching passage first, and fusion retained that lead. Dense admitted a longer earlier chunk. |
| P01 · Minimum 157 credits, 2025 B.Tech FAQ p. 2 | 4 | 3 | 3 | yes / yes / yes | no / no / no | The same FAQ chunk at rank 1 was admitted by all modes. The expected full chunk exceeded the remaining budget. |
| P03 · Engineering Thermodynamics, three lecture hours and four credits, Mechanical Engineering 2025 curriculum p. 2 | 3 | 8 | 3 | yes / no / yes | no / no / no | Lexical preferred other programme and course-description chunks. Fusion recovered the dense top-five position, and earlier chunks still prevented admission. |

S01's partner-institution and NPTEL unit moved from dense rank 8 to lexical rank 2 and hybrid rank 4, and remained outside context. DN03's pinned Jul–Nov attendance evidence moved from 3 to 2 to 3, while all three contexts admitted a Jan–May document at rank 1 and excluded the pinned evidence. Multipart completeness and term scope remain generation regressions for a later answer evaluation.

A separate read-only SQL diagnostic captured all fixed matches from the original E01 and DN04 texts with their original filters, then ran isolated code inputs with the same filters. The query used `LEXICAL_SQL` with `top_k=905` to capture the full fixed ranking. The code-only probe ranked the CSE curriculum row first for `25CS3001` and the CSE (AI) curriculum row second for `25CS3005`. In the latter probe the syllabus and table chunks tied at `ts_rank` 0.06079271, so chunk ID decided the order. The probes isolate broad OR ranking from parser behavior.

## Paired regressions

| Change versus dense | Lexical | Hybrid |
| --- | --- | --- |
| Top-five evidence gained | S01, DN02 | S01, DN02 |
| Top-five evidence lost | S03, E02, P03, M03 (two units) | E02, M03 (two units) |
| Top-ten evidence gained | DN02 | DN02 |
| Top-ten evidence lost | S03, E02, M03 (two units) | None |
| Context evidence gained | E03, L02, DN01, DN05 (two units) | S04, E03, L02, DN01 |
| Context evidence lost | S03, E02, P02, M03 (two units) | E02, M03 (two units) |

E02's Physics row fell from dense rank 1 to fused rank 7 because it lacked lexical support in the first 20. M03's complete grade-review chunk ranked 2 dense and 20 lexical. Six candidates with stronger combined ranks pushed it to fused rank 7. Both cases lost all their labeled evidence at admission in hybrid. Other first-hit rank changes, including unchanged membership, are saved under `paired.per_case` for every measured development case. The capture records each expected unit at top five, top ten and admission.

## Sensitivity experiments

The four follow-ups each ran all 30 regular cases with zero retrieval failures. Each used the primary 20/20, C=60 result as the comparator and changed one factor. Strict and collective results agreed. Hit denominators are 25 and unit denominators are 30. Candidate-pool settings leave evaluation and context prefixes fixed.

| Candidate pool per arm | C | Hit@5 / @10 | Recall@5 / @10 | MRR@5 / @10 | Retrieved / admitted units | Context recall, mean per case | Median / p95, ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 60 | 22 / 23 | 88% / 92% | 0.6680 / 0.6737 | 26 / 18 | 60% | 353.5 / 863.5 |
| 20 (primary) | 60 | 21 / 23 | 84% / 92% | 0.6480 / 0.6594 | 25 / 18 | 60% | 311.0 / 694.2 |
| 40 | 60 | 21 / 22 | 84% / 88% | 0.6533 / 0.6590 | 25 / 18 | 60% | 348.6 / 884.9 |
| 20 | 10 | 21 / 23 | 84% / 92% | 0.6480 / 0.6613 | 25 / 18 | 60% | 295.9 / 519.5 |
| 20 | 30 | 21 / 23 | 84% / 92% | 0.6480 / 0.6604 | 25 / 18 | 60% | 347.7 / 766.3 |

Depth 10 had the highest measured development MRR and restored E02 to the top five. Depth 40 moved E02 out of the top ten. All settings admitted 18 units. Both exact-code cases still lacked their pinned evidence in the fused top ten. Mean shared candidates were 4.27, 8.73 and 18.00 at depths 10, 20 and 40, respectively. The measurements are exploratory. Run-to-run host timing varies. Performance on unseen questions remains open.

## PostgreSQL observations

The local server reported PostgreSQL 16.16 and pgvector 1.0.0. The existing database applied migration 2 and the immediate repeat reported no pending migrations. The GIN index was valid. [PostgreSQL text-search indexes](https://www.postgresql.org/docs/16/textsearch-indexes.html)

| Input to `ts_debug` | Observed token type and normalization |
| --- | --- |
| `25CS3001`, `25CS3005` | Each is one `numword` with the `simple` dictionary. The resulting lexemes are `25cs3001` and `25cs3005`. |
| `R.26.5` | One `file` token, normalized by `simple` to `r.26.5`. |
| `NSS`, `IIITDM` | Each is an `asciiword` processed by `english_stem` to `nss` and `iiitdm`. |
| `B.Tech` | One `host` token normalized to `b.tech` by `simple`. |
| `credit-transfer` | The `asciihword` and its parts produce `credit-transf`, `credit` and `transfer`. |
| `on-duty` | The whole term and the second part produce `on-duti` and `duti`. The part `on` is a stop word. |
| Commas, semicolons, spaces and hyphen separators | `blank` tokens with no dictionary lexemes. |

With the planner's ordinary settings, the actual `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` for `LEXICAL_SQL` selected a bitmap scan on `chunks_search_vector_gin` for the exact `25CS3001` query, the document-scoped `25CS3005?` query and the broader course/registration query. The broad query still evaluated 772 scoped rows before ranking. Reported server execution times were 0.542, 2.134 and 13.199 ms respectively. The probe shows what this server chose for those inputs. Index selection depends on statistics, selectivity, scope and corpus size. These SQL execution times exclude the connection and application and are separate from the comparison latency table. [PostgreSQL parser diagnostics](https://www.postgresql.org/docs/16/textsearch-debugging.html)

## Reproduction and verification

Use the existing PowerShell project environment, named PostgreSQL volume, frozen files and cached checkpoint. In an unchanged checkout of `2a88410701715bce5723f3860d289c61fb85e97c`, make the same ignored frozen artifacts, cache and local database settings available. Run the Phase 4 evaluator there with `HF_HUB_OFFLINE=1`. Use fresh paths under that checkout's `data/processed` directory. The Phase 4 source guard rejects the Phase 5 working source.

```powershell
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.evaluate run --output data/processed/phase5-starting-phase4-live.json
& ./.venv/Scripts/python.exe -m scripts.evaluate compare --reference data/processed/phase4-v1-development-offline.json --candidate data/processed/phase5-starting-phase4-live.json --output data/processed/phase5-starting-baseline-paired.json
```

In the Phase 5 workspace, use the receipt-verified original offline trace at `data/processed/phase4-v1-development-offline.json` or pass its location with `--reference`. Migration is additive. Run the primary before sensitivity and leave the original artifacts in place.

```powershell
docker compose ps db
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m scripts.retrieval migrate
& ./.venv/Scripts/python.exe -m scripts.retrieval migrate
& ./.venv/Scripts/python.exe -m scripts.evaluate_hybrid primary --output data/processed/phase5-primary.json
foreach ($variant in @('pool-10','pool-40','rrf-10','rrf-30')) {
    & ./.venv/Scripts/python.exe -m scripts.evaluate_hybrid $variant --primary data/processed/phase5-primary.json --output "data/processed/phase5-$variant.json"
    if ($LASTEXITCODE -ne 0) { break }
}
& ./.venv/Scripts/python.exe -m scripts.retrieval_lexical_probe --output data/processed/phase5-postgres-probe.json
& ./.venv/Scripts/python.exe -m scripts.retrieval search '25CS3005?' --strategy fixed --mode lexical --top-k 2
& ./.venv/Scripts/python.exe -m pytest -q
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
& ./.venv/Scripts/python.exe -m pytest -q
& ./.venv/Scripts/python.exe -m scripts.retrieval ingest
git diff --check
```

Use the local integration environment for the database commands. In this session, the default sandbox blocked loopback access and the live commands ran with escalation. The offline model path used the pinned BGE revision, CPU float32, four threads and 384 dimensions. The interpreter was Python 3.10.11. No hosted requests were made.

| Check | Observed result |
| --- | --- |
| Dependency check and freeze | `pip check` found no broken requirements. The corpus verifier matched 12 input/output artifact and 24 PDF hashes. |
| Isolated full suite | 204 passed, 6 opt-in skips. |
| Full suite with PostgreSQL and cached BGE | 209 passed, 1 skipped (hosted Groq). The database tests used disposable test databases. Both suite runs emitted the same FastAPI telemetry deprecation warning. |
| Existing PostgreSQL database | The migration applied version 2 once under PostgreSQL 16.16 and pgvector 1.0.0. The repeated command reported no pending versions. The volume and snapshot were preserved. |
| Live FastAPI smoke | `POST /retrieve` returned 200 for the omitted-mode dense request, lexical and hybrid. `POST /answer` with lexical mode returned the local `insufficient_evidence` response for withheld branch transfer. |
| Cached-model re-ingestion | The original snapshot retained 905 fixed and 1,417 structured members. All 2,322 vectors were reused after runtime token verification, with zero generated, removed or inactive vectors. Total 46.69 s, including 37.53 s of token verification. |
| Historical source guard | The unchanged checkout passed baseline reproduction. A deliberate Phase 4 evaluation attempt on the Phase 5 sources exited 2 with the production source differences and produced no run. |
| Git whitespace check | `git diff --check` passed. |

The normalized Phase 5 plan SHA-256 is `75122d3f837dde7a6722410770f67f3a54b8f73e94cae986ac04f318c88c7a59`. Raw traces under ignored `data/processed` carry input identities and per-case results. The primary artifact is a prerequisite for the tuning runs and its digest is recorded in their outputs.

| Raw capture | Start UTC (2026-12-17) | Raw SHA-256 |
| --- | --- | --- |
| `phase5-primary.json` | 14:49:51 | `f3757509bf28abee038a2f802601994e0f16b1810bda93edcbbd0abd553dc7c8` |
| `phase5-pool-10.json` | 14:52:13 | `6f67df82af740d6f9e6a69cd4ec99b11e4f64457aa5ce7fb48d4eed745ebf264` |
| `phase5-pool-40.json` | 14:53:21 | `a099abb3533ef4aadb78f19f3c9c91bf593be13daa8f11c2a0e8412821638b3b` |
| `phase5-rrf-10.json` | 14:54:25 | `4e037a332529ff5208eead3f7264d2bcf57791324abb4616b84659a33d0791c4` |
| `phase5-rrf-30.json` | 14:55:27 | `a941894b7a8650d2c4d73ac620940ee94cbe8c937643526ecd8c4f86975caeab` |
| `phase5-postgres-probe.json` | | `3f2aca98ec534ed82ab1e20634be66f038787912a11bba85a4c4c87eb9494154` |
| `phase5-identifier-diagnostic.json` | | `afc329b2c643cd8f88d6858a17487b492c28568d09d1c076c6172377948b1af7` |
| `phase5-reingest.json` | | `aec32db01bb85b1c69b2d824a3917152e6ffb82d1a0b0a0ea7af0db5a4e5040a` |

## Limitations and review

The frozen coverage limitations still apply, including withheld branch transfer, the historical NSS conflict, uncertain applicability and quarantined curriculum, handbook and ordinance material. Full-text OR matching and unweighted fusion can surface plausible wrong-scope passages when the question has no corresponding metadata filter. The fixed context budget still excludes some correct top-five hits. The comparison does not score generation, calibration, precision or holdout performance.

Keep dense as the default while reviewing the paired wins and losses and independently assessing the source labels and captured Phase 4 answers. Future lexical work should compare BM25 against `ts_rank` as a controlled change in both lexical-only and hybrid modes. Keep the dataset, scope, pools, budget and rank depths pinned for that comparison. Personal exercises, teach-back, final approval and the Git checkpoint remain open.
