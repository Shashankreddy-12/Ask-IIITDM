# Phase 11 Step 1 · Containerized Single-Server Local Beta

**Status:** Verified locally and committed (no push). Phase 9 staging (`deploy/staging/`, `compose.staging.yml`) and `apps/api/app/` remain untouched.

## 1. Architecture & Files

- [compose.beta.yml](../../compose.beta.yml): Single-server Compose project (`ask-iiitdm-beta`) with `db`, `api`, and `web`.
  - `db`: pinned `pgvector/pgvector:pg16@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30`, `beta_pgdata` volume, `private` (`internal: true`) network only, no host port.
  - `api`: `private` + `egress` (outbound HTTPS for Groq, no host port), `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, `cpus: 2.0`, `mem_limit: 2g`.
  - `web`: built React live frontend behind Nginx on `127.0.0.1:8089:8080` (`edge` + `private`).
- Read-only bind mounts (excluded from Git and Docker images via `.dockerignore`):
  - `data/processed/phase9/model-cache` → `/srv/ask/data/processed/model-cache:ro`
  - `data/processed/phase3-budget-review/tokenizer-cache` → `/srv/ask/assets/tokenizer-cache:ro`
  - `data/processed/cleaned_pages.jsonl` → `/srv/ask/assets/cleaned_pages.jsonl:ro`
- Docker secrets under ignored `data/processed/phase11-beta/secrets/`: `admin`, `reader`, `groq_api_key` (never printed or baked into images).
- Entry point [deploy/beta/app.py](../../deploy/beta/app.py) reuses Phase 9 `Operations` middleware, runs `AdvancedAnswerService` + `GroqGenerator` when `ASK_IIITDM_PIPELINE_MODE=advanced` (default in Compose), falls back to `AnswerService` when `BETA_PIPELINE_MODE=baseline`, sets `X-Ask-Pipeline`, and validates all assets eagerly on startup.
- Operations helper [deploy/beta/manage.py](../../deploy/beta/manage.py): generates isolated secrets, restores `data/processed/phase9/retrieval.dump`, verifies full content SHA-256 (`51075d9b0102d45b33a928e6f340b73c8799c096101d0ee18458e3c800d65376`), and creates read-only `beta_reader` role (`default_transaction_read_only = on`).

## 2. Measured Image Sizes, Memory, and Latency

- **Images:**
  - `ask-iiitdm-beta-api:phase11-r1`: **`2.17 GB`** (no model weights, caches, corpus, or secrets)
  - `ask-iiitdm-beta-web:phase11-r1`: **`102 MB`**
  - `pgvector/pgvector:pg16`: **`679 MB`**
- **Cold start:** **`20.3 s`** (`docker compose up -d --wait` until all 3 healthy; `beta_startup` `13.1 s`).
- **API restart to healthy:** **`18.2 s`**.
- **Container RAM:**
  - Idle after cold start: `db` `55.33 MiB`, `api` `474.2 MiB`, `web` `2.72 MiB` (**~532 MiB** total).
  - Idle after live traffic (no exec): `db` `56.62 MiB`, `api` `588.8 MiB`, `web` `2.86 MiB` (**~648 MiB** total).
  - After rollback/restore to `advanced`: `db` `55.81 MiB`, `api` `459.8 MiB`, `web` `3.36 MiB`.
- **Warm `/api/retrieve` latency (n=5, 2 CPU threads, no reranker):** `[106.2, 98.7, 93.1, 121.7, 106.4]` ms — **median `106.2 ms`**.
- **Real `P4-DD03` end-to-end browser path (`/api/answer`):** **`1,053.9 ms`** (retrieval `100.2 ms`, Groq `865.6 ms`).

## 3. Verification Results

1. **Clean build & restore:** Both images built (`pip check` clean, including `tiktoken==0.12.0` from PyPI). Restored DB matched Phase 9 receipt (`36bacfde...`, 905 fixed, 1,417 structured, 2,322 vectors, content SHA-256 `51075d9b...`). `beta_reader` rejected `CREATE TABLE` (`read-only transaction`) and read `2,322` chunks.
2. **Missing-asset fail-fast (all exited `1`):**
   - Missing `cleaned_pages.jsonl`: `RuntimeError: Advanced mode requires cleaned_pages.jsonl at /srv/ask/assets/missing.jsonl.`
   - Missing `tokenizer-cache`: `RuntimeError: Advanced mode requires cached vocabulary at /srv/ask/assets/missing-tok/fb374d419588a4632f3f557e76b4b70aebbca790.`
   - Missing `model-cache`: `ModelUnavailable: Could not load pinned BGE checkpoint (LocalEntryNotFoundError).`
3. **Zero-hosted-call checks via `127.0.0.1:8089`:**
   - `/api/health` → `200` (`X-Ask-Pipeline: advanced`), `/api/ready` → `200` (`X-Ask-Pipeline: advanced`).
   - Scope filters (`/api/retrieve`): `CSE_25CS3001` (`bt-cse-*`), `ME_25CS3001` (all `bt-me-2025`, `82.0 ms`), `JulNov2026` (`attendance-jul-nov-2026`, `66.0 ms`), `Cohort2026` (`calendar-jul-nov-2026-new`, `55.0 ms`).
   - `P4-DN09`: `200` (`132.0 ms`), `insufficient_evidence`, `generation_attempts=0`, `citations=0`.
   - `P4-DL02`: `200` (`109.4 ms`), `conflicting_evidence`, `generation_attempts=0`, `citations=1`.
4. **One real browser-path request (`P4-DD03`):**
   - `GET /` → `200` (`phase11-r1`).
   - `POST /api/answer` → `200` (`1,053.9 ms`), `X-Request-ID: 58b375c22e6bfba9defae41853ac2a62` correlated in both Nginx and FastAPI JSON logs, zero secrets logged.
   - `usage`: `1,625` prompt / `58` completion (`19` reasoning) / `1,683` total; returned full `85%` + `15%` waiver + `10%` conditional leave + `75%` floor citing `S1` (`attendance-jan-may-2026`, pp. 1–2).
5. **Restart & rollback:** `api` restarted healthy in `18.2 s`; `BETA_PIPELINE_MODE=baseline` switched to `X-Ask-Pipeline: baseline` (`mode=dense`, `/api/ready` `200`); restored `BETA_PIPELINE_MODE=advanced` (`X-Ask-Pipeline: advanced`).
6. **Fake Groq `429` inside container (zero real call):** `HTTP 429`, `Retry-After: 5`, `calls: 1`, body `{'detail': {'code': 'provider_rate_limit', 'message': 'Groq rate limit reached.'}}`, logged with `http_status: 429`.

## 4. Git Remote & History Audit

- **Remote:** None configured (`git remote -v` empty).
- **`main` ahead of remote:** N/A (local-only repo, **20 commits** prior to this commit).
- **History scan for secrets / corpus:** Clean. Only placeholder `REPLACE_WITH_LOCAL_PASSWORD` (`.env.example`) and dummy `gsk_fake_test_key_never_sent` (`test_phase10_4_hosted_runner.py`). No PDFs, `.jsonl`, `.dump`, or real API keys in history.
