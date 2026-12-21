# Local staging deployment

Phase 9 runs the frontend and retrieval stack on one workstation. The only published service is Nginx at [127.0.0.1:8088](http://127.0.0.1:8088). The API and PostgreSQL share an internal Compose network with Nginx. The edge network connects only Nginx to the loopback publisher. Both database projects have named volumes with distinct identities. [Compose network reference](https://docs.docker.com/reference/compose-file/networks/) · [Staging Compose](../compose.staging.yml)

```mermaid
flowchart LR
    Browser -->|127.0.0.1:8088| Web["Nginx · compiled React assets"]
    Web -->|/api on internal network| API["FastAPI · one worker · deterministic staging fixture"]
    API -->|reader role| DB["PostgreSQL 16 · pgvector · staging_pgdata"]
    BGE["Verified BGE checkpoint · read-only bind"] --> API
    Original["Original PostgreSQL · source volume"] -->|Read-only logical dump| Archive["Ignored archive and receipts"]
    Archive -->|Verified restore to isolated target| DB
```

`deploy.staging.app` uses the existing retrieval and answer routes, health and readiness handlers, response contracts and citation validation. It injects the two-thread CPU BGE service and the first-admitted deterministic fixture. A fixture statement and `X-Ask-Generation: deterministic-staging` identify the response. The production ASGI entry point and Phase 7 hosted pilot are separate. Neither Groq credentials nor the root `.env` are mounted. The BGE mount contains only ten verified artifacts at the original revision and the runtime uses offline mode.

## Build, backup and start

Run from the repository root on Windows with Docker Desktop in Linux container mode, the existing Python environment and the frozen corpus and pinned model cache available locally. The first build downloads public base images and packages. A CPU-only Torch build satisfies the existing direct pin. Nginx serves the multi-stage frontend build with the same-origin `/api` prefix.

```powershell
$stage = @('--env-file', 'deploy/staging/staging.env.example', '-f', 'compose.staging.yml', '-p', 'ask-iiitdm-staging')
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m deploy.staging.manage prepare
docker compose @stage config --quiet
docker compose @stage build
& ./.venv/Scripts/python.exe -m deploy.staging.manage backup
docker compose @stage up -d --wait db
& ./.venv/Scripts/python.exe -m deploy.staging.manage restore
docker compose @stage up -d --no-build --wait
```

Use `backup` and `restore` for the first setup. For an existing verified staging volume, use `verify` and `up` to reuse it. `prepare` creates two staging-only credentials under the ignored `data/processed/phase9/secrets` directory, restricted by Windows ACL or a private Unix directory. PostgreSQL receives the admin file through `POSTGRES_PASSWORD_FILE`. The API receives only the reader file. Build layers and frontend assets exclude data, evaluation labels, caches and environment files through the allowlisted Docker context. The Compose environment template contains public release tags. `STAGING_WEB_RELEASE` selects a frontend image independently of the API's `STAGING_RELEASE`. Local Compose secrets are protected files mounted into the selected service. [Compose secrets reference](https://docs.docker.com/compose/how-tos/use-secrets/)

`backup` checks the source system identity, endpoint, container and mounted original volume. It compares source provenance and vector aggregates with the historical receipt before streaming a consistent custom-format dump of the `retrieval` schema. Python passes a binary file handle to Docker, avoiding PowerShell text conversion. The dump excludes role definitions and ACLs. The module compares the source inventory across the dump window and saves SHA-256 and version metadata alongside the archive. To take a second copy, retain the first archive and its matching receipt under a different name before invoking the exclusive-create command again. [PostgreSQL pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html)

`restore` checks container labels, the private network, unpublished ports, the pinned image, database name, staging mount and a cluster identity different from the source. It verifies the backup checksum and requires a vacant retrieval schema and no existing reader role. It restores the schema in one transaction using the compatible pgvector extension, checks the inventory and installs a `LOGIN` reader with `CONNECT`, schema `USAGE` and `SELECT` on the six serving tables. The reader defaults to read-only transactions and has no database creation, schema creation, temp-table or modification grants. The administrative test container is temporary and independent of the FastAPI container. [PostgreSQL pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html)

The base-image digests and direct package pins identify build inputs. Python transitive dependencies are resolved during the build, so a fresh build can select different versions and produce different bytes. Use the recorded image digest to identify the tested release. The installed package manifest records the exact Python environment of the verified API image. [Installed dependency manifest](../eval/reports/phase9-deployment.md#installed-staging-dependency-manifest)

## Readiness and demo warm-up

| Check | What it establishes |
| --- | --- |
| Compose `db` health | `pg_isready` confirms that the PostgreSQL process accepts local connections. |
| Compose `api` health and `GET /api/health` | The API process responds. It can remain live during a database outage. |
| `GET /api/ready` | The staging reader can reach PostgreSQL and query the pgvector extension catalog. |
| Successful deterministic `POST /api/answer` | The current worker loaded the pinned BGE model, retrieved evidence and returned a validated fixture and citation. |

Run one warm-up before a demo after each API worker restart. Keep the URL fixed to loopback staging and confirm the deterministic header on both probes before posting. The request uses the same scoped diagnostic as the deployment check.

```powershell
$base = 'http://127.0.0.1:8088/api'
foreach ($route in 'health', 'ready') {
    $probe = Invoke-WebRequest "$base/$route" -UseBasicParsing -TimeoutSec 5
    if ($probe.StatusCode -ne 200 -or $probe.Headers['X-Ask-Generation'] -notcontains 'deterministic-staging') {
        throw 'Expected the ready deterministic staging API.'
    }
}
$payload = @{
    query = 'Where does the academic calendar list course registration dates?'
    filters = @{ academic_term = 'Jul-Nov 2025' }
} | ConvertTo-Json -Compress
$fixture = Invoke-RestMethod "$base/answer" -Method Post -ContentType 'application/json' -Body $payload -TimeoutSec 25
if ($fixture.status -ne 'answered' -or $fixture.provider -ne 'deterministic-staging' -or -not $fixture.citations) {
    throw 'The staging fixture or citation is missing.'
}
```

The first container answer took 9.750 s in the original measurement. Native cold requests reached the 15 s API deadline before model initialization finished. If warm-up times out, allow the active work to drain and check the staging logs before manually submitting one probe. Begin the demo after a successful fixture. Browser submissions and this procedure each make a single answer request per attempt.

## Controls and diagnostic commands

| Layer | Initial values |
| --- | --- |
| Nginx | 5 API requests/s per client IP with burst 8, eight concurrent API connections, 24 KiB body, 8 s header and body inactivity limits, 2 s connect, 10 s proxy send and 22 s proxy read |
| FastAPI adapter | Three concurrent RAG jobs across retrieval and answering, 24 KiB body, 8 s complete body read and 15 s API deadline. The worker slot remains occupied until background work actually ends. |
| Serving contracts | Existing 8,192-character query ceiling, dense default, 512-token BGE input check, fixed top five for answers, original 6,500-unit admission and 1,024 completion reserve |
| PostgreSQL | 3 s connection timeout and 5 s statement timeout for the staging reader. Server permits 24 connections and uses 128 MiB shared buffers. |
| Resources in Docker | Nginx 0.5 CPU and 128 MiB, API 2.5 CPUs and 3 GiB, PostgreSQL 1.5 CPUs and 768 MiB |

The browser can stop waiting independently of the server. The deadline and slots apply at the API regardless of browser behavior. API rate limits protect local resources. Provider quota authorization and token budgets remain separate. [Nginx request limiting](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html)

```powershell
& ./.venv/Scripts/python.exe -m deploy.staging.verify
& ./.venv/Scripts/python.exe -m deploy.staging.manage integration
docker compose @stage logs --tail 20 web api
& ./.venv/Scripts/python.exe -m deploy.staging.manage verify
```

The verification tool briefly locks a table and stops and restarts **only** the staging database to exercise timeouts, busy responses and recovery. Use it when no one else is using staging. It checks scoped retrieval, citations, semantic outcomes and request errors. The integration command runs existing tests against disposable synthetic databases in the staging cluster. All labels used for tests are synthetic or from the approved diagnostic scope. The host offline suite checks the actual holdout solely by opaque digest.

API and edge logs correlate via `X-Request-ID`. The API records fixed route names, timings, counts, status and error categories. The edge records rate and connection outcomes and upstream statuses. Raw question and answer text, complete prompts, credential values, query strings and client IPs are excluded. Accepted fixture answers report no provider usage. The content receipt compares the current source database and restored staging copy using sorted PostgreSQL JSON and binary vector representations. The historical receipt records its original inventory aggregates.

## Benchmark and rollback

Run the benchmark on an otherwise idle workstation after a fresh API start and before submitting a normal answer. It requires the deterministic header before sending requests. The native comparison launches the same adapter on loopback port 8089 against a read-only original database connection. Run the native benchmark from another PowerShell window with the server PID printed by the launcher.

```powershell
& ./.venv/Scripts/python.exe -m deploy.staging.bench staging --output data/processed/phase9/perf-staging.json
& ./.venv/Scripts/python.exe -m deploy.staging.bench serve-native
```

```powershell
& ./.venv/Scripts/python.exe -m deploy.staging.bench native --native-pid <PID> --output data/processed/phase9/perf-native.json
```

Stop the temporary native process with Ctrl+C. The benchmark saves fresh ignored files and records successful and error denominators. It measures the first answer, four warm-ups, 30 paced serial requests and 36 requests in waves of three. When the first answer fails, it waits 20 seconds between up to three recovery probes before measuring the warm batches. A separate staging burst probes rate enforcement. Reported throughput describes the chosen pacing. Native and container latency also reflect Windows versus Linux, Python and Torch builds, cache effects and the database and proxy network paths.

To rehearse a frontend-only release and rollback, retain the initial verified image. Build a second web release with the release marker, deploy only `web`, then select the previous tag and verify the same database receipt. The rehearsal tests image selection and state preservation. API compatibility and schema-changing rollbacks require their own deployment rehearsal.

```powershell
$env:STAGING_WEB_RELEASE = 'phase9-r2'
docker compose @stage build web
docker compose @stage up -d --no-deps --no-build web
Invoke-RestMethod http://127.0.0.1:8088/release.txt
$env:STAGING_WEB_RELEASE = 'phase9-r1'
docker compose @stage up -d --no-deps --no-build web
Invoke-RestMethod http://127.0.0.1:8088/release.txt
& ./.venv/Scripts/python.exe -m deploy.staging.manage verify
Remove-Item Env:STAGING_WEB_RELEASE
docker compose @stage up -d --no-deps --no-build web
```

Use `docker compose @stage stop` to stop the staging processes and retain both database volumes. After an ordinary database outage, `docker compose @stage start db` and the read-only verifier check recovery. A lost staging database needs a fresh isolated target and the verified backup. The restore command refuses an existing retrieval schema. Public access, managed secret rotation, TLS, backup retention and restore testing on a separate host are outside this loopback rehearsal. [Execution report](../eval/reports/phase9-deployment.md)
