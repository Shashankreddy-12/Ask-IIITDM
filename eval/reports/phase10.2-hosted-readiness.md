# Phase 10.2 · Hosted pilot preparation

**Status · The mentor accepted the completed, terminal first-pair hosted diagnostic.** The public metadata checkpoint is `0a76bad47e1b41b95abf32e06e935328459723d4` and the five-file bounded runner checkpoint is `ad78cc40f97b145927dd6e00172dbce789722c70`. Two requests were sent on December 22, 2026. Independent judgments, source-backed revised label approval, broader hosted validation and holdout authorization remain pending.

## Completed first-pair hosted checkpoint

The approved digest `9dbac2844e5a13a9fde25641aac2a1bd81d36bf49acf08c6f17186527e6fc489` bound `first_pair_only` and `bounded_free_tier_diagnostic` for `phase10.2-sanitized-df-v1`. Complete offline preflight passed. Groq returned `openai/gpt-oss-20b` for both dispatches. Both finished with `stop`, passed schema and citation validation, and were classified `validated_awaiting_semantic_review`. The terminal result was two attempts, two validated responses, one completed pair, zero retries and no stop reason. The eight local guards consumed no hosted requests. The other ten manifest payloads were outside the authorized first pair and remain undispatched.

| Ledger observation | D/P4-DD02 | F/P4-DD02 | F reduction within this pair |
| --- | ---: | ---: | ---: |
| Dispatch time on December 22, UTC | 17:15:21.170 | 17:16:27.078 | — |
| HTTP status | 200 | 200 | — |
| Prompt tokens | 1,081 | 707 | 34.6% |
| Completion tokens | 115 | 47 | 59.1% |
| Total tokens | 1,196 | 754 | 37.0% |
| Reported reasoning tokens within completion | 28 | 8 | — |
| Runner-observed provider HTTP latency | 859 ms | 703 ms | 18.2% |
| Provider-reported queue time | 368.129 ms | 367.690 ms | — |
| Provider-reported prompt time | 68.500 ms | 45.124 ms | — |
| Provider-reported completion time | 121.220 ms | 48.867 ms | — |
| Provider-reported total processing time | 189.720 ms | 93.991 ms | — |

Each reduction uses `(D − F) / D` on the observed matched pair. The latency comparison uses runner-observed provider HTTP timing. These figures describe one grading question and supply no dataset-level estimate.

| Provider header | D/P4-DD02 | F/P4-DD02 |
| --- | ---: | ---: |
| `x-ratelimit-limit-requests` | 100 | 100 |
| `x-ratelimit-remaining-requests` | 99 | 98 |
| `x-ratelimit-reset-requests` | `14m24s` | `28m48s` |
| `x-ratelimit-limit-tokens` | 8,000 | 8,000 |
| `x-ratelimit-remaining-tokens` | 6,712 | 7,178 |
| `x-ratelimit-reset-tokens` | `9.66s` | `6.165s` |

The observed daily-request and minute-token headers passed the run's checks. The changed reset durations and increased remaining minute counter were recorded as returned. No daily-token balance was inferred.

**D answer**

> The Jan‑May 2026 grading notice specifies that Continuous Evaluation (CED) carries 25% weightage, the Mid‑Semester Examination (MSE) carries 25% weightage, and the End‑Semester Examination (ESE) carries 50% weightage [S1].

**F answer**

> “The assessment system shall have 25% weightage each in Continuous Evaluation (CED)
> and Mid-Semester Examination (MSE), and 50% weightage for End-Semester
> Examination (ESE).” [S1]

Both citations resolved to `grading-jan-may-2026`, physical page 1, segment 0 and cited chunk `94ad96f6c9badc43bd087787682545f377ebd0653c198955707e68826aff7077` with offsets `[0,889)`. The frozen document hash in both citations is `426c56658f54477b67a2442dbe66ba22f5cece37266f30ad3d71c02bdefcbe67`. Arm F additionally resolved its selected excerpt `E4` to `[301,473)` in the same segment. [Official grading notice](https://old.iiitdm.ac.in/docs/e-notice-board/Circular_Grading%20&%20Evaluation%20Jan-May%202026.pdf)

**Mentor checkpoint and AI-assisted semantic observation.** The mentor accepted the completed diagnostic. The AI-assisted read of the pair observes that both returned all three weights for the requested term, with D paraphrasing and F returning the cited sentence. Independent human verification of correctness, completeness and source support remains pending. The observation supplies no formal label or score.

**Receipt verification.** The terminal ignored file `phase10.2-sanitized-attempts-eb7d4a3ca67692282aa9f06ff7ae674ffcd29da4eb498cc1365ffb82b3ae41c9.jsonl` matched SHA-256 `0eba952f0e706c28f906bc1746891964f1d05077f693bf6971b82ceb78a91d0f`. The private authorization was revalidated against its bound digest and two exact wire hashes. Both the authorization and ledger remain intact. Verification matched all 34 frozen corpus receipts, 50 historical artifact receipts, the historical plan and three stopped-preflight artifacts. Holdout verification used the opaque digest only. No further requests or evaluation runs were made for this handoff.

[Phase 10.3 controlled comparison proposal](phase10.3-controlled-comparison-proposal.md)

## Pinned pilot and offline verification

The Phase 7C.3 pilot reuses the Phase 7C.2 plan exactly. Arm D runs the original answer engine with saved experimental BGE-reranked, tokenizer-admitted evidence. Arm F uses the same saved retrieval and admitted evidence with grouped excerpts, its selection contract and backend rendering. The production dense and heuristic path is absent from the paired pilot. Both arms use `openai/gpt-oss-20b`, temperature 0, low reasoning effort, non-streaming strict structured outputs and a 1,024-token completion cap. The pair order remains D then F. [Approved experimental comparison](phase7c.2-compact-readiness.md#proposed-matched-hosted-diagnostic) · [Pinned plan](../configs/phase7c2-hosted-pilot.json)

| Pair in dispatch order | Diagnostic |
| --- | --- |
| `P4-DD02` | Short grading and schema control |
| `P4-DS02` | Named FAQ and unresolved applicability |
| `P4-DE01` | Compiler Design curriculum row |
| `P4-DN04` | Reinforcement Learning curriculum row |
| `P4-DS01` | Multipart credit transfer |
| `P4-DN03` | Academic term and multipart paperwork |

The other four cases, `P4-DL01`, `P4-DL02`, `P4-DL03` and `P4-DN09`, yield eight D/F local guard probes. They cover evidence limits, NSS conflict and uncertain current applicability and consume zero hosted requests.

| Receipt or check | Verified result |
| --- | --- |
| Plan SHA-256 | `c592fa150436ee32a248e2e26b4c2094ae92da50c87bf27bb908892ad5fa73d1` |
| Phase 7C.2 request comparison | `663148b4b5a4a5deb7da43266ae403ef14727724ede0beb63484675a875d72b5` |
| Phase 7C.1 predecessor audit | `f49de19366ef7601609aaea3c2422ab4c27a5622aca2cdfc427c10f9ff6e2dc1` |
| `scripts.hosted_pilot replay --phase 7c2` | Regenerated all 12 exact wire payloads and their estimates, and reproduced eight local guard outcomes. The existing path verified the 34 frozen and 50 historical receipts, with the development loader checking the holdout digest as opaque bytes. |
| Phase 7C.3 historical artifacts | The stopped preflight, zero-attempt comparison and source-linked review packet matched their three recorded digests. The exclusive ledger for this plan remains absent. |
| Targeted pilot and grouped-answer tests | 19 passed, with one existing dependency deprecation warning. |

The Phase 7C.3 report preserves the prior automatic approval rejection. That run used configured limits and historical activity to propose balances that had not been independently established. Its zero-dispatch result remains the historical record. [Phase 7C.3 preflight and zero-attempt results](phase7c.3-pilot-execution.md)

To reproduce the offline checks from the repository root, use the existing virtual environment and cached tokenizer overlay. Only the replay subcommand was used.

```powershell
$phase10PreviousPythonPath = $env:PYTHONPATH
$env:HF_HUB_OFFLINE = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
try {
    $env:PYTHONPATH = (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path
    & ./.venv/Scripts/python.exe -m scripts.hosted_pilot replay --phase 7c2
    & ./.venv/Scripts/python.exe -m pytest -q apps/api/tests/test_hosted_pilot_readiness.py apps/api/tests/test_compact_answer.py
} finally {
    $env:PYTHONPATH = $phase10PreviousPythonPath
}
```

## Provider compatibility and quota

Groq's public documentation checked on 2026-12-22 lists GPT-OSS-20B as a production model and describes strict structured-output support for it. The public Free plan table lists 10 requests/minute, 100 requests/day, 8,000 tokens/minute and 200,000 tokens/day. Those are published ceilings. Billing tier, permissions for the key's organization and project, applicable account limits and current remaining quota were unverified in this preparation. [Supported models](https://console.groq.com/docs/models) · [Structured outputs](https://console.groq.com/docs/structured-outputs#supported-models) · [Rate limits](https://console.groq.com/docs/rate-limits)

| Pilot requirement | Accounting and evidence |
| --- | --- |
| 12 remaining daily requests | One attempt per hosted payload in a complete run. The eight local checks consume zero requests. Treat a dispatched request as an attempt even if it times out or fails validation. |
| 64,422 remaining daily tokens | 45,990 locally estimated prompt tokens + 12 × 1,024 completion reserve + 12 × 512 quota margin. These estimates establish the authorization floor. Provider usage remains unmeasured. |
| 6,730 available tokens per minute | Largest planned reservation of 6,218 + 512 quota margin. The 65-second gap is applied after each preceding call. Confirm adequate request-per-minute headroom and any separate input/output token limits on the account as well. |
| 1,024 completion tokens per call | Keep the exact cap and settings. Capture the provider's prompt, completion and total token usage and any reported reasoning-token breakdown. If the breakdown is absent, hidden reasoning remains unknown. [Groq API reference](https://console.groq.com/docs/api-reference) · [Reasoning documentation](https://console.groq.com/docs/reasoning) |
| UTC expiry | The runner checks approval both before and after offline replay. At each check expiry must be at least 745 seconds away (`11 × 65 + 30`) and no more than 24 hours away. Allow time for replay and actual request durations when choosing the window. The dispatch loop stops when expiry is within 20 seconds. |

Documented `x-ratelimit-remaining-requests` reports daily request headroom, and `x-ratelimit-remaining-tokens` reports minute-token headroom. Neither reports daily tokens remaining. Limits, historical activity, an idle project and stale observations do not confirm current headroom. The runner records returned headers and subtracts valid provider usage from the starting daily-token attestation. Its post-dispatch accounting is local, and it depends on a quiet organization and fresh evidence before the first call. No inference request was used to obtain headers. [Groq rate-limit headers](https://console.groq.com/docs/rate-limits#rate-limit-headers) · [Runner](../../scripts/hosted_pilot.py)

## Historical developer evidence and authorization requirements

1. In the Groq Console, select the organization and project for the local API key. Confirm the billing tier is Free. Under organization and project Limits, verify that `openai/gpt-oss-20b` is permitted, record the effective request and token limits for the model and check for separate input/output limits. Record the UTC observation time and confirm a quiet window across competing workloads. [Projects and limits](https://console.groq.com/docs/projects#rate-limit-management) · [Model permissions](https://console.groq.com/docs/model-permissions#organization-and-project-level-permissions)
2. Obtain provider-backed **remaining** daily requests, remaining daily tokens and available minute tokens for the relevant scope and window. Record each value with its source, UTC observation time and applicable reset or validity window. If the Console only shows ceilings or lagged usage, obtain authoritative evidence from Groq or leave the pilot blocked. Do not spend an inference request to fill a missing preflight input. [Groq limits page](https://console.groq.com/settings/limits) · [Rate-limit documentation](https://console.groq.com/docs/rate-limits#rate-limit-headers)
3. With current evidence meeting the floors, get explicit **mentor and developer authorization for one execution of the exact pinned SHA-256, at most 12 hosted attempts, eight local probes and a specific UTC expiry**. Bind the signed-off values using the existing `Approval` fields `decision`, `plan_sha256`, `confirmed_free_tier_and_quiet_organization`, `expires_utc`, `remaining_daily_requests`, `remaining_daily_tokens` and `available_tokens_per_minute`. Keep the evidence and approval record locally outside Git. No executable approval record was created in this preparation.
4. The historical runner required separate runtime network permission, a configured server-side key and confirmation of the Free tier. Its approval checks, attempt ledger, pacing and no-retry logic remain available for offline mock simulation. The historical implementation now rejects real transport after the original approval gate and before replay, ledger creation or credential access. The old bytes contain internal metadata. [Archived runner](../../scripts/hosted_pilot.py) · [Historical preflight stop](phase7c.3-pilot-execution.md)

## What the results can support

This pilot can test acceptance of the exact two schemas and payload sets, response validation and evidence restoration, observed token-estimate deltas, completion-cap failures and provider latency on this paced workload. For complete pairs, blinded independent judgments can compare correctness, multipart completeness, grounding, citation support, applicability and abstention. Keep the local probes separate. Six chosen cases in fixed D/F order yield a diagnostic with limited precision and possible order or time effects.

For a production choice, separately preregister a wider paired comparison against the pinned dense fixed-chunk top-five heuristic baseline. Use the same questions, corpus snapshot, scope, provider model and generation settings across arms where applicable. Compare the original serving path with the candidate end to end. Add controlled arms that hold rendering fixed while testing retrieval/admission, or hold admitted context fixed while testing the answer contract, if attribution is needed. Freeze approved development labels and rubrics, balance order, blind reviewers where practical and report coverage, correctness, completeness, grounding, citation support, scope and abstention errors, technical failures, latency and token costs with denominators and uncertainty. Agree on adoption thresholds and rollback criteria before collecting comparative results. Final sealed holdout evaluation needs the existing incident disposition, label approval, frozen evaluation protocol and separate authorization. [Production baseline](../configs/phase3-baseline.json) · [Independent review rules](phase10.1-review-readiness.md#judgment-and-reporting-rules) · [Holdout gates](phase7b.1-holdout-isolation.md)

## Offline safety and regression audit

The latest Claude review was reported as provisional AI evaluation and is being revised against the official rubric. This audit used the original development archive, current source, saved contexts and existing tests. It imported zero Claude judgments and recorded no human validation or label approval.

### Origin and current exposure

The archived strings match the frozen manifest's `Document.verification_notes` exactly. `DN01` and `DN06` point to `calendar-jul-nov-2026-new`. `DN07` points to `calendar-jan-may-2026`. All three carry the note in `qualifications[].detail`. `DN06` and `DN07` also carry it in `citations[].warnings`. `DN01` returned insufficient evidence with zero citations. The exact note is absent from all three saved answer bodies and the admitted chunk text. The archive locations follow deterministic metadata serialization. [Manifest model](../../scripts/documents.py#L36) · [Coverage qualification](../../apps/api/app/answering/coverage.py#L94) · [Citation resolution](../../apps/api/app/answering/validation.py#L58)

| Current path | Observed exposure |
| --- | --- |
| Serving `/answer` and original-answer experimental arms | `context._scope()` and `build_messages()` include raw `verification_notes`, chunk warnings and the coverage registry in original-engine prompts. `AnswerService.answer()` uses `assess_coverage()` for qualifications and `resolve_citations()` for warnings. Both are rendered by the web UI. Offline calls to the current serializers on the three saved contexts reproduced the exact matches. |
| Serving diagnostic `/retrieve` | `retrieve()` returns `RetrievalResult` with the full nested `Document` and the snapshot registry. Serialization of the saved retrieval contexts exposed the same notes. |
| Phase 7B.1 / E extractive experiment | `run_candidate()` serializes full source metadata and the registry. `render()` uses the shared qualifications and citation resolver. Exact excerpt selection protects claim text, while the metadata paths stay open. |
| Phase 7C.2 / F grouped-excerpt experiment | `grouped_messages()` omits `verification_notes` from source scope and omits the full registry. It still forwards raw qualification details. The shared `render()` path also retains qualifications and citation warnings. |

[Serving prompt](../../apps/api/app/answering/context.py#L24) · [Answer service](../../apps/api/app/answering/service.py#L36) · [Retrieval route](../../apps/api/app/retrieval/routes.py#L18) · [Extractive renderer and engine](../../scripts/evaluation/reliable_answer.py#L296) · [Grouped prompt](../../scripts/evaluation/compact_answer.py#L81) · [Answer panel](../../apps/web/src/components/AnswerPanel.tsx#L33) · [Citation card](../../apps/web/src/components/CitationCard.tsx#L38)

### Pinned payload inspection

Checked the exact wire hashes through `load_plan()` and inspected the decoded message bodies and outer request fields locally. The scan covered conventional and obfuscated email forms, contact labels, phone-like strings, common credential signatures, credential fields, URLs with query parameters, filesystem cues and raw metadata. No personal contact values or secrets were identified in the 12 reviewed payloads. Phone-like candidates in D/F for `P4-DE01` and `P4-DN04` were ISBN-formatted curriculum reference numbers, including some with invalid checksums. This is a bounded inspection of the pinned requests.

| Affected payload IDs | Internal content category |
| --- | --- |
| `D/P4-DD02`, `D/P4-DS02`, `D/P4-DE01`, `D/P4-DN04`, `D/P4-DS01`, `D/P4-DN03` | All six contain nonempty raw source-verification notes and the full engineering coverage registry, including internal version and source-index metadata and quarantine/review status. `D/P4-DD02` and `D/P4-DN03` also contain OCR-related evidence warnings. |
| `F/P4-DN03` | Raw calendar note forwarded through `qualifications`. Its bytes match the note exposed in archived `DN01` and `DN06`. The pinned DN03 context obtains it from `calendar-jul-nov-2026-other`. |

The other five F payloads contain no raw maintainer metadata identified by this audit. `F/P4-DS02` includes a public-facing historical applicability qualification derived from the registry. Keep the distinction between that academic caution and raw staff notes. Sensitive values and raw payload bodies remain local. [Plan and receipt loader](../../scripts/hosted_pilot.py#L75)

### Existing evidence for four reliability cases

| Case | Demonstrated offline | Still unresolved |
| --- | --- | --- |
| `DD03` · attendance waiver | Phase 7B.1 rejects a reworded inference assigning the 75% threshold to the personal-reasons waiver. A mocked selection of the exact usual-threshold passage renders successfully. | Choosing an authentic but inapplicable percentage can still be semantically wrong. Current original-engine validation checks citation identity and format. DD03 is outside the 12 pinned requests. |
| `DN03` · term attribution | Phase 7B.1 rejects a verbatim earlier-term selection and renders both paperwork passages from the later notice with injected selections. Saved BGE D admits both notices. F has both later-term sentences selectable, and its shared validation rejects known incompatible terms in the synthetic test. | Earlier notice still ranks first in the saved comparison. F's later-term continuous anchor has a one-space span gap. Correct hosted term and complete selection remain unverified. |
| `DS01` · multipart completeness | The archived admission contains NPTEL evidence only. Saved BGE D/F expose the partner MoU passage. With two explicitly declared parts, the Phase 7B.1 test rejects silent omission, renders a declared partial result, and renders a complete result from an injected selection with the restored evidence. | The actual pinned F payload has one part containing the whole question. `question_parts()` defaults to this shape when parts are absent. Structural part accounting does not ensure that a selection answers both pathways. The hosted outcome is unverified. |
| `DL02` · NSS conflict | Original archive correctly warned locally, with zero citations. The saved BGE D context supports an ordinance citation and the E/F guard exposes two exact conflicting excerpts without choosing a rate or contacting the provider. | Without both passages, only the cautious fallback is supported. The applicable NSS rate still needs authoritative confirmation and review of the explanation independently. |

Ran the four existing case-specific Phase 7B.1 tests and the grouped scope/part test with hosted access disabled. All five passed. The audit inspected saved evidence and guard outputs. It did not rerun retrieval, ranking, tokenization or generation experiments. All 34 frozen corpus receipts, 50 historical artifact receipts, the pinned plan and payloads, and the three Phase 7C.3 stop receipts matched. The holdout was checked as opaque bytes. The exclusive attempt ledger stayed absent. [Reference tests](../../apps/api/tests/test_reliable_answer.py#L56) · [Grouped validation test](../../apps/api/tests/test_compact_answer.py#L103) · [Prior AI-assisted case findings](phase7a-mentor-findings.md) · [Saved evidence and span caveats](phase7c.2-compact-readiness.md)

### Proposed changes for separate scope approval

1. Add a public metadata projection at the provider and response boundaries. Preserve structured programme, term, cohort, source provenance and vetted limitations. Keep raw verification notes, internal registry fields and processing diagnostics in offline/internal views. Apply it to prompt scopes, forwarded qualifications, citation warnings and any student-accessible retrieval response. Test with synthetic maintainer-note and contact sentinels and assert that legitimate applicability warnings still render.
2. Resolve the seven payload disclosures before approving a hosted run. If redaction is selected, retain the existing pilot and historical stop receipts and prepare a separately versioned candidate plan. Review its exact bytes and recompute hashes and budget floors before seeking authorization with verified quota and a UTC expiry.
3. Carry the four cases into an independent comparison before production selection. Prioritize explicit term mismatches, explicit handling of known multipart questions and checking the qualifications around percentages. Retain the NSS conflict fallback when the source pair is incomplete. Validate each proposed guard or change against the serving baseline on controlled cases before considering adoption.

That audit changed only this report and the journal. The separately authorized implementation follows below.

## Public metadata implementation and verification

`public_metadata.source_metadata()`, `public_registry()` and `source_warnings()` allowlist academic scope, recognized limitations and curated warnings. Public serialization has no raw note, filename, registry path, internal registry status/guidance, arbitrary diagnostics or extra metadata fields. Calendar and historical cautions, NSS conflict, and curriculum, language and handbook limits are mapped by ID. The text of question, chunks and experimental excerpts is unchanged. Source titles, official links, physical pages, hashes and offsets remain available on public evidence and citations.

| Boundary | Before | After |
| --- | --- | --- |
| Original provider | Raw scope notes, registry and evidence diagnostics | `provider_messages()` emits source scope, exact evidence text and vetted warnings/limitations. `context.py` is unchanged and continues to calculate internal whole-chunk admission using the original estimator and budget. That internal serialization stays in the trace and offline tooling. |
| E / F providers | E sent full source rows and registry. F could copy raw calendar qualifications. | E uses public source rows and registry. F groups public scope and projects qualifications by ID. Both retain their original schemas and evidence text. |
| Answer API and web | Calendar notes could appear in qualifications even on abstention, and in warnings when cited. | `public_qualifications()` and `resolve_citations()` emit the existing string-shaped fields with vetted text. No frontend change was required. |
| Retrieval API | Returned full document, registry and processing diagnostics | `public_retrieval()` preserves the evidence text, identity, provenance, scope, warnings and ranking results in an allowlisted response. Internal filename, raw notes, chunk processing fields and registry internals are absent. The internal retrieval result is unchanged. |

No guard logic was changed. It still receives the full registry and evidence, including exact source offsets. The current serializers were checked against the saved DN01, DN06 and DN07 records. The exact note remains available internally and is absent from the public prompt, qualification and citation projections. Synthetic tests exercise the HTTP boundaries with verification note, warning, section, registry and limitation sentinels, preserve original source text and citation identity, and retain a two-passage local NSS conflict. Historical Phase 7C.1 and 7C.2 replay reproduced the exact 12 payloads each and seven/eight local guards respectively. The canonical Phase 7A archive verifier uses a separate historical citation comparison. [Projection](../../apps/api/app/public_metadata.py) · [Provider and qualifications](../../apps/api/app/answering/public_context.py) · [Retrieval response](../../apps/api/app/retrieval/public.py) · [Synthetic and saved-context tests](../../apps/api/tests/test_public_metadata.py)

## Sanitized diagnostic plan

Plan `phase10.2-sanitized-df-v1` has SHA-256 `eb7d4a3ca67692282aa9f06ff7ae674ffcd29da4eb498cc1365ffb82b3ae41c9` over the LF plan serialization. It records per-request wire hashes and matched evidence identity. Six D/F pairs use the same ordering and identical ranked/admitted evidence within each pair. The script checked equality of the saved original D texts and F excerpt selections, question and user filters, system instructions, API schemas and generation settings. The eight guard statuses, answer text and decision codes matched historical replay. Qualifications and citation warnings now use public text. The files containing exact proposed requests remain in ignored local storage. [Sanitized manifest](../configs/phase10-sanitized-hosted-pilot.json) · [Offline capture and checks](../../scripts/prepare_sanitized_pilot.py)

| Accounting | Historical | Sanitized |
| --- | ---: | ---: |
| Local estimated prompt tokens, using larger of the two estimates per call | 45,990 | 39,578 |
| Completion reserve across all 12 | 12,288 | 12,288 |
| Per-call quota margin | 512 | 512 |
| Total local reservation including margins | 64,422 | 58,010 |
| Largest minute reservation including margin | 6,730 | 5,691 |
| First pair reservation including margins | — | 6,065 |

The original-engine message carries a smaller, vetted registry and warning set. The grouped message removes internal scope status and forwards vetted qualifications. The inputs to the model therefore differ in content and token estimates even when textual evidence is identical. Neither provider usage nor semantic equivalence has been measured. Every exact new wire payload was scanned locally for raw notes, internal fields/paths, common credentials, mail and phone patterns and contact labels. No reportable values were identified. The remaining ISBN-shaped candidates match the curriculum reference locations from the earlier inspection. Raw evidence was kept intact. Review corpus-derived contact details separately before expanding to new cases or student beta.

Reproduce after setting `PYTHONPATH` to the Phase 3 tokenizer overlay and `HF_HUB_OFFLINE=1`. Choose a fresh ignored destination.

```powershell
& ./.venv/Scripts/python.exe -m scripts.prepare_sanitized_pilot --output data/processed/phase10.2-sanitized-pilot-check.json
```

## Earlier quota protocol design

The implementation below supersedes the initial proposal's quota-evidence binding and reset handling. This section records the design that led to the bounded runner.

The supplied screenshot values are reported evidence of configured ceilings only: 10 RPM, 100 RPD, 8,000 TPM and 200,000 TPD, with no visible project override. A dashboard delayed by up to 15 minutes cannot show real-time headroom. The 58,010-token and 5,691-token reservations are local planning bounds. No live balance or provider usage was established in this work. A quiet period without an account-wide usage check cannot establish daily spend.

1. **Preflight.** Verify the key's Free-tier organization, project, model permission, actual limit types and effective ceilings, and document UTC observation timestamps. Arrange a quiet window covering all competing workloads. Confirm the provider's active quota/reset windows. Prefer provider-confirmed remaining balances. An alternative evidence package must document a defensible upper bound on the relevant window's prior usage, based on provider records and their coverage and timestamps, with a documented allowance for any lag. For example, evidence may span a provider-confirmed reset through a quiet window with complete delayed usage reconciled. Record the limits and the upper bound separately. If any required window or potentially unobserved usage cannot be bounded, stop before dispatch.
2. **Authorize a first pair.** Require at least the first pair's two attempts and 6,065 tokens of conservatively supported daily headroom and the approved effective per-minute and request headroom for each call. Account for separate input and output caps if configured. Freeze the two exact payloads, fixed order, model, cap, pace and the authorization window. Count every dispatched attempt before sending it, including timeouts, failures and rejected responses. Send at most one call at a time with at least 65 seconds between dispatches after completion. Leave the eight local probes outside provider accounting.
3. **Reconcile after each dispatch.** Capture provider request ID, UTC times, status, returned model, finish reason, prompt/completion/total usage and available rate-limit/reset headers. Require valid, consistent usage and status. Require interpretable headers for authorization-relevant current windows. Reject contradictory, missing or stale evidence, an unexpected model, incomplete or invalid output, completion above 1,024, measured prompt plus reserve beyond 6,500, or total beyond that call's reservation plus margin. Charge the attempt even if usage is unknown and stop. Retain its full reservation as a conservative unresolved charge. Stop on 429, other provider/transport failure, policy or validation failure and expiry. Never automatically retry or resume an interrupted run. Remaining-request and minute-token headers cannot prove daily-token headroom.
4. **Decide at the pair boundary.** Default to ending after the first matched pair. Continue only if the mentor and developer have expressly granted conditional continuation on this exact plan and the operator records both validated responses, observed usage and header checks, continued quiet-window and reset evidence, and sufficient conservative balance for every unopened reservation. For the ten remaining payloads the untouched starting reservation is 51,945 tokens. Local accounting subtracts a conservative charge for prior calls from the evidenced starting lower bound and checks applicable live provider signals. It may reduce confidence or stop the run. It cannot increase headroom or guarantee a provider balance. Recheck sufficiency and expiry before each next dispatch and between pairs.
5. **Bound the run and preserve evidence.** Cap the whole plan at 12 attempts and one exclusive ledger. Bind expiry to actual pacing and request/validation overhead. Require enough remaining time before each dispatch and pair transition, with the historical timing floor of 745 seconds for a full uninterrupted schedule as a minimum reference. Stop when an evidence or authorization window expires. Retain observed, failed and unattempted counts and the distinction between validated technical output and independent semantic judgment.

The implemented authorization record and command are below. At this design checkpoint, no executable approval record or live attempt ledger existed. The completed first-pair run is recorded above.

## Evaluation attribution and adjudication

| Review | Status |
| --- | --- |
| Claude v1 | Reported initial provisional AI-assisted diagnostic. Preserve separately as the first pass. |
| Claude v2 | Reported rubric revision accepted by the mentor as a completed AI-assisted diagnostic. No independent human validation or label approval follows from that acceptance. |

The Claude submissions and detailed per-case revisions were unavailable in the workspace. No scores or exact proposed edits are attributed to either version here. From the receipt-bound evidence, proposed human adjudication should confirm the waiver condition and separate thresholds for DD03, the later-term source and both required steps for DN03, both transfer pathways for DS01, and whether an authoritative NSS source resolves DL02. Record proposed changes separately with source version, physical pages, spans, and rationale. The frozen labels, archive and empty human template remain intact. Independent review and the prior holdout incident gates remain open.

## Verification results and proposed Git scope

| Check | Outcome |
| --- | --- |
| Focused Python tests for public metadata, reference reliability, grouped validation and pilot gates | 41 passed. Includes current offline checks of DN01, DN06 and DN07 and the known DD03, DN03, DS01 and DL02 cases. |
| Offline backend regression with hosted and local service opt-ins disabled | 295 passed, 12 opt-in skips and one existing FastAPI telemetry deprecation warning. |
| Frontend `npm run typecheck`, `npm test`, `npm run build` | Type check passed, 49 tests passed, and the production build succeeded. |
| Historical assets | All 34 frozen and 50 historical receipts verified, along with the three Phase 7C.3 historical stop artifacts, canonical Phase 7A packet and blank template, and the historical Phase 7B.1 guard replay. Holdout receipt verified as opaque bytes only. No historical or new attempt ledger was created. |
| Sanitized reproduction | Matched the new plan bytes and all 12 payload hashes, and reproduced the eight local guard decisions. |

The mentor approved offline engineering readiness, and the developer authorized the local commit of exactly these 22 paths. The checkpoint repeated the backend and frontend checks and the historical and sanitized replays. Generated wire bundles, raw data, secrets, reviewer submissions, cache and build outputs remain outside Git.

- Public API and prompt boundary: `apps/api/app/public_metadata.py`, `apps/api/app/answering/public_context.py`, `apps/api/app/answering/service.py`, `apps/api/app/answering/validation.py`, `apps/api/app/retrieval/public.py`, `apps/api/app/retrieval/routes.py`.
- Experiments and offline history: `scripts/audit_reliable_answer.py`, `scripts/evaluation/compact_answer.py`, `scripts/evaluation/compact_readiness.py`, `scripts/evaluation/hosted_readiness.py`, `scripts/evaluation/reliable_answer.py`, `scripts/evaluation/review.py`, `scripts/hosted_pilot.py`, `scripts/prepare_semantic_review.py`.
- New offline plan: `scripts/prepare_sanitized_pilot.py`, `eval/configs/phase10-sanitized-hosted-pilot.json`.
- Tests: `apps/api/tests/test_answering.py`, `apps/api/tests/test_hosted_pilot_readiness.py`, `apps/api/tests/test_public_metadata.py`.
- Documentation: `docs/PROJECT_STATE.md`, `docs/ENGINEERING_JOURNAL.md`, `eval/reports/phase10.2-hosted-readiness.md`.

## Bounded sanitized runner and authorization record

`verified_calls()` verifies a prepared bundle against the pinned manifest and holds the exact wire bytes for the allowlisted calls. `authorize()` validates durable signoffs. `check_runtime()` checks a separate operator-verified quota record immediately before execution. The CLI loads fixed replay contexts before reading minute evidence and uses the already inspected offline bundle, avoiding a tokenizer replay during the dispatch window. `execute()` creates one exclusive ledger and persists each attempt before sending it. The historical runner remains restricted to mock transport. [Runner](../../scripts/run_sanitized_pilot.py) · [Simulation tests](../../apps/api/tests/test_sanitized_pilot_runner.py)

| Authorization JSON fields | Required values and evidence |
| --- | --- |
| `decision`, `plan_sha256`, `allowed_payloads`, `mode` | `developer_and_mentor_approved`, exact sanitized digest `eb7d4a3ca67692282aa9f06ff7ae674ffcd29da4eb498cc1365ffb82b3ae41c9`, exact mapping from manifest call keys to wire hashes. Include only the initial two entries for `first_pair_only`, or all 12 for `conditional_full`. The manifest fixes order, cap, pace and reserves. |
| `operator`, `operator_ref`, `mentor_ref`, `developer_ref` | Operator identity must match `--operator`. Every reference has a sibling `filename` and `sha256`, with distinct role receipt digests. Each referenced JSON signoff has `role`, `actor`, `decision: "approve_sanitized_execution"` and `authorization_sha256`. The last is `authorization_digest()` over canonical sorted JSON of the normalized authorization minus the three role references. The operator signoff actor must match the operator field. |
| `scope`, `scope_ref`, `key_sha256` | Scope fields are `provider: "groq"`, `model: "openai/gpt-oss-20b"`, `organization`, `project` and `tier: "free"`. Scope evidence must substantiate permissions and link the local key to this account and project. Fingerprint the key locally. The runner checks it only after preflight and exclusive ledger creation, before constructing real transport. Keep the key and its fingerprint private. |
| `not_before_utc`, `expires_utc` | Explicit UTC timestamps for the signed authorization. A run requires runway within both this window and the separate runtime evidence window. |
| `max_attempts`, `total_token_reservation`, `largest_minute_reservation` | For the first pair use `2`, `6065`, `3222`. For conditional full use `12`, `58010`, `5691`. These are plan reservations, including each call's 512-token margin once. |
| `completion_cap`, `minimum_gap_seconds`, `stop_policy`, `quota_policy` | `1024`, `65`, `stop_on_first_failure_v2`, and either `evidence_required` or `bounded_free_tier_diagnostic`. The bounded policy is available only for the first pair with explicit signoff. |
| `ledger_name` | Exactly `phase10.2-sanitized-attempts-<full sanitized digest>.jsonl`. The CLI fixes the destination under ignored `data/processed` and refuses a second run for this plan. |

The operator provides the following **separate runtime JSON** next to the authorization and sibling receipts under ignored `data/processed`. A refreshed observation can change its evidence file, hash and validity timestamps without changing the role signoffs. Changes to signed fields require new signoffs.

| Runtime JSON fields | Evidence and rules |
| --- | --- |
| `authorization_sha256`, `operator`, `scope` | Match the signed digest, operator and account/model scope exactly. |
| `reviewed_utc`, `valid_until_utc`, `quiet_since_utc`, `quiet_until_utc`, `quiet_ref` | Record recent operator review and the receipted organization-wide quiet window, including other projects. The signed expiry, quiet window and durable runtime/daily evidence deadlines must cover the remaining schedule. Initial runway is at least 105 seconds for two attempts and 955 seconds for 12. Minute observations need 20 seconds at first dispatch. |
| `ceilings`, `limits_ref`, `split_token_limits` | Verify effective model limits at both organization and project scopes. Record `daily_requests`, `daily_tokens`, `minute_requests`, and `minute_tokens` in `ceilings`. With `split_token_limits: "present"`, also record both directional token ceilings in `minute_input_tokens` and `minute_output_tokens`. These are ceilings, kept separate from remaining balances. |
| `bounds` | With `evidence_required`, cover each applicable measure named in `ceilings`. Each bound has `method`, `observed_utc`, `valid_until_utc`, `value`, and a receipt. Use `provider_remaining` for a provider-backed lower bound. Use `reconciled_provider_usage` for a defensible usage upper bound with `window_start_utc`, `covered_from_utc`, and `covered_through_utc` spanning the provider-evidenced window start through observation. Support the stated validity against the source and intervening use. The runner imposes no fixed window start or duration. |
| `diagnostic_review_ref`, `usage_covered_through_utc` | Required only for bounded diagnostic use. Record what remains unknown, the source and cutoff of relevant provider usage/log evidence, any known competing traffic, and why the quiet window covers dashboard lag. The runner requires at least 15 minutes of quiet time at review and usage coverage through at least its start. Include any available valid bounds. A known shortfall or stale evidence blocks the run even in this mode. Delayed charts and ceilings alone do not establish a balance. |

### Handling uncertain Free-tier quota

Prefer provider evidence for every measure. If exact remaining quota is unavailable, the mentor and developer may separately authorize `bounded_free_tier_diagnostic` for **one matched pair only**. This accepts risk of provider rejection with verified Free-tier scope, effective ceilings, a receipted quiet window and usage review. It does not assert that the pair's 6,065 tokens are available. Unobserved initial daily balances are recorded as null. The first reply must be valid and its observed RPD and TPM must cover the single remaining attempt before the second call can proceed. The maximum remains two attempts, with a 1,024-token completion cap per call and at least 65 seconds after completion. Any failure ends the run. This mode has no continuation to a third call or later upgrade on the same ledger. Conditional full mode requires all applicable balances or defensible bounds and enough daily headroom for the entire 58,010-token reservation up front.

Groq documents RPD for the request limit, remaining and reset headers, and TPM for the corresponding token headers. They provide no TPD balance or RPM balance. The runner accepts in-range counter increases and decreases. It stops on malformed or missing headers, incompatible reported ceilings, insufficient reported RPD for pending calls, or insufficient observed TPM for the next reservation. It records the reset durations and gives no quota credit for the passage of time or a reset. Observed TPM is used conservatively with the operator's quiet-window evidence and 65-second pacing. It is a previous observation, with provider enforcement still authoritative. RPM and any directional token limits are covered by the verified profile, pacing and per-call caps. [Groq header semantics](https://console.groq.com/docs/rate-limits#rate-limit-headers) · [Groq project limits](https://console.groq.com/docs/projects#rate-limit-management)

Each valid response is charged measured total usage. Missing or contradictory results stop the run and charge at least that attempt's reservation. The ledger records the eight offline probes separately. It binds the runtime evidence digest and records attempts, validated responses, and complete pairs. No automatic retry or resume follows a stop, crash or expiry. The runner validates local evidence integrity and declared coverage. The operator and approvers must authenticate provider records and verify account activity. Simulations establish the local behavior only. Actual provider response compatibility and actual quota are unverified.

### Execution checklist and remaining developer actions

1. Confirm the operator, Free-tier organization and project, key fingerprint and GPT-OSS-20B permission. Decide whether to seek evidence-required first-pair or full mode, or explicit acceptance of the bounded first-pair uncertainty.
2. Prepare and inspect the exact ignored bundle **before** the short observation window. Reuse an already verified bundle and keep it private. The offline builder uses the pinned tokenizer overlay. The runner checks pinned wire hashes without rerunning tokenization.
3. Obtain new operator, mentor and developer signoffs on the durable contract and its expiry. Verify the bundle and durable authorization offline with `preflight`. No credentials are accessed and no ledger is created. The mentor's acceptance of offline engineering does not authorize dispatch.
4. Shortly before authorized execution, verify applicable provider ceilings, account-wide quiet and usage records, and gather the supported current bounds. Write and verify the separate runtime JSON and sibling receipts. Refresh only that record if minute evidence expires before dispatch. If neither approved policy has sufficient evidence, stop before dispatch.
5. Only with explicit live approval, run `execute` with the exact reviewed bundle and records. Allow the pace and time checks to run. After any stop or interruption, preserve the one-time ledger and review failed, completed and unattempted records. Never rerun the same ledger or interpret a syntactically validated answer as an independent judgment.

Print the exact schemas without creating approval or runtime records:

```powershell
& ./.venv/Scripts/python.exe -c "import json; from scripts.run_sanitized_pilot import Authorization, RuntimeQuota; print(json.dumps([Authorization.model_json_schema(), RuntimeQuota.model_json_schema()], indent=2))"
```

With the above prerequisites, the commands are:

```powershell
$env:HF_HUB_OFFLINE = '1'
$pilotBundle = 'data/processed/phase10.2-sanitized-pilot-reviewed.json'
$pilotApproval = 'data/processed/sanitized-authorization/approval.json'
$pilotRuntime = 'data/processed/sanitized-authorization/runtime-quota.json'
$env:PYTHONPATH = (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path
& ./.venv/Scripts/python.exe -m scripts.prepare_sanitized_pilot --output $pilotBundle
& ./.venv/Scripts/python.exe -m scripts.run_sanitized_pilot preflight --operator '<authorized operator>' --bundle $pilotBundle --approval $pilotApproval
# Future execution after separate authorization. Preflight also accepts --runtime-quota for an offline check.
& ./.venv/Scripts/python.exe -m scripts.run_sanitized_pilot execute --operator '<authorized operator>' --bundle $pilotBundle --approval $pilotApproval --runtime-quota $pilotRuntime
```

The targeted sanitized and historical runner suite passed **45 tests**. The full offline backend suite passed **334 tests with 12 opt-in skips** and one existing telemetry deprecation warning. A fake clock advanced beyond the first minute observation and the operator replaced it while all three signoff files stayed byte-identical. The evidence-required first-pair and conditional simulations completed two and 12 attempts. The bounded diagnostic completed two while preserving unknown daily-token headroom as null. Simulations also covered replenishing and irregular counters, incompatible limits, insufficient and missing headers, missing evidence, expiry of authorization or runtime evidence between pairs and the existing attempt/transport safeguards. Replaying the historical and sanitized captures reproduced their original digests with eight local guards each. Historical stop receipts matched. These offline engineering checks preceded the separately authorized live pair.

The approved runner checkpoint scope is exactly five paths. The two new paths are `scripts/run_sanitized_pilot.py` and `apps/api/tests/test_sanitized_pilot_runner.py`. The three modified paths are `docs/PROJECT_STATE.md`, `docs/ENGINEERING_JOURNAL.md` and this report. No payloads, credentials, approval records, evidence files or attempt ledgers are in scope.

The mentor recommends `first_pair_only` with `bounded_free_tier_diagnostic`. The prepared bundle was replayed offline. Only the two initial DD02 requests are in the unsigned review proposal. The developer still needs to verify and bind the real operator, organization, project, key fingerprint and scope receipt before calculating the durable authorization digest. Current quota evidence and genuine live signoffs are separate pending inputs. The proposal and provider evidence remain in ignored local storage.
