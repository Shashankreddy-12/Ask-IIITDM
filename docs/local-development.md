# Local development and data preparation

[Project overview](../README.md) · [V2 startup guide](sections-v2.md#start-and-stop)

Run commands from the repository root. The services use different ports.

| Service | Port | Purpose |
|---|---|---|
| Vite | 5173 by default | Synthetic interface preview |
| Development API | 8000 | Local development and baseline experiments |
| Staging | 8088 | Container deployment checks |
| Original beta | 8089 | Earlier answering pipeline and shared database |
| V2 | 8090 | Portfolio demo using the populated beta database |

For a fresh checkout, start with [Windows setup](#first-setup-on-windows), then collect, audit and process the documents. The historical phases below document individual experiments. Starting the development API alone does not reproduce V2. The full beta also needs the populated database, model assets and secrets described in the [beta setup](../eval/reports/phase11-step1-local-beta.md).

## Open an existing local beta

With the populated beta database, pinned model and tokenizer caches, cleaned pages and local Docker secrets already configured, start the existing containers and check readiness.

```powershell
docker compose -f compose.beta.yml start
Invoke-RestMethod http://127.0.0.1:8089/api/ready
```

Open [the local beta](http://127.0.0.1:8089). The evaluated API uses `BETA_PIPELINE_MODE=advanced` and `BETA_ANSWER_MODE=grounded`. A new Compose deployment defaults to extractive answering. See the [container setup and verification record](../eval/reports/phase11-step1-local-beta.md) for dependencies. The Windows setup below covers the separate development stack.

## First setup on Windows

Run PowerShell from the repository root. The verified environment used Python 3.10.11 and Docker Desktop with Linux containers and Docker Compose. Select `.venv\Scripts\python.exe` as the VS Code interpreter. Activation is optional.

For a fresh checkout, create the environment once and install the pinned direct dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

If you already have a local `.env`, keep it. On a new setup, run this once to generate a development password in both positions without printing it. Exclusive creation protects an existing file.

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; template = Path('.env.example').read_text(); f = Path('.env').open('x'); f.write(template.replace('REPLACE_WITH_LOCAL_PASSWORD', secrets.token_hex(24))); f.close()"
```

Compose uses `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `POSTGRES_PORT`. FastAPI reads `DATABASE_URL`. Keep the URL consistent if you change any of these values. Use a URL-safe password or percent-encode the password in the URL. Shell environment variables can override the file. Keep the real file local and avoid printing expanded Compose configuration.

## Start or restart

Start Docker Desktop if stopped. Run these commands from the root with ports 5432 and 8000 available.

```powershell
docker compose config --quiet
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000
```

Run the following in a second PowerShell window at the repository root.

```powershell
foreach ($route in 'health','ready') {
    $result = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/$route" -TimeoutSec 10
    Write-Output "/$route $($result.StatusCode) $($result.Content)"
}
.\.venv\Scripts\python.exe -m pytest -q
```

| Route | HTTP | Body | Meaning |
| --- | --- | --- | --- |
| `GET /health` | 200 | `{"status":"ok"}` | The API process responds. |
| `GET /ready` | 200 | `{"status":"ready"}` | The configured database responds and has the vector extension. |
| `GET /ready` | 503 | `{"status":"not_ready"}` | Check database configuration, connectivity and extension installation. |

Stop foreground Uvicorn with Ctrl+C. Use `docker compose stop db` to stop PostgreSQL while retaining data. Repeat the start commands to resume. If the API is already running, use the checks above without launching a second copy.

## Deploy the local staging stack

Use the [staging runbook](staging-deployment.md) to build the Nginx and FastAPI images, prepare separate secrets and restore the original database's verified logical backup into the dedicated staging volume. The staging project publishes only [127.0.0.1:8088](http://127.0.0.1:8088), serves the production frontend build and uses an explicitly labelled deterministic answer fixture. The original Compose project remains the native development database. [Phase 9 execution results](../eval/reports/phase9-deployment.md)

Once the isolated restore is verified, start the retained images and volumes from the repository root.

```powershell
docker compose --env-file deploy/staging/staging.env.example -f compose.staging.yml -p ask-iiitdm-staging up -d --no-build --wait
```

## Database smoke check

Pytest replaces the database connection. Run this separate live check after starting Compose.

```powershell
docker compose ps db
docker compose exec -T db sh -c 'pg_isready -h 127.0.0.1 -U $POSTGRES_USER -d $POSTGRES_DB'
Get-Content -Raw .\scripts\smoke-db.sql | docker compose exec -T db sh -c 'psql -X -U $POSTGRES_USER -d $POSTGRES_DB'
```

Expect a healthy container, an accepting server, PostgreSQL 16, a vector extension version row and a distance of 5. The SQL uses literal vectors and creates no tables.

Compose mounts [init-vector.sql](../scripts/init-vector.sql) read-only. PostgreSQL runs it when initializing an empty data directory. Changing the environment does not change credentials in an existing cluster. If the intended local database already exists without the extension, verify the target and apply the idempotent script without removing the volume.

```powershell
Get-Content -Raw .\scripts\init-vector.sql | docker compose exec -T db sh -c 'psql -X -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB'
```

## Collect and audit official documents

Use the existing environment from the repository root. These scripts are independent of Docker and FastAPI. The tests use synthetic PDFs and mocked network requests.

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m scripts.download_documents
.\.venv\Scripts\python.exe -m scripts.audit_documents
.\.venv\Scripts\python.exe -m scripts.download_documents
.\.venv\Scripts\python.exe -m pytest -q
```

The [manifest](../data/manifest.json) is the version-controlled registry. Pydantic validates unique IDs, safe filenames and official HTTPS sources. Unknown metadata is null. A verified entry confirms the recorded identity and supported scope, without establishing current policy. Curriculum years and admission batches are separate. Historical terms are retained.

Downloads run sequentially, enforce verified TLS and validate each redirect. Each file has a 64 MiB limit, up to five redirects and up to three attempts for transient failures. Connection and read inactivity limits are 6 and 30 seconds. A validated temporary PDF replaces the target atomically. The last command for the downloader above checks local files again and skips valid copies without contacting the website.

Use these optional commands to check for new bytes or adjust the page heuristics.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_documents --refresh
.\.venv\Scripts\python.exe -m scripts.audit_documents --rich-chars 200 --scan-chars 50 --image-fraction 0.60
```

On a changed refresh the prior valid file is retained under `data/raw_pdfs/.versions/` by SHA-256. Failed refreshes leave it in place. Review the per-file statuses even when the batch finishes. After an upstream change, recheck metadata and [inspection notes](../data/inspection_notes.json). Visual findings are only applied to matching hashes.

| Output | Use |
| --- | --- |
| `data/raw_pdfs/` | Ignored local copies. Public access does not grant redistribution rights. |
| `data/processed/download_report.json` | Latest results. Skips retain known download timestamps and HTTP details. Zero attempts means no new request. |
| `data/processed/download_history.jsonl` | One record per completed run, including earlier failures. |
| `data/processed/dataset_audit.json` | Document diagnostics, category counts, exact duplicates and recommendations. |
| `data/processed/page_audit.jsonl` | One record per PDF page, starting at one. No full text is stored. |
| [Dataset audit](dataset-audit.md) | Regenerated, sanitized summary for Git. Review the diff after rerunning. |

Scan and blank flags are heuristic. Sparse pages can contain photos or visible text that the extractor missed. No OCR, table extraction, cleaning, chunking or database writes occur.

## Preprocess and chunk the audited corpus

**Phase 1 is approved and frozen for limited development use.** The original acceptance score is **14/15**. Unrestricted release readiness remains incomplete. The frozen corpus contains **24 PDFs, 581 physical pages, 492 usable pages, 905 fixed chunks, and 1,417 structured chunks**. The offline suite passed **73 tests**.

Use the [coverage limitations registry](../data/coverage_limitations.json) to decide when evidence requires abstention, clarification, or a qualified answer. The [frozen baseline](../data/preprocessing_baseline.json) records exact settings and artifact hashes. The commands below document how the artifacts were produced. The freeze uses the existing local outputs.

Install the pinned Python dependencies in the existing environment. Install Tesseract 5 with English and Hindi language data, then verify the executable with `tesseract --version` and `tesseract --list-langs`. If the executable is outside PATH, set `$env:TESSERACT_CMD` to its full path. The script also detects the Windows conda-forge installation used here under `.venv/ocr-tools/engine`. See the [Tesseract installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html).

On Windows, the UB Mannheim package is available through `winget install --id UB-Mannheim.TesseractOCR --exact`. Check the language list after installation. With an existing Micromamba installation, the portable alternative is `micromamba create -p .venv/ocr-tools/engine -c conda-forge tesseract=5.5.5`. The known portable layout supplies `Library/bin/tesseract.exe` and `share/tessdata`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
.\.venv\Scripts\python.exe -m scripts.preprocess_documents
.\.venv\Scripts\python.exe -m scripts.preprocess_documents --reprocess
.\.venv\Scripts\python.exe -m scripts.preprocess_documents --document-id bt-cse-2025 --strategy structured --chunk-size 400 --overlap 50 --dpi 300
```

The archived dataset and page audit are required inputs. A changed or missing PDF stops the run before output publication. Re-audit a changed source and review its page-specific overrides before using it. The offline BGE tokenizer definition is pinned to [BAAI revision 5c38ec7](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) and checked by SHA-256. The definition contains the tokenizer vocabulary and configuration.

Full runs write extracted pages, cleaned pages, both chunk files and a report in `data/processed/`. Subsets and single-strategy runs use keyed directories under `data/processed/preprocessing_runs/`. Confirm replacement with `--reprocess` when repeating a configuration. The OCR cache keeps local word-level evidence keyed by rendered pixels and OCR settings. Original PDFs and all runtime text remain local. See the [preprocessing evaluation](preprocessing-report.md) for review coverage and unresolved content.

## Run Phase 2 retrieval

Keep the existing Phase 1 artifacts and start the existing Compose database. From the PowerShell repository root, use Python 3.10.11. Install the model dependencies and download the pinned public checkpoint once.

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements-retrieval.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m scripts.retrieval verify-corpus
.\.venv\Scripts\python.exe -m scripts.retrieval setup-model
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m scripts.retrieval migrate
```

The setup command downloads safetensors and configuration files into the ignored `data/processed/model-cache/` directory. Importing FastAPI and calling either probe leave the model unloaded. The pinned cache supports offline use.

```powershell
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe -m scripts.retrieval check-model
.\.venv\Scripts\python.exe -m scripts.retrieval ingest
.\.venv\Scripts\python.exe -m scripts.retrieval search 'What does the 2025 B.Tech FAQ say about credit transfer?' --strategy structured --top-k 3 --programme 'B.Tech' --document-type faq
.\.venv\Scripts\python.exe -m scripts.retrieval_diagnostics --runs 3
```

Ingestion verifies the source PDFs, frozen hash manifest, both chunk files and their provenance. It supports `--batch-size` and `--cpu-threads`. A successful repeat reports existing embeddings as reused. `search --json` includes exact spans and the complete limitations registry. Scope filters use the literal manifest values documented in [the retrieval architecture](architecture.md#scope-and-result-contract).

With Uvicorn running, send the same request as JSON. Strategy is required for every CLI or API search. The service accepts `top_k` from 1 to 50 and returns HTTP 200 with an empty results list for a valid scope that has no matches.

```powershell
$body = @{ query = 'What does the 2025 B.Tech FAQ say about credit transfer?'; strategy = 'structured'; top_k = 3; filters = @{ programme = 'B.Tech'; document_type = 'faq' } } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/retrieve -ContentType application/json -Body $body
```

Run `python -m pytest -q` with the project interpreter for the isolated suite. To include live checks, set `ASK_IIITDM_LIVE_DB=1` and `ASK_IIITDM_LIVE_MODEL=1` in the test shell. The database tests create and clean up their own uniquely named databases and require local `CREATE DATABASE` permission. The model test uses the downloaded cache. See the [Phase 2 execution report](phase2-retrieval.md) for measured results and review status.

For a database connection problem, first check Docker Desktop and `docker compose ps db`. Compare the configured loopback port with the Compose port mapping without printing `DATABASE_URL`. If the service is stopped, `docker compose up -d --wait db` starts the existing service with its named volume. Check `/ready` once the database reports healthy.

Keep credentials in the ignored `.env`, source PDFs in `data/raw_pdfs/`, generated artifacts and model files in `data/processed/`, and database exports in the ignored `data/db_dumps/` directory. This also covers plain SQL exports placed in that directory. [Git ignore rules](../.gitignore)

## Run Phase 3 answering

Use the Phase 2 database, active snapshot and model cache. The base requirements include the answer SDK. Install the full retrieval runtime for local embeddings and answering.

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements-retrieval.txt
.\.venv\Scripts\python.exe -m pip check
```

Set `GROQ_API_KEY` in the ignored local `.env` or shell. Verify the account's current plan and model quotas in the Groq console. Enable the attestation below for a verified Free plan in the answer process. Retrieval and health probes work independently of Groq configuration.

```powershell
$env:GROQ_FREE_TIER_CONFIRMED = 'true'
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe -m scripts.answer 'After which date did the July-November 2025 semester course registration portal close?' --document-id registration-jul-nov-2025 --json
.\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000
```

In another shell, query the running service. Strategy defaults to `fixed` and `top_k` defaults to 5 with a maximum of 20. Use `--diagnostic` on the CLI to see retrieved and admitted chunk IDs and budget exclusions.

```powershell
$body = @{ query = 'After which date did the July-November 2025 semester course registration portal close?'; filters = @{ document_id = 'registration-jul-nov-2025' } } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/answer -ContentType application/json -Body $body
```

Generation sends the query, admitted official evidence and the coverage registry to the hosted provider. Empty evidence and certain known coverage gaps use local responses. A local smoke can run without a Groq key. Citation checks establish that an answer references admitted evidence. Claim grounding is assessed separately. [Answer contract](architecture.md#phase-3-baseline-answering)

```powershell
.\.venv\Scripts\python.exe -m scripts.answer 'Can B.Tech and Dual Degree students change branches?' --json
```

The offline diagnostic uses live local retrieval and a synthetic generator. The hosted mode runs sequentially and consumes the verified Free-plan budget. Choose fresh output paths under ignored `data/processed/` to preserve the original diagnostic files.

```powershell
.\.venv\Scripts\python.exe -m scripts.answer_diagnostics --output data/processed/phase3_offline_rerun.json
.\.venv\Scripts\python.exe -m scripts.answer_diagnostics --live --output data/processed/phase3_live_rerun.json
```

For a separate, single-call Groq test, set `ASK_IIITDM_LIVE_GROQ=1` after verifying quota availability and run `python -m pytest -q apps/api/tests/test_groq_generation.py -k live_groq` with the project interpreter. Ordinary tests use local doubles. [Phase 3 execution report](phase3-answering.md)

## Run Phase 4 evaluation

The tracked evaluation dataset has 30 development questions and 20 reserved holdout questions. Labels are provisional. Validate their source anchors, run offline evidence measurements with the local database and cached BGE model, and export a compact review worksheet.

```powershell
& ./.venv/Scripts/python.exe -m scripts.evaluate validate
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.evaluate run --output data/processed/phase4-offline-rerun.json
& ./.venv/Scripts/python.exe -m scripts.evaluate worksheet --output data/processed/phase4-label-review.csv
```

For hosted development evaluation, confirm the current free-tier plan and available quotas. Use the local key and attestation from the answering setup, add `--mode hosted --request-budget 40 --token-budget 120000`, and select a fresh ignored output path. The evaluator preserves the earlier diagnostics, saves completed cases individually and records quota blocks separately. Holdout performance is reserved for an explicitly authorized final run after independent label approval. [Baseline, metrics and reproduction](../eval/reports/phase4-baseline.md) · [Review rubric and judge calibration](../eval/datasets/v1/review.md)

## Project notes

- [Project specification](project-spec.md) covers the planned assistant and evaluation.
- [Architecture](architecture.md) explains current service boundaries and design choices.
- [Build log](build-log.md) records the observed local checks.
