# Phase 6B.1 · Model-aware context admission

**Status · Offline development experiment pending mentor review.** The GPT-OSS estimate admitted every chunk in the saved top-five slices under the same 6,500 numerical cap. It recovered 4–9 additional labeled units per ranking configuration. BGE with exact-identifier augmentation increased admission from 22/30 to 30/30. The larger context cost more on a common tokenizer scale, and DN03 still ranked the earlier academic term first.

## Controlled inputs

The run used the approved Phase 5 checkpoint `6e6696163cfe9b4927fd0299a6dc5d2dde5a86d9` with the Phase 6A and 6A.1 changes already in the worktree. The eight ranking configurations pair original and BGE orders with A (dense), B (dense + `ts_rank`), C (dense + BM25), and D (C plus exact identifiers). The input was the entire recorded candidate order for metrics and only its first five items for context. The fixed strategy, snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9`, source intervals, complete coverage registry and metadata filters were carried through from the pinned Phase 3/4 inputs and Phase 6A artifacts. [Phase 6A.1 inputs and ranking results](phase6a.1-cross-encoder-comparison.md)

The preflight independently reproduced all 20 Phase 3 tokenizer diagnostic rows, with the historical 14→19 admitted units across those 20 cases. The experiment verified 44 archived files and their receipt index, including both Phase 6A.1 GPU captures, the four original and BGE ranking sets, and the earlier Phase 4 and 5 captures. Phase 6A.1 checkpoint, runtime configuration identity, candidate provenance and stable raw-score order were checked without running either reranker. It replayed all 120 historical CPU MiniLM rows for receipt verification and matched the exact heuristic admissions, exclusions, estimates and evidence scores of all 240 original/BGE context rows before loading the tokenizer. [Phase 3 tokenizer diagnostic](../../docs/phase3-answering.md#targeted-review--2026-12-15)

The cohort has 30 development cases, including 25 with expected evidence and 30 expected units. The holdout remains isolated. All 50 labels stay provisional. Source evidence labels were applied after selection and were unavailable to the admission function. Precision and semantic answer quality remain unscored. The experiment made zero hosted calls and ran no answer generator.

## Estimators and cost accounting

The production estimator charges one unit per two serialized ASCII characters, rounded up, and one unit per non-ASCII UTF-8 byte. The Phase 3 alternative uses `tiktoken==0.12.0`, `encoding_for_model("gpt-oss-20b")` and the `o200k_harmony` encoding with `encode_ordinary`. Both count the same compact JSON of messages and response schema, including system instructions, question, filters, complete registry, citation IDs, full evidence text and its serialized metadata. Both add half the question's UTF-8 byte length rounded up, a 512-unit framing allowance and the 1,024 completion reserve when testing the 6,500 cap. The tokenizer vocabulary SHA-256 is `446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d`. The runner uses the existing Phase 3 local package and cache and blocks network fallback.

The unchanged production builder walks the fixed prefix in rank order, measures a trial with the complete candidate, and skips a chunk when that trial would exceed the budget. The same builder retains its pre-existing exact-repeat guard. The experiment adds no filtering, deduplication rule, compression, or ranking step. The local coverage guard receives the actual admitted objects and the same registry. Its decisions and qualifications are recorded because the larger set of sources can change an outcome even with the same rule implementation.

Prompt estimates in the results exclude the completion reserve and include both allowances. The **decision estimate** is measured in each method's own units. The **common estimate** uses the pinned tokenizer for both final prompts. Admission per 1,000 common prompt units is the number of admitted labeled units divided by that common prompt cost summed over all 30 requests, multiplied by 1,000. These local estimates do not establish hosted formatter, response schema, rate-limit or billing counts.

## Results

Candidate coverage and rank metrics apply to both estimation modes in each row. Hit and Context Hit counts use 25 cases. Candidate coverage, retrieved and admitted units use 30 expected units. Strict and collective matching agreed in every condition. Macro Context Recall averages per-case evidence fractions across the 25 evidence-bearing cases.

| Order | Pool | Candidate coverage | Hit@5 | Hit@10 | MRR@10 | Retrieved at 5 | Admitted H→T | Context Hit H→T | Macro Context Recall H→T |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | A | 27/30 | 21/25 | 22/25 | .5963 | 26 | 17→26 | 13→21 | 52%→84% |
| Original | B | 28/30 | 21/25 | 23/25 | .6594 | 25 | 18→25 | 15→21 | 60%→84% |
| Original | C | 29/30 | 23/25 | 23/25 | .7100 | 28 | 22→28 | 17→23 | 68%→92% |
| Original | D | 30/30 | 23/25 | 23/25 | .7100 | 28 | 22→28 | 17→23 | 68%→92% |
| BGE | A | 27/30 | 22/25 | 22/25 | .7867 | 27 | 23→27 | 18→22 | 72%→88% |
| BGE | B | 28/30 | 23/25 | 23/25 | .7680 | 28 | 22→28 | 17→23 | 68%→92% |
| BGE | C | 29/30 | 24/25 | 24/25 | .7833 | 29 | 22→29 | 17→24 | 68%→96% |
| BGE | D | 30/30 | 25/25 | 25/25 | .7967 | 30 | 22→30 | 17→25 | 68%→100% |

H denotes production heuristic and T denotes tokenizer estimate. Each condition measured all 30 cases with no retrieval or replay failures. The ranking verification compared full chunk IDs and metadata before replay, then checked each case's rank-based scores after both selections.

| Order and pool | Chunks admitted H→T | Budget exclusions H→T | Mean decision estimate H→T | Mean common estimate H→T | Units per 1,000 common prompt units H→T |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original A | 38→144 | 106→0 | 5,154→4,652 | 2,749→4,652 | .206→.186 |
| Original B | 33→144 | 111→0 | 5,120→4,827 | 2,727→4,827 | .220→.173 |
| Original C | 36→144 | 108→0 | 5,135→4,762 | 2,739→4,762 | .268→.196 |
| Original D | 36→144 | 108→0 | 5,135→4,762 | 2,739→4,762 | .268→.196 |
| BGE A | 34→144 | 110→0 | 5,085→4,766 | 2,723→4,766 | .282→.189 |
| BGE B | 34→144 | 110→0 | 5,132→4,792 | 2,738→4,792 | .268→.195 |
| BGE C | 34→144 | 110→0 | 5,103→4,778 | 2,723→4,778 | .269→.202 |
| BGE D | 34→144 | 110→0 | 5,103→4,781 | 2,723→4,781 | .269→.209 |

Across the eight conditions, the heuristic excluded 873 of 1,152 candidate uses at context depth. The tokenizer admitted all 1,152 uses. The largest tokenizer prompt estimate was 5,431, or 6,455 including completion, leaving 45 units under the numerical cap. Estimated cost on the common scale rose in every condition and evidence per 1,000 common units fell. The gain was absolute evidence coverage with more context.

## Paired admission diagnostics

Every condition retained all its heuristic-admitted units and chunks. Double counts indicate two separate expected evidence units in the same case. The artifact also records exact per-case unit and chunk ID changes, guard results, and each trial's size and exclusion.

| Order and pool | Gained / lost units | Development cases with admission gains |
| --- | ---: | --- |
| Original A | 9 / 0 | DS04, DE03, DP01, DP03, DL02, DN01, DN03, DN05 (two) |
| Original B | 7 / 0 | DS01, DP01, DP03, DN02, DN03, DN05 (two) |
| Original C | 6 / 0 | DS01, DE02, DP01, DP03, DN02, DN03 |
| Original D | 6 / 0 | DS01, DE02, DP01, DP03, DN02, DN03 |
| BGE A | 4 / 0 | DS01, DP01, DP03, DN03 |
| BGE B | 6 / 0 | DS01, DE02, DP01, DP03, DN02, DN03 |
| BGE C | 7 / 0 | DS01, DE01, DE02, DP01, DP03, DN02, DN03 |
| BGE D | 8 / 0 | DS01, DE01, DE02, DP01, DP03, DN02, DN03, DN04 |

The table gives the first strict evidence rank in each A/B/C/D order. A dash means the evidence unit is absent from the full candidate pool. Trial estimates include completion and the chunks already accepted by each estimator at that rank.

| Case and expected evidence | Original A/B/C/D ranks | BGE A/B/C/D ranks | BGE D trial H→T | Paired admission finding |
| --- | --- | --- | ---: | --- |
| DE01 · Compiler Design `25CS3001` | — / — / 29 / 29 | — / — / 3 / 3 | 6,778→5,019 | Gained in BGE C and D. Original C and D still missed the context prefix. |
| DN04 · Reinforcement Learning `25CS3005` | — / — / — / 35 | — / — / — / 3 | 7,015→4,935 | Gained in BGE D. Exact augmentation supplied the row, and reranking had brought it into the prefix. |
| DE02 · Engineering Physics row | 1 / 7 / 2 / 2 | 1 / 2 / 2 / 2 | 7,098→4,377 | Gained in original C/D and BGE B/C/D. Both A orders kept the row; original B missed rank five. |
| DN03 · July–November 2026 attendance notice | 3 / 3 / 2 / 2 | 2 / 2 / 2 / 2 | 7,207→4,207 | Gained in all eight. January–May 2026 still ranked first. |
| DS01 · External-transfer FAQ passage | 8 / 4 / 3 / 3 | 3 / 3 / 3 / 3 | 7,511→4,901 | Gained in all except original A, where it remained below the top five. |
| DP01 · Minimum degree credits | 4 / 3 / 3 / 3 | 3 / 3 / 3 / 3 | 7,492→4,956 | Gained in all eight. |
| DP03 · Engineering Thermodynamics row | 3 / 3 / 3 / 3 | 2 / 3 / 3 / 3 | 7,022→4,852 | Gained in all eight. |
| DN02 · Handbook dance club | — / 5 / 2 / 2 | — / 5 / 4 / 4 | 6,944→5,520 | Gained in all hybrid orders. Both dense orders lacked the labeled unit. |

In DN03, BGE D admitted only the January–May notice under the heuristic. The tokenizer kept that notice first and also admitted the expected July–November notice at rank 2. Other lower-ranked material includes an August–December calendar. The earlier term still leads the prompt across all eight orders. The observation establishes availability of the correct evidence. Which notice an answer would use remains unresolved.

The local coverage guard retained its NSS conflict status throughout. In original A, admitting the full DL02 passage let the existing guard attach a citation to its conflict decision. In DN09, admitting additional FAQ chunks moved the local result from historical-only abstention to no local decision in the four original orders and BGE A. That path remains unverified for current-cohort answer quality. It is a concrete reason to keep the estimator experimental.

## Mentor review excerpts

`model_input_estimate` counts the same request payload as the heuristic. [Estimator and offline loader](../../scripts/evaluation/context_budget.py#L18)

```python
serialized = context._json({"messages": messages, "schema": context.RESPONSE_SCHEMA})
question_reserve = (len(question.encode("utf-8")) + 1) // 2
return len(encoding.encode_ordinary(serialized)) + question_reserve + context.FRAMING_RESERVE
```

`replay_context` substitutes the estimator for one synchronous offline call and restores it at scope exit. The production builder still owns every selection decision. [Offline replay](../../scripts/evaluation/context_budget.py#L54) · [Production builder and scope serialization](../../apps/api/app/answering/context.py#L70)

```python
with patch.object(context, "estimate_input", record):
    result = context.build_context(request, retrieval, budget, completion)
```

`verify_heuristic` compares the full admitted source records, exclusions, numerical input estimate and evidence score to the receipt-verified archive. `score_admission` runs after selection. `compare_admission` records paired evidence and chunk deltas and expresses prompt cost in the same tokenizer units for both methods. [Baseline verification](../../scripts/evaluate_context_budget.py#L109) · [Paired diagnostics](../../scripts/evaluate_context_budget.py#L162)

## Reproduction and verification

Run from the repository root with the same Phase 3 tokenizer files and Phase 4–6A.1 captures. The base environment stays intact. Use fresh output names for each invocation.

```powershell
$contextPriorPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.evaluate_context_budget --output data/processed/phase6b1-mentor-replay.json
Get-FileHash -Algorithm SHA256 -LiteralPath data/processed/phase6b1-mentor-replay.json

$env:ASK_IIITDM_LIVE_CONTEXT_TOKENIZER = '1'
& ./.venv/Scripts/python.exe -m pytest -q apps/api/tests/test_context_budget_experiment.py
$env:ASK_IIITDM_LIVE_CONTEXT_TOKENIZER = '0'
$env:PYTHONPATH = $contextPriorPythonPath
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed

$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
$env:ASK_IIITDM_LIVE_RERANKER = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed
git diff --check
```

The primary capture `data/processed/phase6b1-context-budget.json` and the separately generated `phase6b1-context-budget-replay.json` were byte-identical at SHA-256 `3a6becd3ec638470e236d02230b959f747870af4f63fae7294ce94969556ece3`. Both are ignored by Git. Inspect `conditions.bge_D.modes.tokenizer.P4-DN03` for the full attendance example and `conditions.bge_D.paired.per_case` for all BGE D paired deltas. The artifact carries the full historical receipt identities and the experimental source hashes.

| Verification | Result |
| --- | --- |
| Corpus and local PostgreSQL | All 34 frozen hashes matched. A read-only transaction verified the active snapshot and frozen source provenance for 905 fixed and 1,417 structured chunks with 2,322 cached 384-dimensional vectors. |
| Dependency check | No broken requirements. |
| Full isolated suite | 241 passed, 12 skipped. |
| Full local integration suite | 249 passed, 4 skipped. The hosted opt-in test, two CUDA tests and the separate tokenizer-overlay test were skipped in this suite. |
| Focused suite with cached tokenizer | 6 passed, including the pinned encoding check. |
| Artifact and Git checks | Independent audit checked all 240 paired contexts for source identity, order, cap compliance and unchanged rank scores. `git diff --check` passed and the index is empty. |

The initial unrestricted pytest discovery collected third-party tests in the ignored Phase 6A.1 CUDA wheel directory. The passing regression commands exclude that processed-data tree and discover the full repository suite. The existing FastAPI telemetry deprecation warning appeared. [Focused experiment tests](../../apps/api/tests/test_context_budget_experiment.py)

Keep the tokenizer-based variant available for mentor review as an offline admission result. Its fuller contexts improved the provisional evidence scores but cost more per admitted unit and still carried competing terms. The production heuristic and dense default remain in use. Independent label and semantic review remain open.
