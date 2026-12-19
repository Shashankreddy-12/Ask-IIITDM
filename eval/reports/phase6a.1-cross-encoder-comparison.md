# Phase 6A.1 · Cross-encoder comparison

**Status · Offline development experiment pending mentor and developer review.**

Phase 6A improved MiniLM's MRR@10 over the original ordering and lost Hit@5 in all four pools. The pinned Compiler Design and Reinforcement Learning rows stayed below rank 10 with all input tokens intact. This experiment compares a second pretrained cross-encoder on the identical inputs. Phase 5 remains the latest approved engineering checkpoint at `6e6696163cfe9b4927fd0299a6dc5d2dde5a86d9`. The starting worktree contained the Phase 6A changes and handoff documents. [Phase 6A execution report](phase6a-reranking.md) · [Phase 5 checkpoint](phase5-checkpoint-verification.md)

## Inputs and verification

The comparison reconstructed the original order and unchanged production context for each query and pool from the frozen corpus and earlier capture receipts. It also replayed all 120 archived CPU MiniLM orders and checked their source-anchored evidence, admissions, exclusions and budget estimates. The model scorer receives the original query and complete verified `embedding_text` for every eligible chunk. Evidence labels are applied after ranking.

| Pool | Candidate generation and original ordering | Candidate uses across 30 cases | Expected units present |
| --- | --- | ---: | ---: |
| A | Dense top 20, original cosine order | 552 | 27/30 |
| B | Dense and PostgreSQL `ts_rank` top-20 union, full RRF order | 839 | 28/30 |
| C | Dense and BM25 top-20 union, full RRF order | 835 | 29/30 |
| D | Pool C followed by the archived exact-identifier additions | 836 | 30/30 |

Pool construction preserves snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9`, fixed chunks, the BGE embedding configuration `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490`, the original scope filters and source provenance. RRF uses `C=60`. The existing Phase 4 matcher evaluates prefixes at 5 and 10 and measures context evidence with the production builder, top five and existing 6,500-unit heuristic. The 30 development cases contain 25 evidence-bearing cases and 30 expected units. Hit, macro recall and MRR use the 25 evidence-bearing cases. Retrieved and admitted counts use the 30 units. All 50 labels remain provisional. Holdout evaluation and hosted answer calls were outside this run. Precision and semantic answer quality remain unscored.

## Implementation and model identity

| Source | Responsibility |
| --- | --- |
| [compare_cross_encoders.py](../../scripts/compare_cross_encoders.py) | `verify_phase6a` checks both archived receipts and replays context. `verify_ranked_pairs` checks IDs, source fields, filters, coverage, both ranks and raw score order. `run` scores the shared query union, reconstructs each pool ordering, computes paired deltas and writes a fresh ignored result. |
| [reranking_cuda.py](../../scripts/evaluation/reranking_cuda.py) | `load_cuda_reranker` checks CUDA, runtime versions and model file hashes, loads a local evaluation-mode classifier and returns one finite raw FP32 logit per pair through the existing scorer. `rerank_with_batch_backoff` recognizes CUDA out-of-memory errors and retries the full query at half batch size down to one. |
| [reranking.py](../../scripts/evaluation/reranking.py) | The sealed Phase 6A pair encoder and scorer use the model's own fast tokenizer, measure uncapped and retained lengths including special tokens, and truncate only the document suffix. An original query with no room left for document tokens fails explicitly. Exact logit ties use stable chunk ID. |
| [phase6a1-bge-reranker.json](../configs/phase6a1-bge-reranker.json) | Pins the BGE revision, six file SHA-256 digests, Python and dependency versions, FP32, TF32 policy, 512-token limit and initial batch size. |
| [test_cross_encoder_comparison.py](../../apps/api/tests/test_cross_encoder_comparison.py) | Exercises matched configuration, allocation backoff, archived provenance and tie validation, the development-only CLI and both cached checkpoints on CUDA. |

The BGE checkpoint is `BAAI/bge-reranker-base` at `2cfc18c9415c912f9d8155881c133215df768a70`. The six pinned files include its model configuration, fast tokenizer, SentencePiece vocabulary and safetensors checkpoint. The existing MiniLM checkpoint stays at `233902d25c440f23af6f7d6e94d2946bac0bee0a`. Both loaders require the pinned files from the local cache and use safetensors with remote code disabled. Raw logits determine each model's order independently. [BGE revision](https://huggingface.co/BAAI/bge-reranker-base/tree/2cfc18c9415c912f9d8155881c133215df768a70) · [MiniLM configuration](../configs/phase6a-reranking.json)

The base environment's PyTorch `2.9.1+cpu` reported CUDA unavailable. The CUDA experiment uses the official `2.9.1+cu126` Windows wheel, installed into ignored `data/processed/phase6a1-cuda` and selected with a process-local `PYTHONPATH`. The base virtual environment and project requirements retain their existing versions. The experiment pins Python 3.10.11, Transformers 5.20.2, Tokenizers 0.23.3, Hugging Face Hub 2.7.0, Safetensors 0.8.0 and Sentence Transformers 5.6.1. [Official CUDA 12.6 wheel index](https://download.pytorch.org/whl/cu126/torch/)

Checkpoint, source, configuration and membership mismatches stop the run. Individual inference failures are recorded against the full development cohort with separate failure counts and full-cohort metrics. The runner uses the shared input once per model and per query, then filters the score order down to each complete pool while preserving every member and its original source payload.

## Development results

The main comparison uses the receipt-verified Phase 6A MiniLM CPU ranking. BGE's ordering uses its RTX 4050 run. All 30 cases were measured in each condition. Every candidate set was nonempty, and both cross-encoders completed all inference. Candidate coverage stayed at 27/30, 28/30, 29/30 and 30/30 for A through D. Strict and collective matching agreed. Hit and context-hit cells are counts out of 25. Retrieved and admitted cells are evidence units out of 30. Recall is the previously defined macro average over 25 cases.

| Pool | Order | Hit@5 | Hit@10 | Recall@5 | Recall@10 | MRR@10 | Retrieved@5 | Admitted | Context hit |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | Original | 21 | 22 | 84% | 88% | .5963 | 26 | 17 | 13 |
| A | MiniLM | 20 | 21 | 80% | 84% | .7090 | 25 | 22 | 17 |
| A | BGE | **22** | 22 | 88% | 88% | **.7867** | **27** | **23** | **18** |
| B | Original | 21 | 23 | 84% | 92% | .6594 | 25 | 18 | 15 |
| B | MiniLM | 20 | 22 | 80% | 88% | .7214 | 25 | 22 | 17 |
| B | BGE | **23** | 23 | 92% | 92% | **.7680** | **28** | 22 | 17 |
| C | Original | 23 | 23 | 92% | 92% | .7100 | 28 | 22 | 17 |
| C | MiniLM | 20 | 22 | 80% | 88% | .7214 | 25 | 22 | 17 |
| C | BGE | **24** | **24** | 96% | 96% | **.7833** | **29** | 22 | 17 |
| D | Original | 23 | 23 | 92% | 92% | .7100 | 28 | 22 | 17 |
| D | MiniLM | 20 | 22 | 80% | 88% | .7214 | 25 | 22 | 17 |
| D | BGE | **25** | **25** | 100% | 100% | **.7967** | **30** | 22 | 17 |

BGE retrieved every evidence unit present in each candidate pool within the first five positions. The identifier-augmented pool reached all 30 units at that depth. The unchanged builder admitted 22 units from that order. Dense BGE admitted 23, the largest admission count in this comparison. Retrieval and admission therefore give different answers about which candidate pool helped most on these labels.

### Paired gains and losses

Each cell gives gained/lost evidence units on the same cases and candidate pool. The paired artifacts also retain each case's first evidence ranks and exact unit IDs.

| Pool | BGE vs original @5 | @10 | Admitted | BGE vs MiniLM @5 | @10 | Admitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1/0 | 0/0 | 6/0 | 2/0 | 1/0 | 2/1 |
| B | 3/0 | 0/0 | 4/0 | 3/0 | 1/0 | 1/1 |
| C | 1/0 | 1/0 | 0/0 | 4/0 | 2/0 | 1/1 |
| D | 2/0 | 2/0 | 0/0 | 5/0 | 3/0 | 1/1 |

Against the original ordering, A added the transfer FAQ case (DS01) to the top five. Its six admission gains were the adviser clause (DS04), the GPA denominator (DE03), DL02, DN01 and both DN05 units. B added the Physics row (DE02) and both grade-review units (DM03) to the top five, and gained both DM03 and both DN05 units at admission. C added the Compiler Design row (DE01) to the top five and ten. D also added the Reinforcement Learning row (DN04). The admission set in C and D matched the original one.

Against MiniLM, BGE regained admission for the faculty-adviser clause in all four pools and for the Physics row in A. It lost admission for DN03 in all four pools. In D, BGE put a January–May 2026 attendance chunk at rank 1 and the expected July–November 2026 notice at rank 2. The rank-1 chunk was admitted, and the later notice was excluded by the budget. MiniLM had placed the expected notice first and admitted it. This is a scope-sensitive ordering and context regression on the provisional label.

### Named evidence and competition for rank

The order in each rank cell is original → MiniLM → BGE. A dash indicates the pinned chunk was absent from that pool. A rank at most 5 or 10 indicates the corresponding prefix recovered the unit. Context cells report the BGE run with the unchanged builder. Scores are BGE raw logits.

| Case and pinned evidence | Chunk | A | B | C | D | BGE score · retained/original tokens | BGE context |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| DE01 · Compiler Design, 25CS3001 | `0fe52664` | — | — | 29→27→3 | 29→27→3 | 4.4676 · 512/571 | Excluded by budget in C and D. |
| DN04 · Reinforcement Learning, 25CS3005 | `e75523b6` | — | — | — | 35→29→3 | 3.8126 · 512/572 | D supplied the row. It was excluded by budget. |
| DE02 · Engineering Physics | `f02e9f89` | 1→3→1 | 7→7→2 | 2→7→2 | 2→7→2 | 3.2321 · 512/574 | Admitted in A. Budget excluded it in B, C and D. |
| DS04 · Faculty-adviser clause | `037c1f23` | 5→12→1 | 1→19→1 | 1→17→1 | 1→17→1 | −2.5931 · 477/477 | Admitted in all four pools. |
| DM03 · Both grade-review units | `d7e82ad3` | 2→1→1 | 7→1→1 | 4→1→1 | 4→1→1 | 0.8137 · 162/162 | Both units admitted in all four pools. |
| DE03 · GPA denominator | `933c3060` | 4→1→1 | 1→1→1 | 1→1→1 | 1→1→1 | 6.071 · 143/143 | Admitted in all four pools. |
| DP01 · Minimum degree credits | `e8e3f750` | 4→2→3 | 3→2→3 | 3→2→3 | 3→2→3 | 2.465 · 441/441 | Budget excluded it in every pool. |
| DP03 · Engineering Thermodynamics | `17d16b3e` | 3→4→2 | 3→4→3 | 3→4→3 | 3→4→3 | −1.960 · 512/572 | Budget excluded it in every pool. |

MiniLM had placed curriculum covers first for both course-code questions and Physics in pool D. BGE placed those covers below the precise rows in that pool. For DE01 the leading chunks were a related CSE-AI semester table (5.0672) and a CSE syllabus chunk (4.5720). For DN04 two syllabus chunks scored 4.3735 and 4.1686. For Physics the competing chunk came from pages 38–39 of the same curriculum (3.4111). In each of these D cases the builder admitted the leading chunk, then excluded the pinned row on budget. BGE reduced the cover-page preference on these examples, while related tables and syllabi still competed with the precise evidence.

### Tokenization

BGE truncated **260/933 unique pairs (27.9%)** across 20 cases. The longest pair was 699 tokens. Counts by pool were A 164/552, B 239/839, C 231/835 and D 232/836. MiniLM truncated 0/933 pairs on both devices and its longest pair had 433 tokens. The diagnostic compared each truncated chunk's retained source intervals against its strict anchors and found zero pairs with an anchor newly hidden by clipping. This includes both pinned course rows, Physics and DP03. The pointwise comparison includes each checkpoint's own tokenizer and effective document suffix, so it does not isolate the effect of truncation on scores. Context admission uses the full source chunks. The run artifacts record every affected case, chunk, uncapped and retained length and retained source boundary.

## Matched GPU performance

Both fresh processes ran on `cuda:0`, an RTX 4050 Laptop GPU (compute capability 8.9, 6,141 MiB reported by NVIDIA, driver 591.59), with CUDA 12.6, PyTorch 2.9.1+cu126 and FP32. CUDA matmul and cuDNN TF32 were both disabled. Both runs stayed at batch size four and reported zero allocation retries. Each warmed up on the same first case with 39 pairs, excluded the warm-up from latency, and then scored the same 933 query–chunk pairs once. Query unions ranged from 1 to 49 candidates (mean 31.1). GPU MiniLM and archived CPU MiniLM agreed on all evidence and admitted context. Their full order agreed on 29/30 cases per pool. DN08 had a near-tie swap (ranks 9–10 in A), with no measured evidence change. The maximum observed MiniLM logit difference was approximately 0.0000162.

| Measurement | BGE on GPU | MiniLM on GPU |
| --- | ---: | ---: |
| Parameters | 278,044,417 | 22,713,601 |
| One-time verified load | 11.79 s | 4.67 s |
| Checkpoint hash verification within load | 3.24 s | 0.28 s |
| Tokenizer initialization within load | 3.74 s | 0.18 s |
| Model initialization and transfer within load | 4.41 s | 3.89 s |
| Warm-up | 2.35 s | 1.26 s |
| Pair tokenization median / p95 | 108.7 / 182.4 ms | 112.0 / 188.2 ms |
| Inference median / p95 | 634.0 / 898.6 ms | 280.3 / 473.7 ms |
| Ordering and result construction median / p95 | 0.154 / 0.227 ms | 0.161 / 0.231 ms |
| Actual shared reranking median / p95 | **719 / 1,078 ms** | **395 / 615 ms** |
| Peak allocated GPU memory | 1,137 MiB | 125 MiB |

Inference timing includes transfers of model inputs to the GPU and the synchronous copy of logits to the host. Shared reranking starts after candidate construction and ends before per-pool replay, scoring and context building. Median per-pool score replay was 0.19–0.30 ms for BGE and 0.20–0.33 ms for GPU MiniLM. Phase 6A's archived CPU MiniLM reranking median/p95 were 10.26/16.20 s with batch size eight. The speed comparison above uses the matched GPU captures. These timings cover local reranking stages. Production retrieval, context building and answer latency are outside these measurements.

## Verification and recommendation

| Check | Result |
| --- | --- |
| Base dependency integrity and CUDA overlay dependency integrity | Both `pip check` runs passed. |
| Frozen corpus and read-only PostgreSQL inventory | All 34 frozen hashes verified. The active snapshot matched the freeze, with 905 fixed and 1,417 structured chunks and 2,322 384-dimensional cached vectors. |
| Isolated regression suite | 236 passed, 11 skipped. |
| Local PostgreSQL, cached BGE embedding and cached CPU MiniLM suite | 244 passed, 3 skipped. The hosted opt-in test and two CUDA tests were skipped in the base environment. |
| Cached CUDA checkpoint and focused suite | 6 passed, including real BGE and MiniLM inference and document clipping. Suites reported the existing FastAPI telemetry deprecation warning. |
| Artifact and repository checks | 36 earlier receipts verified. Each new GPU run verified 120 original and 120 archived MiniLM ranking/context rows and preserved full candidate identity and provenance in 120 paired rows. `git diff --check` passed. |

Use BGE as the reranker reference for the next reviewed offline comparison. It improved Hit@5 and MRR@10 across the four pools and recovered both course rows where present. The augmented pool achieved complete top-five retrieval on these 30 cases, yet its admission count stayed at 22/30 and both course rows were excluded. Dense BGE admitted the most units, while the DN03 loss relative to MiniLM shows an outstanding term-scope risk. These provisional development results support comparing context admission separately after review. Dense remains the serving default.

The Phase 6A.1 changes comprise the comparison runner, CUDA runtime, model configuration, focused tests, this report and both handoff documents. The Phase 5 HEAD and all earlier captures remain in place. Exercises, teach-back and checkpoint approval remain pending. [Project state](../../docs/PROJECT_STATE.md) · [Engineering journal](../../docs/ENGINEERING_JOURNAL.md)

| Local artifact under ignored `data/processed` | SHA-256 |
| --- | --- |
| `phase6a1-bge.json` · started 2026-12-19 12:17:49 UTC | `8c7e7aff61b093d7d20ad9cfd0eb1d38eadea0a3f06d9a016d00bb02b43b768a` |
| `phase6a1-minilm-gpu.json` · started 2026-12-19 12:19:35 UTC | `a4c8e91286b75158e02054f1e41da82e4e024f148cb5b01990bc4c118aa9204c` |
| `phase6a1-named-audit.json` | `30650414d43e797738f6db6cdffe8ae8be09edc9a58c1314cb7af98cc2757bf3` |
| `phase6a1-inventory.json` | `e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec` |

The original Phase 6A baseline replay and MiniLM trace receipts begin with `033f9c09` and `44424632`. The Phase 6A.1 model configuration's normalized SHA-256 is `6657d5710631c3de1d8c20c147b5122ef40a74bea638df3c043f355628b0d990`. Each scored capture records the full Phase 6A receipts, runtime configuration and source hashes.

## Reproduction

Use the same Phase 6A worktree inputs and ignored capture files. The initial BGE cache fetch only downloads the six allowlisted files at the pinned revision. With both caches populated and CUDA working, the experiment runs with `HF_HUB_OFFLINE=1`. Use distinct fresh output names for every capture.

The recorded download used `python data/processed/phase6a1-fetch-wheel.py` after the full transfer stalled. It assembled 155 ranges from the official endpoint, checked the published hash and supplied the resulting wheel under `data/processed/phase6a1-range-wheel` to the install command. The local named audit used `python data/processed/phase6a1-audit.py data/processed/phase6a1-named-audit.json` with the repository root on `PYTHONPATH`. The scored captures also contain the complete ranked IDs, scores, paired evidence records, context exclusions and token diagnostics.

```powershell
# Run the initial cache setup with HF_HUB_OFFLINE unset.
$env:HF_HUB_DISABLE_XET = '1'
@'
from huggingface_hub import snapshot_download
from apps.api.app.retrieval.embeddings import CACHE
from scripts.compare_cross_encoders import model_config

config = model_config("bge")
snapshot_download(config.model, revision=config.revision, cache_dir=CACHE,
                  allow_patterns=list(config.artifacts), token=False)
'@ | & ./.venv/Scripts/python.exe -

# Standard wheel setup. A resumable ranged fetch was used when the full transfer stalled.
& ./.venv/Scripts/python.exe -m pip download --index-url https://download.pytorch.org/whl/cu126 --no-deps --dest data/processed/phase6a1-wheels 'torch==2.9.1+cu126'
$phase6a1Wheel = 'data/processed/phase6a1-wheels/torch-2.9.1+cu126-cp310-cp310-win_amd64.whl'
$phase6a1WheelSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $phase6a1Wheel).Hash.ToLowerInvariant()
if ($phase6a1WheelSha -ne '37249b92a40042cdd35e536fd8d628453093c879678c9e5587279e2055d69c40') { throw 'CUDA wheel receipt mismatch' }
& ./.venv/Scripts/python.exe -m pip install --no-index --no-deps --target data/processed/phase6a1-cuda $phase6a1Wheel

$phase6a1PriorPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = (Resolve-Path data/processed/phase6a1-cuda).Path
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.compare_cross_encoders --model bge --output data/processed/phase6a1-bge-reproduction.json
& ./.venv/Scripts/python.exe -m scripts.compare_cross_encoders --model minilm --output data/processed/phase6a1-minilm-gpu-reproduction.json
$env:ASK_IIITDM_LIVE_CUDA_RERANKER = '1'
& ./.venv/Scripts/python.exe -m pytest -q apps/api/tests/test_cross_encoder_comparison.py
$env:ASK_IIITDM_LIVE_CUDA_RERANKER = '0'
$env:PYTHONPATH = $phase6a1PriorPythonPath

& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m pytest -q
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
$env:ASK_IIITDM_LIVE_RERANKER = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
& ./.venv/Scripts/python.exe -m pytest -q
git diff --check
git status --short --branch
```
