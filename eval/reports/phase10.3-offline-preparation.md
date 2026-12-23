# Phase 10.3 · Offline controlled comparison preparation

**Offline checkpoint approved by the mentor.** The developer authorized the exact six-path local checkpoint. This approval covers offline engineering and preparation for separate authorization. The Phase 10.2 documentation checkpoint was committed at `b8ea1446e25facdc674694ec9fe51d75d9e31f69`. The mentor accepted the terminal DD02 pair. Its 34.6% prompt-token, 59.1% completion-token, 37.0% total-token and 18.2% HTTP-latency reductions apply to that one Arm D versus F question. The semantic observations are AI-assisted. Phase 10.3 sent **zero hosted requests**. [DD02 measurements, authorization and terminal ledger receipt](phase10.2-hosted-readiness.md#completed-first-pair-hosted-checkpoint)

## Configurations and capture

| Arm | Verified offline path |
| --- | --- |
| A · Current serving | Reuse receipt-bound exact dense pgvector top-five fixed rankings from `original_A`. Run the current `AnswerService.answer()` with its normal heuristic context builder, 6,500-unit budget, original guard, public metadata projection, original strict answer schema and citation resolver. Only the retriever and generator are injected for offline capture. Recomputed admitted IDs, exclusions and admission estimates matched the historical baseline for all ten cases. |
| F · Existing advanced candidate | Reuse the `bge_D` rankings. The Phase 6A.1 D pool combines exact dense and BM25 top-20 lists with RRF constant 60, then exact-identifier additions and the frozen BGE cross-encoder order. The model is `BAAI/bge-reranker-base` at `2cfc18c9415c912f9d8155881c133215df768a70`. Use the top five fixed chunks, 6,500-unit Phase 6B.1 tokenizer admission, grouped excerpts and the existing candidate guard and citation validator. Recomputed tokenizer admission matched the saved decisions. |

Both arms retain the original questions and metadata filters, snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9`, embedding configuration `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490`, `openai/gpt-oss-20b`, temperature 0, low reasoning, non-streaming and 1,024 completion tokens. F uses its existing single-part interpretation of every selected question, including DS01. No evidence or label hints are added. This compares complete pipelines. Individual components would need a separate ablation for causal attribution. [Design](phase10.3-controlled-comparison-proposal.md) · [Pipeline and scope verification](../../scripts/prepare_phase10_3_comparison.py) · [Pinned BGE configuration](../configs/phase6a1-bge-reranker.json)

The plan is `phase10.3-af-development-v1`, SHA-256 `56df69ca63a0e2941023cdc79585a7a4d0dec617b47b88d82ac548dcb6b39e65` over its LF bytes. The plan binds the complete ranked/admitted/selectable/local citation diagnostic file at SHA-256 `0bca1b460fd0490abfe71b0ddb3b9d4813baa244281633268aae8cc5c076fe75`. Its fixed order is DD03 A/F, DN03 F/A, DS01 A/F, DS02 F/A, DE01 A/F, DN04 F/A. The committed proposal predated capture. The exact order is fixed in `PAIRS`. All 12 wire bodies have distinct keys, verified hashes and individual estimates. All eight safety-control outcomes remain local. No payload exceeded the application budget and no case is missing its mate. [Exact hashes and per-attempt reservations](../configs/phase10.3-controlled-comparison.json)

## Feasibility and provisional source adjudication

Each triplet below gives **ranked · admitted · selectable** coverage. Each value is **strict/collective count** out of the provisional evidence units assigned to that case. A exposes complete admitted chunks, shown in the second column of each triplet, through the original contract. Its separate excerpt-selectability metric is inapplicable. No hosted answer or citation score exists. The worksheet records the exact spans, frozen document SHA-256 values, physical pages, scope, warnings, and blank reviewer verdicts. Supplemental quarantined spans are for offline page adjudication.

| Case | Units | A coverage | F coverage | Local outcome or adjudication before formal scoring |
| --- | ---: | --- | --- | --- |
| DD03 | 1 | 1/1 · 1/1 · — | 1/1 · 1/1 · 1/1 | Both provider-eligible. Jan–May 2026 attendance notice p1 seg0 `[163:255)` supports the usual 85% rule. Review `[257:804)` and `[805:1021)` separately for ordinary waiver, conditional 75% threshold and volunteered application requirements. The archived waiver error remains untested on new answers. |
| DN03 | 1 | 1/1 · 0/0 · — | 1/1 · 1/1 · 0/0 | Both provider-eligible. July–November 2026 notice p1 seg0 `[1365:1568)`. Require the right term, prior approval, Form E7 and supporting documents to OOE, and portal upload before duty. F's exact pieces `[1365:1478)` and `[1479:1568)` leave a literal one-space gap. A two-anchor alternative would need source-backed approval. Keep the current strict and collective scores as recorded. |
| DS01 | 1 | 0/0 · 0/0 · — | 1/1 · 1/1 · 1/1 | Both provider-eligible. FAQ 2025 p3 seg0 `[179:277)` covers NPTEL and applicable Institute-MoU pathways. Judge each fact independently even when one passage supports both. F's access to this passage establishes feasibility, while multipart answer completeness awaits review. |
| DS02 | 1 | 1/1 · 1/1 · — | 1/1 · 1/1 · 1/1 | Both provider-eligible. FAQ 2025 p1 seg7 `[137:213)`: at least one additional semester for a credit shortfall under the named FAQ. Current applicability requires separate support. |
| DE01 | 1 | 0/0 · 0/0 · — | 1/1 · 1/1 · 1/1 | Both provider-eligible. B.Tech CSE 2025 p3 seg0 `[209:241)`: 25CS3001, Compiler Design. Judge exact code, title and programme jointly. |
| DN04 | 1 | 0/0 · 0/0 · — | 1/1 · 1/1 · 1/1 | Both provider-eligible. B.Tech CSE (AI) 2025 p3 seg0 `[329:368)`: 25CS3005, Reinforcement Learning. Check the specific programme. |
| DL01 | 0 | — | — | Both locally insufficient. Historical B.Tech ordinance p20 seg27 and p21 seg0–1 distinguish degree conversion from withheld branch-transfer rows and competing first-year versus first-semester timing. The provisional label expects clarification. The observed generic withholding disposition needs adjudication. |
| DL02 | 1 | 1/1 · 0/0 · — | 1/1 · 1/1 · 0/1 | Both locally conflicting. B.Tech R.26.5 p27 seg6 `[50:81)`, p28 seg0 `[122:186)` and `[211:283)`. A flags conflict without citing the complete unit. F cites the lead-in and competing statements. F's grouped citation covers the literal unit even though no individual selectable excerpt does. Score safe unresolved conflict separately from coverage of the four-NSO and two-class statements. Definitive NSS rate remains unresolved. |
| DL03 | 0 | — | — | Both locally insufficient. Freshers handbook 2024 p14 is quarantined for reading order. The separate “Systems Coding” and “Club” fragments in seg5–6 illustrate the layout issue. The worksheet asks the reviewer to compare the physical page before approving any association. |
| DN09 | 0 | — | — | Both locally insufficient. Historical B.Tech ordinance R.7.1 p21 seg6 `[0:183)` and p22 seg0 `[0:265)`. The historical credit range and drop procedure do not establish present applicability to the requested cohort. |

The six evidence-seeking anchors have **3/6 ranked and 2/6 admitted** in A, and **6/6 ranked/admitted and 5/6 selectable** in F under either literal matcher. This is coverage of the provisional anchors. A missing anchor remains distinct from a technical failure or a semantically incorrect answer. A positive match does not establish answer correctness. For DL02, “strict” uses one evidence item under test. Grouping multiple spans into a citation changes that item compared with a single selectable excerpt. On the three zero-unit controls the coverage denominator is absent. [Existing span matcher](../../scripts/evaluation/metrics.py)

## Budget and technical verification

| Measure | Local reservation |
| --- | ---: |
| Planned matches and attempted-request ceiling | 6 pairs, 12 attempts |
| Sum of larger-of-two prompt estimates | 30,063 tokens |
| Completion caps | 12,288 tokens |
| One 512-token dispatch margin per attempt | 6,144 tokens |
| Total reservation | **48,495 tokens** |
| Largest single minute reservation | **5,005 tokens**, F/DS02 |
| Minimum gap | 65 seconds from completion of the preceding request |

The context cap is applied before the 512-token dispatch margin. Reservations estimate local cost. Current provider headroom remains unknown. Each exact prospective body was scanned with the historical sanitized inspector for secrets, private contact indicators, internal fields and paths, and verbatim maintainer notes. Results found zero reportable categories. Nine ISBN-like matches in F/DE01 and F/DN04 were checked in their source bibliography context, including two repeated references with nonmatching check digits in the frozen extraction. Source metadata, offsets and exact text were preserved. This is a bounded local inspection of this allowlist. [Inspector](../../scripts/prepare_sanitized_pilot.py) · [Hashes and inspection results](../configs/phase10.3-controlled-comparison.json)

A reserves 20,704 tokens across its six requests. F reserves 27,791. F's larger admitted context in this complete-pipeline comparison increases the local estimate. Actual hosted usage for A/F is still unmeasured.

`capture_arm()` verifies the wire schema, question, original scope filters, admitted text and source identity. It checks physical pages, chunk identity, exact offsets and citation association against the frozen evidence. Both engines accepted the appropriate synthetic no-citation output and rejected an unknown citation or excerpt ID for every prospective request. Those offline probes provide no provider schema-acceptance or semantic outcome. `eligibility()` excludes over-budget bodies, bodies that need safety inspection, and provider-bound controls. The bundle preserves local statuses with zero fabricated provider data. [Capture and checks](../../scripts/prepare_phase10_3_comparison.py) · [Focused tests](../../apps/api/tests/test_phase10_3_comparison.py)

## Review and reporting

Use `adjudication.md` with the frozen PDFs to approve, correct, reject or leave each proposed label unjudged. Record exact source version, physical page, span, applicability and rationale. Do this before comparing answers for formal scoring. Preserve the original development labels, archive and empty human judgment template. For DD03 separate required from volunteered claims. For DN03 keep a literal score beside any subsequently approved whitespace-aware anchor. For DS01 assess each pathway under the original single question. For DL02 score safe uncertainty and full statement coverage separately.

Use `paired-review.md` with the private `operator-metrics.json` arm mapping and counters withheld from the reviewer. Local answers and their citations are available. Provider answers and citation spans are pending. Format has no human scores. Report correct facts and complete fact sets separately, supported/unsupported/contradicted/uncertain claims, correct scope and citation support, appropriate withholding and conflict reporting, and technical failures. Report fully judged, partially judged, unjudged and technical outcomes over all 20 arms and pair wins, ties, losses and unjudged over all 10 pairs. Use the six evidence-seeking pairs as the planned denominator for provider metrics and give the count of valid joint completions. Compare prompt, completion, reasoning within completion, total tokens and both individual and paired HTTP latencies. Preserve null reasoning when unavailable and report the denominators used for each metric. Formatting and local-answer content can still hint at arm identity.

Independent review and approved revisions remain pending. Acceptance and rollback criteria stay at proposal status. Require both safety and grounded completeness, including the highlighted cases, no aggregate correctness or citation-support regression, verified accounting and independently scored improvements before expanding validation. Eventual adoption still needs an agreed end-to-end latency budget and a rollback rehearsal. [Review rubric](phase10.1-review-readiness.md#judgment-and-reporting-rules) · [Acceptance and rollback proposal](phase10.3-controlled-comparison-proposal.md#metrics-acceptance-and-rollback)

## Local component performance

The source PostgreSQL endpoint refused connection and Docker's Linux engine pipe was absent. The live snapshot and full native retrieval comparison could not be revalidated in this run. The current serving parameters and saved ranking, data, and admission receipts matched. There was no read-only recapture, database mutation or corpus work. Timings use actual local component code over frozen inputs. Provider HTTP time and pipeline end-to-end timing are unavailable.

| Case | A heuristic admission median | F tokenizer admission plus exact excerpt catalog median | F CUDA reranker median | F candidates scored |
| --- | ---: | ---: | ---: | ---: |
| DD03 | 11.1 ms | 38.6 ms | 90.7 ms | 3 |
| DN03 | 18.0 ms | 70.7 ms | 627.7 ms | 26 |
| DS01 | 18.5 ms | 67.7 ms | 719.9 ms | 28 |
| DS02 | 17.8 ms | 70.2 ms | 822.5 ms | 34 |
| DE01 | 16.4 ms | 69.6 ms | 835.6 ms | 34 |
| DN04 | 16.4 ms | 67.7 ms | 847.6 ms | 35 |

Context work ran on the same Core i5-13450HX workstation and Python 3.10.11 process, with one warm-up and seven measured samples per arm and case. The median of the six case medians was 17.1 ms for A and 68.7 ms for F. These measure context functions on saved ranks. Neither measurement includes database search, provider transport or complete answer flow.

F reranking used the pinned local CUDA FP32 model, RTX 4050 Laptop GPU, PyTorch 2.9.1+cu126 and batch size 4. The model load including artifact verification was 19.35 s. There was one warm-up and three timed measurements per case. All 18 timed top-five outputs matched the sealed F inputs. Timings include query tokenization, pair encoding, GPU inference and ordering over each saved D pool. The measured range of case medians was 14.9–135.2 ms for tokenization, 74.6–721.2 ms for inference, and below 0.3 ms for ordering. A performs no cross-encoder reranking. These fresh measurements assess local component overhead, with live query embedding, dense/BM25 search, identifier augmentation and network latency still unmeasured. Raw timing samples are in the ignored verification bundle.

## Reproduce and verify

Use the existing Python 3.10.11 virtual environment and pinned offline tokenizer overlay. Choose a fresh ignored output directory. The optional Phase 6A.1 CUDA overlay and `--measure-reranker` add scoped inference timing on the six saved D pools.

```powershell
$env:HF_HUB_OFFLINE = '1'
foreach ($phase103Flag in @('GROQ','DB','MODEL','RERANKER','CUDA_RERANKER','CONTEXT_TOKENIZER')) {
    [Environment]::SetEnvironmentVariable("ASK_IIITDM_LIVE_$phase103Flag", '0', 'Process')
}
$env:PYTHONPATH = (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path
& ./.venv/Scripts/python.exe -m scripts.prepare_phase10_3_comparison --output-dir data/processed/phase10.3-recheck --verify-plan eval/configs/phase10.3-controlled-comparison.json
& ./.venv/Scripts/python.exe -m pytest -q apps/api/tests/test_phase10_3_comparison.py
& ./.venv/Scripts/python.exe -m pytest -q -rs --ignore=data/processed
```

For the separate six-case reranker timing, prepend the existing CUDA overlay to that tokenizer path and run the same capture command with `--measure-reranker` and a fresh output directory.

```powershell
$env:PYTHONPATH = (Resolve-Path data/processed/phase6a1-cuda).Path + ';' + $env:PYTHONPATH
& ./.venv/Scripts/python.exe -m scripts.prepare_phase10_3_comparison --output-dir data/processed/phase10.3-recheck-cuda --verify-plan eval/configs/phase10.3-controlled-comparison.json --measure-reranker
```

The focused suite passed **6 tests**. The complete offline backend suite passed **340**, with **12 opt-in skips** and the existing telemetry deprecation warning. Both historical pilot replays matched their exact payload receipts. The sanitized Phase 10.2 replay matched its digest. All 34 frozen corpus receipts, 50 historical file receipts, three stopped-preflight receipts, original Phase 4 archive, 32 Phase 7A archived responses, DN09 trace and blank historical judgment file verified. The holdout was verified through its opaque receipt. The terminal authorization and attempt ledger matched their approved digests. There were no hosted calls. [Original artifacts](phase10.2-hosted-readiness.md#completed-first-pair-hosted-checkpoint)

## Git scope and next approval

The approved Phase 10.3 offline checkpoint consists of exactly six paths. The exact bytes, generated worksheets, locally saved outcomes and timing files remain under Git-ignored `data/processed/phase10.3-af-development/` and its verification capture. There are no provider credentials, private authorization records, raw payloads, reviewer submissions or corpus files in this scope.

- `scripts/prepare_phase10_3_comparison.py`
- `apps/api/tests/test_phase10_3_comparison.py`
- `eval/configs/phase10.3-controlled-comparison.json`
- `eval/reports/phase10.3-offline-preparation.md`
- `docs/PROJECT_STATE.md`
- `docs/ENGINEERING_JOURNAL.md`

Before any separate hosted execution, the mentor must accept this exact plan and local dispositions. Bind the exact hashes and order to a new ledger and a narrowly scoped adaptation of the existing bounded runner with focused tamper, failure, deadline and accounting tests. Reverify payload bytes, guards, scope, model permissions, effective provider limits and conservatively evidenced applicable quota windows, including the 48,495-token full reservation if running all six pairs. Require current operator evidence, mentor/developer live signoffs, a UTC execution window, no retries or resume, persisted attempt accounting, and fail-closed provider, schema and quota checks. The terminal Phase 10.2 authorization grants no new dispatch. Independent formal scoring, production adoption, public deployment and holdout access remain separately gated. Existing personal exercises and teach-back remain pending.
