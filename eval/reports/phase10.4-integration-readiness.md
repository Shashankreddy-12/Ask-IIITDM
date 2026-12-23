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

## 4. Hosted Verification Results (Option B, `attempts-r2.jsonl`)

- **First attempt ledger (preserved, untouched):** `data/processed/phase10.4-hosted/attempts.jsonl` (SHA-256 `ffd78d969a17c8d1d70e7f9b8f41459a9c3def497431c4bf0e0a7bcefe3a33ef`) records **1 spent `P4-DD03` call** against `a89143f9a712b3b191d05d3f3c25a2a08a7229c4`. Groq returned HTTP 200 (`openai/gpt-oss-20b`, `reasoning_tokens=40`, ~824 ms), and the response was **lost** before validation because the initial scratch runner passed positional arguments to `Completion(...)` in the wrong order.
- **Runner moved into repository:** [run_phase10_4_hosted.py](../../scripts/run_phase10_4_hosted.py) uses the committed `AdvancedAnswerService` and `GroqGenerator` directly (never constructing `Completion`), wraps `client_factory` to persist raw provider responses before any validation, wraps `generate()` only to record its return value, enforces an exclusive ledger (`attempts-r2.jsonl`), and requires explicit `--allow-guarded-no-retry` while `GroqGenerator` hardcodes `MAX_ATTEMPTS = 2` (leaving `apps/api/app/` untouched at `a89143f`).
- **Pre-dispatch fake-SDK tests:** [test_phase10_4_hosted_runner.py](../../apps/api/tests/test_phase10_4_hosted_runner.py) passed **5/5** (`8.13 s`): full 5-case dry-run, `MAX_ATTEMPTS=2` default refusal, and single-call stop-on-failure ledger records for HTTP 429 (`Retry-After: 0.5`), timeout (`APITimeoutError`), and HTTP 503.
- **Option B terminal run (against `a89143f9a712b3b191d05d3f3c25a2a08a7229c4`):**
  - Exclusive ledger: `data/processed/phase10.4-hosted/attempts-r2.jsonl` (SHA-256 `29e9ffacf6edc88b12f452f522279e3217b5650afc894ad72d7297b6cb8072c4`).
  - Completed: **5/5**, `generation_attempts=1` on every case, `stopped_reason: null`, 65 s gap between calls, zero retries.
  - Tokens: reserved **20,806** (limit 23,000) | prompt **12,528** | completion **463** (reasoning **257**) | **total 12,991**.
  - Results bundle: `data/processed/phase10.4-hosted/results-r2.json`.

| Case | Status | Tokens (p / c / r / total) | Observed outcome (AI-assisted, dev cohort) | Cited chunk & spans |
| --- | --- | --- | --- | --- |
| `P4-DD03` | `answered` | `1625 / 58 / 19 / 1683` | Includes ordinary `85%` rule, `15%` personal waiver, `10%` conditional leave, and `75%` floor together. | `S1` · `attendance-jan-may-2026` · `p1 seg0 [0:1882)`, `p2 seg0 [0:54)` |
| `P4-DS01` | `answered` | `2533 / 96 / 57 / 2629` | Directly answers both MoU partner-institution and NPTEL credit-transfer pathways in one sentence. Omits nothing asked by the question (omits unasked in-house contrast before `"Whereas"` and separate 9-credit NPTEL cap on pp. 3–4). | `S3` · `faq-2025` · `p2 seg9–12`, `p3 seg0–4` |
| `P4-DS02` | `answered` | `2769 / 86 / 47 / 2855` | One exact sentence on registering for at least one more semester; zero tangential 157-credit `S4` excerpts. | `S1` · `faq-2025` · `p1 seg7–8`, `p2 seg0–3` |
| `P4-DN03` | `answered` | `2512 / 156 / 106 / 2668` | One contiguous merged quote from the Jul–Nov 2026 circular (prior approval, Form E7 to OOE, portal upload before OD). | `S2` · `attendance-jul-nov-2026` · `p1 seg0 [0:1882)` |
| `P4-DE01` | `answered` | `3089 / 67 / 28 / 3156` | Exact `25CS3001 \| Compiler Design` from the `bt-cse-2025` syllabus header (`S1`, pp. 30–31) rather than the p. 3 curriculum row. | `S1` · `bt-cse-2025` · `p30 seg2`, `p31 seg0–2` |

### Important Limitations and Open Gates
- **Development cases, not unseen evaluation:** All 5 hosted checks are drawn from the same 30-case development cohort used during engineering. They do not substitute for unseen evaluation or independent human review.
- **Chunk-level citations:** Returned citation `sources` span the entire admitted chunk (e.g., `S3` in `P4-DS01` lists nine segments across pp. 2–3), not the narrower selected excerpt span.
- **Raw table-row rendering:** Table excerpts render with pipe delimiters verbatim (e.g., `P4-DE01`: `“Course Code | 25CS3001 | Course Title | Compiler Design | | |” [S1]`).
- **Single-part completeness limitation:** `AdvancedAnswerService.answer()` assigns every query to a single part (`questions = {"P1": request.query}`), so multi-part questions cannot track per-subquestion completeness independently at the schema level.
- **Open gates:** Independent human review of Phase 4, Phase 10.3, and Phase 10.4 responses, provisional approval of all 50 labels, Phase 7A holdout incident disposition, production default switch (`baseline` remains default), and Phase 11 public deployment remain open gates.
- **Phase 11 hosting note:** No-reranker peak RSS is `632.7 MiB`, so select infrastructure with ≥1 GiB RAM (or reduce memory footprint before deploying to a 512 MiB tier).
