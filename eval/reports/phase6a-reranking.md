# Phase 6A · Cross-encoder reranking

**2026-12-19 · Offline development experiment. Mentor and developer review pending.**

## Baseline and scope

The worktree started clean on `main` at the approved Phase 5 checkpoint `6e6696163cfe9b4927fd0299a6dc5d2dde5a86d9`. All 34 frozen hashes verified. A read-only PostgreSQL check found the same active snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` and BGE configuration `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490`. The fixed and structured memberships remained 905 and 1,417, with 2,322 matching 384-dimensional stored vectors. The prior receipt inventory matched all 29 archived files. [Phase 5 checkpoint](phase5-checkpoint-verification.md) · [Phase 5.1 BM25](phase5.1-bm25.md) · [Exact-identifier diagnostic](phase5-exact-identifiers.md)

The runner checked the receipt-verified Phase 4 offline trace, Phase 5 primary ranking, Phase 5.1 BM25 ranking and exact-token augmentation. It reconstructed and scored all four original rankings and saved the baseline before loading the cross-encoder. All shared archived prefixes, evidence rows, admitted IDs and exclusions, and context estimates matched. Each of the four original candidate coverage totals reproduced. Filters and provenance were checked against the frozen corpus. The 30 regular development cases have 25 evidence-bearing cases and 30 expected evidence units. All 50 labels remain provisional, and the holdout digest is checked without parsing its queries.

| Input | Original order | Mean candidates, range | Candidate coverage |
| --- | --- | ---: | ---: |
| A | Original dense cosine top 20 | 18.40, 1–20 | 27/30 |
| B | Full RRF union of dense and `ts_rank` top 20, `C=60` | 27.97, 1–40 | 28/30 |
| C | Full RRF union of dense and BM25 top 20, `C=60` | 27.83, 1–40 | 29/30 |
| D | C followed by bounded exact-only additions in the saved order | 27.87, 1–40 | 30/30 |

Both RRF inputs retain candidates below rank 20. Exact-only additions carry no historical RRF score. The existing Phase 4 evidence matcher scores each top-five and top-ten prefix. The unchanged context builder admits whole chunks from the top five under the 6,500-unit budget with the original 512-unit framing allowance and 1,024-token completion reserve. Dense remains the production default, and the generator is outside this evaluation. Precision and semantic answer quality remain unscored.

## Implementation and model identity

| Location | Responsibility |
| --- | --- |
| [load_cross_encoder](../../scripts/evaluation/reranking.py#L145) | Checks the pinned Python and package versions, immutable revision, and SHA-256 of each local checkpoint asset. Loads safetensors, a fast tokenizer and a CPU FP32 single-logit classifier with remote code disabled. |
| [CrossEncoderReranker](../../scripts/evaluation/reranking.py#L69) | Receives the original query and ordered verified chunks. Keeps the first occurrence of each ID, rejects conflicting duplicate payloads, scores batches of eight and sorts true ties by stable chunk ID. Returns the unchanged chunk objects with both ranks, scalar logits, lengths and timings. |
| [prepare_baseline](../../scripts/evaluate_reranking.py#L220) · [original_membership](../../scripts/evaluate_reranking.py#L56) | Checks archived receipts and reconstructs the full original candidate orders without using evidence labels. Baseline metrics must reproduce before inference. |
| [shared_pool and replay_scores](../../scripts/evaluate_reranking.py#L187) | Scores each query's shared union once, then filters the common score order separately into A, B, C and D. Pool-specific original ranks and source objects are restored during replay. |
| [score_reranked](../../scripts/evaluate_reranking.py#L160) · [retained_evidence](../../scripts/evaluate_reranking.py#L147) | Verifies paired membership, provenance, filters and candidate coverage. Records token cutoff effects on source anchors for diagnostic purposes and sends full candidates to the existing evidence and context logic. |

The model is `cross-encoder/ms-marco-MiniLM-L6-v2` at revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`. The model and tokenizer configuration, vocabulary, special-token map and 90,870,598-byte safetensors checkpoint are pinned in the [Phase 6A configuration](../configs/phase6a-reranking.json). The weight digest is `821d1aa69520101d6e0737f78a042ae25b19e5cb9160701909d10434f4aeb0ae`. Runtime pins include Python 3.10.11, PyTorch 2.9.1, Transformers 5.20.2 and Sentence Transformers 5.6.1. The scorer calls Transformers directly to expose exact tokenization and inference boundaries. The same cache is sufficient for subsequent offline runs. [Pinned model repository](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a)

The fast tokenizer measures the complete untruncated query–document pair including special tokens. The second pass retains the entire original query and a right-truncated document prefix within 512 tokens, and cross-checks both token sequences. A query that leaves no room for the document fails explicitly. An unavailable model, encoding error, incompatible output shape or non-finite logit makes that comparison unmeasured. The runner retains failures in the cohort and reports them separately. The scorer runs in evaluation and inference mode and uses the uncalibrated classifier logit alone to determine order.

## Timing boundaries

One warm-up used the first development case's shared union and was excluded from latency summaries. Each measured case scored the deduplicated union of A through D once with four CPU threads. Pair-tokenization time includes the untruncated measurement and padded input preparation. Inference includes creating model tensors and obtaining logits. Ordering time includes sorting and constructing result records. Total reranking time also includes candidate deduplication and loop overhead. Model loading includes hash checks and checkpoint construction after Python imports. Pool replay uses the common scores and has a separate timing, excluding evidence scoring and context construction. The p95 uses nearest rank. These measurements describe offline reranking rather than production retrieval or end-to-end RAG latency.

The loaded classifier had **22,713,601 parameters** and reported CPU `torch.float32`. Windows reported an Intel Core i5-13450HX with 10 cores and 16 logical processors. The running process used about **622 MiB** of working set with a **641 MiB** peak observed at the sample, while system RAM was **15.78 GiB** with **3.31 GiB** available. This sample is a measured high-water mark through the sample time. One-time model load took **3.98 s**. The warm-up scored 39 pairs in 10.65 s.

| Measurement | Median | p95 |
| --- | ---: | ---: |
| Actual shared query tokenization | 98.61 ms | 139.48 ms |
| Actual shared model inference | 10.159 s | 16.058 s |
| Actual shared sorting and result construction | 0.175 ms | 0.231 ms |
| Actual shared reranking total | 10.260 s | 16.198 s |
| Pool A score replay | 0.210 ms | 0.231 ms |
| Pool B score replay | 0.332 ms | 0.441 ms |
| Pool C score replay | 0.331 ms | 0.397 ms |
| Pool D score replay | 0.355 ms | 0.469 ms |

The shared inference processed **933** distinct query–chunk pairs across the 30 measured cases, with 1–49 pairs per query and a mean of 31.1. Independently running the four conditions would repeat 2,129 of the 3,062 pair uses. The replay measurements only time filtering the pre-scored order and restoring the ranks and objects specific to that pool.

## Eight-way results

Each row measured 30 cases with zero execution failures or empty candidate sets. Strict and collective matching agreed on all reported metrics. Hit rates, mean recall, and MRR use the 25 evidence-bearing cases. Retrieved, admitted and pool coverage counts use the 30 expected units. Macro context recall averages per-case unit recall over the 25 cases. The pooled context recall is admitted units divided by 30.

| Configuration | Pool coverage | Hit@5 / @10 | Recall@5 / @10 | MRR@5 / @10 | Retrieved at 5 | Admitted | Context hit | Context recall, macro / pooled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A original | 27/30 | 21/25 · 22/25 | 84% · 88% | .5913 · .5963 | 26/30 | 17/30 | 13/25 | 52% · 56.7% |
| A reranked | 27/30 | 20/25 · 21/25 | 80% · 84% | .7033 · .7090 | 25/30 | 22/30 | 17/25 | 68% · 73.3% |
| B original | 28/30 | 21/25 · 23/25 | 84% · 92% | .6480 · .6594 | 25/30 | 18/30 | 15/25 | 60% · 60.0% |
| B reranked | 28/30 | 20/25 · 22/25 | 80% · 88% | .7100 · .7214 | 25/30 | 22/30 | 17/25 | 68% · 73.3% |
| C original | 29/30 | 23/25 · 23/25 | 92% · 92% | .7100 · .7100 | 28/30 | 22/30 | 17/25 | 68% · 73.3% |
| C reranked | 29/30 | 20/25 · 22/25 | 80% · 88% | .7100 · .7214 | 25/30 | 22/30 | 17/25 | 68% · 73.3% |
| D original | 30/30 | 23/25 · 23/25 | 92% · 92% | .7100 · .7100 | 28/30 | 22/30 | 17/25 | 68% · 73.3% |
| D reranked | 30/30 | 20/25 · 22/25 | 80% · 88% | .7100 · .7214 | 25/30 | 22/30 | 17/25 | 68% · 73.3% |

All four conditions preserved candidate membership, coverage and filters. Reranking made the first hits earlier on average by MRR@10 while losing at least one Hit@5 and Hit@10 case in every condition. The dense and `ts_rank` pools admitted five and four additional units respectively. The BM25 pools swapped individual admissions while holding the total fixed. Adding another candidate to a pool expanded its ceiling and did not guarantee an improved final rank.

### Truncation

There were **zero truncated pairs (0%)** among the 933 unique pairs. Counts by pool were A 552, B 839, C 835 and D 836, all with zero truncation. The longest complete pair was **433 tokens**. No candidate or expected unit lost text to the 512-token limit on this cohort. Tests separately exercised document clipping, preservation of query tokens, explicit failure for an oversized query and context construction from the original unmodified chunk.

## Paired case analysis

Each row below is a pinned, source-anchored chunk supporting the named evidence. Ranks show original → cross-encoder order. A dash means the chunk was absent from that pool. A rank at most 5 or 10 indicates recovery in that prefix. Scores and pair lengths are shared across pools for an identical query–chunk pair. Every named pair retained its entire token sequence.

| Case and evidence | Chunk prefix | A | B | C | D | Raw logit · tokens retained/original | Context outcome |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| P4-DE01 · Compiler Design row | `0fe52664` | — | — | 29→27 | 29→27 | −0.6008 · 421/421 | Outside the top ten and context in each available pool. |
| P4-DN04 · Reinforcement Learning row | `e75523b6` | — | — | — | 35→29 | −0.8918 · 423/423 | Exact augmentation supplied the row. It stayed outside the top ten and context. |
| P4-DE02 · Engineering Physics row | `f02e9f89` | 1→3 | 7→7 | 2→7 | 2→7 | 2.4030 · 417/417 | A kept the top-five hit and lost admission to the budget. C and D lost the top-five hit and kept the top-ten hit. B stayed outside context. |
| P4-DM03 · Both grade-review units | `d7e82ad3` | 2→1 | 7→1 | 4→1 | 4→1 | −0.7676 · 140/140 | B gained both units in the top five and context. A, C and D retained both. |
| P4-DS04 · Faculty-adviser clause | `037c1f23` | 5→12 | 1→19 | 1→17 | 1→17 | −6.7452 · 424/424 | Every pool lost top-five and top-ten recovery. B, C and D also lost admission. A already excluded it under the budget. |
| P4-DE03 · GPA denominator clause | `933c3060` | 4→1 | 1→1 | 1→1 | 1→1 | 4.7158 · 136/136 | A gained admission. All pools kept top-five and top-ten recovery. |
| P4-DP01 · Minimum degree credits | `e8e3f750` | 4→2 | 3→2 | 3→2 | 3→2 | 2.2610 · 424/424 | The hit stayed in the top five, but rank 1 consumed enough budget to exclude it in all pools. |
| P4-DP03 · Engineering Thermodynamics row | `17d16b3e` | 3→4 | 3→4 | 3→4 | 3→4 | −6.0021 · 422/422 | The hit stayed in the top five, and context continued to exclude it on budget. |

For P4-DE01 and P4-DN04, the reranker placed curriculum front matter at the top of the lists. The first-ranked cover chunks received scores of approximately 6.10 and 6.13, and the exact source rows scored below zero. The matching syllabus chunks also outranked the source rows in C and D respectively. This is competition for rank among intact inputs. For P4-DS04, the model preferred ordinance text on earlier pages, demoting the intact adviser clause despite its prior rank 1 across the hybrid pools. For P4-DE02, the Engineering Physics front matter and other curriculum front matter scored higher. In A the row was still present at rank 3, but the earlier admitted chunk left insufficient room. In C and D the row fell to 7. For P4-DS01 in D, other FAQ chunks outranked the pinned transfer passage, which fell from rank 3 to rank 7. No named loss is attributable to truncation.

| Pool | Top-five unit gains / losses | Top-ten unit gains / losses | Context unit gains / losses |
| --- | --- | --- | --- |
| A | 0 / 1 (DS04) | 0 / 1 (DS04) | 6 / 1. Gained DE03, DL02, DN01, DN03 and both DN05 units. Lost DE02. |
| B | 2 / 2. Gained both DM03 units. Lost DS01 and DS04. | 0 / 1 (DS04) | 5 / 1. Gained both DM03 units, DN03 and both DN05 units. Lost DS04. |
| C and D, each | 0 / 3 (DS01, DS04 and DE02) | 0 / 1 (DS04) | 1 / 1. Gained DN03. Lost DS04. |

The comparison artifact contains all 120 matched pairs, per-case first ranks and unit changes, scores for every eligible candidate and each top-five admission trace. The named audit records the supporting chunks with rank, score, token lengths and both prefix and context outcomes. The audit independently compared all ranked source payloads with rank omitted, and verified sorted score order, unchanged membership and coverage, and the archived receipts.

## Recommendation

Retain the existing rankings and dense default, with this model as an offline reference. The dense pool gained five admitted units, but lost a top-five and a top-ten hit and lost admission for P4-DE02. The original BM25 hybrid admitted the same 22 units as its reranked counterpart, while keeping three more Hit@5 cases and one more Hit@10 case. The identifier-augmented pool reached 30/30 candidate coverage, but the added row remained outside the top ten. The CPU inference cost and paired regressions support keeping the current serving behavior.

## Reproduction

Start from the approved Phase 5 commit with the Phase 6A files and the original ignored Phase 4, 5 and 5.1 captures. Use fresh output paths. The baseline-only command needs no cross-encoder load. With the public checkpoint already cached, the experiment needs neither a hosted answer provider nor network access.

```powershell
# Initial cache setup if the pinned cross-encoder is absent. Leave HF_HUB_OFFLINE unset for this command.
& ./.venv/Scripts/python.exe -m scripts.evaluate_reranking check-model --download

$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m scripts.evaluate_reranking baseline --output data/processed/phase6a-baseline-only.json
& ./.venv/Scripts/python.exe -m scripts.evaluate_reranking run --baseline-output data/processed/phase6a-baseline-replay.json --output data/processed/phase6a-reranking.json
& ./.venv/Scripts/python.exe -m pytest -q
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
$env:ASK_IIITDM_LIVE_RERANKER = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
& ./.venv/Scripts/python.exe -m pytest -q
git diff --check
```

Changed files are the experiment driver and scorer, their focused tests and pinned model configuration, this report, [project state](../../docs/PROJECT_STATE.md) and the [engineering journal](../../docs/ENGINEERING_JOURNAL.md). The test environment used the existing PostgreSQL volume and model cache. The first baseline capture is retained separately from the shared-scoring run's baseline. The initial direct per-pool experiment was stopped after baseline verification and warm-up to avoid repeating inference for candidates already scored for the same query. No rankings from that timing attempt enter this comparison.

| Verification | Actual result |
| --- | --- |
| Frozen corpus and active database | 34 frozen hashes verified. The active configuration and all 2,322 vectors matched. |
| Dependency check | `pip check` reported no broken requirements. |
| Isolated suite | **232 passed, 9 skipped**. |
| PostgreSQL, cached BGE and cached cross-encoder suite | **240 passed, 1 skipped**. The hosted opt-in test was skipped. Both runs emitted the existing FastAPI telemetry deprecation warning. |
| Trace integrity | All 120 membership/provenance pairs, 933 distinct pair records, and all 29 prior artifact hashes verified. |
| Workspace | `git diff --check` passed. The Phase 5 commit remains HEAD. BM25, exact augmentation and cross-encoding remain experimental. |

Local captures under ignored `data/processed` are listed below. The timed run started at 11:11:01 UTC on 2026-12-19. The reranker configuration digest is `82c194b988ed1964c542c1629aa747293f0d68fce66a6b2e09862db444325a3a`. The scored artifact contains the exact source hashes, runtime settings, split identity and baseline receipt.

| Artifact | SHA-256 |
| --- | --- |
| `phase6a-baseline.json` | `da170d4ece38a7564f7d00659c3cf4c33b3701ee8be66f2cfd82b540b607d2ad` |
| `phase6a-baseline-replay.json` | `033f9c09cd0c5fa0d996c81fa7a8412ca1e31a4243e2d5edcec2c02fb509b7ac` |
| `phase6a-reranking.json` | `444246320d0901e9102e2cd80e55aa0acaf44bf234996b1e37b7532c00b73de2` |
| `phase6a-named-audit.json` | `3e524b09220413fc73a0fb3675e96c887750149214bc58fc65ac7e4060b9fd05` |
| `phase6a-inventory.json` | `1c36e5ad78b2af029533be47606f42fc56e38e372961e23ec1d10703e5ab7c82` |
| `phase6a-frozen-verification.json` | `95e413840c37d734614c6b1bbf5054c025a3ce4ee4ef139613e8df19f7578fc3` |
| `phase6a-shared-memory.json` | `d5d9f9ec6c549c4ecba729267391326b01cc4b81c250c5ecf28afc5b47c46a1f` |
