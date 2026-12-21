# Phase 7 engineering checkpoint verification

**Phase 7 offline engineering is approved by the mentor and developer for the local Git checkpoint. Phase 8 has not started.** The mentor accepted the Phase 7C.3 pre-dispatch stop. This checkpoint made zero hosted generation requests, left production defaults and pilot controls unchanged, and verified the holdout through its opaque receipt. The Phase 7A holdout parsing incident and its remediation remain documented. Hosted validation, live PostgreSQL inventory revalidation, independent semantic judgments, provisional label approval, and undemonstrated exercises and teach-back remain open. [Phase 7C.3 preflight](phase7c.3-pilot-execution.md) · [Holdout incident](phase7b.1-holdout-isolation.md)

## Consolidated comparison

Rank and context comparisons use the same 30 provisional development cases, including 25 evidence-bearing cases with 30 expected evidence units. Candidate coverage measures complete labeled units found in a candidate pool. Hit@k counts cases with any evidence in the top k, and MRR@10 uses the first matching rank per evidence-bearing case. Retrieved units count span coverage at rank five. Admitted units count evidence surviving whole-chunk budget selection. Strict matching requires the applicable anchor set in one candidate. Collective matching permits coverage across candidates. Precision and independent semantic scores remain unavailable.

| Ranking configuration | Candidate units / 30 | Hit@5 / Hit@10, each out of 25 | MRR@10 | Retrieved units at 5 / 30 | Heuristic admitted / 30 | Tokenizer admitted / 30 |
|---|---:|---:|---:|---:|---:|---:|
| Phase 4 dense reference and later dense pool | 27 | 21 / 22 | .5963 | 26 | 17 | 26 |
| Phase 5 PostgreSQL `ts_rank` | 27 | 19 / 20 | .6317 | 23 | 17 | — |
| Phase 5 dense + `ts_rank` RRF | 28 | 21 / 23 | .6594 | 25 | 18 | 25 |
| Phase 5.1 BM25 | 29 | 20 / 22 | .6987 | 24 | 18 | — |
| Phase 5.1 dense + BM25 RRF | 29 | 23 / 23 | .7100 | 28 | 22 | 28 |
| Exact-identifier union in original order | 30 | 23 / 23 | .7100 | 28 | 22 | 28 |
| Phase 6A MiniLM, dense | 27 | 20 / 21 | .7090 | 25 | 22 | — |
| Phase 6A MiniLM, `ts_rank` union | 28 | 20 / 22 | .7214 | 25 | 22 | — |
| Phase 6A MiniLM, BM25 union | 29 | 20 / 22 | .7214 | 25 | 22 | — |
| Phase 6A MiniLM, identifier union | 30 | 20 / 22 | .7214 | 25 | 22 | — |
| Phase 6A.1 BGE, dense | 27 | 22 / 22 | .7867 | 27 | 23 | 27 |
| Phase 6A.1 BGE, `ts_rank` union | 28 | 23 / 23 | .7680 | 28 | 22 | 28 |
| Phase 6A.1 BGE, BM25 union | 29 | 24 / 24 | .7833 | 29 | 22 | 29 |
| Phase 6A.1 BGE, identifier union | 30 | 25 / 25 | .7967 | 30 | 22 | 30 |

Dense candidate coverage comes from the Phase 5 depth-20 pool. Phase 4 saved rank-five and rank-ten results. Exact identifiers raised union coverage from 29 to 30 by adding the missing Reinforcement Learning row. Appending that candidate left the original fused prefix unchanged. BGE placed both pinned course rows at rank three where available. The heuristic excluded them. Phase 6B.1 changed only admission estimates and admitted both under the same 6,500-unit budget. The Phase 3 increase from 14 to 18 refers to 20 expected units in 17 answerable cases. The increase from 14 to 19 refers to 21 expected units across 20 regular cases, including the NSS conflict unit. [Phase 4 baseline](phase4-baseline.md) · [Phase 5 checkpoint](phase5-checkpoint-verification.md) · [Phase 6 checkpoint](phase6-checkpoint-verification.md)

### Answer and request evidence

| Stage | Measured outcome | Interpretation |
|---|---|---|
| Phase 4 original answer archive | 30 regular records, including 15 answered, 14 abstentions and one conflict, plus two answered oracles. 28 historical provider attempts reported 62,763 total tokens across both cohorts. | Archived status and provider accounting. Technical citation identity passed for 17 resolved references. |
| Phase 7A | All 32 archived responses, 39 draft claims or qualifications and the empty judgment template reproduced. The separate DN09 packet covers 16 saved contexts. | The claim inventory supports review. Human correctness, completeness, support and abstention scores are unsubmitted. |
| Phase 7B.1 | The reference extractive contract checks exact quotation, declared parts and known incompatibilities. Paired replay reproduced 16 DN09 guard outcomes and two DL02 conflict contexts. | Verbatim text and provenance prevent rewritten claims in this contract. Choosing a relevant, sufficient excerpt still requires judgment. |
| Phase 7C.1 | 150 case-arm rows. 106 fit the local cap, 25 were over, and 19 resolved locally. The original extractive arm fit 2 of 25 model-bound requests. | Serialized wire and messages-plus-schema estimates under the same allowances and completion reserve. |
| Phase 7C.2 | D original fit 26/26 model-bound requests, E extractive fit 2/25, and F compact fit 26/26. Local guard counts were 4, 5 and 4 respectively, out of 30 per arm. Median reserved estimates were 6,068.5, 16,327 and 4,185. | D and F use the same BGE/identifier ranking and tokenizer admissions. The F architecture groups duplicate physical spans and produces excerpt IDs. Provider acceptance remains unmeasured. |
| Phase 7C.3 and this checkpoint | Zero hosted attempts, zero completed hosted pairs, zero calibration samples. Eight local guard probes reproduced. | Hosted technical success rates, actual provider tokens, hidden reasoning cost, latency and paired semantic scores are unavailable (null). |

For Phase 7C.2 D, whole admitted chunks expose 30/30 expected units by either convention. For E and F, scope-compatible **selectable** excerpts expose 26/30 strictly and 29/30 collectively. F retains 2,851 distinct spans compared with E's 2,923 entries. The sendable F cases account for 26 strict and 28 collective units out of the same 30. There is no model-selected evidence measurement for E or F. The two exact NSS excerpts come from a local guard. For D, 30 admitted units remain a context measure. An answer can support only a subset or interpret passages incorrectly. Local reserved-size estimates and visible completion probes differ from historical provider usage and from the provider’s unmeasured accounting for the revised requests. [Phase 7C.1 audit](phase7c.1-readiness.md) · [Phase 7C.2 comparison](phase7c.2-compact-readiness.md)

The AI-assisted mentor notes flag DD03’s attribution of the 75% figure to the wrong waiver, DS01’s missing partner-institution pathway, DM03’s missing justification, DN03’s wrong-term citation and DL02’s incomplete conflict explanation. They found both oracles supported by the supplied evidence, nine answerable abstentions without sufficient admitted evidence, and five appropriately withheld cases. Newer FAQ admission changed the original DN09 guard in five configurations without establishing present applicability. These are AI-assisted case observations. The original template and independent human scores remain empty. [Mentor findings](phase7a-mentor-findings.md) · [Original review packet report](phase7a-semantic-baseline.md)

## Verification results and preserved receipts

| Verification | Result |
|---|---|
| Frozen corpus | All **34 explicit frozen receipts** passed, comprising 10 baseline-pinned input/output or tokenizer digests and 24 source PDFs. The loader also includes the baseline file and coverage registry in the snapshot identity. Snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` has 905 fixed and 1,417 structured chunks. |
| Stored embeddings | The historical Phase 6 read-only inventory receipt verifies 2,322 384-dimensional vectors bound to configuration `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490`. A fresh connection to the configured loopback PostgreSQL endpoint was refused before SQL. The Docker Linux engine pipe was absent and `docker desktop start --timeout 25` failed because the launcher registry entry was missing. Recorded inventory only. |
| Phase 4–6 archives | The 50 file receipts in the Phase 6 checkpoint index matched, including the original Phase 4 reference, Phase 5 captures and Phase 6 reranking/admission records. The Phase 6 vector inventory digest matched `e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec`. Historical results were receipt-verified here. |
| Phase 7A | All four files in the regenerated packet directory matched canonical bytes. This includes the review packet, DN09 context trace, technical receipt and original empty template. |
| Phase 7B.1 | The new paired-guard replay matched the canonical capture byte for byte. The archived extractive schema digest and generated schema matched. |
| Phase 7C.1–7C.2 | The C1 audit and both pilot plan receipts matched. The fresh C2 comparison and worksheet matched canonical bytes. The approved C2 replay rebuilt 12 exact payloads and eight local guard outcomes without dispatch. |
| Phase 7C.3 | The preflight, zero-attempt paired comparison and source-linked local review packet retained their checksums and shared plan binding. The execution approval record and hosted attempt ledger are absent. |
| Authorization | Against the exact approved plan, seven offline negative cases failed before replay, credential access or HTTP client creation. They covered absent and unapproved records, expired approval, each of the three quota minima short by one, and a mismatched plan digest. All fixtures were invalid, temporary, and isolated from the approval path. The suite also exercised a mocked provider error and no resend. |
| Holdout boundary | The development reader checked both normalized receipts and parsed 30 provisional development cases. The holdout was checked by opaque digest. Synthetic fixtures exercised malformed but hash-matching holdout bytes, receipt tampering, split authorization and the parse boundary. The recorded Phase 7A incident involved three legacy tests parsing actual holdout labels into pytest. No holdout retrieval, generation or evaluation was observed then, and the evidence does not establish any exposure beyond in-process access. |
| Dependencies and regression | `pip check` found no broken requirements. The offline suite passed **279 tests** with **12 opt-in skips**, no deselections and one existing FastAPI/OpenTelemetry deprecation warning. Skips covered six disposable PostgreSQL tests, one cached BGE embedding test, one local CPU reranker test, two CUDA reranker tests, one tokenizer-overlay opt-in test and one hosted Groq test. The tokenizer ran separately in the C2 replay. No skipped live test is counted as passed. |
| Serving and Git | Production API, migrations, prompts, retrieval/answer CLI, baseline configuration, dependency pins and data manifests matched the approved Phase 6 checkpoint. The intentional Phase 7 change in `scripts/evaluate.py` isolates development parsing. The historical Phase 5 source seal still requires the Phase 6 checkout when reproducing original execution. |

The originally approved C2 plan remains `c592fa150436ee32a248e2e26b4c2094ae92da50c87bf27bb908892ad5fa73d1`. Its comparison is `663148b4b5a4a5deb7da43266ae403ef14727724ede0beb63484675a875d72b5` and its predecessor audit is `f49de19366ef7601609aaea3c2422ab4c27a5622aca2cdfc427c10f9ff6e2dc1`. The preserved Phase 7C.3 preflight is `1030f04ea3b036c075e163d0d7180878d68010ab72876483617686d3af7a78d5`. The planned 12 GPT-OSS-20B requests still require at least 12 remaining daily requests, 64,422 remaining daily tokens, 6,730 available tokens per minute, an approved UTC expiry and the 65-second gap. Groq documents standard remaining-request headers for the daily request window and remaining-token headers for the minute window. These headers do not establish remaining daily tokens. The authenticated Console showed configured limits and historical activity in Phase 7C.3. Neither establishes authoritative remaining balances. This checkpoint's replay used no Groq credentials and sent no inference request. [Exact plan](../configs/phase7c2-hosted-pilot.json) · [Groq rate-limit headers](https://console.groq.com/docs/rate-limits#rate-limit-headers)

## Source review and execution flow

Production `POST /answer` runs one query through the frozen snapshot retriever, applies fixed top-five whole-chunk admission and the registry guard, then validates the original three-field model response and resolves citations. Dense exact pgvector retrieval, the existing heuristic, original GPT-OSS-20B prompt and the 1,024 completion reserve remain the defaults. Phase 5 FTS and RRF remain explicit options. BM25, identifier augmentation, reranking and tokenizer admission have offline paths. Phase 7 experiments receive saved rankings and admitted sources. They never replace the production route.

| Source and function | Inputs, outputs and limits |
|---|---|
| `prepare_semantic_review.build_bundle`, `admitted_sources`, `claims_for` | Consume the pinned archive, development manifest, draft claim offsets and frozen sources. Validate record identities, claims and citation spans. Produce a review packet, a DN09 comparison and an empty human judgment template. The draft inventory provides no human assessment. [Bundle](../../scripts/prepare_semantic_review.py#L203) · [Source spans](../../scripts/prepare_semantic_review.py#L43) · [Claims](../../scripts/prepare_semantic_review.py#L58) |
| `validate_completion`, `resolve_citations` | Check original status and inline citation IDs against the structured list and admitted chunks. Return trusted source metadata. Claim-level entailment requires independent assessment. [Production validation](../../apps/api/app/answering/validation.py#L28) |
| `parse_draft`, `validate_draft`, `finish_candidate`, `render` | Parse strict structured selections, reject duplicate or missing part accounting and mismatched scope, verify exact text, and render validated quotations and resolved source identities. Part-level bookkeeping depends on caller-provided parts. Primary experiments use a whole-query part. An authentic quote can still be irrelevant or incomplete. [Reference validation](../../scripts/evaluation/reliable_answer.py#L227) · [Rendering](../../scripts/evaluation/reliable_answer.py#L296) |
| `asks_current_applicability`, `requested_scope`, `establishes_current_scope` | Detect named-source reporting versus current applicability, normalize known scope and require verified cohort and date support where needed. Text patterns and metadata can miss unseen phrasing or uncertain supersession. [Compact detector](../../scripts/evaluation/compact_answer.py#L61) · [Scope checks](../../scripts/evaluation/reliable_answer.py#L137) |
| `assess_coverage`, `candidate_guard`, `nss_conflict_claims` | Apply the frozen coverage registry, return local abstentions or conflicts, and attach both exact NSS excerpts when present and admissible. Unknown coverage or applicability can still require abstention. [Coverage registry use](../../apps/api/app/answering/coverage.py#L46) · [Experimental guards](../../scripts/evaluation/reliable_answer.py#L273) |
| `FrozenSources.excerpts`, `distinct_excerpts`, `grouped_messages` | Verify snapshot and chunk provenance, enumerate complete cleaned sentences or table rows and collapse duplicate physical spans. Serialize scope once per document and expose numbered quotes. Individual boundaries can split multi-segment or continuous anchors. [Frozen catalog](../../scripts/evaluation/reliable_answer.py#L174) · [Compact serialization](../../scripts/evaluation/compact_answer.py#L72) |
| `run_compact`, `restore_draft` | Accept the question, frozen admitted context and injected generator. Restore IDs to server-held exact spans and call shared validation/rendering. Reject invented IDs. There is no free-text answer field in the model contract. [Restore and run](../../scripts/evaluation/compact_answer.py#L102) |
| `build_context`, `measures`, `capture` | The serving builder greedily admits whole chunks under the heuristic and completion reserve. The offline capture checks the larger of two pinned local token estimates plus allowances and reserve against 6,500. It keeps oversized rows for reporting. Estimates give no provider guarantee. [Production context](../../apps/api/app/answering/context.py#L70) · [Estimator](../../scripts/evaluation/hosted_readiness.py#L120) · [Capture](../../scripts/evaluation/compact_readiness.py#L44) |
| `load_plan`, `require_approval`, `verify_replay`, `execute`, `quota_stop`, `response_record` | Verify plan and artifact hashes, eligibility, recomputed bytes, guards, valid attestation and quota. A future authorized execution uses an exclusive fsynced attempt ledger, one HTTPS attempt per row, and stops on errors, budget or quota violations and expiry. The approval record validates attested values. The operator still needs authoritative quota evidence. [Plan and approval](../../scripts/hosted_pilot.py#L75) · [Replay](../../scripts/hosted_pilot.py#L132) · [Execution](../../scripts/hosted_pilot.py#L254) |
| `evaluation_inputs`, `read_development`, `select_cases` | Route ordinary evaluation to the reader that checks opaque receipts and parses development only. Explicit final access and independently approved labels gate real holdout execution. [CLI boundary](../../scripts/evaluate.py#L233) · [Reader](../../scripts/evaluation/dataset.py#L125) · [Final gate](../../scripts/evaluation/dataset.py#L225) |

The evaluation flow is receipt verification → saved ranking and admission selection → registry/scope guard → reference or grouped prompt → intercept and count exact wire bytes → record budget eligibility → evaluate source overlap using provisional labels. Replay stops at the interception point. An authorized future run must recheck approval and payloads before credential access. A returned compact selection would travel from excerpt ID to frozen offsets to verified claim to rendered citation. Independent humans review the complete answer afterward.

The following source excerpts identify the decision boundaries.

```python
# scripts/evaluation/compact_answer.py:105
excerpt = excerpts.get(f"E{selection.excerpt_id}")
if excerpt is None:
    raise CandidateError("unknown_or_mismatched_evidence")

# scripts/evaluation/reliable_answer.py:260
if not compatible(item.document, request, scope):
    raise CandidateError("citation_scope_mismatch")

# apps/api/app/answering/context.py:90
if candidate_size + completion_tokens > budget_tokens:
    excluded.append(ExcludedEvidence(item.rank, item.chunk_id, "context_budget"))
    continue

# scripts/hosted_pilot.py:256
approval = require_approval(approval_path, plan, digest, now())
sources, settings, cases = verify_replay(plan, rows)
approval = require_approval(approval_path, plan, digest, now())
```

In `read_development`, `for split in ("holdout", "development")` checks both digests before `Case.model_validate_json` parses the last-read bytes, which belong to development. The synthetic malformed-holdout fixture guards the boundary. [Development reader](../../scripts/evaluation/dataset.py#L125)

## Open requirements and roadmap audit

- Complete independent semantic review of the 30 regular archive records and two separate oracles with receipt-bound judgments. Keep abstentions, conflicts and technical failures separate. Independently approve all provisional source labels. Retain the Phase 7A incident record and resolve its impact on the final evaluation before authorizing holdout access.
- Establish authoritative quota and valid time-bounded approval before executing the exact pilot. Verify actual provider acceptance of the compact JSON schema, estimate deltas, completion and hidden reasoning accounting, and paired original-versus-compact correctness, completeness, readability, grounding and citations. Leave the compact candidate experimental.
- DN03 still ranks the earlier notice first, while both later-term sentences are now selectable. The one-space gap between offsets 1478 and 1479 defeats the frozen continuous anchor. DS02 reached named-FAQ request capture without generation. DN09 abstained across the saved contexts and controlled fixtures. Generalization to unseen current-policy phrasing and metadata is unverified.
- BGE clipped 260 of 933 unique reranker pairs at 512 tokens. The saved strict-anchor check found no additional lost anchors in that cohort. The matched GPU rerank medians were 395 ms for MiniLM and 719 ms for BGE with identical pair inputs. These are component times. End-to-end request latency and clipping effects on unseen evidence remain open.
- Restore or identify more authoritative sources for quarantined material and ambiguous policy or cohort applicability. Preserve the documented withheld cases, incomplete sources and version qualifications. Personal exercises and teach-back remain open.

**Conversational RAG audit.** The product purpose is question answering over institutional evidence. The current API reads one `query` with literal filters. The prompt builder emits one system and one user message. The web directory has a placeholder, and there is no conversation ID, turn history, follow-up resolution or session store in application code. Per the mentor's direction, the original conversational requirement is deferred to an optional Phase 8 extension. Preserve the stateless single-turn route as the baseline. [Project specification](../../docs/project-spec.md) · [Answer API](../../apps/api/app/answering/routes.py#L16) · [Request model](../../apps/api/app/answering/contracts.py#L14) · [Prompt builder](../../apps/api/app/answering/context.py#L30)

1. **Phase 8** starts with a single-turn frontend. Mock-based frontend work can proceed independently. Before real backend integration, restore local PostgreSQL connectivity and verify the existing active snapshot, embedding configuration, membership and stored vector inventory through the read-only path. Show source scopes and citations, distinguish abstention, conflict and technical errors, and make evidence review accessible. Conversational RAG remains an optional extension with an explicit history and privacy contract, turn-scoped provenance tests and a separate evaluation.
2. **Phase 9** establishes reproducible deployment, secrets and least-privilege access, local and production-safe integration checks, monitoring, quota handling, end-to-end latency and load measurements, backup/restore and rollback. Verify the frozen corpus and serving choices in the release environment.
3. **Phase 10** independently reviews labels and archived answers, resolves the holdout incident disposition, defines success measures and acceptance tolerances before testing, and freezes the chosen corpus, code, configuration and judging procedure. Authorize any final holdout execution explicitly with approved labels and one sealed run. Preserve receipts and report judged, unjudged, abstention and failure denominators.

Adoption of an experimental component requires approved development evidence that it improves the intended metrics without unacceptable grounding, applicability, abstention, latency or cost regressions. An answer-contract change also requires provider/schema compatibility, measured token headroom and independent paired semantic review. An estimator change requires calibration and a safe budget margin. Require rollback and operational checks before promotion. Personal mastery, checkpoint approval and deployment readiness are separate decisions.

## Reproduction commands

Run from the workspace root with fresh ignored paths. The checkpoint used the following commands, plus independent byte comparisons and read-only local inventory preflight.

Answer CLI examples elsewhere in the project documentation can invoke hosted generation when a local guard does not resolve the question. Execute those examples only with appropriate hosted authorization. The Phase 5 and Phase 6 handoff instructions describe historical work.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
$env:ASK_IIITDM_LIVE_DB = '0'
$env:ASK_IIITDM_LIVE_MODEL = '0'
$env:ASK_IIITDM_LIVE_RERANKER = '0'
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m pytest -q -rs --ignore=data/processed
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review build --output-dir data/processed/phase7-checkpoint-phase7a-replay
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review verify --output-dir data/processed/phase7-checkpoint-phase7a-replay
& ./.venv/Scripts/python.exe -m scripts.audit_reliable_answer --output data/processed/phase7-checkpoint-phase7b1-guards.json
$env:PYTHONPATH = (Resolve-Path data/processed/phase3-budget-review/tokenizer).Path
& ./.venv/Scripts/python.exe -m scripts.evaluation.compact_readiness --output data/processed/phase7-checkpoint-phase7c2-comparison.json
& ./.venv/Scripts/python.exe -m scripts.phase7c2_review_worksheet --output data/processed/phase7-checkpoint-phase7c2-worksheet.md
& ./.venv/Scripts/python.exe -m scripts.hosted_pilot replay --phase 7c2
git diff --check
git diff --cached --name-only
git status --short --branch
```

`load_frozen_corpus` was invoked directly to verify the 34 pinned corpus inputs and frozen chunk provenance. The attempted fresh inventory used `retrieval_connection` restricted to the configured loopback DSN and a repeatable-read, read-only transaction as in the historical inventory. The handshake was refused before transaction setup. `docker compose ps -a` and `docker desktop start --timeout 25` identified the missing local engine. No database repair, migration or ingestion was run.

The checkpoint also invoked `verify_historical_receipts(SavedContexts())`, compared seven fresh files by bytes, checked the two pilot plan digests and three Phase 7C.3 artifact digests, and checked that the revised approval and attempt-ledger paths remain absent. For the negative authorization checks it loaded the exact plan and intercepted replay, credentials and the HTTP client with fail-fast test doubles. All seven negative scenarios failed at the approval gate. Test fixtures stayed outside the project approval path.

| Fresh ignored replay | SHA-256 shared with canonical capture |
|---|---|
| `phase7-checkpoint-phase7a-replay/technical-verification.json` | `6eeef55cce5caab30157fda3ff14b991e6eb092a4e36e754ee1036095283ab1f` |
| `phase7-checkpoint-phase7a-replay/semantic-judgments.template.json` | `09f91d4cd72d2e3b8a155794c54a2d2fd8974d2862d0871da6b0a09894c843c7` |
| `phase7-checkpoint-phase7b1-guards.json` | `e65fe75124925e4468cd95cdda8abbd5bfc5b3b4f1aeb467e948581b0572e3f8` |
| `phase7-checkpoint-phase7c2-comparison.json` | `663148b4b5a4a5deb7da43266ae403ef14727724ede0beb63484675a875d72b5` |
| `phase7-checkpoint-phase7c2-worksheet.md` | `1baaac00763a4ecbde1b9d9c1be391389bed78072a8409df5bf533792ce854c5` |

## Proposed Git checkpoint

The starting checkpoint on `main` is `ab3e3affaaab65d5060c213c4334f00413704901`. The mentor approved, and the developer authorized, a local commit of **6 modified files and 24 new files**. The approved message is `feat: add offline answer reliability and compact evidence selection experiments`. The table records the approved pre-commit scope.

| Proposed file | Reason |
|---|---|
| `apps/api/tests/test_evaluation.py` | Synthetic split, gate and receipt tests replace actual holdout parsing. |
| `apps/api/tests/test_hybrid_retrieval.py` | Uses opaque synthetic holdout bytes for boundary and tamper tests. |
| `docs/ENGINEERING_JOURNAL.md` | Records experiments, incident, verification and open ownership work. |
| `docs/PROJECT_STATE.md` | Records checkpoints, defaults, limitations and the Phase 8–10 handoff. |
| `eval/datasets/v1/review.md` | Clarifies explicit authorization on the holdout label-review path. |
| `scripts/evaluate.py` | Routes development workflows through the hash-only boundary and gates holdout parsing. |
| `apps/api/tests/test_compact_answer.py` | Covers ID selections, scope/applicability, rendering and worksheet integrity. |
| `apps/api/tests/test_hosted_pilot_readiness.py` | Covers exact wire budgets, fail-closed approval and mock-only transport/usage behavior. |
| `apps/api/tests/test_reliable_answer.py` | Exercises reference extractive validation and frozen guard contexts. |
| `apps/api/tests/test_semantic_review_packet.py` | Tests archive provenance, judgment and opaque parser boundaries. |
| `eval/configs/phase7a-claim-inventory.json` | Pins draft archived claim offsets. |
| `eval/configs/phase7c1-hosted-pilot.json` | Preserves the historical superseded proposal for offline replay. |
| `eval/configs/phase7c2-hosted-pilot.json` | Pins the approved conditional plan and exact payload digests. |
| `eval/reports/phase7a-mentor-findings.md` | Separates AI-assisted notes from independent human reviews. |
| `eval/reports/phase7a-semantic-baseline.md` | Documents the archived review bundle and denominators. |
| `eval/reports/phase7b.1-answer-reliability.md` | Documents the reference contract, guard tests and semantic limits. |
| `eval/reports/phase7b.1-holdout-isolation.md` | Preserves the parsing incident and remediation. |
| `eval/reports/phase7c.1-readiness.md` | Records the original request sizing and limitations. |
| `eval/reports/phase7c.2-compact-readiness.md` | Records grouped-contract sizing, boundary diagnostics and pilot replay. |
| `eval/reports/phase7c.3-pilot-execution.md` | Records the fail-closed preflight and absent hosted results. |
| `eval/reports/phase7-checkpoint-verification.md` | Consolidates evidence, verification and handoff. |
| `scripts/audit_reliable_answer.py` | Replays saved development contexts and paired guard diagnostics. |
| `scripts/evaluation/compact_answer.py` | Adds the versioned grouped excerpt-ID contract. |
| `scripts/evaluation/compact_readiness.py` | Replays D/E/F, accounts for wire sizes and traces excerpt boundaries. |
| `scripts/evaluation/hosted_readiness.py` | Captures real request objects offline and verifies historical receipts. |
| `scripts/evaluation/reliable_answer.py` | Provides the reference extractive guard, strict validation and rendering. |
| `scripts/evaluation/reliable_answer_prompt.txt` | Versions the reference extractive prompt. |
| `scripts/hosted_pilot.py` | Binds receipts, authorization, quota checks, offline replay and single-attempt dispatch. |
| `scripts/phase7c2_review_worksheet.py` | Builds the development-only 32-record human-review worksheet. |
| `scripts/prepare_semantic_review.py` | Rebuilds the original archive review packet and empty template. |

The scan checked 151 Git-visible paths and all 30 approved files. It found zero prohibited paths and no common provider-key, Git token or private-key signatures in the approved text. The example environment file, checked-in tokenizer asset and data-directory placeholders are unchanged. Raw PDFs, model weights, caches and generated corpus text and captures remain outside the approved scope. Canonical and replayed packets and audits stay under ignored `data/processed`. The local checkpoint authorization excludes a remote push.

The commit check compares the staged Git blobs of both pilot plans and the Phase 7A claim inventory directly against their SHA-256 receipts. These pins require LF-preserving working copies for replay on Windows. A checkout with `core.autocrlf=true` can rewrite the working copy despite exact bytes in Git. Use an LF-preserving verification checkout.
