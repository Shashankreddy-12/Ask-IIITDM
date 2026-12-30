# Local backend architecture

The following describes the host development process. See the [V2 diagram](../README.md#architecture) for the containerized demo on port 8090 and the [local setup guide](local-development.md) for the earlier beta on port 8089.

## Runtime boundary

A local client calls Uvicorn and FastAPI on `127.0.0.1:8000`. The host Python process uses psycopg to reach PostgreSQL through the Compose port on `127.0.0.1:5432` by default. Only the database runs in Docker. The host process loads the local Sentence Transformers model on first retrieval.

| Component | Responsibility |
| --- | --- |
| [main.py](../apps/api/app/main.py) | Map liveness and readiness results to small HTTP responses. |
| [config.py](../apps/api/app/core/config.py) | Locate the root `.env` from the module path and load the secret URL with Pydantic Settings. |
| [readiness.py](../apps/api/app/db/readiness.py) | Open a bounded connection, query the extension catalog and close the connection. |
| [Compose](../docker-compose.yml) | Supply the database environment, loopback port, named volume, initialization script and health check. |
| [Retrieval service](../apps/api/app/retrieval/service.py) | Serve the Python, CLI and HTTP entry points with shared validation, scope filters and evidence ranking. |
| [Answer service](../apps/api/app/answering/service.py) | Assemble and validate an answer through the shared Python, CLI and HTTP entry points. |

## Probe behavior

`/health` makes no external calls. A database outage leaves this endpoint available. The synchronous `/ready` dependency runs in FastAPI's worker thread pool. It opens one connection per probe with a three-second connection timeout and sets a three-second PostgreSQL statement timeout. These are separate limits. The context manager closes the connection on normal return and on exceptions.

A row for `vector` in `pg_extension` proves the configured database accepted a query and has the extension installed. A missing row, configuration validation failure or driver error produces a generic 503 response. The application does not log exception details or the connection string. The independent smoke script also exercises the distance operator.

## Staging deployment

The separate staging Compose project publishes Nginx on loopback. Nginx serves the built React client and strips `/api` when proxying the four existing FastAPI routes. Its API locations return JSON errors independently of the frontend fallback. The API and PostgreSQL connect through an internal network. The staging database is a verified logical restore in its own volume, with a separate administrator and a read-only serving role.

The staging ASGI adapter imports the existing routers and injects offline CPU retrieval with the pinned model and a deterministic evidence-selection fixture. The production application and its hosted generator retain their existing entry point and configuration. A request deadline, bounded concurrent jobs, database timeouts and an edge rate limit guard the isolated deployment. Correlated structured logs describe timings and outcomes without including question or answer text. [Runbook](staging-deployment.md) · [Phase 9 verification](../eval/reports/phase9-deployment.md)

## Database lifecycle

The [pgvector project's image](https://github.com/pgvector/pgvector#docker) supplies the extension binaries. `CREATE EXTENSION IF NOT EXISTS vector` enables them in the initialized database. Compose checks TCP readiness with `pg_isready`. The named volume retains the PostgreSQL data directory across container recreation. The `pg16` tag follows PostgreSQL 16 image updates, so exact patch and extension versions may change on a new pull.

The development bootstrap role is local to this setup. A deployed service will require a separate least-privilege application role. Phase 2 applies [its migration](../apps/api/app/db/migrations/001_dense_retrieval.sql) explicitly to the existing database using `python -m scripts.retrieval migrate`. The runner records the migration version under a transaction lock and works with an initialized volume.

## Offline preprocessing

Phase 1 is frozen and approved for limited development use. The [coverage limitations registry](../data/coverage_limitations.json) and [frozen baseline](../data/preprocessing_baseline.json) define the available evidence and its reproducibility record. Future answers must respect source scope, quarantine, and the safe answering behaviour recorded for each limitation. Unrestricted release readiness remains incomplete.

The preprocessing CLI checks each source against the Phase 0C audit, then reads physical pages with PyMuPDF. It retains native text, geometry, structured table groups and OCR evidence. A PDF hash protects every reviewed exception. Publishing reviewed OCR also requires a match on the OCR transcript hash. Calendar dates are reconstructed from grid coordinates, month headers and printed weekdays. The three original calendar grids and their term labels remain the citation sources.

Cleaning preserves source spelling and academic identifiers. Chunk spans are half-open character offsets into the numbered segments in the cleaned page JSONL. Fixed windows use BGE token offsets and can span adjacent pages of one document. The structured strategy uses clause and table boundaries, repeats the available table header, and records any row it must withhold because the row exceeds 512 tokens. Both strategies count the final text with special tokens and any prefix.

Each strategy uses the same quality gate before chunking. Review pages, blank pages and photo pages keep their page records. The misconduct policy has a reviewed opening passage and a separate record of the unresolved sanction grids. The structured strategy uses the overlap setting only as part of the recorded configuration. Fixed windows use it to select the next token offset.

## Phase 2 dense retrieval

```mermaid
flowchart LR
    F[Frozen PDFs, JSONL and manifest] --> V[Verify hashes, eligibility and provenance]
    V --> B[Validate model inputs and encode missing chunks]
    B --> P[Validate and publish complete snapshot]
    P --> DB[(PostgreSQL and pgvector)]
    C[Python, CLI or POST /retrieve] --> Q[Encode query with BGE instruction]
    Q --> DB
    DB --> R[Ranked evidence and snapshot limitations]
```

Documents identify PDF bytes by original document ID and SHA-256. Snapshot document metadata preserves each frozen manifest record, including unknown scope, dates, verification notes and calendar naming discrepancies. Chunks reference the PDF identity and retain their original IDs and exact text. Source spans, section paths, tokenization settings, page lists and warnings round-trip as typed JSON data. The embedding table keys a `vector(384)` and its generating runtime by chunk and semantic configuration. A different output dimension needs a deliberate schema migration.

The snapshot ID hashes the baseline, preprocessing settings, artifact bytes, PDFs and coverage registry. Snapshot membership is independent of embeddings. A session advisory lock serializes ingestion while the model runs with autocommit. One transaction inserts missing rows, verifies complete round-trip membership and provenance, and updates the active pointer for the selected embedding configuration. A reader uses the same immutable snapshot ID for scope and evidence even if another ingestion publishes during its search. Previously published chunks can remain stored and are searchable only through the active membership for the requested configuration.

The dense model is `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. It produces 384-dimensional float32 vectors with checkpoint CLS pooling and L2 normalization on CPU. The verified runtime used batch size 32 and four threads. The service verifies the actual unpadded IDs including special tokens, rejects input over 512 tokens and sends the verified features into the model. Query text receives one BGE instruction. Document text is passed verbatim. Inference loads the local cache, checks the pinned artifact hashes and disables remote code. [Pinned model files](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) · [Runtime package pins](../apps/api/requirements-retrieval.txt)

### Scope and result contract

- Both interfaces require `fixed` or `structured` and use the same Python service. The optional configuration ID must match the current model. Query input is bounded at 8,192 characters and 512 model tokens including special tokens and the instruction.
- Filters are ANDed, exact and case-sensitive after removing surrounding whitespace. Document ID and type match the recorded identity. Programme and version label match literal manifest fields. Curriculum year does not infer a cohort.
- A cohort must match an entire `applicable_batches` entry. A shared label such as `All UG, DD and PG batches` is selectable as written. A specific label such as `UG/DD 2026` has no implicit expansion to shared or unknown scopes. A filtered field with unknown scope is excluded. Without programme or cohort filters, shared and unknown scopes remain discoverable with their original metadata.
- PostgreSQL ranks only eligible active rows with `<=>` and breaks ties by ascending chunk ID in C collation. Similarity is one minus cosine distance. The development schema contains relational indexes for exact search.
- Each result preserves its official URL, exact chunk text and one-based physical pages. Its half-open source offsets address cleaned segments. `limitation_ids` link to entries in the complete snapshot `limitations` registry returned on every response, including empty results. Downstream answer generation should evaluate that full registry alongside chunk warnings and manifest notes, since held evidence can never produce a result to carry its own warning.

## Phase 3 baseline answering

```mermaid
flowchart LR
    Q["Python, CLI or POST /answer"] --> R["Existing exact dense retrieval"]
    R --> C["Admit whole evidence chunks in rank order"]
    C --> G["Coverage and applicability guards"]
    G -->|generation needed| P["Pinned prompt and strict JSON schema"]
    P --> L["Groq GPT-OSS 20B"]
    L --> V["Validate completion and evidence IDs"]
    V --> A["Answer and citations from admitted metadata"]
    G -->|local decision| A
```

The answer service passes the selected strategy, filters, and top-k to the existing retriever. It defaults to fixed and five hits. Context admission serializes the question, literal metadata filters, complete snapshot coverage registry, and whole chunks along with their recorded scope and warnings. Exact repeats collapse by payload identity, while distinct origins and warnings remain eligible. Stable request-local evidence IDs are assigned in admission order.

The versioned system prompt directs the model to use only the evidence, distinguish historical applicability and treat retrieved text as data. A configurable 6,500-unit default budget reserves up to 1,024 completion tokens, including reasoning, and includes a 512-unit framing allowance. The remaining estimate counts half the escaped ASCII bytes, every non-ASCII UTF-8 byte and a query allowance. This estimate is independent of BGE token counts. Budget exclusions are whole chunks and the same ID mapping controls allowed citations.

The only hosted provider is Groq with Python SDK 1.7.0, `openai/gpt-oss-20b`, low reasoning and requested temperature zero. Calls are non-streaming, hide reasoning text and supply no tools. Strict JSON schema defines the three required response fields. The backend checks the finish reason, parses and validates the structured response, and compares ordered unique inline evidence IDs across the full answer with the structured list. Citations resolve via admitted objects and preserve their original document IDs, PDF hashes, URLs, scope, pages and spans. Sentence-level citation coverage and claim entailment require separate review. Stronger claim-level validation remains Phase 7 work.

Local safeguards cover empty evidence, known withheld branch transfer, the historical NSS conflict, certain quarantined handbook and Hindi questions, and explicitly requested current applicability. The B.Tech branch-transfer and NSS guards apply to recognized mixed B.Tech and Dual Degree scope. Unknown historical scope and calendar naming qualifications are carried into the answer. These guards use inspectable text and source checks plus the full registry, so coverage depends on the query formulation. The prompt and JSON boundary reduce role confusion. Robustness against arbitrary instruction-like evidence is unevaluated.

The sync HTTP route runs off the event loop. `answer_service()` wires the production dependencies, and tests can inject a retriever and generator through the service constructor. Groq configuration loads lazily. Network, authentication and model failures yield explicit dependency errors. Provider rate limits return 429 and forward a safe `Retry-After` value when available, timeouts return 504, and an invalid completion returns 502. Health and exact retrieval routes preserve their Phase 2 behaviour. [Execution record and source functions](phase3-answering.md)

## Phase 4 evaluation

The evaluation CLI is separate from serving. It validates pinned development and holdout JSONL manifests against the frozen PDF hashes and cleaned spans. The selected development split passes into a runner which verifies an expanded ranking against the original production prefix, measures both strict and collective evidence coverage, and optionally passes the original prefix into `AnswerService`. The answer trace records admitted and excluded chunks and preserves trusted citation metadata. A separate oracle uses preselected source anchors and keeps its results outside rank aggregates.

The evaluator checks production source against the configuration's Git checkpoint before opening runtime dependencies. The approved baseline hash identifies the reserved configuration. Paired reports require identical case IDs and expose both retrieval failures and their effect on measured denominators. The run records evaluation elapsed time, expanded retrieval, generation and the production end-to-end estimate separately.

The review contract validates the saved run, dataset and configuration before accepting judgments. It keeps submission, partial assessment, full assessment and unjudged items visible. Current semantic scores use independent human judgments. Final holdout access requires explicit selection and approved labels. [Source map and measured baseline](../eval/reports/phase4-baseline.md)

## Phase 5 lexical and hybrid retrieval

The shared Python service accepts `dense`, `lexical` and `hybrid` through the retrieval and answer APIs and CLIs. Existing callers default to exact dense search. Each mode searches one active snapshot and one chunking strategy. The common scope predicates cover document ID and type, programme, cohort, curriculum year, version and academic term. Hybrid resolves the active pointer once and runs both arms in one read-only repeatable-read transaction.

Migration 2 stores an English `tsvector` derived from the eligible chunk text and adds a GIN index. PostgreSQL maintains both on chunk writes. Snapshot membership controls which indexed rows are searchable. The lexical query parses bound text into individual English lexemes, quotes those lexemes and joins them with OR. Ranking uses `ts_rank` with normalization 0 and default D/C/B/A weights, with every occurrence carrying the default D weight. Lexical-only retrieval resolves a configuration's active snapshot using metadata and does no embedding inference.

Hybrid takes the first 20 results per arm by default and sums `1/(60 + rank)` once per arm and stable chunk ID. Ranks begin at one. Scores tie by ascending chunk ID. The response carries raw cosine and lexical scores where available, separate contributions, the fused score, ordered candidate IDs and configuration. Empty arms are valid, and arm errors fail the request. The answer path uses the existing whole-chunk admission, coverage guards and provider settings. [Implementation and measured development results](../eval/reports/phase5-retrieval.md)

## Later retrieval and answering

Independent review still needs to establish the golden labels and semantic baseline. BM25 is a future controlled comparison with `ts_rank` in lexical-only and hybrid modes. Reranking is a later experiment. [Roadmap and next action](PROJECT_STATE.md)
