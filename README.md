# Ask-IIITDM

Ask-IIITDM will answer questions about IIITDM Kancheepuram using cited public institutional documents. Phase 0B provides FastAPI and PostgreSQL 16 with pgvector. Phase 0C adds local collection and quality auditing of public PDFs. Ingestion, answering and the frontend remain future work.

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

## Database smoke check

Pytest replaces the database connection. Run this separate live check after starting Compose.

```powershell
docker compose ps db
docker compose exec -T db sh -c 'pg_isready -h 127.0.0.1 -U $POSTGRES_USER -d $POSTGRES_DB'
Get-Content -Raw .\scripts\smoke-db.sql | docker compose exec -T db sh -c 'psql -X -U $POSTGRES_USER -d $POSTGRES_DB'
```

Expect a healthy container, an accepting server, PostgreSQL 16, a vector extension version row and a distance of 5. The SQL uses literal vectors and creates no tables.

Compose mounts [init-vector.sql](scripts/init-vector.sql) read-only. PostgreSQL runs it when initializing an empty data directory. Changing the environment does not change credentials in an existing cluster. If the intended local database already exists without the extension, verify the target and apply the idempotent script without removing the volume.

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

The [manifest](data/manifest.json) is the version-controlled registry. Pydantic validates unique IDs, safe filenames and official HTTPS sources. Unknown metadata is null. A verified entry confirms the recorded identity and supported scope, without establishing current policy. Curriculum years and admission batches are separate. Historical terms are retained.

Downloads run sequentially, enforce verified TLS and validate each redirect. Each file has a 64 MiB limit, up to five redirects and up to three attempts for transient failures. Connection and read inactivity limits are 6 and 30 seconds. A validated temporary PDF replaces the target atomically. The last command for the downloader above checks local files again and skips valid copies without contacting the website.

Use these optional commands to check for new bytes or adjust the page heuristics.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_documents --refresh
.\.venv\Scripts\python.exe -m scripts.audit_documents --rich-chars 200 --scan-chars 50 --image-fraction 0.60
```

On a changed refresh the prior valid file is retained under `data/raw_pdfs/.versions/` by SHA-256. Failed refreshes leave it in place. Review the per-file statuses even when the batch finishes. After an upstream change, recheck metadata and [inspection notes](data/inspection_notes.json). Visual findings are only applied to matching hashes.

| Output | Use |
| --- | --- |
| `data/raw_pdfs/` | Ignored local copies. Public access does not grant redistribution rights. |
| `data/processed/download_report.json` | Latest results. Skips retain known download timestamps and HTTP details. Zero attempts means no new request. |
| `data/processed/download_history.jsonl` | One record per completed run, including earlier failures. |
| `data/processed/dataset_audit.json` | Document diagnostics, category counts, exact duplicates and recommendations. |
| `data/processed/page_audit.jsonl` | One record per PDF page, starting at one. No full text is stored. |
| [Dataset audit](docs/dataset-audit.md) | Regenerated, sanitized summary for Git. Review the diff after rerunning. |

Scan and blank flags are heuristic. Sparse pages can contain photos or visible text that the extractor missed. No OCR, table extraction, cleaning, chunking or database writes occur.

## Preprocess and chunk the audited corpus

**Phase 1 is approved and frozen for limited development use.** The original acceptance score is **14/15**. Unrestricted release readiness remains incomplete. The frozen corpus contains **24 PDFs, 581 physical pages, 492 usable pages, 905 fixed chunks, and 1,417 structured chunks**. The offline suite passed **73 tests**.

Use the [coverage limitations registry](data/coverage_limitations.json) to decide when evidence requires abstention, clarification, or a qualified answer. The [frozen baseline](data/preprocessing_baseline.json) records exact settings and artifact hashes. The commands below document how the artifacts were produced. The freeze uses the existing local outputs.

Install the pinned Python dependencies in the existing environment. Install Tesseract 5 with English and Hindi language data, then verify the executable with `tesseract --version` and `tesseract --list-langs`. If the executable is outside PATH, set `$env:TESSERACT_CMD` to its full path. The script also detects the Windows conda-forge installation used here under `.venv/ocr-tools/engine`. See the [Tesseract installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html).

On Windows, the UB Mannheim package is available through `winget install --id UB-Mannheim.TesseractOCR --exact`. Check the language list after installation. With an existing Micromamba installation, the portable alternative is `micromamba create -p .venv/ocr-tools/engine -c conda-forge tesseract=5.5.5`. The known portable layout supplies `Library/bin/tesseract.exe` and `share/tessdata`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
.\.venv\Scripts\python.exe -m scripts.preprocess_documents
.\.venv\Scripts\python.exe -m scripts.preprocess_documents --reprocess
.\.venv\Scripts\python.exe -m scripts.preprocess_documents --document-id bt-cse-2025 --strategy structured --chunk-size 400 --overlap 50 --dpi 300
```

The archived dataset and page audit are required inputs. A changed or missing PDF stops the run before output publication. Re-audit a changed source and review its page-specific overrides before using it. The offline BGE tokenizer definition is pinned to [BAAI revision 5c38ec7](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) and checked by SHA-256. The definition contains the tokenizer vocabulary and configuration.

Full runs write extracted pages, cleaned pages, both chunk files and a report in `data/processed/`. Subsets and single-strategy runs use keyed directories under `data/processed/preprocessing_runs/`. Confirm replacement with `--reprocess` when repeating a configuration. The OCR cache keeps local word-level evidence keyed by rendered pixels and OCR settings. Original PDFs and all runtime text remain local. See the [preprocessing evaluation](docs/preprocessing-report.md) for review coverage and unresolved content.

## Project notes

- [Project specification](docs/project-spec.md) covers the planned assistant and evaluation.
- [Architecture](docs/architecture.md) explains current service boundaries and design choices.
- [Build log](docs/build-log.md) records the observed local checks.
