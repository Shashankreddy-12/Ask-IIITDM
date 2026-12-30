# Phase 2 embeddings and exact retrieval

Implementation and source review are complete, and the final repository checks passed on 2026-12-14. The mentor recommended continued development, and the developer approved the Phase 2 Git checkpoint for that scope. [Final verification](#checkpoint-verification--2026-12-14)

## Starting baseline

The clean `main` worktree started at `55296b9`, a documentation-only commit on top of the expected implementation checkpoint `7ec56ee`. Python 3.10.11 and the existing environment passed `pip check` and all 73 pre-existing tests. The test run reported the known FastAPI OpenTelemetry deprecation warning.

The 34 recorded artifact hashes matched before implementation. The checks covered 24 distinct official source PDFs, five audited inputs, the vendored tokenizer and all four frozen JSONL outputs. The cleaned corpus contained 581 physical pages, of which 492 were usable, 81 held for review and eight excluded, blank or photographic. Both chunk files cover all 492 usable pages and contain 905 fixed and 1,417 structured records. Phase 1 remains recorded as 14 of 15 original criteria and approved for limited development. [Frozen baseline](../data/preprocessing_baseline.json)

| Output | SHA-256 |
| --- | --- |
| Fixed chunks | `14762dc8260a0ed2312e70a469628726a1aa1a1c64879f8ec38496480fa8f975` |
| Structured chunks | `ac0ceb9b755b9e0cd004b3c6396d11bf3335bb62d52f28564576f2cdced846d7` |
| Cleaned pages | `f5b9ca25c2813114d1cafdbd8137548d3c74723a918a2cf87e1ea2598f3bfe8c` |
| Extracted pages | `c981d26fbd02efb936a8080acc477aab124ce8373c744f12ad736e60a52019ec` |

## Components and failure boundaries

| File and symbol | Inputs, output and failure behavior |
| --- | --- |
| [corpus.py](../apps/api/app/retrieval/corpus.py) · `load_frozen_corpus`, `validate_chunk`, `identity` | Loads hash-verified files and resolves chunks to manifest documents and eligible cleaned spans. Validates the original deterministic ID, exact token count, represented text, method, page coverage and warnings. Stops on discrepancies. Canonical JSON identities key the snapshot and model configuration. |
| [embeddings.py](../apps/api/app/retrieval/embeddings.py) · `resolve_checkpoint`, `EmbeddingService.load_model`, `_load_model` | Resolves the explicitly downloaded commit from a local cache, verifies file hashes and loads the model once per service instance. Validates the pretrained configuration and reports setup or compatibility failures. The API shares one instance per process. |
| [embeddings.py](../apps/api/app/retrieval/embeddings.py) · `embed_documents`, `embed_query`, `_prepare`, `validate_tokens`, `validate_vectors`, `configuration_id` | Preserves document text, canonicalizes a leading query instruction, validates the actual features including special tokens, and uses those same features for inference. Outputs ordered unit vectors in explicit bounded batches. A token-ID or count disagreement, invalid vector or length violation stops the operation. |
| [database.py](../apps/api/app/retrieval/database.py) · `migrate`, `vector_connection` | Applies the tracked [001 schema](../apps/api/app/db/migrations/001_dense_retrieval.sql) on the existing database and registers the psycopg vector adapter for data operations. A missing extension or connection failure is explicit. |
| [ingestion.py](../apps/api/app/retrieval/ingestion.py) · `ingest`, `reusable_embeddings`, `publish_snapshot`, `_verify_publication` | Locks out concurrent ingesters, reuses validated same-configuration vectors and generates missing vectors outside a transaction. Rechecks actual text, metadata, member counts and vector presence before changing the per-configuration active pointer. Failures roll back the publication. |
| [service.py](../apps/api/app/retrieval/service.py) · `RetrievalService.retrieve`, `SEARCH_SQL`, `MetadataFilters`, `matches_filters` | Validates request scope and model compatibility, embeds the question and searches the selected active membership. Uses parameter-bound exact cosine distance and a stable chunk-ID tie-breaker. Returns evidence with snapshot and configuration IDs or an explicit dependency error. |
| [routes.py](../apps/api/app/retrieval/routes.py) · `retrieve`; [retrieval.py](../scripts/retrieval.py) · `main` | Maps requests to the service, with typed response models and safe HTTP errors. The sync route runs in FastAPI's thread pool. The CLI also runs corpus verification, model setup, migration and ingestion. |
| [retrieval_diagnostics.py](../scripts/retrieval_diagnostics.py) · `load_questions`, `match_units`, `score_evidence`, `evaluate` | Validates labels against the frozen source spans, runs paired comparisons and checks scope, provenance and registry preservation. Stops if the snapshot or repeated ranks change. |

## Model and database design

The semantic configuration pins `BAAI/bge-small-en-v1.5` revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, pretrained CLS pooling, a 512-token input budget including special tokens, float32 compute and output, 384 dimensions and L2 normalization. Norm validation uses an absolute tolerance of `1e-4`. Inputs beyond the model window are rejected. Queries receive the BGE retrieval instruction once and document text is passed verbatim. Batch size and CPU thread count are runtime settings with separate provenance. Numeric tolerances apply across execution environments. [Pinned model artifacts](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a)

The [inference requirements](../apps/api/requirements-retrieval.txt) pin Sentence Transformers 5.6.1, Transformers 5.20.2, PyTorch 2.9.1, Hugging Face Hub 2.7.0 and Safetensors 0.8.0. The base requirements add NumPy 2.2.6 and pgvector 0.4.2 alongside psycopg 3.3.10 and the frozen tokenizers 0.23.3. Setup retrieves the pinned safetensors and model configuration, using the ignored project cache. Subsequent model loading is local-only with remote code disabled. Configuration file, tokenizer and weight digests are enumerated in `MODEL_ARTIFACTS`. [Operations](local-development.md#run-phase-2-retrieval)

The migration creates a `retrieval` schema with document and chunk identities, snapshot-scoped official metadata, semantic embedding configurations, vectors, snapshots, membership and one active pointer per configuration. Primary keys and foreign keys tie the records together. The `vector(384)` column enforces dimensionality and finite elements, and a check constraint enforces near-unit norm. The migration runner serializes schema changes and records version 1. New model dimensions require a deliberate schema change. [Migration and result contract](architecture.md#phase-2-dense-retrieval)

## Execution record

The development PostgreSQL server reported **16.16** and pgvector **1.0.0**. The migration applied version 1 on its first call, then reported `applied=false` on a repeat and through the migration CLI. `pip check` passed before and after installation. `python -m scripts.retrieval setup-model` verified the pinned revision from the model cache. Offline `python -m scripts.retrieval check-model` verified the pinned artifacts, a 384-component query vector and the actual runtime token IDs and recorded token counts of all **2,322** chunks. Recorded maximum input lengths were 400 fixed and 496 structured tokens, including special tokens. Inference used batch size 32 and four CPU threads on a 13th Gen Intel Core i5-13450HX with 10 cores and 16 logical processors.

| Identity | Value |
| --- | --- |
| Corpus snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Embedding configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| Safetensors SHA-256 | `3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad` |
| Tokenizer SHA-256 | `d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66` |

The first real `python -m scripts.retrieval ingest` generated all 2,322 vectors and indexed the expected 905 fixed and 1,417 structured chunks, with zero failed records. Wall time was 287.23 seconds, including 7.39 seconds to verify the freeze, 278.65 seconds for tokenization and inference and 1.04 seconds to publish. A concurrent `pg_stat_activity` check confirmed the ingestion connection was idle outside a transaction during inference. The publication read back every expected row and compared its emitted text, source offsets, physical pages, flags and document metadata. The PostgreSQL norm range was `0.9999998665–1.0000001400`, with dimension 384 throughout. Vector payloads used 3,575,880 bytes and the embeddings relation including indexes used 6,021,120 bytes.

The repeat ingestion reused all 2,322 vectors, generated zero and preserved the same snapshot and configuration IDs. It took 13.59 seconds, including 11.27 seconds for local model loading and runtime token verification and 0.14 seconds for publication checks. The initial and repeat corpus had zero removed or inactive chunks. A separate live test published a changed synthetic snapshot and observed one removed, historically retained embedding.

| Executed check | Actual outcome |
| --- | --- |
| `python -m pytest -q` before editing | 73 passing tests and one known upstream warning. |
| `python -m pytest -q` with the default isolated settings | 109 passes, three explicit live-test skips and one known upstream warning. |
| `ASK_IIITDM_LIVE_DB=1` and `ASK_IIITDM_LIVE_MODEL=1`, then `python -m pytest -q` | 112 passes, zero skips and the same warning. Two live PostgreSQL tests used disposable databases. One cached BGE test exercised real model outputs. |
| `python -m pip check` | No broken requirements after the pinned installs. |
| PostgreSQL and pgvector smoke queries | PostgreSQL 16.16, pgvector 1.0.0, reference Euclidean distance 5.0 and zero approximate indexes in `retrieval`. |
| Independent NumPy cosine comparison | Both top-ten chunk ID orders matched SQL after independently scoring all 905 fixed and 1,417 structured candidates for “How can a student change course registration after the deadline?” with no metadata filters. Maximum absolute distance differences were `1.49e-7` and `7.85e-8`, respectively. A synthetic live test also checked tie ordering and scores within `1e-6`. |
| Live failure-recovery tests | Inference failure in a later batch and a validation failure after SQL writes both left the previous snapshot active. Retry published the complete new snapshot, and a competing ingester could not acquire the session lock. |
| CLI retrieval with `--json` | An explicitly scoped structured FAQ query returned three ranked records under the published snapshot. |
| In-process HTTP smoke with live BGE and PostgreSQL | Probes and valid retrieval returned 200. A valid filter with no hits returned 200 with an empty list. An overlong query and invalid `top_k` returned 422. Both probes ran before Torch was imported in that process. |
| `python -m scripts.retrieval verify-corpus` after implementation | Passed the same 34 original hashes and both strategy counts. Git reported no tracked changes to the frozen data or Phase 1 preprocessing code. |

### Checkpoint verification · 2026-12-14

| Check | Observed result |
| --- | --- |
| Phase 1 freeze | `python -m scripts.retrieval verify-corpus` matched all 34 hashes. Git comparison with `7ec56ee` found no changes to the frozen data or Phase 1 preprocessing code. |
| Dependencies and isolated regression suite | `pip check` reported no broken requirements. `pytest -q` passed 109 tests with three opt-in skips and the existing FastAPI OpenTelemetry deprecation warning. |
| PostgreSQL and pgvector | The sandbox denied access to Docker's named pipe. The host check confirmed a healthy existing Compose container on loopback, PostgreSQL 16.16, pgvector 1.0.0 and reference distance 5.0. The persistent volume was retained. |
| Active membership and repeat ingestion | Direct SQL found 905 fixed and 1,417 structured members, each with a compatible vector. Offline `python -m scripts.retrieval ingest` took **42.51 s**, including 6.28 s to verify the freeze, 34.37 s for model loading and tokenizer validation, and 0.42 s to check publication. It reused **2,322** vectors and generated **0**, with zero failed records. Snapshot ID, configuration ID, publication timestamp and row counts matched before and after. |
| Live CLI and HTTP retrieval | A structured `faq-2025` query about the minimum B.Tech credits returned three citations on physical pages 2, 1 and 1. Over loopback HTTP, `/health`, `/ready` and `POST /retrieve` returned 200. The CLI and API returned identical ranked evidence, scores and limitations. The two probes left the model unloaded. |
| Full suite with integrations | `ASK_IIITDM_LIVE_DB=1` and `ASK_IIITDM_LIVE_MODEL=1` with `pytest -q` passed **112 tests** with zero skips and the same warning. |

The original 287.23 s first ingestion and 13.59 s immediate repeat above are from 2026-12-13. The final verification measured a separate repeat on 2026-12-14. All three timings include their respective local validation and publication checks.

## Diagnostic design

The 20 version-controlled questions have four direct, four paraphrase, three exact-term, three programme-specific, three multi-page and three limitation cases. Expected evidence was selected before querying retrieval, using the frozen official PDFs, the reviewed Phase 1 visual transcriptions and the coverage registry. Scanned attendance, grading and registration labels were checked against rendered source pages. The labels retain their provisional diagnostic status after the implementation source review. A formal golden dataset is a later deliverable. [Diagnostic questions and evidence spans](../eval/phase2_diagnostics.json)

A hit requires the expected document ID and full containment of every half-open anchor span in an evidence unit, using both physical page and cleaned segment ID. A unit that spans pages can require one chunk to carry all of its anchors. A question can also require multiple independent units that may arrive in separate hits. Overlapping or repeated chunks count once per unit. Hit Rate@K counts questions with at least one unit at K and Recall@K is the mean fraction of a question's units returned at K. MRR uses the first matching rank through rank 10. The three limitation cases stay outside those denominators. Their results track directive availability, linked warnings and any matching source-backed conflict evidence.

The runner retrieves up to 10 hits for each strategy, using the same filters and exact BGE configuration. It warms up once per strategy and alternates strategy order by question and repetition. It verifies rank stability across repetitions, checks every returned scope and chunk against the frozen inputs and compares the full limitations registry. Timings use `perf_counter`. Query embedding covers formatting, tokenization and inference. Database search times the exact SQL statement and fetch. End-to-end includes opening the connection, registering the adapter and building typed evidence. The timing summary includes all 20 questions. Median and nearest-rank p95 are calculated over individual measured queries. The default full machine-readable result is written under ignored `data/processed/`.

The original `python -m scripts.retrieval_diagnostics --runs 3` run recorded 16/17 fixed and 13/17 structured evidence hits at rank 10, with MRR@10 of 0.686 and 0.624, respectively. Both reached 12/17 at rank 3. Fixed leads on this small diagnostic. Relative performance across other corpora and tasks remains unestablished. The run recorded zero scope, provenance or registry mismatches. The original definitions, labels, results and failures are retained. [Per-question diagnostic report](../eval/reports/phase2-baseline.md)

## Acceptance evidence

These engineering verification results support the approved Phase 2 development checkpoint.

| # | Criterion | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Frozen input and output hashes unchanged | PASS | All 34 Phase 1 artifact hashes matched before and after. The tracked frozen paths matched the implementation checkpoint. |
| 2 | Full baseline indexed | PASS | The active configuration contains 905 fixed and 1,417 structured chunks. |
| 3 | Embeddings are finite, 384-dimensional and near-unit | PASS | Every batch validated output shape and finite values. The stored dimensions and norm range were checked for all 2,322 vectors. |
| 4 | Overlong inputs are rejected | PASS | Actual preprocessing runs with truncation disabled. Runtime token IDs and frozen counts matched for every chunk. The live model test accepted a 512-token document and rejected a 513-token one. A live request returned 422 for an oversized prefixed query. |
| 5 | Citation and warning provenance round-trips | PASS | Publication compared every stored chunk and manifest record with the frozen inputs. All 1,122 diagnostic hits matched frozen provenance and warnings. |
| 6 | Identical re-ingestion reuses embeddings without duplicates | PASS | The live repeat retained 2,322 rows, reused every vector and generated zero. Primary keys and live uniqueness tests enforce duplicate exclusion. |
| 7 | Configuration and snapshot isolation | PASS | Live fixture configurations selected independent active snapshots. A removed chunk disappeared from the new active corpus and remained available to the configuration still pointing to the historical corpus. |
| 8 | Failed ingest cannot activate partial membership | PASS | Real database rollback after a forced post-write failure preserved the old pointer and row counts. A separate batch failure also left the old snapshot active. |
| 9 | PostgreSQL exact ranking agrees with independent cosine | PASS | The real-corpus top-ten IDs matched NumPy in both strategies within `1e-6`. Live synthetic ties used ascending chunk ID. |
| 10 | Strategy and metadata filters | PASS | Live and isolated tests covered exact scope, no results, shared cohort labels, unknown scope, strategy and top-k. The measured benchmark had zero scope violations. |
| 11 | Reproducible diagnostic results for both strategies | PASS | Three paired repetitions completed with stable ranks. Source-grounded labels were selected in advance and marked provisional pending review. |
| 12 | Regression and new tests | PASS | The isolated suite passed with three opt-in skips. The complete run passed 112 tests with all live checks enabled and zero skips. |

## Debugging history

- Docker Desktop's Linux engine was stopped. The sandbox could not find the registration for `docker desktop start`. Starting the installed user-scope Docker Desktop on the host and running `docker compose up -d --wait db` brought the existing container up with its named volume. The sandbox could not reach its TCP port directly, so live DB commands used host loopback.
- The shell sandbox could not resolve PyPI or Hugging Face. Host HTTPS allowed installation into the existing virtual environment and download of the exact public commit. Transformers 5.20.2 is the newest release line listed by pip for Python 3.10 at the time of the run. Transformers 5.21.0 requires Python 3.11. [Transformers 5.21.0 package metadata](https://pypi.org/project/transformers/5.21.0/)
- The first model check rejected its module layout. The pinned checkpoint includes a third, pretrained Normalize module, and the pinned Sentence Transformers runtime presents the legacy pooling flags as `pooling_mode="cls"`. The loader now verifies those effective modules and uses the checkpoint's normalization once.
- The baseline, coverage registry and diagnostic JSON use byte-level identities. Git attributes pin their existing bytes across checkouts, including Windows line-ending settings.

## Review handoff

Trace `load_frozen_corpus` into `ingest` and `publish_snapshot` to check evidence and transactional publication. Review `_prepare` and `validate_tokens` together to see which model features are counted. Read `SEARCH_SQL` beside `MetadataFilters`, then inspect how `match_units` scores the same spans for both strategies.

- [ ] Add a synthetic cohort filter case with a new shared label and write an assertion for an exact label and for a partial string.
- [ ] Use the isolated PostgreSQL fixture to change a document's applicability metadata without changing its PDF hash. Assert that its vector is reused and the new snapshot returns the updated metadata.
- [ ] Add one source-offset matcher fixture where both strategies retrieve the correct page but only one contains all required spans. Predict each strategy's Hit@1 and Recall@3 before running it.

The developer attempted the coding exercises and encountered a database connection problem in the retrieval exercises. Successful completion remains unverified. The teach-back was attempted and reviewed, with corrections on tokenizer validation, configuration identity, snapshot publication, and Hit@K versus Recall@K. Personal mastery remains partially demonstrated. [Ownership and revision notes](ENGINEERING_JOURNAL.md#personal-ownership-and-revision-notes)

## Outstanding coverage and review

The curriculum, Hindi ordinance and handbook quarantines remain in force. B.Tech branch-transfer eligibility and timing remain unresolved. The B.Tech NSS rates conflict, historical cohort applicability is unverified, and the calendar manifest preserves its naming and printed-term discrepancies. The coverage registry and manifest notes remain the source of these qualifications.

Both strategies missed the `25CS3001` Compiler Design evidence on physical page 3 of the 2025 CSE curriculum within ten results. Explicit programme and cohort filters require manifest labels. Use the original E01 result as a regression case in future lexical and hybrid comparisons. [Benchmark misses](../eval/reports/phase2-baseline.md#examples-and-misses)

## Future controlled experiments

Keep the original corpus snapshot, provisional diagnostic labels, scope filters and cutoffs fixed when comparing retrieval changes. Record the changed setting, model or configuration IDs, rank metrics, latency and per-question regressions. These comparisons are planned.

| Experiment | Change to isolate |
| --- | --- |
| Chunk strategy | Compare fixed and structured under the same model and query policy with broader reviewed evidence coverage. |
| Embedding model and query instruction | Change one factor per run. Record the semantic configuration and measure any required re-embedding separately. |
| Lexical and hybrid retrieval | Compare lexical retrieval and dense–lexical fusion with the exact dense baseline. Track the Compiler Design course row and other code or term misses. |
| Reranking and approximate search | Evaluate reranking against the same initial candidates. Evaluate approximate vector search separately against exact neighbors at matched cutoffs. |
