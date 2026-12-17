# Phase 4 evaluation baseline

**Phase 4 engineering checkpoint approved for continued development.** Phase 4 began on a clean `main` at approved Phase 3 commit `0978ede8c814a9617dd76eb209b0d7016bdc1c30`. All 34 pinned hashes matched. The 24 PDFs still cover 492 usable physical pages, and the snapshot contains 905 fixed and 1,417 structured chunks. Phase 1 stays frozen for limited development. The Phase 2 and Phase 3 diagnostics and the production code for retrieval, context, prompting, generation and coverage were preserved. The Phase 3 local integration suite had 169 passes. [Project state](../../docs/PROJECT_STATE.md) · [Phase 3 baseline](phase3-baseline.md)

## Dataset

Version `1.0.0-provisional` has 50 questions from 19 official documents across curricula, ordinances, circulars, calendars, a FAQ and a handbook. Development contains the 20 earlier questions with separate scoped labels plus 10 new questions. Holdout contains 20 newly authored questions. Authoring used frozen official source passages, reviewed transcriptions and coverage decisions, and preceded retrieval or generation measurements. This run validated source hashes and offsets and spot-checked representative original PDF pages. All 50 labels remain provisional pending independent human approval.

| Category | Development | Holdout | Total |
| --- | ---: | ---: | ---: |
| Direct factual | 6 | 4 | 10 |
| Semantic paraphrase | 5 | 3 | 8 |
| Exact code or regulation | 5 | 3 | 8 |
| Programme or cohort | 4 | 2 | 6 |
| Multi-page or multipart | 4 | 4 | 8 |
| Missing, conflicting or ambiguous evidence | 6 | 4 | 10 |
| **Total** | **30** | **20** | **50** |

The label set records 61 required facts, 50 evidence units and 55 exact anchor spans including alternatives. The B.Tech degree minimum case includes a separately anchored programme-by-programme list from the same FAQ. Only 25 development cases have positive expected evidence units. That includes the historical NSS conflict, whose two source statements are graded as a complete unit. The other five development cases document withheld gaps. Questions with related targets stay in one split. The automated audit found zero duplicate or cross-split leakage flags under its checks. Independent semantic leakage review remains open. No holdout case was executed. [Dataset manifest](../datasets/v1/manifest.json) · [Review worksheet](../datasets/v1/review.md)

## Pinned execution

The manifest is tied to the frozen corpus snapshot and BGE-small embedding configuration. The baseline queries the exact cosine retriever at the production fixed top-k of 5. A second same-snapshot query at k=10 supplies rank metrics and must reproduce the production prefix. Whole-chunk admission uses the original 6,500-unit estimator and 1,024-token completion reserve. The manifest pins the context source, normalized prompt and response schema hashes, Groq `openai/gpt-oss-20b`, low reasoning and requested temperature 0. The hosted SDK is Groq 1.7.0. Run manifest SHA-256 is `68b4663667047b6878af2ebb4c8c3a33730a586ed9bb5c1e532a803027ef2354`. [Run configuration](../configs/phase3-baseline.json)

Strict matching requires a complete alternative anchor set in one chunk. Collective matching pools overlapping or adjacent source intervals across chunks and requires complete coverage of an alternative. A page match alone is insufficient. Both count each evidence unit once regardless of duplicate source coverage. Precision counts judged-relevant, judged-irrelevant and unjudged ranked rows. Hit@K is the per-case indicator of at least one expected unit. Recall@K is the case-level fraction of expected units recovered, macro-averaged over cases with expected units. MRR@10 uses the first prefix with an expected unit. Context loss compares admitted evidence with production top five and remains separate from retrieval misses.

## Measured development retrieval and context

The offline run completed all 30 development cases and two oracle contexts. Strict and collective scores agree on this run. The separate synthetic tests exercise examples where they diverge.

| Rank cutoff | Evidence hit | Mean per-case recall |
| --- | ---: | ---: |
| @1 | 12/25 · 48% | 48% |
| @3 | 17/25 · 68% | 68% |
| @5 | 21/25 · 84% | 84% |
| @10 | 22/25 · 88% | 88% |

**MRR@10 was 0.5963** over 25 cases. Production top five recovered **26/30 units** and admission retained **17/30**. Four units were missing at retrieval and nine were lost at admission. Context hit was **13/25** and mean per-case recall was **52%**. Across all 30 cases, 144 chunks were retrieved, 38 admitted and 106 excluded for budget. Mean estimated input was 5,153.87 units. Median production retrieval time was 388.44 ms on this run, including local query embedding and excluding the expanded-rank query. Independent relevance coverage was **0/144 production retrieved chunks** and **0/38 admitted chunks**, so precision is unscored.

| Category | Cases with units / cases | Hit@5 | MRR@10 | Context hit | Units admitted / expected |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 6/6 | 5/6 | 0.7222 | 4/6 | 4/6 |
| Paraphrase | 5/5 | 4/5 | 0.5317 | 2/5 | 2/5 |
| Exact term | 5/5 | 3/5 | 0.3167 | 1/5 | 1/6 |
| Programme | 4/4 | 4/4 | 0.6458 | 2/4 | 2/4 |
| Multi-page or multipart | 4/4 | 4/4 | 0.8750 | 4/4 | 8/8 |
| Limitations | 1/6 | 1/1 | 0.2500 | 0/1 | 0/1 |

- E01's Compiler Design row had no hit through rank 10. The S01 external credit-transfer passage first appeared at rank 8, outside production top five. The new handbook dance-club and CSE (AI) course-code cases also missed through rank 10.
- S04, E03, P01 and P03 reproduced the original budget losses. The NSS conflict continuation, the Jan–May calendar enrollment date, the on-duty paperwork and both committee-meeting facts also reached top five and were excluded during admission.
- Both independently source-anchored oracle contexts admitted their expected unit. D01 uses physical page 1 of the scanned July–November 2025 circular, which says closure after 29 July 2025. E01 uses the Compiler Design row on physical page 3 of the CSE 2025 curriculum. The two frozen source pages were rendered and checked. Oracle ordering is synthetic and its distance values are placeholders. The oracle is kept out of ordinary rank and context aggregates.

The raw offline trace is in ignored `data/processed/phase4-v1-development-offline.json`. It records ranked chunk provenance, admitted text and evidence IDs, exclusions and per-fact loss stage. A second offline run reproduced the ranked IDs, admitted IDs, exclusions, estimator results and evidence metrics across all 32 cases, including both oracles.

## Hosted generation and independent review

The signed-in Groq console confirmed the Free plan at 10 requests per minute, 100 per day, 8,000 tokens per minute and 200,000 per day for GPT-OSS 20B. The run uses a sequential 62-second rolling window capped at eight attempted calls and 7,500 reserved units, with a run allocation of 40 attempted requests and 120,000 token units. Each retry reserves a separate attempt. The harness saves completed cases after each response and tracks blocked cases. [Groq organization limits](https://console.groq.com/settings/limits) · [Public rate-limit documentation](https://console.groq.com/docs/rate-limits)

All **30 development cases and both oracle cases completed**. Ranked evidence, exclusions and unit scores matched the offline run. Four responses were decided locally, and 28 hosted requests consumed **62,763 reported tokens** including both oracle cases. There were zero retries, provider errors, response-validation errors and blocked cases. Median generation time was **910.42 ms** over the 28 provider calls, excluding pacing before a request. All **17 citation references** resolved to the exact admitted metadata, including both oracle references. No independent relevance or answer judgments were supplied.

| Category | Answered / cases | Insufficient evidence | Conflict | Reported tokens |
| --- | ---: | ---: | ---: | ---: |
| Direct | 4/6 | 2 | 0 | 13,268 |
| Paraphrase | 4/5 | 1 | 0 | 11,005 |
| Exact term | 1/5 | 4 | 0 | 11,404 |
| Programme | 2/4 | 2 | 0 | 8,994 |
| Multi-page or multipart | 4/4 | 0 | 0 | 9,114 |
| Limitations | 0/6 | 5 | 1 | 4,403 |
| **Development** | **15/30** | **14** | **1** | **58,188** |
| Oracle | 2/2 | 0 | 0 | 4,575 |

Both hosted oracle pairs completed. D01 produced the source-checked date with ordinary and oracle context. E01 abstained with ordinary retrieval and returned Compiler Design when the oracle chunk supplied the missing row on physical page 3. The fresh S01 response again covered NPTEL and omitted partner institutions. Its citation resolved to the NPTEL discussion. These source checks cover individual examples.

DN03 returned the Form E7 procedure while citing the Jan–May 2026 notice for the question scoped to Jul–Nov 2026. The citation resolved and the date scope was mismatched. L02 returned the registry-based conflict status without choosing a rate after the complete conflict passage was excluded. The run's semantic scores remain pending until an independent reviewer checks factual correctness, completeness of required facts, faithfulness to admitted evidence, citation support and abstention. The rubric keeps provider failures and response-validation failures separate from abstentions. [Original Phase 3 observations](phase3-baseline.md) · [Semantic review and proposed judge calibration](../datasets/v1/review.md)

The ignored hosted trace is `data/processed/phase4-v1-development-hosted.json` with SHA-256 `8542cfcd808133cfabd25b2f6ee64063e6aad9023012b00961fc437892c27e35`. Review workload includes 50 provisional labels, 30 regular responses and two oracle responses. Precision judgments require a further pool review.

## Reproduce and review

```powershell
& ./.venv/Scripts/python.exe -m scripts.evaluate validate
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.evaluate run --output data/processed/phase4-offline-rerun.json
& ./.venv/Scripts/python.exe -m scripts.evaluate compare --reference data/processed/phase4-v1-development-offline.json --candidate data/processed/phase4-offline-rerun.json --output data/processed/phase4-paired-rerun.json
```

Use the existing PostgreSQL/pgvector service and cached BGE model. Confirm the Groq Free plan and remaining quota before an authorized hosted run, set the existing `GROQ_FREE_TIER_CONFIRMED` attestation in the shell, and add `--mode hosted --request-budget 40 --token-budget 120000` with a fresh output path. If a run stops before all cases finish, use repeated `--case` flags to target the unfinished development cases in a fresh run. This path preserves completed results. Baseline reproduction needs the original corpus and model cache. A later controlled comparison can pin a separate configuration and use the same dataset and review contract.

| Implementation | Role |
| --- | --- |
| [Dataset validation](../../scripts/evaluation/dataset.py) | Load pinned splits, check leakage and validate source spans, scope and filters against the freeze. |
| [Evidence metrics](../../scripts/evaluation/metrics.py) | Check full span coverage, score ranks and context and retain precision denominators with unjudged rows. |
| [Run and quota control](../../scripts/evaluation/run.py) | Collect two rankings and a production trace, choose source-driven oracle chunks and pace hosted attempts. |
| [Review](../../scripts/evaluation/review.py) | Check trusted citation identity, apply human judgments and report unscored dimensions and failure classes. |
| [Saved run contracts](../../scripts/evaluation/artifacts.py) | Validate corpus, dataset and configuration metadata, confirm the trace receipt and bind review judgments to the captured run. |
| [CLI](../../scripts/evaluate.py) · [Deterministic tests](../../apps/api/tests/test_evaluation.py) | Run verification, write traces and worksheets, enforce the final holdout gate and check contracts with synthetic fixtures. |

## Final review corrections · 2026-12-17

The evaluator checks baseline-critical working files against the Git blobs at the configured production commit. This includes answering and retrieval, settings, schema and dependency inputs. The reserved baseline name requires the exact approved configuration hash. The report identifies the original captured run by its separate trace hash and marks future configurations as experiments. A subset replay can use the baseline configuration but has a different cohort. [Pinned run configuration](../configs/phase3-baseline.json) · [Trace receipt](phase4-reference.json)

Paired comparisons require the same dataset split and exact regular case IDs. Each side reports retrieval failures, pending cases, measured cases and positive-label denominators. Paired deltas use jointly measured cases eligible for the metric, with unmatched case IDs and reasons shown. The corrected offline run measured **30/30** regular cases on each side, with **zero retrieval failures**, **25** positive-label pairs and **zero** paired Hit@5 delta. The corrected ranking and admission decisions matched all 32 original offline records, including both oracle contexts.

Per-case evaluation elapsed time includes the evaluator's extra ranking query, evidence scoring and quota waits. The expanded query has its own timer. Generation latency is the SDK/adapter measurement recorded by the production trace and can include retry wait. The production end-to-end estimate adds measured production retrieval to the answer replay after removing cached lookup time and evaluator quota waits. This is a reconstructed latency. The preserved hosted trace lacks an independently measured production end-to-end value. Its 910.42 ms result refers to median generation latency.

The original hosted trace and a read-only ignored local copy matched the pinned receipt. Worksheet export and scoring check the exact run hash, split, dataset version and split hash, and configuration hash. The two prepared worksheets have 30 development labels and 32 captured answers. Zero independent judgments have been submitted. Review counts separate submission from assessment, and expose unjudged claims and citation associations. [Review commands and rubric](../datasets/v1/review.md)

Before the review corrections, the original Phase 4 run passed **179 isolated tests** and **182 tests with local integrations**. After the corrections, the final isolated suite passed **189 tests** with four opt-in skips. Local PostgreSQL and cached BGE verification passed **192 tests** with the hosted test skipped. All 34 frozen hashes, dependency consistency and Git whitespace checks passed. The suite retained the existing OpenTelemetry warning. Verification used zero new hosted calls.

## Acceptance and open work

| # | Criterion | Result | Evidence |
| ---: | --- | --- | --- |
| 1 | Frozen corpus and production RAG | PASS | All 34 hashes matched. The Git comparison against Phase 3 found zero differences in production and the original diagnostics. |
| 2 | Dataset and category targets | PASS | 50 questions with the requested category distribution and split counts. |
| 3 | Evidence and answerability labels | PASS | All anchors and source scopes validated. Human semantic approval remains pending for all 50 provisional labels. |
| 4 | Split isolation | PASS | Zero automated leakage flags and explicit holdout gate exercised. The holdout was never run. |
| 5 | Rank metrics | PASS | Synthetic tests check hit, recall, precision denominators, MRR and competing anchor variants. |
| 6 | Context loss | PASS | Synthetic loss tests and nine measured admission losses, including the four Phase 3 regressions. |
| 7 | Review rubric | PASS | Explicit human correctness, fact completeness, claim faithfulness and claim-to-citation judgments. Independent scoring remains pending. |
| 8 | Abstention and failures | PASS | Deterministic cases and provider and validation failures have distinct outcome and test coverage. |
| 9 | Reproducible development baseline | PASS | An offline replay reproduced all 32 rank and admission records and evidence scores on the same manifest. |
| 10 | Hosted and oracle evidence | PASS | All 32 outcomes were saved, including two oracle completions. The run used 28 provider calls and 62,763 reported tokens. Human judgments are still pending. |
| 11 | Regression tests | PASS | The original run passed 179 isolated tests and 182 with local integrations. The final corrected run passed 189 isolated tests with four skips and 192 with local integrations and the separate Groq test skipped. The existing OpenTelemetry warning remained. `pip check` passed. |
| 12 | Reports and pinned configurations | PASS | Versioned dataset and run identities, local stage-level traces and report denominators support controlled comparisons. |

Golden label approval, pool relevance judgments, complete semantic answer review and final holdout evaluation remain open. Controlled comparisons for later phases include full-text and hybrid search, reranking, chunking, top-k, model and provider changes, prompt changes, generation controls and calibration of the context estimator. Retain Phase 3's exact baseline and the original diagnostics for those comparisons.
