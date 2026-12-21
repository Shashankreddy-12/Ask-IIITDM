# Phase 9 · Deployment and operations

The mentor approved the final Phase 9 engineering checkpoint for continued development, and the developer authorized the exact 21-file local commit. The workstation-only staging stack uses real retrieval from a restored copy of the frozen corpus and an explicitly labelled deterministic answer fixture. Hosted generation requests were **zero**. The working tree started clean on `main` at `75fedb011fb7f6f65d70f6df108386e9a1a7a57a`. The prerequisite review covered the project state, engineering journal, architecture, specification and Phase 7 and 8 reports. No `AGENTS.md` was present.

## Deployment and version record

Nginx serves production React assets at `127.0.0.1:8088`. `/api/health`, `/api/ready`, `/api/retrieve` and `/api/answer` proxy to FastAPI on private Docker DNS. The API paths return JSON on rejection, and the React fallback applies to frontend paths. API and PostgreSQL have no published host ports. The isolated staging project is `ask-iiitdm-staging`. The original Compose file and volume are outside its lifecycle. [Deployment commands and architecture](../../docs/staging-deployment.md)

| Layer | Verified runtime and image identity |
| --- | --- |
| Host | Windows, Intel Core i5-13450HX, 16 logical CPUs, 15.8 GiB installed RAM recorded in project state. Docker Desktop Linux engine 29.9.2, Compose 5.6.1, 16 CPUs and 7.64 GiB available to Docker. |
| Frontend builder | Node 24.24.0, npm 11.21.3, Node base `sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202`. `npm ci` used the Phase 8 lockfile. |
| Frontend runtime | Nginx 1.30.9, base `sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`. Candidate and rollback images are recorded below. |
| Backend runtime | Python 3.11.18, base `sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254`. FastAPI 0.162.5, Uvicorn 0.54.0, psycopg 3.3.10, pgvector adapter 0.4.2, Torch 2.9.1+cpu, Transformers 5.20.2, Sentence Transformers 5.6.1. |
| Backend release | `ask-iiitdm-staging-api:phase9-r1` at `sha256:e1cd83029107a66db15e7c7dfdeea1b7a2e5a6d5ca8d1f6c3ad3d443e0016ac8`. One Uvicorn worker. |
| Database | PostgreSQL 16.16 and pgvector 1.0.0. Both source and staging used `pgvector/pgvector:pg16` at `sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30`. |

Base images are selected by digest. The same existing direct Python dependency pins are used for staging. The CPU wheel satisfies the original Torch version pin. Transitive dependencies are resolved at build time, and the measured local release is identified by its exact image hash. The frontend inputs are locked by the existing npm lockfile. The build produced a 1.2 MB API build context and a 172 KB frontend build context. Approved inference uses the ten hash-verified BGE files for revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, copied from the local cache into the read-only mount. The API sets offline flags and uses two CPU threads.

| Review entry point | Responsibility |
| --- | --- |
| [compose.staging.yml](../../compose.staging.yml) | Project, private network, isolated volume, loopback publisher, secret mounts and container limits |
| [web.Dockerfile](../../deploy/staging/web.Dockerfile), [nginx.conf](../../deploy/staging/nginx.conf) | Locked multi-stage build, static assets, same-origin API routing and edge policy |
| [api.Dockerfile](../../deploy/staging/api.Dockerfile), [app.py](../../deploy/staging/app.py) | Non-root API image, pinned dependencies, staging dependency injection, operational middleware and fixture generator |
| [manage.py](../../deploy/staging/manage.py), [inventory.py](../../deploy/staging/inventory.py) | Secret and model preparation, source and target identity, backup, restore and receipt reconciliation |
| [bench.py](../../deploy/staging/bench.py), [verify.py](../../deploy/staging/verify.py) | Bounded benchmark, operations checks and staging-only failure rehearsal |

## Isolation and operational checks

The API and Nginx run as non-root. The staging API has no default external route, no provider credentials, no `DATABASE_URL` in its runtime environment and no access to the staging admin secret. It reads only the staging reader secret. PostgreSQL receives a separate admin secret, and Nginx receives neither. The host secrets directory was protected with a Windows ACL. The container secret mounts and model bind are read-only. The allowlisted build context excludes all corpus data, actual evaluation labels, caches, backups and runtime secret files. [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/) · [Internal networks](https://docs.docker.com/reference/compose-file/networks/)

The fixture is injected through the staging FastAPI entry point. It returns only a statement about evidence admission and the first admitted source ID. Existing FastAPI validation and citation resolution remain active. The staging reader successfully retrieves evidence and is denied row modification, retrieval schema DDL, public schema DDL and temporary-table creation. The denial checks changed the connection to read-write within disposable transactions to test grants independently of the read-only default.

Nginx applies 24 KiB body limits, 5 API requests/s with burst 8 per client, eight concurrent API connections and 2 s connect, 10 s send and 22 s read proxy timeouts. The API adapter bounds full body reads at eight seconds, allows three concurrent answer or retrieval jobs and stops waiting at a 15-second deadline while retaining the job slot until the worker finishes. PostgreSQL uses a three-second connection timeout and five-second statement timeout for serving. The API configuration preserves the 8,192-character request schema limit and 512-token embedding limit. CPU and memory caps total 4.5 logical CPUs and 3.875 GiB across the three containers. The edge rate limit protects workstation resources independently of provider dispatch and token budgeting. [Nginx rate limit reference](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html)

The logs correlate API and edge results by request ID. They record HTTP and semantic outcomes, retriever and fixture timings, evidence counts, technical categories, rate-limit events and total duration. Fixture responses have null provider usage. The smoke checks compared logs against private marker text, the diagnostic query, the generated fixture sentence and the staging secrets without printing those values from logs. No matches were found. The limiter and database outage tests used only the separate staging services. Application throughput and timing reflect the fixture and local infrastructure.

## Backup and restore

`manage.backup` verified the original container `be46872b4b59` and `ask-iiitdm_postgres_data`, the source loopback endpoint and matching cluster identity. The existing read-only publication verifier matched every frozen document and chunk. A custom-format `pg_dump` captured a consistent snapshot of the `retrieval` schema. Python passed binary file handles to dump and restore instead of using PowerShell text redirection. The dump is 5,564,127 bytes, created at `2026-12-21T17:57:56.436638+00:00`, with SHA-256 `684bc8465b0ca3bd3aac9d6528e6d6060a30c0e4dff198a2e4042e3311e5ff36`. The archive and receipt are ignored under `data/processed/phase9`. [PostgreSQL pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) · [PostgreSQL pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html)

The fresh staging volume `ask-iiitdm-staging_staging_pgdata` used a distinct cluster identity and an absent retrieval schema before restore. The restore verified the target, archive hash and matching server version before loading the backup in one transaction. Role grants were created separately. The original volume and active snapshot remained in place. The replay verified the following values from live database reads.

| Check | Verified value |
| --- | --- |
| Snapshot | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Embedding configuration | `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` |
| Membership and vectors | 905 fixed, 1,417 structured, 2,322 vectors of 384 dimensions |
| Historical inventory statistics | Norms `0.9999998665078736` through `1.000000140033722`, 3,575,880 vector bytes |
| Historical receipt SHA-256 | `e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec` |
| New content and provenance SHA-256 | `51075d9b0102d45b33a928e6f340b73c8799c096101d0ee18458e3c800d65376` on source and restore |

The new receipt hashes sorted PostgreSQL JSON projections containing snapshot and document metadata, chunk membership and provenance, and pgvector's binary send representation for each member. The historical receipt still records its original aggregates. The new comparator verified the full content it covers without re-embedding documents. Three fixed hits from the exact `Jul-Nov 2025` scope matched the Phase 8 diagnostic. The browser and API associated the fixture with the first admitted response source, `Course registration (Jul-Nov 2025)`.

## Deterministic performance measurements

The benchmark used the same calendar question and `Jul-Nov 2025` filter, a persistent host HTTP client, one API worker, two CPU inference threads, the same pinned model, identical source and restored content and the deterministic first-admitted fixture. The native host used Python 3.10.11 and a read-only connection to the original loopback database. The container used Linux and the CPU-only Torch wheel and included Nginx in the end-to-end path. The native comparison therefore includes runtime, filesystem and network differences. The tests expose latency under a bounded workload on this workstation. They do not estimate maximum capacity or hosted inference performance.

The Compose API and web services took 8.731 seconds to start with PostgreSQL already healthy. The first staged answer from the fresh worker took 9.750 seconds, including 9.713 seconds reported by retrieval and 0.071 ms in the local fixture. After four successful warm-ups, the benchmark paced serial requests 240 ms apart and launched waves of three every 680 ms. P50 is the median and P95 is nearest rank among successful responses. Throughput counts successful completions over each batch's full wall time, including pacing. Data files are ignored under `data/processed/phase9`.

| Staging workload | Successful / attempted | End-to-end P50 / P95 ms | Retrieval P50 / P95 ms | Successes/s |
| --- | ---: | ---: | ---: | ---: |
| Serial | 30 / 30 | 72.410 / 93.924 | 59.030 / 76.443 | 4.129 |
| Three concurrent | 36 / 36 | 119.731 / 175.127 | 103.351 / 157.492 | 4.672 |
| 16-request burst | 3 / 16 | 139.564 / 165.630 | 121.402 / 145.303 | Burst only |

The burst returned seven HTTP 429 rate rejections, six HTTP 503 busy responses and three answers. Local fixture median time was 0.091 ms serial and 0.076 ms at concurrency three. Staging sampled `docker stats` 14 times per service across cold and warm work. CPU is in percent of one logical CPU, and memory figures are sampled Docker working usage.

| Staging container | Median / maximum sampled CPU | Median / maximum sampled memory |
| --- | ---: | ---: |
| Nginx | 0.23% / 1.11% | 2.72 / 3.32 MiB |
| API | 41.48% / 126.00% | 391.70 / 399.60 MiB |
| PostgreSQL | 6.68% / 15.66% | 53.67 / 56.79 MiB |

The first native launch took 7.168 seconds to readiness. Its cold request reached the 15-second API deadline. Outstanding cold work kept the job slots until completion. That first run returned 3 HTTP 504 deadlines, 54 HTTP 503 concurrency rejections and 14 answers across the cold request, warm-up and scored batches. Because model initialization spilled into the scored batches, the first run is retained as cold overload evidence. The repeat used the same resource settings and requests and required a successful fixture response before warm-up. It took 6.475 seconds to readiness, returned 504 after 15.029 seconds on the first answer, then answered the recovery probe in 1.286 seconds after a 20-second pause. The warm-up succeeded four times. Both measured warm batches succeeded on all requests.

| Native warm workload | Successful / attempted | End-to-end P50 / P95 ms | Retrieval P50 / P95 ms | Successes/s |
| --- | ---: | ---: | ---: | ---: |
| Serial | 30 / 30 | 193.989 / 278.651 | 167.853 / 251.172 | 4.014 |
| Three concurrent | 36 / 36 | 340.506 / 589.900 | 308.820 / 556.003 | 4.451 |

The native warm-gated run sampled process CPU 21 times and working set 22 times. Median and maximum sampled CPU were 89.26% and 126.14% of one logical CPU. Median and maximum working set were 354.02 MiB and 543.97 MiB. Native Windows working set and Docker memory usage use different accounting. The native counts cover only its API process, and staging separates API, web and database samples. Local fixture median time was 0.265 ms serial and 0.263 ms in waves of three. Staging was faster for this scoped request on this workstation, with both warm tests operating near the paced request rate. These results leave retrieval defaults and resource limits as measured.

## Integration and failure verification

| Check | Final outcome |
| --- | --- |
| Frontend | Type check and production build passed. 43 tests passed. Nginx served the lockfile-built assets. |
| Offline backend | 283 passed, 12 skipped, 0 failed. The 279 pre-existing passes were joined by four staging operation tests. |
| PostgreSQL and cached model opt-ins | 7 passed, 13 deselected. Six database tests used disposable synthetic databases in the isolated staging cluster. One tested the cached BGE model. |
| Browser | Headless Chrome loaded the production assets, set a literal term filter and sent one same-origin answer request. It displayed the fixture and its source card. The card title and official URL matched the retrieved source. Screenshot `data/processed/phase9/browser-staging-answer.png` is ignored. |
| Semantic and request handling | Scoped retrieval, `answered`, `insufficient_evidence` and the existing `conflicting_evidence` guard passed. Unknown API paths returned JSON 404. An invalid field, malformed JSON and a too-long query returned 422. An oversized body returned JSON 413. |
| Concurrency and deadlines | Three of six simultaneous requests received 503 busy responses in 0.02–0.03 s during a staging-only lock. Three admitted requests received 503 when the five-second statement deadline elapsed, measured at 5.09–5.13 s. Unit coverage also verified 504 and retention of an active slot until a timed-out worker finishes, and technical failure for malformed internal response output. |
| Nginx upstream failure | Pausing the staging API returned JSON 504 after 22.541 s. Stopping it returned JSON 502. Restarting it restored readiness and returned a valid deterministic answer with `S1`. |
| Database stop and recovery | Nginx liveness stayed 200 while readiness and `/answer` returned 503. After restarting the same staging DB, readiness and answering recovered and the complete content receipt matched. |
| Receipts and holdout | 34 frozen corpus and 50 historical artifact receipts passed. The holdout receipt was checked as opaque bytes. Only development labels were decoded. |

The first integration container run could not collect two opt-in test modules because they import the source manifest and coverage limits. The final command mounts just those two public metadata files read-only for that test container. The serving image, approved tests and dataset gates were not changed. The initial browser harness guessed the citation title and had a JavaScript asset assertion error. The successful repeat checks the actual retrieval title and URL and the bundled asset path. npm reported esbuild's optional install-script policy warning, and both backend suites emitted the existing OpenTelemetry deprecation warning. The pinned platform binary and builds succeeded.

## Rollback verification

The second frontend image `phase9-r2` at `sha256:bae6f57c1ca7ff3a8b90aa4de6f335ecd1c857a857672bd88d67aea2dd6503d0` changed the release marker while reusing the compiled UI and configuration. The browser endpoint served `phase9-r2` after swapping only the web container. Rollback selected the previously verified `phase9-r1` image at `sha256:dc641c0ac961182255a688cc6acce8c89bfa6539cdfa6e8d5a1934d4aec84cec`. The marker and actual image ID changed back. The API image and database container stayed in place. The restored route returned a valid deterministic answer and `S1` citation, and the database content receipt matched again. This rehearsed the application image rollback mechanism without a schema change or data restore. A separate closing read-only check confirmed that the original database still matches the backup and historical inventory receipts.

## Final engineering verification

The frontend now classifies deployment failures using the existing response contracts. The revised web image `ask-iiitdm-staging-web:phase9-review-r1` has identity `sha256:bba01ff4d837f716dcf92ad337a6ac2d1400d3d9e4525de551ab0713ff0b888d`. Only `web` was rebuilt and replaced. The API retained its image and container identity, and the database retained its original staging container and volume. The separate web release selector preserves the images from the measured rollback rehearsal.

| HTTP | Staging condition | Verified browser alert |
| --- | --- | --- |
| 413 | Request body exceeds the edge limit | Request too large |
| 429 | Nginx edge rate limit | Too many requests |
| 503 | Three API work slots are occupied | Service busy |
| 502 | API process is stopped | Service unavailable |
| 504 | Nginx deadline while the API is paused | Service timed out |

Chrome observed each status on the production bundle with one answer POST per submission. A short staging-only table lock occupied the three API slots. A temporary API pause and stop exercised the Nginx failure routes. The same API container was restarted and returned to readiness. With an unmatched academic scope the browser displayed HTTP 200 Insufficient evidence. Structured provider failures keep the generation alert and are covered by simulated 429, 502, 503 and 504 responses. The existing adapter deadline test covers HTTP 504 after its 15-second wait, and the same unstructured 504 classification applies to both server deadlines. No answer request is automatically retried. Ignored `review-413.png`, `review-429.png`, `review-503.png`, `review-502.png` and `review-504.png` record the alerts.

The final run passed TypeScript, production build and 49 frontend tests, including six new error cases. Offline backend regression returned 283 passed and 12 skipped. The staged database and cached-model integration returned seven passed and 13 deselected. The warm-up and targeted staging checks reverified network and secret isolation, four reader privilege denials, healthy probes, scoped retrieval, answer and source association, abstention and conflict, request validation, oversized requests and correlated logs. The existing source, existing archive and restored staging inventory matched the historical aggregates and the new current-source content digest. All 34 frozen and 50 historical receipts matched and the holdout receipt was verified opaquely. Hosted requests were zero. No full benchmark, original restoration or database failure drill was repeated.

The runbook separates liveness, database readiness and verified model operation. A single approved deterministic query warms the worker after the loopback probes and checks the returned citation. The original 9.750 s container cold answer and native cold 504 results remain the recorded evidence. Throughput describes the chosen pacing. Native Windows and container Linux differ in Python and Torch builds, caches, memory accounting, database target and network path. The earlier rollback verified the frontend image only. The new content receipt binds the current source and its restored copy at the checked projection. The historical receipt retains its original aggregate scope. Image digests identify the tested images. Fully byte-reproducible builds would also require pinning build-time transitive artifacts and controlling the build process. [Readiness and warm-up](../../docs/staging-deployment.md#readiness-and-demo-warm-up)

### Relevant source excerpts

**Staging scheduling and deadline.** The staging adapter rejects a fourth RAG job when its three slots are full. The completion callback releases a slot even when the response deadline has already elapsed. [Operations](../../deploy/staging/app.py)

```python
if route in RAG_ROUTES and len(self.jobs) >= self.slots:
    return await error(503, "concurrency_limit", "Staging API is busy.")
# The handler buffers the request and captures the FastAPI response.
task = asyncio.create_task(handle())
if route in RAG_ROUTES:
    self.jobs.add(task)

def finish(job):
    self.jobs.discard(job)
    if not job.cancelled():
        job.exception()  # A timed-out request may have no waiter left.

task.add_done_callback(finish)
done, _ = await asyncio.wait({task}, timeout=self.deadline)
if not done:
    return await error(504, "api_deadline", "Staging API timed out.")
```

**Source and restore target identity.** Backup requires the known loopback endpoint and original volume. It compares the connection's PostgreSQL system identifier to the source container. The restore target checks the known staging container, private network, absence of published ports and separate volume, then requires a distinct cluster ID and a compatible PostgreSQL version. `restore` also verifies the archive digest and empty target before writing. [Backup and restore guards](../../deploy/staging/manage.py)

```python
# Before backup
if dsn.get("host") != "127.0.0.1" or dsn.get("port", "5432") != "5432":
    raise RuntimeError("Source DATABASE_URL must name the original loopback binding.")
source_id = assert_container(SOURCE, "ask-iiitdm", "ask-iiitdm_postgres_data")
# The source container provides identity, and the read-only connection provides before.
if identity != before["versions"]["system_id"] or dsn.get("dbname") != before["versions"]["database"]:
    raise RuntimeError("Original container and source connection identity disagree.")

# In target(receipt), before restore or verification
assert_container(STAGING, PROJECT, VOLUME, staging=True)
versions = json.loads(stage_psql(f"SELECT row_to_json(v) FROM ({VERSIONS_SQL}) v;"))
if (versions["database"] != STAGING_DATABASE or versions["role"] != STAGING_ADMIN or
        versions["system_id"] == receipt["versions"]["system_id"] or
        versions["postgres"] != receipt["versions"]["postgres"]):
    raise RuntimeError("Restore target is not an isolated compatible staging database.")
```

**Vector content receipt.** The content query includes `encode(vector_send(e.embedding), 'hex')` alongside chunk provenance and orders the rows with C collation. The source reader hashes the UTF-8 rows with newline boundaries. The staging verifier hashes the same ordered psql output and compares both the digest and the historical aggregate values. [Content projection and hashing](../../deploy/staging/inventory.py) · [Restored inventory comparison](../../deploy/staging/manage.py)

```python
content = sha256()
for row in connection.execute(CONTENT_SQL):
    content.update(row["payload"].encode("utf-8") + b"\n")
```

**Frontend classification.** The provider envelope is checked first for overlapping statuses. The adapter's existing detail distinguishes busy from other 503s. The generic backend branch includes 502. [API client](../../apps/web/src/api/client.ts) · [Status message](../../apps/web/src/components/StatusMessage.tsx)

```ts
if (isRecord(detail) && typeof detail.code === 'string' && typeof detail.message === 'string' &&
    [429, 502, 503, 504].includes(status)) return 'generation'
if (status === 413) return 'request_too_large'
if (status === 429) return 'rate_limited'
if (status === 503 && detail === 'Staging API is busy.') return 'busy'
if (status === 503 && detail === 'Retrieval dependencies are unavailable.') return 'retrieval'
if (status === 504) return 'server_timeout'
if (status >= 500 || status === 404) return 'backend'
```

### Installed staging dependency manifest

The 77 entries below are the complete `python -m pip list --format=freeze` result from the unchanged running API image. The raw manifest has SHA-256 `f42b11846295ccdf29a324e9ff7fc8140e947639f8ce2b1e3ef3f12a4bc56b83`. The web build uses the existing npm lockfile. The frontend runtime contains static assets and the pinned Nginx image.

Additional complete OS inventories are stored under ignored `data/processed/phase9`. `phase9-final-api-os.txt` contains 105 entries with SHA-256 `5a7103c15d481fd91420304a338ee019918286fe20d8622033d63fa26771e1d6`. `phase9-final-db-os.txt` contains 154 entries with SHA-256 `e2d51054240c9a77324447261cf1b586389ac31d059fc8e317f87b7b1df569f4`. `phase9-final-web-os.txt` contains 71 entries with SHA-256 `fd66b9c16ac3d99301fabde00bc9eb343218c6b0f341d0cf14b76d60db4ef9b7`.

```text
annotated-doc==0.0.7
annotated-types==0.8.0
anyio==4.16.0
certifi==2026.11.20
cffi==2.1.1
charset-normalizer==3.5.3
click==8.5.1
cloudpickle==3.1.3
cryptography==51.0.1
distro==1.9.0
fastapi==0.162.5
filelock==4.6.1
fsspec==2026.9.0
groq==1.7.0
h11==0.16.0
hf-xet==1.8.2
httpcore==1.0.9
httpcore2==2.18.1
httpx==0.29.0
httpx2==2.18.1
huggingface_hub==2.7.0
idna==3.22
iniconfig==2.3.1
Jinja2==3.1.6
joblib==1.6.0
markdown-it-py==4.4.0
MarkupSafe==3.0.3
mdurl==0.1.2
mpmath==1.3.0
narwhals==2.31.0
networkx==3.6.1
numpy==2.2.6
opentelemetry-api==1.46.2
packaging==26.4
pdfminer.six==20260107
pdfplumber==0.11.10
pgvector==0.4.2
pillow==12.3.0
pip==24.0
pluggy==1.7.0
psycopg==3.3.10
psycopg-binary==3.3.10
pycparser==3.12
pydantic==2.14.4
pydantic_core==2.50.5
pydantic-settings==2.15.0
Pygments==2.21.0
pymupdf==1.28.2
pypdfium2==5.15.2
pytesseract==0.3.13
pytest==9.2.0
python-dotenv==1.2.4
PyYAML==6.0.5
regex==2026.12.19
requests==2.34.2
rich==15.0.0
safetensors==0.8.0
scikit-learn==1.9.1
scipy==1.17.1
sentence-transformers==5.6.1
setuptools==79.0.1
shellingham==1.5.4
sniffio==1.3.1
starlette==1.11.2
sympy==1.14.0
threadpoolctl==3.8.0
tokenizers==0.23.3
torch==2.9.1+cpu
tqdm==4.70.2
transformers==5.20.2
truststore==0.10.5
typer==0.29.5
typing_extensions==4.16.0
typing-inspection==0.4.5
urllib3==2.8.1
uvicorn==0.54.0
wheel==0.46.3
```

## Review scope and next gates

The developer authorized the local commit `feat: add isolated staging deployment and operational verification` with exactly the following scope.

The 14 new paths are `.dockerignore`, `compose.staging.yml`, `deploy/staging/api.Dockerfile`, `deploy/staging/app.py`, `deploy/staging/bench.py`, `deploy/staging/inventory.py`, `deploy/staging/manage.py`, `deploy/staging/nginx.conf`, `deploy/staging/staging.env.example`, `deploy/staging/test_operations.py`, `deploy/staging/verify.py`, `deploy/staging/web.Dockerfile`, `docs/staging-deployment.md` and `eval/reports/phase9-deployment.md`. The seven modified paths are `README.md`, `docs/PROJECT_STATE.md`, `docs/ENGINEERING_JOURNAL.md`, `docs/architecture.md`, `apps/web/src/api/client.ts`, `apps/web/src/components/StatusMessage.tsx` and `apps/web/src/App.test.tsx`. The serving source, original Compose file, historical reports, Phase 4 baseline and evaluation gate files remain at the approved starting commit. Secrets, backups, logs, model weights, corpus data, actual evaluation labels and generated artifacts are outside the approved scope. `git diff --check` and the new-file checks passed. Before approval, `main` had seven modified, 14 untracked and zero staged files.

Public deployment still needs authorization, an access and TLS design, secrets rotation and retention policy, off-host recovery, operational alerting and measurements in the intended environment. Deployment readiness with hosted generation requires independent provider and quota evidence and the existing Phase 7 pilot gates. Phase 10 requires explicit authorization, independent semantic decisions, provisional label approval, incident disposition and a sealed protocol before final holdout access. Optional conversational RAG remains deferred. The three Phase 9 exercises and five teach-back questions are pending, alongside the earlier pending exercises. [Pending exercises and unanswered teach-back](../../docs/ENGINEERING_JOURNAL.md#pending-phase-9-personal-exercises)
