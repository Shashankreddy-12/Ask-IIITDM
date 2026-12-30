# Phase 8 · Frontend, database recovery and local verification

The mentor and developer approved the verified Phase 8.1–8.3 engineering checkpoint for continued development and authorized the exact 25-file local commit. The browser assistant is anonymous and single-turn. Verification used synthetic frontend fixtures and real local retrieval with a deterministic generator. Hosted generation requests were **zero**. Phase 8.4 conversational RAG remains deferred.

## Starting point and invariants

The workspace started clean on `main` at `05a1f897dc5cf33739df739213dc22783c161f86`. `AGENTS.md` was absent. The prerequisite review used the project state, engineering journal, architecture, specification and Phase 7 checkpoint. `apps/web` contained a placeholder. Node.js **24.21.0** and npm **12.2.0** resolved React **19.3.1**, TypeScript **5.9.3**, Vite **7.3.8**, Tailwind CSS **4.3.5**, Vitest **4.1.12** and React Testing Library **16.3.3** in a project-local npm lockfile. Tailwind uses its Vite plugin. [Vite Node compatibility](https://v7.vite.dev/guide/migration) · [Tailwind Vite setup](https://tailwindcss.com/docs/installation/using-vite)

`load_frozen_corpus` verified **34** pinned digests and the frozen provenance. `verify_historical_receipts(SavedContexts())` verified **50** Phase 4–6 receipts plus the Phase 7 sources it binds. `read_development` used the opaque holdout hash and parsed the 30 provisional development cases. The actual holdout labels were neither parsed nor evaluated. Synthetic tests covered parse isolation, receipt tampering and split authorization. The earlier Phase 7A incident and remediation remain part of the historical record. [Holdout incident](phase7b.1-holdout-isolation.md) · [Historical checkpoint](phase7-checkpoint-verification.md)

The Git comparison covered the backend, serving prompt and settings, scripts, data, evaluation configurations, datasets, historical reports and Compose definition. Dense exact retrieval, fixed top five, the 6,500-unit heuristic, original GPT-OSS-20B contract and 1,024 completion reserve are the approved serving defaults. The evaluation experiments and hosted pilot authorization and quota gates retain their historical scope. No experiment rerun or hosted pilot dispatch was needed for Phase 8.

## Browser request and response flow

1. `QuestionInput` validates empty input and submits one trimmed question. `ScopeFilters.serializeFilters` sends selected programme, admitted batch, academic term, curriculum year and version values using exact FastAPI field names. Curriculum year is numeric. Blank options omit the corresponding predicate. Choices come from the frozen manifest and combine with AND. A programme or batch filter can exclude shared or unknown scope.
2. `useAnswer.submit` snapshots that request and reserves an `AbortController` synchronously to prevent duplicate submissions. The browser shows a single waiting state. A manual stop or a 45-second deadline ends the browser wait, which may leave server-side work in progress. Controller identity prevents a cancelled or obsolete response from replacing the current result. Each user submit yields at most one browser `POST`.
3. `createLiveClient.answer` uses Fetch to send `{ query, filters }` to `/api/answer` through the same-origin Vite proxy. FastAPI supplies the approved configuration. The client checks the complete `AnswerResult` at runtime, including citation metadata, valid physical pages and spans, and agreement between ordered unique `[S1]`-style references and returned citations. It handles validation, retrieval dependencies, generic service failures, structured provider failures, network errors, timeouts and malformed responses distinctly. `ServiceStatus` checks `/health` and `/ready` independently of `/answer`. Those probes establish backend and database readiness. Provider readiness needs separate evidence.
4. `AnswerPanel` shows the submitted question, selected scope and complete result. The four semantic statuses are answer, insufficient evidence, conflict and clarification needed. React renders answer content as text and converts only returned IDs into internal source links. `CitationCard` renders source version, programme, batch, one-based physical PDF pages, available dates and warnings. Verified institutional HTTPS hosts gate clickable official URLs. The linked PDF can change, and citation identity establishes provenance. Claim support and current applicability require review.

The `/answer` contract returns span offsets and qualification metadata. It currently has no excerpt text field. The browser displays the available citation data. An automatic `/retrieve` call could yield a different evidence selection than the admitted citations, so `/retrieve` was used solely as a diagnostic during local verification. The ordinary browser path has a single answer request. The application has no user account, stored session or history and the answer client omits credentials from requests.

| Location | Review entry point |
| --- | --- |
| [App.tsx](../../apps/web/src/App.tsx), [QuestionInput.tsx](../../apps/web/src/components/QuestionInput.tsx), ScopeFilters.tsx (historical file in `87157dc`, removed from the current interface) | Layout, question entry, explicit mock examples and literal scope serialization |
| [useAnswer.ts](../../apps/web/src/useAnswer.ts) | Submission state, cancellation and protection from stale results |
| [client.ts](../../apps/web/src/api/client.ts), [contracts.ts](../../apps/web/src/api/contracts.ts) | Fetch, deadline and failure mapping, runtime wire and citation checks |
| [config.ts](../../apps/web/src/api/config.ts), [mock.ts](../../apps/web/src/api/mock.ts), [vite.config.ts](../../apps/web/vite.config.ts) | Client selection, isolated synthetic fixtures and the development proxy |
| [AnswerPanel.tsx](../../apps/web/src/components/AnswerPanel.tsx), [CitationCard.tsx](../../apps/web/src/components/CitationCard.tsx) | Safe answer text, source association, metadata, URL validation and link caveats |
| [ServiceStatus.tsx](../../apps/web/src/components/ServiceStatus.tsx), [StatusMessage.tsx](../../apps/web/src/components/StatusMessage.tsx) | Liveness and readiness feedback, loading and request errors |

Native Fetch and a React hook keep the request boundary small and enable injected transport tests. The frontend uses a reviewed list of literal academic values instead of a new metadata endpoint or copy of the corpus. Review the filter list and approved hosts when the corpus changes. A same-origin path avoids CORS changes. The browser build includes only `VITE_ASK_` public configuration. Database credentials and Groq settings belong to the server.

## PostgreSQL recovery

Initial checks found the per-user Docker Desktop installation and selected `desktop-linux` context. The Linux engine named pipe was missing. The restricted shell could not inspect WSL. Host-level checks showed WSL default version 2 and stopped `Ubuntu-22.04` and `docker-desktop` distributions. Phase 7's refused handshake preceded SQL execution. Those facts explain the observed unavailability without establishing a data fault.

`docker desktop start --timeout 25` succeeded on the host. Docker Engine **29.9.2** exposed the existing exited `ask-iiitdm-db-1` container. Inspection confirmed that `ask-iiitdm_postgres_data` was its `/var/lib/postgresql/data` mount. `docker compose start --wait db` started the same container, which became healthy on `127.0.0.1:5432`. No container recreation, volume replacement, migration, corpus ingestion or embedding regeneration was used for recovery.

The verification confirmed that the DSN targets that loopback address, then used `retrieval_connection` and `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY`. It checked PostgreSQL **16.16**, pgvector **1.0.0**, the active pointer, the snapshot specification and limitations, and the embedding configuration semantics. `_verify_publication` round-tripped all frozen document and chunk provenance, verified complete membership and checked stored vector statistics. Every field of the live inventory matched the historical receipt payload.

| Inventory property | Verified live result |
| --- | --- |
| Active snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Embedding configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| Snapshot members | 905 fixed and 1,417 structured |
| Stored vectors | 2,322, with minimum and maximum dimension 384 |
| Norm extrema | `0.9999998665078736`, `1.000000140033722` |
| Vector storage bytes | `3,575,880` |
| Historical inventory file SHA-256 | `e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec` |

The historical receipt records inventory aggregates and identity. It contains no per-vector content digest. The phase verified equality at that recorded resolution plus the full frozen membership and provenance checks. [Historical inventory reference](phase6a.1-cross-encoder-comparison.md#verification-and-recommendation) · [Read-only verification function](../../apps/api/app/retrieval/ingestion.py)

## Implementation verification results

| Check | Outcome |
| --- | --- |
| `npm ci --offline --no-audit --no-fund` in a clean ignored directory | Lockfile installation verified |
| `npm run typecheck` | Passed |
| `npm test` | 43 passed across two files, 0 failed or skipped |
| `npm run build` | Passed, production assets generated |
| Chrome mock browser check | Desktop and 390 px mobile layouts, answer, conflict, abstention and service outage. Zero browser `/api` requests in mock mode. |
| Chrome local API check | Both probes returned 200. Real `/retrieve` returned three fixed hits for the literal `Jul-Nov 2025` term. The browser made one proxied `/answer` post and linked the returned source title, page and official URL. The generator was explicitly labelled a local fixture, with backend citation validation and resolution enabled. |
| Offline `pytest -q -rs --ignore=data/processed` | 279 passed, 12 skipped, 0 failed |
| Local PostgreSQL and cached BGE integration with the same pytest command | 286 passed, 5 skipped, 0 failed. The database test fixtures created disposable synthetic test databases, separate from the frozen corpus. |
| `pip check` and preserved receipt checks | No broken Python requirements. All frozen, historical and opaque split receipt checks passed. |

An initial TypeScript check after adding tests found three unsupported `exact` options on role queries. Removing those options restored the check. One concurrent frontend verification run had two test failures after a DOM test exceeded its five-second budget. The test runner now allows 15 seconds per test on the verification host. The browser harness initially treated the desktop scrollbar width as horizontal overflow. The corrected assertion compared document width to the viewport content width. Both Python test runs reported the existing OpenTelemetry deprecation warning. npm 12 blocked esbuild's postinstall script under its default script policy. The clean lockfile install and Vite build succeeded using the platform binary dependency.

The offline skips were six PostgreSQL cases, one cached embedding case, one hosted Groq case, one CPU and two CUDA reranker cases and one experimental tokenizer case. After recovery, the database and embedding checks passed. The hosted Groq case, reranker cases and experimental tokenizer case stayed skipped. No production hosted availability, quota, semantic quality or deployed performance result was collected.

## Preview and reproduction

From the repository root, launch the explicitly labelled synthetic preview in PowerShell.

```powershell
Set-Location apps/web
$env:VITE_ASK_MODE = 'mock'
npm.cmd ci
npm.cmd run dev
```

Visit [the local development app](http://127.0.0.1:5173). Choose a demo scenario and select **Ask IIITDM**. For the built mock version, run `npm.cmd run build` and `npm.cmd run preview` from the same directory. The screenshots are local ignored evidence under `data/processed/phase8-screenshots/`. The folder contains desktop preview, answer and conflict, mobile conflict, abstention and technical error, and the separate desktop local-test-double run.

The local test used `VITE_ASK_MODE=live` with `ASK_WEB_PROXY_TARGET=http://127.0.0.1:8018`. The Vite development server strips `/api` before passing the requests to loopback FastAPI. `VITE_ASK_API_BASE` selects a same-origin prefix for builds, defaulting to `/api`. Serve deployed builds behind a matching reverse proxy. Release serving belongs to Phase 9.

For local integration, save this isolated FastAPI entry point as `data/processed/phase8_local_api.py`. It injects a fixture generator and retains the existing retriever and answer validator. The `/retrieve` diagnostic and browser used the question “Where does the academic calendar list course registration dates?” with `filters.academic_term` set to `Jul-Nov 2025`. The diagnostic explicitly used the `fixed` strategy.

```python
import json

from apps.api.app.answering.generation import Completion
from apps.api.app.answering.service import AnswerService, answer_service
from apps.api.app.main import app
from apps.api.app.retrieval.service import retrieval_service


class Phase8Stub:
    provider = "phase8-local-test-double"
    model = "deterministic-fixture"

    def generate(self, messages, schema, settings):
        assert settings.max_completion_tokens == 1024
        first = json.loads(messages[-1]["content"])["evidence"][0]["id"]
        text = f"Local verification fixture. The API admitted this source for the submitted question [{first}]."
        result = dict(status="answered", answer=text, citation_ids=[first])
        return Completion(json.dumps(result), "stop", 0.0)


def local_test_answer_service():
    return AnswerService(retrieval_service(), Phase8Stub())


app.dependency_overrides[answer_service] = local_test_answer_service
```

```powershell
# From the repository root. Start the isolated test entry point.
$env:HF_HUB_OFFLINE = '1'
$env:ASK_IIITDM_LIVE_GROQ = '0'
$env:GROQ_FREE_TIER_CONFIRMED = 'false'
& ./.venv/Scripts/python.exe -m uvicorn phase8_local_api:app --app-dir data/processed --host 127.0.0.1 --port 8018
```

For backend regression, set `HF_HUB_OFFLINE=1`, `ASK_IIITDM_LIVE_GROQ=0`, `ASK_IIITDM_LIVE_DB=0` and `ASK_IIITDM_LIVE_MODEL=0` before running `& ./.venv/Scripts/python.exe -m pytest -q -rs --ignore=data/processed`. Set the database and model flags to `1` only for the existing disposable PostgreSQL and cached-model tests after inventory verification. Keep the reranker, CUDA and context-tokenizer opt-ins disabled for this phase.

## Final engineering checkpoint

The full proposed change set was reviewed, including the untracked frontend sources, tests and lockfile. The verification started on `main` at `05a1f897dc5cf33739df739213dc22783c161f86`. The tracked backend, Compose, corpus, Phase 4 baseline, experimental archives, dataset gates and hosted-pilot controls have no changes from that commit. The approved production settings remain in force. The source review required no implementation or test edits.

| Fresh check | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| `npm.cmd run typecheck` | Pass | — | — |
| `npm.cmd test` | 43 | 0 | 0 |
| `npm.cmd run build` | Pass | — | — |
| Offline backend `pytest -q -rs --ignore=data/processed` | 279 | 0 | 12 |
| Same backend suite with local PostgreSQL and cached BGE enabled | 286 | 0 | 5 |

The results matched the implementation runs. The local opt-ins accounted for six PostgreSQL and one cached-model test. The remaining skips were one hosted Groq case, one CPU and two CUDA reranker cases and one experimental tokenizer case. Both backend runs emitted the existing OpenTelemetry deprecation warning. The hosted opt-in was disabled throughout, for zero generation requests.

Using the existing read-only verification path on PostgreSQL 16.16 and pgvector 1.0.0 at `127.0.0.1:5432`, the checkpoint matched every value in the inventory table above against the pinned historical receipt. `_verify_publication` checked frozen document and chunk provenance and complete snapshot membership. The checkpoint also matched 34 frozen corpus receipts, 50 historical artifact receipts and the opaque holdout receipt. Only the development split was decoded. Phase 7 hosted validation, provisional labels, independent semantic review and the holdout incident disposition and final access gates remain open.

### Targeted source review

| Area | Verified behavior and boundary |
| --- | --- |
| Client and submitted state | `main.tsx` creates the client once and passes it to React. The form builds a fresh query and filter object for each submission. Later draft edits operate on separate state and leave the submitted request intact. |
| Duplicate and stale handling | The synchronous controller ref prevents duplicate dispatch before React updates the button. Completion, failure and cleanup check controller identity. The existing test resolves an older cancelled request after a newer completion. |
| Cancellation and deadline | Manual stop clears the active controller, aborts the Fetch transport and returns the UI to idle. The live request bounds both the response and body at 45 seconds, clears timers and listeners and makes one browser attempt. The server may finish work after the browser stops waiting. |
| Response and citation association | The live client checks the JSON at runtime. `isAnswerResult` requires source shape, physical-page and span consistency, and an exact ordered match between unique inline IDs and citation records. The unknown-ID test reaches the malformed-response path. FastAPI validates admitted-source membership before resolving citations. |
| Rendering and source URLs | React interpolates untrusted answer text as text nodes. Validated citation IDs produce local links. External links require HTTPS on one of the two frozen source hosts, without credentials or a non-default port. Unsafe links are suppressed, and new-tab links use `noopener noreferrer`. |
| Mock, local and hosted modes | The default synthetic client makes no network requests. Live browser mode uses the same-origin API and leaves generator selection to the server. The local integration overrides FastAPI's answer-service dependency with the fixture generator. A normally configured backend can call Groq when its server-side checks pass. The separate Phase 7 hosted pilot retains its authorization and quota gates. |
| Semantic and technical outcomes | The UI renders insufficient evidence only for the corresponding successful result status. Transport failures, invalid JSON, validation errors, retrieval outages and provider failures render technical outcomes. The readiness probe establishes connectivity and the vector extension. Full RAG availability needs separate verification. |

## Handoff

The mentor reviewed this report and five important frontend source files. The developer reports opening the mock frontend and testing the frontend-to-FastAPI flow with real retrieval and the deterministic test generator. These are reported manual checks. The fixture cites the first admitted evidence chunk and demonstrates citation transport and association. Answer correctness, applicability and completeness still require independent semantic review. Personal exercises and teach-back are deferred and incomplete. [Pending exercises and unanswered teach-back](../../docs/ENGINEERING_JOURNAL.md#pending-personal-exercises)

### Proposed Git scope

The mentor and developer approved the 25 files listed below for the local commit `feat: add citation-first frontend and verify local RAG integration`.

| Directory | Exact paths relative to the directory |
| --- | --- |
| `apps/web/` | `.gitignore`, `index.html`, `package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts` |
| `apps/web/src/` | `App.tsx`, `App.test.tsx`, `main.tsx`, `styles.css`, `useAnswer.ts` |
| `apps/web/src/api/` | `client.ts`, `client.test.ts`, `config.ts`, `contracts.ts`, `mock.ts` |
| `apps/web/src/components/` | `AnswerPanel.tsx`, `CitationCard.tsx`, `QuestionInput.tsx`, `ScopeFilters.tsx`, `ServiceStatus.tsx`, `StatusMessage.tsx` |
| `docs/` | `PROJECT_STATE.md`, `ENGINEERING_JOURNAL.md` |
| `eval/reports/` | `phase8-frontend.md` |

The proposed paths contain source, tests, configuration, the npm lockfile and documentation. Secrets, raw PDFs, generated artifacts, screenshots, caches, model weights and `node_modules` are excluded. The browser screenshots and deterministic integration launcher stay in the ignored local evidence directory.

Before approval, `git diff --check` passed. The untracked files also passed the whitespace and scope checks. The reviewed worktree on `main` had two modified documents, 23 untracked files and zero staged changes. The lockfile has 239 registry entries with integrity values and six entries bundled in a pinned package.

Phase 9 requires mentor and developer review, explicit authorization, a same-origin deployment plan, server secret and database access controls, production-safe health and failure monitoring, backup and rollback verification and measured end-to-end behavior. Hosted calibration remains subject to the exact Phase 7 plan, official quota evidence and valid authorization. Independent semantic judgments and provisional source-label approval remain open. Final holdout evaluation still requires an independent incident disposition, explicit final authorization and a sealed protocol. Personal exercises and teach-back remain open. [Phase 7 gates](phase7-checkpoint-verification.md#open-requirements-and-roadmap-audit)
