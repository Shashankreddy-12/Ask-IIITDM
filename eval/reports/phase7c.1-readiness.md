# Phase 7C.1 · Hosted evaluation readiness

The offline audit covers 30 regular development questions in each of five configurations, yielding 150 case-arm rows. Of the 131 model-bound rows, 106 fit the local 6,500-unit request cap and 25 exceed it. The extractive contract fits only 2 of its 25 model-bound rows. The proposed diagnostic has a ceiling of 12 hosted requests, including those two extractive rows and their original-generator controls. It is awaiting developer and mentor approval. Hosted generation calls during preparation were **zero**.

## Inputs and experiment design

| Arm | Saved top-five input | Context admission | Answer contract |
|---|---|---|---|
| A | Original dense | Heuristic | Original |
| B | Original dense | GPT-OSS tokenizer | Original |
| C | Original dense + BM25 | GPT-OSS tokenizer | Original |
| D | Dense + BM25 + exact identifiers, BGE reranked | GPT-OSS tokenizer | Original |
| E | Same ranking and admitted chunks as D | GPT-OSS tokenizer | Phase 7B.1 extractive |

The audit pins the Phase 6B.1 replay and configuration, verifies 50 historical receipts listed by the Phase 6 checkpoint, verifies the Phase 7A packet, DN09 capture and independent judgment template, and checks the Phase 7B.1 paired-guard and schema receipts. All 30 arm-A admitted, excluded and context-estimate records match the original Phase 4 hosted archive. That archive, including its two oracles, remains a separate historical reference. Arm A uses the original prompt and answer validator to prepare a contemporaneous control. Its pilot sample covers the selected arm-A cases.

`SavedContexts` verifies frozen sources, the embedding configuration, snapshot identity and the dataset manifest before replay. All rows use the original questions and scope filters. Arm E uses the existing whole-query field `P1`, since there are no caller-supplied parts. It performs no automatic decomposition. Independent reviewers must assess multipart completeness even when a response satisfies the declared part field. Provisional labels enter only the post-construction source-evidence evaluation. Holdout access remains the opaque normalized hash check documented in the isolation incident. [Phase 4 baseline](phase4-baseline.md) · [Phase 6 checkpoint](phase6-checkpoint-verification.md) · [Phase 7B.1 incident record](phase7b.1-holdout-isolation.md)

## Actual payloads and estimated budget

The audit saves every model-bound object, its compact UTF-8 wire SHA-256 and both GPT-OSS `o200k_harmony` prompt estimates. The first estimate uses the pinned Phase 3 tokenizer overlay to count sorted compact messages and schema JSON. The second counts the complete outbound compact JSON, including the schema wrapper and generation fields. Both include the existing 512 framing allowance and half the original question's UTF-8 bytes, rounded up. The audit adds the unchanged 1,024-token completion cap to the larger estimate and applies the 6,500-unit cap. The full-wire count includes transport syntax and the allowances are conservative. Groq's internal prompt rendering and reasoning usage require hosted calibration.

| Arm | Local guard, no call | Model bound | Within cap | Over cap | Reserved total min / median / max |
|---|---:|---:|---:|---:|---|
| A | 4 | 26 | 26 | 0 | 3,557 / 3,867 / 3,927 |
| B | 3 | 27 | 27 | 0 | 3,676 / 5,930 / 6,489 |
| C | 3 | 27 | 25 | 2 | 3,676 / 6,043 / 6,517 |
| D | 4 | 26 | 26 | 0 | 3,676 / 6,068.5 / 6,319 |
| E | 5 | 25 | 2 | 23 | 4,957 / 16,327 / 22,537 |

Arm C exceeds the cap on DE01 at 6,517 and DN04 at 6,502. Arm E fits DD02 at 4,957 and DS03 at 6,177. DE01, DN04 and DN03 would reserve 13,700, 13,547 and 17,444 in E. The audit preserves all over-cap bodies and stops them from entering the pilot. It changes neither context admission nor the selected evidence.

The extractive contract sends a source metadata map and a verbatim excerpt catalog with per-excerpt provenance. A completion repeats each selected quote as claim text and supporting quote. The serialized schema uses 306 local tokens versus the original's 142. In the matched DD02 and DS03 rows, the extractive user message grows from 1,437 to 2,692 and from 2,397 to 3,943 tokens respectively. A probe of one largest serialized extractive claim fits the reserve on all 30 catalogs. Packing up to 24 of the largest distinct excerpts reaches 2,126 median visible output tokens and exceeds 1,024 on 29 catalogs, including DS03. DD02's two probe counts are 131 and 671. DS03's are 251 and 1,260. These are visible-output stress probes, with reasoning usage and completion fit for the actual provider still unknown.

A separate in-memory compact prototype measures an ID-only completion and an excerpt catalog carrying only ID, evidence ID and quote per entry. The renderer would resolve and quote the selected spans. This prototype keeps the source map, uses a short surrogate system prompt and carries no behavioral result. It reduces E's model-bound median reserved total to 7,202, with 6 of 25 fitting and a maximum of 8,685. It still exceeds the cap on both course-row probes. The primary payloads and runner retain the Phase 7B.1 contract. A compact follow-up would need its own measured prompt, schema, scope and answer-behavior review.

## Selectable evidence

The arm-E catalog has 2,923 excerpts across all 30 cases, including the five local guard cases whose catalogs are counterfactual for selection. The existing scope and course-ID checks make 2,046 excerpts eligible for selection. The denominator is 30 expected units across 25 evidence-bearing development cases.

| Evidence match | Whole admitted chunks | Span catalog | After scope and identifier checks | Units lost at segmentation |
|---|---:|---:|---:|---:|
| Strict, one span set on one candidate | 30/30 | 26/30 | 26/30 | 4 |
| Collective, union of spans | 30/30 | 29/30 | 29/30 | 1 |

Strict losses occur on DS04 (faculty adviser), DM01 (continued sanction), DL02 (conflicting rate) and DN03 (later-term duty form). The first three still match collectively. DN03's expected later-term passage spans offsets `[1365,1568)`. The catalog contains `[1365,1478)` and `[1479,1568)`, leaving one separating space outside the exact offsets. Both procedural sentences remain selectable. The exact collective anchor loses coverage at that boundary, and an independent semantic judgment still has to check term selection and procedural completeness. Neither the extra admitted source nor scope compatibility establishes a correct answer.

## Provider compatibility and proposed pilot

Groq documents strict structured outputs for `openai/gpt-oss-20b`, including closed objects with all properties required, local `$defs`/references and no streaming for structured outputs. Both exact schemas pass a local structural profile. Groq documents a subset of JSON Schema, and the published guidance does not establish enforcement of every length, item-count and regex constraint in these payloads. Any future response must pass local schema and answer validation. Groq lists GPT-OSS 20B with a 131,072-token context window and up to 65,536 completion tokens. The pilot keeps its smaller application limits and uses the existing low reasoning, temperature 0 and hidden reasoning settings. Actual acceptance by the provider remains unverified. [Groq structured outputs](https://console.groq.com/docs/structured-outputs) · [GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b) · [Chat completions API](https://console.groq.com/docs/api-reference)

| Sequence | Arm / case | Estimated prompt + completion reserve | Diagnostic |
|---:|---|---:|---|
| 1 | A / P4-DD03 | 3,898 | Short prompt and attendance-waiver attribution |
| 2 | D / P4-DD02 | 3,676 | Original-generator control for grading |
| 3 | E / P4-DD02 | 4,957 | Short extractive schema and grading |
| 4 | A / P4-DS01 | 3,839 | Contemporaneous dense/heuristic multipart control |
| 5 | C / P4-DS01 | 6,048 | Multipart credit transfer with BM25 admission |
| 6 | A / P4-DN03 | 3,900 | Unicode academic-term query with heuristic context |
| 7 | D / P4-DN03 | 6,104 | Same question with the later-term notice also admitted |
| 8 | B / P4-DN04 | 6,489 | Near-budget dense/tokenizer request |
| 9 | D / P4-DN04 | 6,155 | Structured Reinforcement Learning curriculum row |
| 10 | D / P4-DS03 | 4,664 | Original-generator control for misconduct |
| 11 | E / P4-DS03 | 6,177 | Longer extractive request and fixed completion cap |
| 12 | C / P4-DN10 | 6,452 | Near-budget hybrid request |

The pilot reserves 50,071 estimated prompt units plus at most 12,288 completion tokens, totaling 62,359 before a quota allowance of 512 per call. Execution requires at least 12 remaining daily requests, 68,503 remaining daily tokens and 7,001 available tokens/minute, and allows 65 seconds between calls after each response. Groq advertises free-plan limits of 10 RPM, 100 RPD, 8,000 TPM and 200,000 TPD for this model. The account owner's organization limits and other consumers must be checked before approval. Those limits were not queried during readiness. The order is intentionally diagnostic and budget-selected. Its results cannot estimate unbiased answer quality or establish an extractive comparison for curriculum or term selection. [Groq rate limits](https://console.groq.com/docs/rate-limits) · [Organization limits](https://console.groq.com/settings/limits)

**Separate no-call probes.** A/D/E on P4-DL02 reproduce the NSS conflict, with E resolving both excerpts. A/D/E on P4-DN09 reproduce abstention under the selected contexts; E records unverified current scope. E/P4-DS02 also records unverified current scope. These seven guards use no call slots. All 19 audit guard rows retain their reasons and outcomes in the machine-readable artifact.

## Execution controls and review

The proposal pins every sendable request to its wire digest and the complete audit digest. Before dispatch, the runner requires a separately supplied, time-bounded record attesting developer and mentor approval of the exact plan, free-tier status, available quota and a quiet organization. It reconstructs the selected requests and guards offline before reading credentials. A new ignored ledger for the plan digest is exclusive and records each attempt before transmission. Requests go to the fixed Groq HTTPS endpoint with a single attempt each, no redirects or retries, and no automatic continuation from an existing ledger. The run stops on a provider failure, local validation failure, unexpected model, budget overrun or expired approval.

Each future response record preserves HTTP and provider status, latency, returned model, raw response, reported prompt/completion/total usage, local schema compliance, answer-validation outcome, and reported-minus-estimated prompt deltas against both estimates. Missing or inconsistent accounting triggers a provider failure. A quota stop uses reported usage and cannot reverse the request that revealed the mismatch. Model abstention, clarification and conflict receive separate statuses. Independent semantic fields remain empty for factual correctness, completeness, claim grounding, citation support and abstention appropriateness. Independent review determines semantic failures and whether an abstention was appropriate. A double-counted, invented, wrong-term or irrelevant claim may need semantic review even when the structure checks pass.

## Artifacts, source map and reproduction

- Audit `data/processed/phase7c1-request-audit.json` SHA-256 `f49de19366ef7601609aaea3c2422ab4c27a5622aca2cdfc427c10f9ff6e2dc1`. The ignored artifact includes every actual payload, per-row local estimates, exact body digests, budget flags, completion probes and all per-case evidence diagnostics.
- Proposed plan `eval/configs/phase7c1-hosted-pilot.json` SHA-256 `8707c4322a52fa50d3795fa005353514312bb2a870aea8a5f5648bc277715f3b`. No approval record or hosted ledger was created. [Proposed plan](../configs/phase7c1-hosted-pilot.json)
- `run_fixed` injects the frozen admitted evidence into the historical answer path or passes it to the candidate. `CaptureRequest.generate` captures the body at the generation boundary. `build_audit` calculates labeled coverage after the request pass. [Fixed-context execution](../../scripts/evaluation/hosted_readiness.py#L108) · [Capture](../../scripts/evaluation/hosted_readiness.py#L84) · [Audit](../../scripts/evaluation/hosted_readiness.py#L226)
- `load_plan` and `verify_replay` bind request identities and budgets. `require_approval` validates the separately supplied authorization. `response_record` records calibration and technical outcomes before semantic review. [Plan verification](../../scripts/hosted_pilot.py#L69) · [Approval and replay](../../scripts/hosted_pilot.py#L109) · [Response logging](../../scripts/hosted_pilot.py#L163)
- `FrozenSources.excerpts` builds exact frozen-span choices. `run_candidate` applies the coverage and current-scope guards before generating. [Excerpt construction](../../scripts/evaluation/reliable_answer.py#L182) · [Candidate guards](../../scripts/evaluation/reliable_answer.py#L307)

```python
raw_wire = wire(body)
allowance = FRAMING_RESERVE + (len(question.encode("utf-8")) + 1) // 2
reserved_total = max(structured, transport) + allowance + reserve
```

`structured` counts the messages and schema serialization. `transport` counts `raw_wire`. The replay rejects a single-byte payload change before dispatch.

```powershell
$phase7cOldPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path
$env:HF_HUB_OFFLINE = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
& ./.venv/Scripts/python.exe -m scripts.evaluation.hosted_readiness --output data/processed/phase7c1-request-audit-reproduce.json
Get-FileHash -Algorithm SHA256 data/processed/phase7c1-request-audit*.json, eval/configs/phase7c1-hosted-pilot.json
& ./.venv/Scripts/python.exe -m scripts.hosted_pilot check
& ./.venv/Scripts/python.exe -m scripts.hosted_pilot replay
$env:PYTHONPATH = $phase7cOldPythonPath
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review verify
& ./.venv/Scripts/python.exe -m scripts.retrieval verify-corpus
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed
git diff --check
```

Use a fresh ignored audit output path for every replay. If the primary audit is absent, run `scripts.evaluation.hosted_readiness` without the output override to recreate the expected file first. The check and replay operations are offline. The separate `execute --approval <path>` entry point must only be used after approval of this exact proposal.

## Verification results

The repeated audit matched the original SHA-256 and reproduced the proposed payloads and local guards. All 34 frozen hashes passed. The frozen snapshot has 905 fixed and 1,417 structured chunks. Stored vectors were covered by the preserved Phase 6 receipt, and this replay did not access PostgreSQL or run a new model inference. The 32 archived Phase 7A records, DN09 traces and empty human judgments rebuilt against their receipts. Git comparison against `ab3e3af` confirmed the API source, requirements, frozen baseline and both label files and manifest are unchanged. `pip check` passed. Offline pytest passed 265 tests with 12 opt-in skips and one dependency deprecation warning. New tests cover bounds, exact wire payloads, the missing-approval path, status and accounting separation, and a mocked first-error stop with no resend. No hosted request or commit was made.
