# Ask-IIITDM project state

**Snapshot · 2026-12-13 · implementation checkpoint `7ec56ee`**

Phase 0A–0C are complete. Phase 1 is frozen and approved for limited development use with **14 of 15 original acceptance criteria passed**. Unrestricted release readiness remains incomplete. Phase 2 is next and is still proposed.

**How to read this document.** *Verified* describes behaviour in source, Git, or local artifact checks. *Reported* describes a recorded execution under its original conditions. *Planned* describes future scope. Unknown applicability, design choices, and evidence gaps are called out explicitly.

## 1. Project overview

Ask-IIITDM is a citation-first retrieval-augmented generation (RAG) project for IIITDM Kancheepuram. Students, applicants, and staff may need to reconcile curricula, ordinances, circulars, calendars, and FAQs across programmes and cohorts. The project aims to make that evidence easier to find and let a reader verify a claim against its document and physical page. It is also a portfolio project for learning and demonstrating GenAI and backend engineering.

- **Core objectives.** Use official public institutional sources, preserve provenance and policy scope, keep document structure intact, and distinguish supported answers from incomplete or conflicting evidence.
- **Mandatory product scope.** Repeatable collection and ingestion, structure-aware chunking, vector and PostgreSQL full-text retrieval, rank fusion, reranking, version-aware answers, citations, abstention, custom evaluation, and reproducible deployment with operational controls.
- **Optional product scope.** Multilingual answers, feedback, source-change notifications, richer evidence previews, and tool calling. The specification treats OCR as corpus-dependent. Targeted OCR is implemented because this corpus includes scans. The roadmap schedules a frontend, with richer UI features optional.
- **Timeline and constraints.** Phase 0 setup and collection were checkpointed on 2026-12-11. Phase 1 was frozen and checkpointed on 2026-12-13. Later phases follow the roadmap below. The repository records no committed delivery dates for them. [Product specification](project-spec.md)

## 2. Current architecture

**Verified implementation.** The offline corpus tools run as Python commands and write ignored local artifacts. FastAPI has a separate runtime path. `GET /health` responds without a database dependency. `GET /ready` checks PostgreSQL connectivity and whether the `vector` extension is installed in the configured database. An unavailable dependency yields a generic 503.

```mermaid
flowchart LR
    M["Official HTTPS sources + manifest"] --> D["Download, validate, hash"]
    D --> P["Local PDFs"]
    P --> A["Document and page audit"]
    P --> X["Extract and clean"]
    A --> X
    R["Hash-bound review data"] --> X
    X --> C["Fixed and structured JSONL chunks"]
    H["FastAPI /health and /ready"] -->|"readiness only"| DB["PostgreSQL + pgvector"]
```

The extractor combines native text, table geometry, targeted OCR and approved visual corrections. Quality gates apply both to pages and to individual segments. An eligible chunk carries a document identity and digest, one-based physical pages, half-open offsets into cleaned segments, warnings, and an exact tokenizer count. The coverage registry is versioned guidance for future answering. The current runtime has no answer path that applies it. [Architecture](architecture.md)

**Planned architecture.** Eligible chunks → embedding generation and a PostgreSQL vector store → evidence retrieval → scoped answer generation with citations or abstention. Full-text search, fusion, reranking, evaluation, and the UI enter at the phases below. The current database provides the extension and smoke checks. The vector schema, embedding runner, retrieval and answer endpoints, evaluation implementation, and frontend are future work.

## 3. Technology stack

| Layer | Verified or recorded configuration |
|---|---|
| Workstation | Windows PowerShell, Python **3.10.11** in `.venv`, Git **2.52.0.windows.1** recorded during setup |
| API and settings | FastAPI **0.162.5**, Uvicorn **0.54.0**, pydantic-settings **2.15.0**, psycopg[binary] **3.3.10** |
| Database | Docker Compose with `pgvector/pgvector:pg16`. Smoke checks reported PostgreSQL **16.16**, pgvector **1.0.0**. The image tag can resolve to a different patch version on a later pull. |
| Collection and PDF layout | requests **2.34.2**, PyMuPDF **1.28.2**, pdfplumber **0.11.10** |
| OCR and text budgets | Tesseract **5.5.5** with English and Hindi data on the recorded host, pytesseract **0.3.13**, Pillow **12.3.0**, tokenizers **0.23.3** |
| Tests | pytest **9.2.0**, HTTPX **0.29.0**. Tests exercise in-process API calls, mocked network and OCR operations, and synthetic pages and chunks. |

The pinned dependency file and baseline record the precise package versions. Node.js and npm were detected during setup and the frontend directory contains only a placeholder. [Dependency pins](../apps/api/requirements.txt) · [Frozen baseline](../data/preprocessing_baseline.json)

## 4. Completed phase history

| Phase | Objective and verified deliverables | Reported evidence and checkpoint |
|---|---|---|
| **0A · Environment and Git** | Establish the workspace and reproducible setup. Git, the Windows workflow and virtual-environment setup are documented in [README](../README.md) and the first [build-log entry](build-log.md). | Complete. No separate Phase 0A commit or test run is recorded. Setup evidence appears alongside 0B. Earliest available commit is `1569622`. |
| **0B · Local backend** | Set up FastAPI, Docker Compose, PostgreSQL and pgvector. Implement independent liveness and database readiness checks. [API routes](../apps/api/app/main.py) · [Database check](../apps/api/app/db/readiness.py) · [Compose](../docker-compose.yml) | Complete. Five tests passed. Both live probes returned 200, an isolated database failure returned readiness 503, and the pgvector sample distance was 5. Included in `1569622`. |
| **0C · Official-source corpus** | Validate a typed source manifest, download official PDFs with digests, and audit document and page quality. [Manifest](../data/manifest.json) · [Downloader](../scripts/download_documents.py) · [Auditor](../scripts/audit_documents.py) | Complete. 24 distinct valid PDFs and 581 physical pages. The replacement of one broken calendar URL completed collection, and two subsequent runs skipped all 24 valid local files. 41 tests passed. Included in `1569622`. |
| **1 · Preprocessing and chunking** | Extract and clean source-backed text and tables, quarantine unreliable content, and produce fixed and structured chunks. [Preprocessing entry point](../scripts/preprocess_documents.py) · [Review registry](../data/preprocessing_reviews.json) | Approved for limited development. Initial run reported 486 usable pages and 62 tests. Phase 1.1 rebuilt misconduct tables and improved chunk boundaries, reaching 489 pages and 69 tests. Phase 1.2 recovered ordinance material, reaching 492 pages and 73 tests. The final repeat matched all four JSONL hashes. `7ec56ee` contains the freeze. |

Git records `1569622` as `feat: initialize backend and auditable document collection pipeline` and `7ec56ee` as `feat: implement validated document preprocessing and chunking pipeline`. The Phase 1.1 and 1.2 labels refer to documented iterations within the latter commit. [Build log](build-log.md) · [Dataset audit](dataset-audit.md) · [Preprocessing report](preprocessing-report.md)

## 5. Current technical configuration

- **Corpus and tests.** 24 PDFs, 581 physical pages, 492 usable pages in either strategy, and 81 fully quarantined pages. The remaining eight pages are four margin-only exclusions, three blanks and one photograph. Two branch-transfer regions remain held on an otherwise usable page. The checkpoint has **73 passing tests** with a known upstream deprecation warning. The documentation pass independently reran the tests and dependency check and matched the local source and output hashes to the frozen baseline.
- **Collection and audit.** The downloader uses a 64 MiB file limit, up to five redirects and three attempts for retryable failures. The page audit marks text-rich pages at 200 characters or more and uses at most 50 characters with at least 60% largest-image coverage to flag likely scans. Visual exceptions qualify these heuristics.
- **Chunking.** Both strategies target 400 tokens. Fixed windows use 50 tokens of overlap. Structured chunks follow headings, paragraphs and table rows. Some intact rows can exceed the target while staying within the **512-token** model limit. Both strategies keep verified multi-page units together when all required pages and the configured budget permit. The frozen files contain **905 fixed** and **1,417 structured** chunks. The repeat verification reported zero empty chunks, duplicate IDs, or model-limit violations.
- **Tokenizer.** Vendored `BAAI/bge-small-en-v1.5` tokenizer at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. The loader verifies SHA-256 and disables truncation and padding. Final token counts include special tokens. This checkpoint pins a tokenizer. The embedding model runtime remains a Phase 2 choice.
- **Database.** Compose runs service `db` with a named data volume, local port `127.0.0.1:5432` by default and `pg_isready` health checks. The root ignored `.env` supplies Compose variables and the API's `DATABASE_URL`. The API uses separate three-second connection and statement timeouts. The Uvicorn example binds `127.0.0.1:8000`. Keep real values local. [Configuration template](../.env.example)
- **Local artifacts.** `data/raw_pdfs/` holds the sources. `data/processed/` contains download report and history, `dataset_audit.json`, `page_audit.jsonl`, `extracted_pages.jsonl`, `cleaned_pages.jsonl`, `chunks_fixed.jsonl`, `chunks_structured.jsonl`, `preprocessing_report.json` and the OCR cache. The tracked baseline holds the authoritative per-document, input, tokenizer, and four output hashes. The manifest maps IDs to official URLs and recorded scope. [Baseline](../data/preprocessing_baseline.json) · [Source manifest](../data/manifest.json)

Common commands from the PowerShell repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000
```

The historical corpus commands are `python -m scripts.download_documents`, `python -m scripts.audit_documents`, and `python -m scripts.preprocess_documents --strategy both --chunk-size 400 --overlap 50 --dpi 300` with the project interpreter. Use existing artifacts for the freeze. Reproducing into a separate workspace protects the baseline. `--reprocess` replaces matching existing output. [Operating instructions](../README.md)

## 6. Known limitations and unresolved issues

- **B.Tech branch transfer, pp. 20–21.** The p. 21 row refers to the p. 20 degree-conversion row. The inherited conditions and first-year versus first-semester timing remain unresolved. The branch-transfer regions are withheld from both strategies. Abstain from definitive eligibility or deadline claims.
- **B.Tech NSS makeup, pp. 27–28, R.26.5.** NSS appears in both printed makeup statements. The associated unit carries a warning. Preserve the conflict and avoid choosing a rate or substituting the Dual Degree rule.
- **Historical applicability.** The B.Tech and Dual Degree ordinances do not establish present applicability or supersession for a specific cohort. The two odd-semester calendar IDs and URLs retain Jul–Nov naming while the printed term says Aug–Dec 2026. The FAQ establishes B.Tech 2025 curriculum scope. Wider cohort applicability is unconfirmed.
- **Quarantined coverage.** 54 curriculum pages, 26 mixed-script ordinance pages, and one handbook page remain held. Syllabus, prerequisites, credits, reading lists, Hindi-to-English equivalence, and handbook club questions can lack complete evidence. A few short layout fragments and complex tables also require care. Do not fill gaps across versions or treat retrieved excerpts as exhaustive.
- **Evidence of quality.** Approval applies to limited development with the existing gates. Reported timings used the local OCR cache and are not retrieval benchmarks. Neither current retrieval accuracy nor answer quality has been measured.

Use the precise source IDs, pages and safe answering actions in the [limitations registry](../data/coverage_limitations.json). Source metadata caveats are recorded in the [manifest](../data/manifest.json) and [dataset audit](dataset-audit.md).

## 7. Engineering constraints

- Build a custom, inspectable RAG pipeline. Adopt a framework only when there is a documented need.
- Collect official, public institute sources. Preserve document identity, version, programme, cohort, citations, and page boundaries.
- Leave unknown policy metadata unknown. Gate unreliable content and abstain or qualify when evidence is missing or conflicting.
- Preserve verified functionality and reproducibility. Attribute experiments and report measured results with their scope.
- Keep credentials, raw PDFs, OCR output and generated corpus text out of Git. Track reviewed metadata, dependencies, code, and concise reports. [Ignore rules](../.gitignore)

## 8. Remaining roadmap

| Phase | Planned scope |
|---|---|
| 2 | Embeddings and vector retrieval |
| 3 | Baseline end-to-end RAG |
| 4 | Golden dataset and evaluation framework |
| 5 | Hybrid retrieval and Reciprocal Rank Fusion |
| 6 | Reranking and retrieval optimization |
| 7 | Abstention, citations and conversational RAG |
| 8 | Frontend and optional tool calling |
| 9 | Deployment, security and testing |
| 10 | Final evaluation, documentation and interview preparation |

## 9. Immediate next phase

**Proposed Phase 2 objectives.** Embed eligible frozen chunks, preserve their IDs and citations in storage, and verify vector queries with a reproducible smoke test. Treat coverage flags and source scope as inputs to retrieval and later answering.

**Prerequisites.** Confirm the Phase 1 hashes, availability of both local chunk files, phase-specific tests, and working PostgreSQL/pgvector. Review the implementation and try the ownership exercises before changing the pipeline. [Engineering journal](ENGINEERING_JOURNAL.md)

**Open design choices.** Choose and pin the embedding runtime and model revision, verify dimensions and similarity semantics, decide which chunk strategy or comparison to use, and agree on the storage schema, re-ingestion behaviour and first benchmark. The pinned tokenizer and pgvector bootstrap provide starting evidence. They do not settle those choices.

## 10. Update procedure

1. After a phase, record the date, scope, Git reference, and current readiness. Separate what changed from proposed work.
2. Link measured results to an execution record. Add environment and input/configuration hashes where they affect reproducibility. Keep old measurements dated as baselines rather than editing their original scope.
3. Update limitations only with updated evidence. Preserve a short rationale for any lifted gate, design change or remaining uncertainty. Keep the tracked baseline and source registry aligned if the corpus is deliberately refreshed.
4. Add a journal entry using its phase template. Label clearly who decided, what was measured, and what is hypothetical. Leave personal exercises and teach-back unchecked until the developer reports completing them.
