# Phase 10.4 · Final Advanced Pipeline Integration and Verification

**Status:** Approved Phase 10.4 configuration implemented, verified offline and against live PostgreSQL/pgvector, ready for local commit and the authorized 5-request bounded Groq Free verification. **Production default remains `baseline`.** Holdout remains opaque and unevaluated.

## 1. Selected Advanced Configuration (Mentor Decision)

- `ASK_IIITDM_PIPELINE_MODE=advanced` (default remains **`baseline`**; instant rollback by setting `baseline`):
  - **Retrieval:** Dense BGE-small top-20 + snapshot-scoped BM25 top-20 + unweighted RRF (`k=60`) + exact course-code identifier promotion into top-5 (up to 4 unique exact matches) + **no reranker by default** (`reranker_device="disabled"`; `LocalBGEReranker` remains optional via `cpu`/`cuda`).
  - **Admission:** Pinned `tiktoken==0.12.0` (`gpt-oss-20b` → `o200k_harmony`, vocab `fb374d419588a4632f3f557e76b4b70aebbca790`, SHA-256 `446a9538cb6c348e3516120d7c08b09f5a7c36495e2acfffe59a5bf8b0cfb1a2d`, network fallback blocked) with `context.RESPONSE_SCHEMA`. Fails fast at startup if missing or mismatched.
  - **Segmentation & excerpts:** Receipt-verified `cleaned_pages.jsonl` (2.21 MB, SHA-256 `f5b9ca25c2813114d1cafdbd8137548d3c74723a918a2cf87e1ea2598f3bfe8c`) is required in advanced mode so local and container deployments produce identical segment-type splits and character offsets. No silent fallback to `embedding_text` heuristic (which previously diverged on 900/905 fixed chunks).
  - **Answering:** Discourse-aware backward premise grouping (`segment_units`), adjacent whitespace span merging (`merge_adjacent_excerpts`), baseline-vs-exception & minimal-selection prompt (`ADVANCED_PROMPT_VERSION = 860b6a9055e67596...`), strict server-resolved citations, existing coverage guards, and 4-status `AnswerResult` compatibility with `apps/web`.
- Added `tiktoken==0.12.0` to `apps/api/requirements.txt` (local `.venv` verified via the existing Phase 3 overlay).

## 2. Phase 10.3 Baseline & Preserved Receipts

- Phase 10.3 terminal run committed at `76b6bf4a55152286e07d9843fbcaf720e347250a` (`6 files changed, 80 insertions(+), 14 deletions(-)`).
- Exclusive Phase 10.3 ledger SHA-256 untouched: `896f9f2f3cbba8b2df6b7b4d454309b6595059af834f44f8525c13cd0b1937e8`.
- Active PostgreSQL snapshot verified non-destructively: `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` (905 fixed, 1,417 structured chunks).

## 3. Verified Metrics and Benchmarks

### Live 30-case reproduction (exact-identifier promotion, no reranker)
- **Hit@5:** **25/25**
- **MRR@10:** **0.7700**
- **Admitted expected units:** **30/30**
- Exact match against the offline development-tuned option (b) benchmark (vs A: `21/25`, `0.5963`, `17/30`; vs F+BGE `bge_D`: `25/25`, `0.7967`, `30/30`).
- Earlier live 30-case CUDA BGE parity check (optional reranker enabled) matched archived `bge_D` / Phase 5.1 / Phase 6B.1 **30/30 with 0 pool, top-5, admitted ID, or token-count diffs**.

### Zero-provider local safety guards (`AdvancedAnswerService`)
- `P4-DL02`: `status="conflicting_evidence"`, `generation_attempts=0`, `citations=1`, includes both competing NSS statements verbatim (`four NSO classes` and `two classes for each class missed`).
- `P4-DN09`: `status="insufficient_evidence"`, `generation_attempts=0`, `citations=0` (`The retrieved historical ordinance does not establish the current rule for this cohort.`).

### Full-corpus `segment_units` audit
- **26 segments** across 6 documents merged **34 discourse-dependent sentences** into self-contained rule blocks (including DD03's `85%` + `15%` waiver + `10%` leave + `75%` consequence).
- **0 cap cuts** (4-sentence / 1,600-char cap) across all 24 PDFs.
- **8 `segment_start` boundary stops** (`btech-ordinance` pp. 19/25, `dd-ordinance` pp. 19/20/23/26) — cross-segment backward lookup is not implemented.
- **16 of 30 development cases** reduced excerpt count (1–6 fewer IDs); **30/30 fit** within the 6,500-unit budget (max among changed cases: `4,507` reserved tokens).

### Standalone 2-thread no-reranker RAM & warm latency
- Measured alone via 64-bit Win32 `GetProcessMemoryInfo` (`cpu_threads=2`, `reranker=None`, 1 warm-up + 30 development queries):
  - Start RSS: `76.9 MiB`
  - Idle RSS after warm-up: **`628.9 MiB`**
  - Peak RSS after 30 queries: **`632.7 MiB`** (exceeds typical 512 MiB free-tier container ceilings)
  - Warm retrieval only: min `75.7 ms` | **p50 `245.2 ms`** | **p95 `287.1 ms`** | max `320.1 ms`
  - Warm retrieval + admission + excerpts: min `90.4 ms` | **p50 `306.0 ms`** | **p95 `363.9 ms`** | max `403.0 ms`

### Verification suites
- Full offline backend suite (`pytest -q -rs --ignore=data/processed`): **379 passed, 13 skipped, 1 warning, 0 failed** (`157.94 s`).
- Live DB + model integration tests (`test_retrieval_live.py`, `test_bm25.py`, `test_exact_identifiers.py`, `test_phase10_4_advanced_pipeline.py`): **35 passed, 0 failed** (`115.97 s`), including real manifest `programme`, `academic_term`, and `cohort` filter enforcement on dense, BM25, and exact-identifier SQL pools.
- Dependency integrity: `pip check` → `No broken requirements found.`
- Frontend (`apps/web`): `tsc --noEmit` passed, **49/49 Vitest tests passed**, `vite build` succeeded (`238.83 kB` JS / `75.09 kB` gzip).

## 4. Remaining Open Gates
- Independent human review of Phase 4 and Phase 10.3 responses, provisional label approval, holdout incident disposition, production default switch, and Phase 11 public deployment remain open gates.
- Note for Phase 11 hosting: no-reranker peak RSS is `632.7 MiB`, so select infrastructure with ≥1 GiB RAM (or reduce memory footprint before deploying to a 512 MiB tier).
- Bounded 5-request Groq Free verification (`P4-DD03`, `P4-DS01`, `P4-DS02`, `P4-DN03`, `P4-DE01`, max 23,000 reserved tokens, 65 s gap, zero retries) executes **after** the local Phase 10.4 commit.
