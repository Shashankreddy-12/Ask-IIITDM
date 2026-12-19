# Phase 6 engineering checkpoint verification

**Verified on 2026-12-19. Mentor approval recorded by the developer.** The Phase 6 comparisons replayed from the preserved rankings and receipts. A fresh Phase 6B.1 capture was byte-identical to both saved captures. The production default remains dense retrieval with the Phase 3 whole-chunk heuristic. The Phase 5 commit `6e6696163cfe9b4927fd0299a6dc5d2dde5a86d9` was the starting HEAD for verification. [Phase 6A](phase6a-reranking.md) · [Phase 6A.1](phase6a.1-cross-encoder-comparison.md) · [Phase 6B.1](phase6b.1-context-admission.md)

## Checkpoint evidence

| Area | Verified outcome |
| --- | --- |
| Phase 4 reference | The pinned configuration, development and holdout hashes and original offline and hosted receipts matched. All 30 regular cases and two separate oracle rows agreed across the two saved runs on rankings, admissions, exclusions, estimates and evidence scores. The hosted archive has 17 valid citation identity references across regular and oracle rows. Independent semantic judgments remain unsubmitted. |
| Phase 5 and 5.1 inputs | The original dense, PostgreSQL full-text, fused, BM25, identifier and sensitivity captures matched their receipts. The five Phase 5 checkpoint captures also matched. The audit checked 50 files across phases, including the earlier receipt index. Phase 6 pool reconstruction reproduced the original 120 order/context rows, including all 30 dense top-ten Phase 4 prefixes. |
| Phase 6A and 6A.1 | The original, MiniLM CPU, MiniLM GPU and BGE GPU captures each supplied 120 independently replayed order/context rows. The audit matched ranked chunk IDs, source records, scope, context, exclusions and summaries. It checked capture/runtime identities, stable rank order and shared pair diagnostics. The recorded model logits and performance timings come from the original inference runs. |
| Phase 6B.1 | All 240 paired contexts and 2,304 per-chunk budget trials were checked. The audit rebuilt the compact messages-and-schema payload at every trial, applied both estimators and the same allowances, verified the selected whole chunks and recalculated strict and collective evidence changes and common prompt costs. All three copies share digest `3a6becd3ec638470e236d02230b959f747870af4f63fae7294ce94969556ece3`. |
| Freeze and embeddings | All 34 frozen hashes passed. A read-only PostgreSQL transaction matched the Phase 6A.1 inventory and checked frozen document and chunk provenance, snapshot membership, all 905 fixed and 1,417 structured chunks, and 2,322 stored 384-dimensional vectors under the pinned embedding configuration. |
| Labels and holdout | Dataset `1.0.0-provisional` matched the Phase 4 receipt and the tracked label files matched HEAD. The experiments scored only the 30 provisional development cases, with 25 evidence-bearing cases and 30 expected units. The 20 holdout records were checked by opaque file hash. The explicit final-access and independent-approval gate remains in place. |
| Production and Git | The production application, prompt, schema, baseline configuration, dependencies and dataset files matched the approved worktree inputs. Omitted retrieval mode still selects dense, and the answer path retains fixed top five, the 6,500-unit heuristic and 1,024 completion reserve. Git whitespace checks passed. The index remained empty and generated data, model caches and source PDFs remain ignored. |

The historical hosted capture used 28 requests and reported 62,763 tokens including both oracles. It is an archive. This verification made zero hosted generation calls and performed no holdout evaluation.

## Phase 4–6 development comparison

A is dense. B is dense + PostgreSQL `ts_rank` with reciprocal rank fusion. C is dense + BM25 with the same fusion. D adds exact-identifier candidates to C. The original D order appends those additions below the existing union. Unit coverage at candidate depth is distinct from retrieval at rank five and from admission. Hit and MRR use 25 evidence-bearing cases, unit counts use 30 expected units. Strict and collective scores agree on these runs.

| Ranking reference | Candidate units | Hit@5 / @10 | MRR@10 | Units retrieved at 5 | Heuristic admitted | Tokenizer admitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 4 dense baseline / Phase 5 and 6 dense A | 27 | 21/25 · 22/25 | .5963 | 26 | 17 | 26 |
| Phase 5 `ts_rank` only | 27 | 19/25 · 20/25 | .6317 | 23 | 17 | — |
| Phase 5 original B | 28 | 21/25 · 23/25 | .6594 | 25 | 18 | 25 |
| Phase 5.1 BM25 only | 29 | 20/25 · 22/25 | .6987 | 24 | 18 | — |
| Phase 5.1 original C | 29 | 23/25 · 23/25 | .7100 | 28 | 22 | 28 |
| Phase 6 original D | 30 | 23/25 · 23/25 | .7100 | 28 | 22 | 28 |
| Phase 6A MiniLM A | 27 | 20/25 · 21/25 | .7090 | 25 | 22 | — |
| Phase 6A MiniLM B | 28 | 20/25 · 22/25 | .7214 | 25 | 22 | — |
| Phase 6A MiniLM C | 29 | 20/25 · 22/25 | .7214 | 25 | 22 | — |
| Phase 6A MiniLM D | 30 | 20/25 · 22/25 | .7214 | 25 | 22 | — |
| Phase 6A.1 BGE A | 27 | 22/25 · 22/25 | .7867 | 27 | 23 | 27 |
| Phase 6A.1 BGE B | 28 | 23/25 · 23/25 | .7680 | 28 | 22 | 28 |
| Phase 6A.1 BGE C | 29 | 24/25 · 24/25 | .7833 | 29 | 22 | 29 |
| Phase 6A.1 BGE D | 30 | 25/25 · 25/25 | .7967 | 30 | 22 | 30 |

Dense candidate coverage is from the Phase 5 top-20 capture. Phase 4 recorded the production five and evaluation ten. A dash means Phase 6B.1 did not test that ranking. The GPU MiniLM run reproduced the CPU MiniLM evidence metrics and admissions despite one near-tie order difference per pool. The archived same-GPU FP32 median reranking times were 395 ms for MiniLM and 719 ms for BGE, measuring the identical shared pair set. [Phase 4 baseline](phase4-baseline.md) · [Phase 5 checkpoint](phase5-checkpoint-verification.md) · [Phase 5.1 candidate coverage](phase5.1-bm25.md#candidate-coverage-and-first-loss) · [Phase 6A.1 matched GPU comparison](phase6a.1-cross-encoder-comparison.md#matched-gpu-performance)

The exact-identifier experiment supplied the final missing candidate and moved union coverage from 29/30 to 30/30. BGE then placed the two pinned course rows at rank 3 where present. Under the heuristic both rows were excluded by budget. With the experimental estimate both were admitted. Phase 6B.1 recovered 4–9 units per tested order and lost none. It removed 873 budget exclusions across the eight paired conditions. BGE D went from 17/25 to 25/25 at Context Hit, and from 22/30 to 30/30 in pooled admission. These are provisional evidence-admission measurements. Precision and semantic answer quality remain unscored. [Exact identifier experiment](phase5-exact-identifiers.md) · [Paired admission results](phase6b.1-context-admission.md#paired-admission-diagnostics)

## Phase 3 tokenizer figures reconciled

The pinned diagnostic reproduced all 20 historical regular rows. The figures refer to two views of the same replay.

| Phase 3 cohort | Cases | Expected evidence units | Heuristic admitted | Tokenizer admitted | Cases with an admitted unit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Answerable cases | 17 | 20 | 14/20 | 18/20 | 11/17 → 15/17 |
| All regular cases | 20 | 21 | 14/21 | 19/21 | 11/20 → 16/20 |

The additional unit in the full cohort is the complete L02 NSS conflict passage, which is labeled `conflicting-rate`. The other two non-answerable cases contribute no expected unit. L02 still represents a conflict and carries no approved NSS rate. The later 30-case Phase 4–6 development cohort has its own provisional labels and denominators. [Original Phase 3 tokenizer review](../../docs/phase3-answering.md#targeted-review--2026-12-15)

## Outstanding limitations

- **DN03 academic term.** The earlier January–May 2026 attendance notice still ranks first in all eight Phase 6B.1 orders. The tokenizer admits the expected July–November notice at rank 2 or 3 alongside earlier material. The historical Phase 4 answer used the earlier notice for the later-term question. Both notices reaching the prompt leaves term selection and claim support open. [DN03 paired admission](phase6b.1-context-admission.md#paired-admission-diagnostics)
- **DN09 local guard behavior.** Adding FAQ chunks changed the historical-only abstention to no local decision in all four original orders and BGE A. That permits the generation path under the existing guard. Current-cohort applicability, answer correctness and the appropriateness of abstention remain unjudged. [Guard trace](phase6b.1-context-admission.md#paired-admission-diagnostics)
- **Reranker truncation.** BGE clipped 260/933 unique pairs across 20 cases at a 512-token cap, with a longest pair of 699 tokens. The retained-source check found zero newly hidden strict anchors in that cohort. The models also differ in tokenizer and document suffix, so the comparison leaves the effect of clipping on rank and unseen evidence unresolved. The production context builder received full source chunks. [Tokenization comparison](phase6a.1-cross-encoder-comparison.md#tokenization)
- **Context cost and hosted accounting.** BGE D's mean common prompt estimate rose from 2,723 to 4,781 and its admitted-unit yield per 1,000 common units fell from .269 to .209. Common estimated cost rose and yield fell for all eight orders. The largest experimental prompt plus reserve was 6,455 under the 6,500 local cap. The GPT-OSS tokenizer measures local serialized JSON with fixed allowances. Hosted framing, schema accounting, actual token limits and quota impact have yet to be calibrated. [Prompt accounting results](phase6b.1-context-admission.md#results)

## Source references and revision notes

| Area | Functions to review |
| --- | --- |
| Receipt and split boundaries | `load_saved_run` checks the exact dataset, config, row identities and original trace receipts. `read_development` verifies both digests and parses development. `select_cases` enforces the holdout gate. [Saved runs](../../scripts/evaluation/artifacts.py#L26) · [Development reader](../../scripts/evaluation/dataset.py#L125) · [Holdout gate](../../scripts/evaluation/dataset.py#L225) |
| Candidate order and reranking | `prepare_baseline` reconstructs eligible frozen order and checks prior prefixes. `CrossEncoderReranker.encode_pairs` preserves the query and reports clipping. `replay_scores` filters one shared score order to each original pool. `verify_ranked_pairs` checks identity, provenance, rank continuity and ties. [Baseline replay](../../scripts/evaluate_reranking.py#L220) · [Pair encoding](../../scripts/evaluation/reranking.py#L77) · [Pool score replay](../../scripts/evaluate_reranking.py#L187) · [Order verification](../../scripts/compare_cross_encoders.py#L44) |
| Prompt and admission | `build_context` makes whole-chunk trial decisions. `model_input_estimate` counts compact JSON and preserves allowances. `replay_context` scopes the estimator change to the offline call. `compare_admission` pairs the evidence gains and costs. [Production builder](../../apps/api/app/answering/context.py#L70) · [Experimental estimator](../../scripts/evaluation/context_budget.py#L41) · [Paired admission](../../scripts/evaluate_context_budget.py#L162) |
| Answer and judgment | `AnswerService.answer` runs registry checks before generation. `assess_coverage` handles local abstentions and conflicts. `validate_completion` and `resolve_citations` check output structure and source identities. `score_case` measures evidence presence, while `review_case` and `judgment_binding` handle independent answer assessment. [Answer service](../../apps/api/app/answering/service.py#L36) · [Coverage guard](../../apps/api/app/answering/coverage.py#L46) · [Citation validation](../../apps/api/app/answering/validation.py#L28) · [Evidence scoring](../../scripts/evaluation/metrics.py#L55) · [Review scoring](../../scripts/evaluation/review.py#L42) · [Judgment binding](../../scripts/evaluation/artifacts.py#L92) |

The Phase 6 stages isolate three interventions. Phase 6A changes order over fixed candidate sets. Phase 6A.1 changes the scoring model and records equal-input device timing separately from replay. Phase 6B.1 keeps the ranking fixed and changes only how the builder estimates cost. Recall and rank gains therefore distinguish evidence availability from context admission. Citation resolution is a provenance check and leaves claim support to independent judgment. The verification turn changes this report and the two handoff documents. Personal exercises, teach-back and independent semantic review remain open.

## Phase 7 handoff

1. Start with independent review of the 32 archived Phase 4 responses. Keep regular cases and oracles separate, bind reviews to the run and dataset receipts, and record judged and unjudged denominators. Score factual correctness and required-fact completeness alongside claim grounding, citation support and abstention appropriateness. Use S01 multipart completeness as an explicit regression.
2. For claim grounding and citations, map each material claim to a returned citation and its source span. Check that the claim follows from the cited text and respects academic term, programme and cohort. Keep valid citation identity distinct from claim support. Use DN03 as a paired case where valid metadata can still cite the wrong term.
3. For abstention and conflicts, cover missing evidence, scoped ambiguity, stale applicability and contradictory rules. Compare DN09 with historical-only context and with the FAQ added. Check the NSS conflict response for accurate neutral description and traceable support. Record provider failures and output validation failures separately from legitimate abstention.
4. After explicit authorization for a development-only hosted sample, calibrate the two local estimates against provider-reported prompt and completion tokens for identical serialized inputs, recording model, schema, framing, response usage and current quota assumptions. Include short and near-cap prompts, Unicode and longer structured evidence. Compare deltas and observed limit failures before considering an estimator change.

The production defaults remain the comparison controls. Advance beyond this verified checkpoint after developer approval. [Phase 4 semantic review workflow](../datasets/v1/review.md)

## Tests and reproducibility

| Check | Result |
| --- | --- |
| Isolated repository regression | 241 passed, 12 skipped. |
| Local PostgreSQL and cached-model regression | 249 passed, 4 skipped. Hosted generation, two CUDA smokes and the tokenizer-overlay test were disabled in this run. |
| Focused cached CUDA and tokenizer checks | 12 passed, including both real CUDA model smokes and the pinned tokenizer check. |
| Dependencies and Git | Both base and scoped overlay `pip check` runs passed. The existing FastAPI telemetry deprecation warning appeared. `git diff --check` and the index check passed. |

From the repository root, use the existing Phase 3 tokenizer overlay for the replay and a fresh output name. The ignored audit helper independently checks the three saved copies and both historical and experimental receipts. Run the repository tests with the experiment cache excluded from discovery.

```powershell
$phase6PriorPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = ((Get-Location).Path, (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path) -join [IO.Path]::PathSeparator
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.evaluate_context_budget --output data/processed/phase6-checkpoint-mentor-replay.json
Get-FileHash -Algorithm SHA256 -LiteralPath data/processed/phase6-checkpoint-mentor-replay.json
& ./.venv/Scripts/python.exe data/processed/phase6-checkpoint-audit.py --replay data/processed/phase6-checkpoint-mentor-replay.json --output data/processed/phase6-checkpoint-mentor-audit.json
$env:PYTHONPATH = $phase6PriorPythonPath

& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
$env:ASK_IIITDM_LIVE_RERANKER = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed
git diff --check
git status --short --branch
```

For the focused cached checks, combine the existing CUDA and tokenizer overlays in a fresh PowerShell process with `HF_HUB_OFFLINE=1`. The Phase 3 figure reconciliation reran `phase3-budget-review/replay.py` against its original frozen trace and compared its JSON with `results.json`. [Phase 6B.1 local overlays](phase6b.1-context-admission.md#reproduction-and-verification) · [CUDA environment](phase6a.1-cross-encoder-comparison.md#reproduction)

```powershell
$env:PYTHONPATH = ((Resolve-Path data/processed/phase6a1-cuda).Path, (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path) -join [IO.Path]::PathSeparator
$env:HF_HUB_OFFLINE = '1'
$env:ASK_IIITDM_LIVE_CUDA_RERANKER = '1'
$env:ASK_IIITDM_LIVE_CONTEXT_TOKENIZER = '1'
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m pytest -q apps/api/tests/test_cross_encoder_comparison.py apps/api/tests/test_context_budget_experiment.py
```

| Local checkpoint receipt under `data/processed` | SHA-256 |
| --- | --- |
| `phase6-checkpoint-context-replay.json` | `3a6becd3ec638470e236d02230b959f747870af4f63fae7294ce94969556ece3` |
| `phase6-checkpoint-audit.json` | `0363439799d629db194658da6fca0e94fb42380d7c726904b334e1cf6e837fe2` |
| `phase6-checkpoint-inventory.json` | `e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec` |

The captures and `phase6-checkpoint-audit.py` helper are ignored. Historical Phase 4–6 artifacts remain in place. The worktree retains the prior Phase 6 implementation files alongside this verification report and the two updated handoff documents.
