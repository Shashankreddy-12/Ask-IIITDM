# Phase 3 baseline answering

**2026-12-16 · Checkpoint approved.** The mentor approved Phase 3 for continued development subject to final repository verification. The developer approved the verified Git checkpoint on 2026-12-16. Phase 3 began from clean `main` at the approved Phase 2 checkpoint `d6a4efcac2c3b2d561aa7f2d8c0df4db496be074` and retains the Phase 1 limited-development freeze. Phase 4 implementation remains pending.

## Starting baseline

`verify-corpus` matched all 34 frozen hashes and returned 905 fixed and 1,417 structured chunks. The existing Compose volume served PostgreSQL 16.16 with pgvector 1.0.0. The active snapshot contained 2,322 vectors in the expected proportions, all with dimension 384. Observed norms ranged from 0.9999998665 to 1.0000001400. The starting live-dependency suite passed 112 tests with the existing FastAPI OpenTelemetry warning. No corpus or vector regeneration was needed. [Approved Phase 2 evidence](phase2-retrieval.md)

## Implementation and effective configuration

Phase 3 uses the official Groq Python SDK **1.7.0** under Python 3.10.11. Its added runtime dependencies are pinned. The hosted model identifier is `openai/gpt-oss-20b`. Requests use low reasoning, temperature 0, strict JSON schema and up to 1,024 completion tokens, including reasoning. They are non-streaming with reasoning text hidden. No tools are supplied. Model ID, requested settings, returned model, attempt count, elapsed time and available token usage are recorded. The hosted identifier provides a deployment reference while exact provider weights and rollout state are unverified. [Groq model](https://console.groq.com/docs/model/openai/gpt-oss-20b) · [Structured outputs](https://console.groq.com/docs/structured-outputs) · [Chat API](https://console.groq.com/docs/api-reference) · [SDK release](https://pypi.org/project/groq/1.7.0/)

The signed-in Groq console showed the Free plan active. The organization limits for GPT-OSS 20B were 10 requests per minute, 100 per day, 8,000 tokens per minute and 200,000 per day. The project uses only the official Groq endpoint. The local key remains in the ignored settings, and verification set the Free-plan attestation only in the test shell. Routine use requires the operator to confirm the active plan and quotas. [Account limits](https://console.groq.com/settings/limits) · [Groq quota documentation](https://console.groq.com/docs/rate-limits)

The SDK has retries disabled. Application retries allow at most two attempts for transient failures. A short `Retry-After` is honoured within the two-second retry allowance. A longer delay is returned with a rate-limit error where applicable. The HTTP client uses a three-second connect timeout and 15 seconds for read, write and pool operations. Authentication, model availability, timeouts, quota errors and malformed completions have distinct safe outcomes. Dependency failures remain errors.

## Context and response contract

The service asks the exact Phase 2 retriever for up to five fixed chunks by default, with a maximum request top-k of 20. Whole chunks are admitted in original rank order. Exact duplicate payloads collapse, while distinct provenance and warnings remain eligible. Stable IDs start at `S1`. The prompt sends separate system instructions and a JSON user envelope holding the question, filters, full coverage registry and admitted evidence. The normalized UTF-8 system prompt SHA-256 is `46d05df2cffb49cb70f4eef1d18136ea381753842a1c918c5dcb5a298f0d8284`.

The default budget is **6,500 estimated tokens**, with a 7,000 ceiling for an explicitly configured service. The estimate counts one unit per two serialized ASCII bytes and one per non-ASCII UTF-8 byte. It adds a question allowance and 512 units for framing, and budgets the complete JSON schema and the 1,024-token completion reserve. It is a conservative heuristic for this English-heavy corpus. Hosted token usage can differ. Whole-chunk budget exclusions are visible through local diagnostics. [Context builder](../apps/api/app/answering/context.py) · [Versioned prompt](../apps/api/app/answering/system_prompt.txt)

Model output requires `status`, `answer` and `citation_ids`. The validator checks completion status, duplicate JSON fields, the strict Pydantic schema and status-dependent text and citations. `validate_completion` compares the ordered unique inline IDs across the entire answer with the structured list. Citation rows resolve from admitted Phase 2 evidence only. The backend supplies original IDs, hashes, official URLs, pages, spans, version and programme metadata and warnings. Sentence-level citation coverage, claim entailment and factual correctness still require separate review. Stronger claim-level validation remains Phase 7 work.

The full registry informs every applicable prompt. Withheld B.Tech branch-transfer rules and unclear branch scope can trigger an abstention or clarification before a provider call. For an NSS makeup question, the local guard preserves the conflict and cites the competing text when the complete linked source is admitted. Both B.Tech safeguards apply when the recognized scope includes B.Tech alongside Dual Degree. Explicitly Dual Degree-only scope bypasses these B.Tech-specific guards. Historical citations receive an explicit caveat, and historical-only evidence cannot establish a specific current cohort rule. Certain questions about withheld technical-club mappings or the Hindi ordinance also stop locally. The rules cover specific text and source patterns. Other wordings and adversarial evidence can still produce unsafe model interpretations.

## Important source functions

| Source | Responsibility |
| --- | --- |
| [`AnswerService.answer`](../apps/api/app/answering/service.py) | Coordinate the existing retriever, context admission, local safety, generation, validation and response assembly. |
| [`build_context`, `build_messages`, `estimate_input`](../apps/api/app/answering/context.py) | Keep whole ranked evidence, assign IDs, serialize the prompt and track budget exclusions. |
| [`assess_coverage`](../apps/api/app/answering/coverage.py) | Apply inspectable registry safeguards and expose qualifications. |
| [`GroqGenerator.generate`](../apps/api/app/answering/generation.py) | Lock provider and model selection, bound retries and timeouts, and extract completion and usage fields. |
| [`validate_completion`, `resolve_citations`](../apps/api/app/answering/validation.py) | Validate model output and map admitted references to trusted citations. |
| [`POST /answer`](../apps/api/app/answering/routes.py) and [answer CLI](../scripts/answer.py) | Use the same service and return safe errors. CLI diagnostics include rank and admission metadata. |
| [`run_case`, `OracleRetriever`, `PacedGroq`](../scripts/answer_diagnostics.py) | Track provisional diagnostic stages, inject independently checked evidence only for oracle cases, and bound live traffic. |

## Diagnostic method

The Phase 2 labels, source anchors and published results are unchanged. The Phase 3 diagnostic uses all 20 provisional questions, including 17 answerable cases. It records retrieved and admitted evidence, expected evidence units at both stages, returned status and answer, citation IDs, prompt and provider identifiers, token usage, timings and safe error codes. The runner separates retrieval misses, context losses, provider failures and response-validation failures. A successful no-citation local abstention has an empty citation list.

Oracle cases reuse the original source chunks for D01 and E01. D01 was visually checked on physical page 1 of the scanned registration circular, which states closure after 29 July 2025. E01 was checked on physical page 3 of the 2025 CSE curriculum, where course code `25CS3001` appears with Compiler Design. The runner locates each independently reviewed source unit in the verified frozen chunk spans. It passes the same question, budget and generator through the regular answer service. Oracle evidence ordering is synthetic and carries no measured cosine ranking. [Provisional Phase 2 definitions](../eval/phase2_diagnostics.json)

The live runner reserves room for the next request within its rolling 62-second window and records provider usage where available. It runs sequentially, budgets at most eight calls per window with a 7,500-token allowance, and limits its overall traffic allocation. It records progress after every case and stops on account, model or quota errors. The offline probe uses a labelled synthetic completion alongside real local retrieval. Full JSON output remains ignored under `data/processed/`.

The four manual assessment dimensions are factual correctness, claim grounding, citation correctness and abstention appropriateness. The runner leaves these judgments unset. The mentor can review source-backed examples without deriving quality claims from citation validity.

## Original verification and smoke tests · 2026-12-14

| Check | Observed result |
| --- | --- |
| Starting regression suite | 112 passed with live PostgreSQL and cached BGE enabled. |
| Final isolated suite | `python -m pytest -q` passed **161** tests with four opt-in skips. |
| Final local integrations | With `ASK_IIITDM_LIVE_DB=1` and `ASK_IIITDM_LIVE_MODEL=1`, **164** tests passed with the hosted test skipped. |
| Opt-in Groq integration | `ASK_IIITDM_LIVE_GROQ=1` with `pytest -q apps/api/tests/test_groq_generation.py -k live_groq` passed one separate test. The single synthetic request verified the returned model, completion, schema and usage. |
| Dependency check | `python -m pip check` found no broken requirements after installing the pinned SDK and its new dependencies. |
| Local CLI and loopback HTTP | The branch-transfer question produced the same deterministic abstention and qualifications in both interfaces, with zero generation attempts. `/health`, `/ready`, `/retrieve` and `/answer` returned 200. A top-k of 21 returned 422. Health probes loaded neither BGE nor Groq. |
| Hosted CLI and loopback HTTP | Both interfaces answered the public D01 registration question using GPT-OSS 20B and cited physical p. 1. `POST /answer` returned HTTP 200. Each hosted response reported 2,246 total tokens. |
| Frozen data and exact ranking code | Git comparison with `d6a4efc` found no changes to Phase 1 inputs or preprocessing, Phase 2 retrieval implementation, or Phase 2 diagnostic definition and report. |

The isolated and local integration runs emitted the existing FastAPI OpenTelemetry deprecation warning. Synthetic tests verified unknown and malformed citations, truncated and empty completions, status mismatches, safe authentication and timeout handling, rate limit responses and bounded retries. Diagnostics distinguish SDK failure from application validation failure.

## Measured diagnostic results

`python -m scripts.answer_diagnostics --live` completed all **20 regular cases and two oracle cases**. It used 19 hosted requests and 42,661 reported tokens. Median hosted generation time was 904.36 ms excluding the quota pacing wait. The recorded run had zero provider or response-validation errors, and all 14 returned citation references resolved. The offline synthetic run also completed 22 cases, with real local retrieval and zero hosted requests. [Per-question results and source review](../eval/reports/phase3-baseline.md)

The 20 regular cases produced 12 answers, seven insufficient-evidence responses and one conflict. Of 17 answerable cases, 15 retrieved a labeled unit and 11 admitted one. The fixed top-five retrieval missed the labeled unit in S01 and E01. Budgeting excluded labeled evidence in S04, E03, P01 and P03. S01 returned a valid reference for its NPTEL discussion while omitting the partner-institution part of the question. L02 reported a known NSS conflict locally after the complete competing passage was excluded.

Both oracle cases answered. E01 abstained under ordinary retrieval and identified Compiler Design once the original course row was supplied. D01 answered with the checked registration date both ways. The full four-dimension assessment remains open for independent review.

## Targeted review · 2026-12-15

The offline replay reconstructed the stored fixed top-five rankings for all 20 regular cases from `data/processed/phase3_diagnostics.json` and the verified frozen chunks. It reproduced every archived admission, exclusion, input estimate and provisional unit match. For the alternative, only the serialized request count changed. The replay applied `encode_ordinary` from `tiktoken==0.12.0` using the GPT-OSS `o200k_harmony` vocabulary to the same compact messages-and-schema JSON. Both runs used the complete registry, the same greedy whole-chunk admission, the 6,500 cap and the same question, framing and completion allowances. This local token count uses the application's JSON serialization. Groq's internal formatting and schema accounting remain unverified. [Pinned GPT-OSS encoding mapping](https://github.com/openai/tiktoken/blob/0.12.0/tiktoken/model.py#L20)

The table profiles the original admitted context. Components are incremental costs as envelope, system prompt, registry, question, filters, schema and evidence are added in that order. The question allowance is separate from its serialized contribution. All rows include a framing allowance of **512** and a completion reserve of **1,024**.

| Case | Envelope + filters | System | Registry | Question | Schema | Evidence | Question allowance | Input estimate | With completion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S04 | 55 | 855 | 2,205 | 66 | 325 | 569 | 57 | 4,644 | 5,668 |
| E03 | 54 | 855 | 2,205 | 62 | 325 | 1,287 | 53 | 5,353 | 6,377 |
| P01 | 80 | 855 | 2,205 | 57 | 325 | 1,234 | 48 | 5,316 | 6,340 |
| P03 | 92 | 855 | 2,205 | 67 | 325 | 855 | 58 | 4,969 | 5,993 |

Under the tokenizer estimate the same system prompt, registry and schema contribute 318, 1,110 and 139 units respectively. For the original admitted chunks, the tokenizer-based input estimates including the allowances were 2,471, 2,823, 2,768 and 2,823 respectively. The corresponding historical Groq-reported prompt counts were 1,867, 2,182, 2,158 and 2,215. These four observations illustrate the gap in the original estimator. They are too few to establish the tokenizer estimate as an upper bound for all requests.

| Case and labeled unit | Rank | Baseline total at that rank | Tokenizer total at that rank | Chunks admitted, baseline → tokenizer |
| --- | ---: | ---: | ---: | ---: |
| S04 · faculty adviser | 5 | 6,992 | 5,276 | 2 → 5 |
| E03 · GPA denominator | 4 | 6,953 | 5,052 | 1 → 5 |
| P01 · degree minimum | 4 | 7,492 | 5,496 | 1 → 5 |
| P03 · Thermodynamics row | 3 | 6,852 | 4,918 | 1 → 5 |

At each target rank, the total includes previously admitted chunks and the complete candidate, with all allowances. The full registry was the largest fixed contributor. In each of the four cases the original estimate exceeded 6,500 at the target rank. The tokenizer replay admitted all four labeled units. Across the 17 answerable cases, labeled admissions rose from **14/20 to 18/20 units**, or from **11/17 to 15/17 questions** with at least one unit. L02 also regained its complete labeled NSS conflict passage, bringing the totals across all 20 cases from **14/21 to 19/21 units**. S01 and E01 still missed their labeled units at retrieval. This is an admission comparison on provisional labels with zero new hosted calls. It measures neither answer quality nor hosted quota impact.

The production estimator and 6,500 cap remain in use. A future controlled comparison can calibrate the alternative against hosted accounting on longer and multilingual inputs, then check free-tier headroom and answer quality with the extra evidence admitted. The original Phase 3 run, prompt, raw results and oracle cases remain preserved. The replay script and detailed per-case output are local under the ignored `data/processed/phase3-budget-review/` directory. [Original diagnostic report](../eval/reports/phase3-baseline.md)

The coverage correction uses the union of recognized programme mentions and filters. Four mixed-programme paraphrases reproduced the former bypass and now verify local branch-transfer abstention or an NSS conflict without generation. Dual Degree-only branch and NSS tests preserve the scope exception. Detection remains limited to recognized programme and topic patterns. [Guard implementation](../apps/api/app/answering/coverage.py) · [Regression tests](../apps/api/tests/test_answering.py)

Keep S01 as a future prompt and evaluation regression. Its NPTEL discussion had a resolvable citation while the partner-institution question went unanswered and its labeled evidence was missing from retrieval. Review both subquestions independently. Each should receive a supported answer or an explicit evidence limitation. A resolvable citation alone cannot establish multi-part completeness. [Original S01 finding](../eval/reports/phase3-baseline.md)

The targeted review passed **166 isolated tests** with four opt-in skips and **169 tests with local PostgreSQL, pgvector and cached BGE enabled** with the Groq test skipped. The first database attempt was refused while Docker was stopped. Restarting the existing database container with its persistent volume restored the integration tests. With live local retrieval, the CLI returned `insufficient_evidence` for mixed-programme branch transfer with 3/5 chunks admitted. `POST /answer` returned HTTP 200 and `conflicting_evidence` for mixed-programme NSS with 2/5 admitted. Both used the verified snapshot and zero generation calls. `pip check` reported no broken requirements. All 34 frozen hashes matched, with 905 fixed and 1,417 structured chunks. The Phase 2 ranking source and diagnostic were unchanged against `d6a4efc`.

## Final checkpoint verification · 2026-12-15

| Check | Result |
| --- | --- |
| Phase 1 freeze | All 34 pinned hashes matched. This covers 24 PDFs, five evidence inputs, four JSONL outputs and the tokenizer. The Phase 1 limited-development approval remains in force. |
| Phase 2 retrieval and original diagnostics | Code, tests, schema and Phase 2 benchmark match `d6a4efc`. The original Phase 3 report and both ignored diagnostic JSON files matched their recorded SHA-256 hashes. |
| Active database and vectors | Existing PostgreSQL 16.16 and pgvector 1.0.0 were healthy. Read-only queries verified 905 fixed and 1,417 structured embeddings in the expected snapshot, all 384-dimensional. |
| Isolated suite and focused controls | 166 passed, four opt-in skips. The separate guard selection passed eight cases, including four mixed-scope regressions and both Dual Degree-only controls. |
| Local integrations | 169 passed with local PostgreSQL, pgvector and cached BGE. The standalone Groq test was kept separate and skipped in this run. `pip check` reported no broken requirements. |
| Offline replay and checkpoint diff | The replay reproduced the stored comparison exactly, including the 14/20 to 18/20 labeled-unit gain. Whitespace and the sensitive-file review passed across the 25-file proposed checkpoint. Git's index remained empty. |
| Post-correction local smokes | The CLI returned `insufficient_evidence` for mixed-programme branch transfer and the ASGI `POST /answer` returned HTTP 200 with `conflicting_evidence` for mixed-programme NSS. Both used live local retrieval and zero generation calls. `/health` and `/ready` also returned 200. |
| Post-correction hosted smoke | The signed-in console reconfirmed the Free plan and quotas of 10 RPM, 100 RPD, 8,000 TPM and 200,000 TPD. Two spaced ASGI `POST /answer` smokes each used one real Groq request with retries disabled in the smoke harness. Both returned HTTP 200, `answered`, `openai/gpt-oss-20b`, the expected registration-circular citation on physical p. 1 and 2,235 reported tokens each. The follow-up answer recorded closure after 29.07.2025. Offline date parsing confirmed the captured date after the smoke assertions rejected date formatting. |

The two hosted requests tested the corrected candidate on one previously source-checked public question. The original hosted CLI, separate synthetic Groq test and 22-case generation diagnostic remain earlier verification. The full diagnostic and tokenizer alternative received no additional hosted runs. The suite still reports the existing FastAPI OpenTelemetry deprecation warning. [Account limits](https://console.groq.com/settings/limits) · [Original diagnostic](../eval/reports/phase3-baseline.md)

## Acceptance evidence

| # | Criterion | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Frozen inputs and Phase 2 retrieval intact | PASS | All 34 hashes matched. The retrieval implementation and original diagnostic remained byte-identical, and live retrieval and probe tests passed. |
| 2 | Shared retriever powers end-to-end answers | PASS | The orchestrator calls Phase 2 directly. Hosted CLI, HTTP and diagnostic calls used the verified active snapshot. |
| 3 | Groq model and SDK compatible | PASS | SDK 1.7.0 installed on Python 3.10.11, `pip check` passed and live GPT-OSS 20B returned structured completions under the approved settings. |
| 4 | Budgeted context preserves complete evidence | PASS | Unit tests verify rank order, duplicates, provenance, whole-chunk exclusions and empty context. Real diagnostics record four answerable admission losses explicitly. |
| 5 | Prompt and scope reproducible | PASS | Versioned instructions, a stable SHA-256, deterministic JSON message boundaries and scope preservation were verified. |
| 6 | Invalid structured output rejected | PASS | Isolated tests cover wrong status combinations, malformed JSON, missing fields, bad citations and incomplete replies. The initial live smoke rejected a missing inline reference safely. |
| 7 | Citations resolve only admitted evidence | PASS | Citation tests verify the allow-list and original metadata. All 14 diagnostic references resolved, and an excluded ID failed the targeted test. |
| 8 | Critical coverage and empty evidence guarded | PASS | Synthetic tests cover empty evidence, withheld branch transfer, NSS conflict, mixed scope and unverified current applicability. L01–L03 returned local decisions during the live diagnostic. |
| 9 | Provider errors and retries safe | PASS | SDK-transport tests cover missing configuration, authentication, unavailable or unexpected models, rate limits, timeouts, malformed replies and bounded retries. |
| 10 | CLI and API share the answer service | PASS | Shared-service tests and both hosted entry points passed. Existing health, readiness and retrieval behaviour was exercised. |
| 11 | Provisional diagnostic and oracle results recorded | PASS | All 22 live cases completed with a per-case journal and targeted source review. The retained Compiler Design miss is distinct from the successful oracle. |
| 12 | Existing and new tests pass | PASS | 161 isolated passes, 164 passes with local integrations, and one separate live Groq pass. Counts overlap across suite modes. |

Passes describe the Phase 3 engineering baseline. Developer and mentor review of this candidate and the full factual evaluation remain open.

## Debugging and remaining limits

- The first live CLI call returned a complete schema-shaped response with a structured citation but no inline marker. The validator rejected it. Clarifying both the prompt and schema field descriptions produced an inline citation in the first recorded live diagnostic case.
- The SDK can deserialize an incomplete successful HTTP reply. A fixture with an empty choice array exposed an error-classification ordering issue after the model identity check was added. The adapter now checks for a single choice and a present model before distinguishing a model substitution.
- The registration circular is a scan. PDF text search alone could verify the Compiler Design row, while the registration date required checking the rendered physical page.
- The preserved exact retriever can return irrelevant results even when citation IDs and filters are valid. Fixed and structured remain controlled alternatives. Programme scope and applicability can be unclear, and the registry contains known quarantines and conflicts.
- Planned comparisons include another provider or model, prompt variants, fixed versus structured, top-k, generation settings and calibrated tokenizer budgeting. Compare one factor at a time on pinned evidence, and review answer quality separately. Lexical, hybrid and reranked comparisons should retain the Compiler Design miss as a regression case. Track S01's multipart coverage and the four answerable-case budget losses independently.

## Review handoff

Trace the answer path through the orchestrator, context builder, registry guards, SDK adapter and citation validator. The diagnostic runner exercises this path with regular and oracle evidence. The developer attempted the coding exercises and received corrections in teach-back. Successful exercise completion remains unverified. [Source map](#important-source-functions) · [Engineering journal](ENGINEERING_JOURNAL.md#phase-3--baseline-end-to-end-answering)

Phase 4 begins only after separate authorization. Agree on reviewed source anchors and labels, freeze the Phase 3 comparison inputs, design an independent holdout, and specify separate metrics for retrieval, context admission and generation. The original provisional labels remain a diagnostic. [Handoff and prerequisites](PROJECT_STATE.md#9-immediate-next-action)
