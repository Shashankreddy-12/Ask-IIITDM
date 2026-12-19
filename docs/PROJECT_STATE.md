# Ask-IIITDM project state

**Snapshot · Phase 6 is the latest approved engineering checkpoint. Independent semantic review remains open.**

Phase 0A–0C are complete. Phase 1 is frozen at `7ec56ee` and approved for limited development use with **14 of 15 original acceptance criteria passed**. Unrestricted release readiness remains incomplete.

Phase 2 implementation, source review and final verification are complete. The mentor recommended continued development, and the developer approved the Phase 2 Git checkpoint for that scope. The evidence limitations below still apply. [Final verification and acceptance evidence](phase2-retrieval.md)

The developer approved the corrected Phase 4 engineering checkpoint for continued development. Phase 4 uses the approved Phase 3 production baseline at `0978ede8c814a9617dd76eb209b0d7016bdc1c30`, built on Phase 2. The 50 labels remain provisional, semantic quality for the 32 captured responses remains unscored, and the holdout remains unevaluated. [Phase 3 verification](phase3-answering.md) · [Phase 4 verification](../eval/reports/phase4-baseline.md#final-review-corrections--2026-12-17)

The developer recorded mentor and developer approval of the Phase 5 engineering checkpoint for continued development into Phase 6. Phase 5 adds opt-in PostgreSQL full-text retrieval and reciprocal rank fusion to the shared service. Exact dense retrieval remains the production default. The checkpoint rerun reproduced all original Phase 5 rankings and the primary comparison. Hybrid tied dense at Hit@5 (21/25), reached 23/25 at Hit@10 versus 22/25 for dense, and admitted 18/30 expected units versus 17/30. [Phase 5 execution report](../eval/reports/phase5-retrieval.md) · [Checkpoint verification](../eval/reports/phase5-checkpoint-verification.md)

Phase 5.1 is a separate offline BM25 experiment. All three Phase 5 controls reproduced. Dense + BM25 reached 23/25 at Hit@5 and admitted 22/30 expected units, compared with 21/25 and 18/30 for dense + `ts_rank`. Hit@10 remained 23/25. The Compiler Design row entered BM25's candidate pool and missed the fused prefix. The Reinforcement Learning row missed candidate generation. Results remain provisional pending review, and dense remains the production default. [Phase 5.1 execution report](../eval/reports/phase5.1-bm25.md)

BM25 was investigated because the full `ts_rank` questions placed the pinned Compiler Design and Reinforcement Learning rows at 99 and 360, while code-only inputs found them at 1 and 2. BM25 improved the full-query ranks to 18 and 58, leaving the Reinforcement Learning row outside the 20-candidate pool. The separate exact-identifier diagnostic added that row and raised dense + BM25 union coverage from 29/30 to 30/30 units. Compiler Design was already in the union and ranked 29th in the original BM25 fusion. BM25 and exact-identifier augmentation remain offline experiments. Exact augmentation measured candidate coverage only. [BM25 identifier diagnostics](../eval/reports/phase5.1-bm25.md#identifier-diagnostics) · [Exact-identifier results](../eval/reports/phase5-exact-identifiers.md)

Phase 6A evaluated a pinned local MiniLM cross-encoder on the full archived dense, `ts_rank` hybrid, BM25 hybrid, and identifier-augmented pools. It reproduced the original rankings and context outcomes before reranking. Dense context admission went from 17/30 to 22/30 and `ts_rank` hybrid from 18/30 to 22/30. Both BM25 pools held at 22/30. Hit@5 fell for all four inputs. The 6,500-unit context budget and dense production default remain in use. [Phase 6A report](../eval/reports/phase6a-reranking.md)

Phase 6A.1 compared the original orders and archived MiniLM run with a pinned BGE reranker on the same 30 development cases and four full candidate pools. BGE improved Hit@5 and MRR@10 in all four pools. With identifier augmentation it retrieved 30/30 units in the top five and admitted 22/30. Both pinned course rows moved to rank 3 and were excluded by the context budget. Dense BGE admitted 23/30, the largest admission count in the comparison. On the matched RTX 4050 FP32 benchmark, median shared reranking was 719 ms for BGE and 395 ms for MiniLM. These are provisional offline results. Dense remains the production default. [Phase 6A.1 report](../eval/reports/phase6a.1-cross-encoder-comparison.md)

Phase 6B.1 replayed the eight original and BGE orders with the existing 6,500-unit cap. The pinned Phase 3 GPT-OSS tokenizer estimate admitted all chunks in the existing top-five slices. Admission rose by 4–9 units per configuration, including 22→30/30 for BGE with exact identifiers. Both course rows reached context. DN03 gained the July–November notice while the January–May notice still ranked first. Full prompts cost more on a common local estimate, and hosted accounting and answer quality remain unverified. The production estimator remains in use. [Phase 6B.1 report](../eval/reports/phase6b.1-context-admission.md)

Final Phase 6 verification checked the original Phase 4 references, all 34 frozen hashes, 2,322 cached vectors, 480 Phase 6 order/context rows and 2,304 Phase 6B.1 budget trials. The new Phase 6B.1 replay matched both saved captures byte for byte. Checks passed with 241 isolated tests, 249 local integration tests and 12 focused CUDA/tokenizer tests. Dense and the original heuristic remain the production defaults. [Engineering checkpoint verification](../eval/reports/phase6-checkpoint-verification.md)

The developer recorded mentor approval of the Phase 6 engineering checkpoint and authorized the checkpoint commit on 2026-12-19. The rerankers and tokenizer estimate remain offline experiments. Independent semantic judgments, label approval, and personal exercises and teach-back remain open. [Engineering journal](ENGINEERING_JOURNAL.md#phase-6-checkpoint-verification--2026-12-19)

**How to read this document.** *Verified* describes behaviour in source, Git, or local artifact checks. *Reported* describes a recorded execution under its original conditions. *Planned* describes future scope. Unknown applicability, design choices, and evidence gaps are called out explicitly.

## 1. Project overview

Ask-IIITDM is a citation-first retrieval-augmented generation (RAG) project for IIITDM Kancheepuram. Students, applicants, and staff may need to reconcile curricula, ordinances, circulars, calendars, and FAQs across programmes and cohorts. The project aims to make that evidence easier to find and let a reader verify a claim against its document and physical page. It is also a portfolio project for learning and demonstrating GenAI and backend engineering.

- **Core objectives.** Use official public institutional sources, preserve provenance and policy scope, keep document structure intact, and distinguish supported answers from incomplete or conflicting evidence.
- **Mandatory product scope.** Repeatable collection and ingestion, structure-aware chunking, vector and PostgreSQL full-text retrieval, rank fusion, reranking, version-aware answers, citations, abstention, custom evaluation, and reproducible deployment with operational controls.
- **Optional product scope.** Multilingual answers, feedback, source-change notifications, richer evidence previews, and tool calling. The specification treats OCR as corpus-dependent. Targeted OCR is implemented because this corpus includes scans. The roadmap schedules a frontend, with richer UI features optional.
- **Timeline and constraints.** Phase 0 setup and collection were checkpointed on 2026-12-11. Phase 1 was frozen and checkpointed on 2026-12-13. Later phases follow the roadmap below. The repository records no committed delivery dates for them. [Product specification](project-spec.md)
- **Developer learning workflow.** Trace the shared service from entry point to dependencies, reproduce the relevant checks, then try a small independent change and explain its trade-offs in teach-back. Record attempted work, demonstrated behaviour and review corrections before requesting checkpoint approval. [Engineering journal](ENGINEERING_JOURNAL.md)

## 2. Current architecture

**Verified implementation.** Offline tools produce the frozen corpus. The Phase 2 CLI validates the freeze, reuses compatible vectors or embeds new chunks locally, then publishes a complete PostgreSQL snapshot. The Python service, CLI and FastAPI `POST /retrieve` search one explicitly selected chunking strategy and return ranked evidence, source scope and coverage warnings.

The Phase 3 Python service, CLI and `POST /answer` call the same retriever, admit whole chunks in rank order and apply registry-based guards before generation. Groq returns structured answer fields. The backend checks status and citation IDs and resolves source details from admitted records. Follow `AnswerService.answer` through `build_context`, `assess_coverage`, `GroqGenerator.generate`, `validate_completion` and `resolve_citations` to see where each decision is made. [Answer flow and source map](phase3-answering.md#important-source-functions)

```mermaid
flowchart LR
    M["Official HTTPS sources + manifest"] --> D["Download, validate, hash"]
    D --> P["Local PDFs"]
    P --> A["Document and page audit"]
    P --> X["Extract and clean"]
    A --> X
    R["Hash-bound review data"] --> X
    X --> C["Fixed and structured JSONL chunks"]
    C --> I["Validate freeze and ingest"]
    I --> DB["PostgreSQL + pgvector"]
    Q["Python, CLI or POST /retrieve"] --> R["Retrieval mode"]
    R --> E["Pinned BGE query embedding for dense and hybrid"]
    R --> XQ["PostgreSQL English text search for lexical and hybrid"]
    E --> DB
    XQ --> DB
    DB --> S["Ranked evidence and coverage warnings, with RRF in hybrid"]
    S --> B["Phase 3 budget and coverage guards"]
    B --> L["Groq GPT-OSS 20B when needed"]
    B --> O["Answer and resolved citations"]
    L --> O
```

The extractor combines native text, table geometry, targeted OCR and approved visual corrections. Quality gates apply to pages and individual segments. An eligible chunk carries a document identity and digest, one-based physical pages, half-open offsets into cleaned segments, warnings, and an exact tokenizer count. Retrieval returns the coverage registry with the evidence. Baseline answering uses it to qualify or withhold certain claims. [Architecture](architecture.md)

`GET /health` responds independently of PostgreSQL. `GET /ready` verifies connectivity and the `vector` extension and returns a generic 503 when either is unavailable. Both probes and retrieval operate without Groq configuration. Phase 5 adds the lexical index and fusion through one shared service. Phase 6 reranking and token-aware context admission remain offline experiments. The UI is planned.

The offline evaluation CLI lives under `scripts/evaluate.py` and `scripts/evaluation/`. It checks label anchors against the frozen corpus, queries the existing retriever at production k=5 and a checked k=10 prefix, saves the production context trace, and optionally invokes the existing generator. Source matches, citation identity and independent semantic judgments have separate denominators. The holdout requires explicit final access and independently approved labels. [Evaluation design](../eval/reports/phase4-baseline.md)

## 3. Technology stack

| Layer | Verified or recorded configuration |
|---|---|
| Workstation | Windows PowerShell, Intel Core **i5-13450HX** with 10 cores and 16 logical processors, **15.8 GiB RAM** reported by Windows, Python **3.10.11** in `.venv`, Git **2.52.0.windows.1** recorded during setup |
| API and settings | FastAPI **0.162.5**, Uvicorn **0.54.0**, pydantic-settings **2.15.0**, psycopg[binary] **3.3.10** |
| Database | Docker Compose with `pgvector/pgvector:pg16`. Smoke checks reported PostgreSQL **16.16**, pgvector **1.0.0**. The image tag can resolve to a different patch version on a later pull. |
| Dense retrieval | `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. CPU float32, checkpoint CLS pooling and L2 normalization, 384 dimensions, 512 model tokens, batch size 32 and four CPU threads on the verification host. Sentence Transformers **5.6.1**, Transformers **5.20.2**, PyTorch **2.9.1**, pgvector adapter **0.4.2**. |
| Baseline generation | Groq Python SDK **1.7.0**, `openai/gpt-oss-20b` on the hosted Free plan, low reasoning, requested temperature 0 and strict JSON schema. Retrieving five fixed chunks and admitting whole evidence under 6,500 estimated units is the default. The completion cap is 1,024 tokens. The Phase 4 account check recorded 10 requests/minute, 100/day, 8,000 tokens/minute and 200,000/day. Reconfirm before hosted runs. |
| Collection and PDF layout | requests **2.34.2**, PyMuPDF **1.28.2**, pdfplumber **0.11.10** |
| OCR and text budgets | Tesseract **5.5.5** with English and Hindi data on the recorded host, pytesseract **0.3.13**, Pillow **12.3.0**, tokenizers **0.23.3** |
| Tests | pytest **9.2.0**, HTTPX **0.29.0**. The isolated suite covers API, corpus and retrieval behaviour. Opt-in integration tests exercise the cached model and disposable PostgreSQL databases. |

The pinned dependency file and baseline record the precise package versions. Node.js and npm were detected during setup and the frontend directory contains only a placeholder. [Dependency pins](../apps/api/requirements.txt) · [Frozen baseline](../data/preprocessing_baseline.json)

## 4. Phase history

| Phase | Objective and verified deliverables | Reported evidence and checkpoint |
|---|---|---|
| **0A · Environment and Git** | Establish the workspace and reproducible setup. Git, the Windows workflow and virtual-environment setup are documented in [README](../README.md) and the first [build-log entry](build-log.md). | Complete. No separate Phase 0A commit or test run is recorded. Setup evidence appears alongside 0B. Earliest available commit is `1569622`. |
| **0B · Local backend** | Set up FastAPI, Docker Compose, PostgreSQL and pgvector. Implement independent liveness and database readiness checks. [API routes](../apps/api/app/main.py) · [Database check](../apps/api/app/db/readiness.py) · [Compose](../docker-compose.yml) | Complete. Five tests passed. Both live probes returned 200, an isolated database failure returned readiness 503, and the pgvector sample distance was 5. Included in `1569622`. |
| **0C · Official-source corpus** | Validate a typed source manifest, download official PDFs with digests, and audit document and page quality. [Manifest](../data/manifest.json) · [Downloader](../scripts/download_documents.py) · [Auditor](../scripts/audit_documents.py) | Complete. 24 distinct valid PDFs and 581 physical pages. The replacement of one broken calendar URL completed collection, and two subsequent runs skipped all 24 valid local files. 41 tests passed. Included in `1569622`. |
| **1 · Preprocessing and chunking** | Extract and clean source-backed text and tables, quarantine unreliable content, and produce fixed and structured chunks. [Preprocessing entry point](../scripts/preprocess_documents.py) · [Review registry](../data/preprocessing_reviews.json) | Approved for limited development. Initial run reported 486 usable pages and 62 tests. Phase 1.1 rebuilt misconduct tables and improved chunk boundaries, reaching 489 pages and 69 tests. Phase 1.2 recovered ordinance material, reaching 492 pages and 73 tests. The final repeat matched all four JSONL hashes. `7ec56ee` contains the freeze. |
| **2 · Embeddings and exact retrieval** | Pin the offline embedding configuration, validate and publish a complete corpus, search by exact cosine distance, and return verifiable evidence. [Execution report](phase2-retrieval.md) | Approved for continued development on 2026-12-14. The first ingestion took 287.23 s and the immediate repeat took 13.59 s with full reuse. Final verification passed all 112 tests with live dependencies enabled. |
| **3 · Baseline end-to-end RAG** | Reuse exact retrieval, build budgeted evidence and a versioned prompt, and validate hosted structured answers and backend-resolved citations. [Execution report](phase3-answering.md) | Mentor approved continued development subject to final verification. The final isolated run passed 166 tests, and the local integration run passed 169. The original hosted diagnostic completed 20 regular and two oracle cases. The developer approved the checkpoint on 2026-12-16. |
| **4 · Golden Dataset and RAG Evaluation** | Validate versioned evidence labels, isolate development and holdout, measure rank and admission, and support structured human assessment. [Baseline](../eval/reports/phase4-baseline.md) | Engineering approved for continued development. 50 provisional labels, 30 development and 20 holdout. Development Hit@5 was 21/25 and context hit was 13/25. The original hosted run completed 30 development cases and two oracles. Final verification passed 189 isolated tests and 192 with local integrations. Semantic quality is unscored and the holdout remains unevaluated. |
| **5 · Hybrid retrieval and Reciprocal Rank Fusion** | Add PostgreSQL English full-text retrieval and unweighted rank fusion behind explicit modes. [Execution report](../eval/reports/phase5-retrieval.md) | Mentor and developer approved continued development on 2026-12-18 after verification on provisional development labels. Dense rankings reproduced. [Checkpoint verification](../eval/reports/phase5-checkpoint-verification.md) |
| **6 · Reranking and context admission** | Compare MiniLM and BGE on archived candidate pools and compare two context estimates at the existing numerical cap. | Engineering verified and mentor approval recorded on 2026-12-19. Reranking and the tokenizer estimate remain offline. [Checkpoint verification](../eval/reports/phase6-checkpoint-verification.md) |

Git records `1569622` as `feat: initialize backend and auditable document collection pipeline` and `7ec56ee` as `feat: implement validated document preprocessing and chunking pipeline`. The Phase 1.1 and 1.2 labels refer to documented iterations within the latter commit. [Build log](build-log.md) · [Dataset audit](dataset-audit.md) · [Preprocessing report](preprocessing-report.md)

## 5. Current technical configuration

- **Corpus and tests.** 24 PDFs, 581 physical pages, 492 usable pages in either strategy, and 81 fully quarantined pages. The remaining eight pages are four margin-only exclusions, three blanks and one photograph. Two branch-transfer regions remain held on an otherwise usable page. The Phase 1 checkpoint recorded **73 passing tests**. The Phase 2 verification matched all 34 frozen artifact hashes and passed dependency and regression checks. [Execution record](phase2-retrieval.md#execution-record)
- **Collection and audit.** The downloader uses a 64 MiB file limit, up to five redirects and three attempts for retryable failures. The page audit marks text-rich pages at 200 characters or more and uses at most 50 characters with at least 60% largest-image coverage to flag likely scans. Visual exceptions qualify these heuristics.
- **Chunking.** Both strategies target 400 tokens. Fixed windows use 50 tokens of overlap. Structured chunks follow headings, paragraphs and table rows. Some intact rows can exceed the target while staying within the **512-token** model limit. Both strategies keep verified multi-page units together when all required pages and the configured budget permit. The frozen files contain **905 fixed** and **1,417 structured** chunks. The repeat verification reported zero empty chunks, duplicate IDs, or model-limit violations.
- **Tokenizer and embeddings.** Phase 1's vendored tokenizer and Phase 2's cached model share the pinned revision. Phase 2 checks untruncated runtime token IDs against the vendored tokenizer, including special tokens. Semantic settings identify compatible vectors. Batch size and thread count are recorded as runtime settings.
- **Database.** Compose preserves a named volume and binds PostgreSQL to loopback. The ignored root `.env` supplies Compose variables and `DATABASE_URL`. Readiness uses three-second connection and statement timeouts. The Phase 2 database path uses a three-second connection timeout and a 30-second statement timeout. The verified active configuration maps to 905 fixed and 1,417 structured members. [Configuration template](../.env.example) · [Schema and publication](architecture.md#phase-2-dense-retrieval)
- **Answer baseline identity.** Snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9`, embedding configuration `48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490` and system prompt SHA-256 `46d05df2cffb49cb70f4eef1d18136ea381753842a1c918c5dcb5a298f0d8284`. The production heuristic counts serialized UTF-8 and reserves 512 framing units, an extra question allowance and up to 1,024 completion tokens within the 6,500 default. Structured retrieval remains selectable. [Measured run](../eval/reports/phase3-baseline.md) · [Context builder](../apps/api/app/answering/context.py)
- **Evaluation dataset.** `1.0.0-provisional` stores 50 case IDs, splits, categories, questions and filters, answerability and expected behavior, required fact IDs, evidence units with alternative document/page/segment/span sets, source scope, coverage limitations and review metadata. Development reuses 20 diagnostic questions and adds 10 new ones. The 20 new holdout questions remain reserved. The development and holdout SHA-256 values are pinned in the manifest. [Dataset manifest](../eval/datasets/v1/manifest.json) · [Schema and validation](../scripts/evaluation/dataset.py)
- **Evaluation run identity.** The Phase 3 manifest pins the complete configuration at SHA-256 `68b4663667047b6878af2ebb4c8c3a33730a586ed9bb5c1e532a803027ef2354`, fixed production top-k 5 and rank-probe k=10. Baseline-critical live source files are checked against the production commit. Trace hashes identify the original captures independently. Raw runs and worksheets live under ignored `data/processed/`. The read-only hosted copy is `data/processed/evaluation-archive/phase4-v1-development-hosted.json`. [Run configuration](../eval/configs/phase3-baseline.json) · [Trace receipt](../eval/reports/phase4-reference.json)
- **Local artifacts.** `data/raw_pdfs/` holds the sources. `data/processed/` contains download report and history, `dataset_audit.json`, `page_audit.jsonl`, `extracted_pages.jsonl`, `cleaned_pages.jsonl`, `chunks_fixed.jsonl`, `chunks_structured.jsonl`, `preprocessing_report.json` and the OCR cache. The tracked baseline holds the authoritative per-document, input, tokenizer, and four output hashes. The manifest maps IDs to official URLs and recorded scope. [Baseline](../data/preprocessing_baseline.json) · [Source manifest](../data/manifest.json)

Common commands from the PowerShell repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m scripts.retrieval verify-corpus
.\.venv\Scripts\python.exe -m scripts.evaluate validate
.\.venv\Scripts\python.exe -m scripts.evaluate run --output data/processed/phase4-offline-rerun.json
.\.venv\Scripts\python.exe -m scripts.answer 'Can B.Tech and Dual Degree students change branches?' --json
.\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000
```

For the local integration suite, set `ASK_IIITDM_LIVE_DB=1`, `ASK_IIITDM_LIVE_MODEL=1` and `HF_HUB_OFFLINE=1` in the test shell. A hosted check additionally needs the ignored `GROQ_API_KEY` and fresh confirmation of the account's Free plan and quotas. For diagnostics, use a new `--output` path under `data/processed/` to retain the original runs. [Windows setup and operation](../README.md)

The historical corpus commands are `python -m scripts.download_documents`, `python -m scripts.audit_documents`, and `python -m scripts.preprocess_documents --strategy both --chunk-size 400 --overlap 50 --dpi 300` with the project interpreter. Use existing artifacts for the freeze. Reproducing into a separate workspace protects the baseline. `--reprocess` replaces matching existing output. [Operating instructions](../README.md)

## 6. Known limitations and unresolved issues

- **B.Tech branch transfer, pp. 20–21.** The p. 21 row refers to the p. 20 degree-conversion row. The inherited conditions and first-year versus first-semester timing remain unresolved. The branch-transfer regions are withheld from both strategies. Abstain from definitive eligibility or deadline claims.
- **B.Tech NSS makeup, pp. 27–28, R.26.5.** NSS appears in both printed makeup statements. The associated unit carries a warning. Preserve the conflict and avoid choosing a rate or substituting the Dual Degree rule.
- **Historical applicability.** The B.Tech and Dual Degree ordinances do not establish present applicability or supersession for a specific cohort. The two odd-semester calendar IDs and URLs retain Jul–Nov naming while the printed term says Aug–Dec 2026. The FAQ establishes B.Tech 2025 curriculum scope. Wider cohort applicability is unconfirmed.
- **Quarantined coverage.** 54 curriculum pages, 26 mixed-script ordinance pages, and one handbook page remain held. Syllabus, prerequisites, credits, reading lists, Hindi-to-English equivalence, and handbook club questions can lack complete evidence. A few short layout fragments and complex tables also require care. Do not fill gaps across versions or treat retrieved excerpts as exhaustive.
- **Retrieval quality.** Fixed leads on the small Phase 2 diagnostic with Hit@10 of **16/17** versus **13/17** for structured. Both strategies missed the `25CS3001` Compiler Design row in the top ten. The labels remain provisional and broader strategy superiority is unestablished. Preserve this miss for lexical and hybrid comparisons. [Diagnostic results](../eval/reports/phase2-baseline.md)
- **Baseline answer quality.** The provisional Phase 3 run retrieved a labeled unit on 15 of 17 answerable cases and admitted one on 11. S01 omitted the partner-institution subquestion despite a valid NPTEL citation. Compiler Design was answered only in the checked oracle case. Citations are checked across the answer as a whole. Claim grounding and multi-part completeness need separate review. Registry matching covers a narrow set of phrases and source scopes. With the same 6,500 cap, the offline GPT-OSS tokenizer replay went from 14/20 to 18/20 evidence units for the 17 answerable cases and from 14/21 to 19/21 across all 20 regular cases. The full cohort includes the L02 NSS conflict passage. The production heuristic remains in use. Answer quality and hosted quota performance for the alternative are unverified. [Measured diagnostic](../eval/reports/phase3-baseline.md) · [Cohort reconciliation](../eval/reports/phase6-checkpoint-verification.md#phase-3-tokenizer-figures-reconciled)
- **Phase 4 evidence and human review.** Strict and collective matching recovered the same units on this development run. Four expected units missed top five and nine more were lost at admission. Precision remains unscored without independent relevance judgments. Citation identity does not establish claim support. All label decisions and semantic output judgments need independent review. The cross-split leakage checks use lexical overlap, registered facts and source intervals, so human review must also check semantic and version-dependent overlap. [Evaluation results](../eval/reports/phase4-baseline.md) · [Reviewer worksheet](../eval/datasets/v1/review.md)
- **Phase 4 measured failures and denominators.** Thirty regular cases were measured, with 25 carrying expected units. Hit@5 was 21/25, Hit@10 was 22/25, MRR@10 was 0.5963, and 17 of 30 expected units reached context. The replay had zero retrieval failures. E01 Compiler Design, DN04 reinforcement learning and DN02 handbook dance club missed through rank 10. S04, E03, P01 and P03 lost evidence at admission. S01 omitted partner institutions and DN03 cited a Jan–May notice for a Jul–Nov question. Hosted status counts of 15 answered, 14 insufficient evidence and one conflict describe observed behavior. Formal answer-quality scores remain unscored. [Measured failures and oracle evidence](../eval/reports/phase4-baseline.md)
- **Phase 5 development limitations.** The full E01 Compiler Design and DN04 Reinforcement Learning questions still missed their pinned rows in the hybrid top ten. The DN02 handbook evidence reached the hybrid top five and was excluded by budget. S04 and E03 reached context while P01 and P03 remained budget losses. Phase 5 added no generation measurements. [Named cases and paired regressions](../eval/reports/phase5-retrieval.md#named-cases)
- **Phase 6 development limitations.** DN03 still presents the earlier academic term first alongside the newly admitted later notice. Additional FAQ evidence removed DN09's local historical-only abstention in five orders and opened the generation path without evaluating an answer. BGE clipped 260/933 query–chunk pairs. Zero strict anchors were newly hidden on this cohort. The tokenizer variant increased common estimated prompt cost in all eight orders and lowered admitted evidence per estimated unit. Hosted token accounting remains unverified. [Outstanding limitations](../eval/reports/phase6-checkpoint-verification.md#outstanding-limitations)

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
| 4 | Golden Dataset and RAG Evaluation. Engineering checkpoint approved. Independent label and answer review pending. |
| 5 | Engineering checkpoint approved. BM25 and exact-identifier diagnostics remain experimental. |
| 6A | Local cross-encoder reranking implemented for offline development evaluation. Mentor and developer review pending. |
| 6B.1 | Offline tokenizer-estimate comparison on fixed rankings at the existing budget. Mentor review pending. |
| 7 | After checkpoint approval, review answer quality, claim grounding, citation correctness and abstention. Calibrate hosted token estimates only with separate authorization. |
| 8 | Frontend and optional tool calling |
| 9 | Deployment, security and testing |
| 10 | Final evaluation, documentation and interview preparation |

## 9. Immediate next action

Prepare the Phase 7A packet for independent semantic review of the 32 archived responses. Independent review of all 50 provisional source labels remains pending. Use a new dataset version for label changes and keep judgments bound to the archived run, split and configuration. The holdout remains unevaluated and awaits independent label approval and explicit final access. [Phase 6 checkpoint](../eval/reports/phase6-checkpoint-verification.md) · [Phase 7 handoff](../eval/reports/phase6-checkpoint-verification.md#phase-7-handoff) · [Review workflow](../eval/datasets/v1/review.md)

### Phase 5 prerequisites · Hybrid retrieval and Reciprocal Rank Fusion

- Compare dense-only, lexical-only and hybrid retrieval on the same pinned evaluation labels and case IDs. Preserve the unchanged dense baseline and show each run's failures, measured denominators and paired deltas.
- Record dense and lexical candidate-pool sizes, fusion settings, and final retrieval k separately. Preserve programme, term, cohort, strategy and snapshot filtering.
- Retain Compiler Design `25CS3001`, CSE (AI) `25CS3005` and the other exact-term or budget failures as regressions. Hold context budgeting, the embedding checkpoint and the generation prompt fixed during the initial retrieval comparison.
- Keep holdout evaluation separate from tuning. Describe retrieval changes as provisional results until relevant labels and semantic quality claims receive independent approval. Later comparisons can vary reranking, context budget, chunking, embedding models, generation prompts or providers one factor at a time. [Evaluation baseline](../eval/reports/phase4-baseline.md)

The developer attempted the Phase 2 and Phase 3 coding exercises. Successful completion remains unverified. The Phase 3 teach-back was reviewed with corrections on dependency injection, structured JSON and deterministic local decisions. The Phase 4 conceptual exercises and teach-back were attempted and reviewed. The separate Phase 4 programming exercises remain open. Personal mastery remains partially demonstrated. [Engineering journal](ENGINEERING_JOURNAL.md)

The developer reported attempting the Phase 5 exercises. Independent completion remains unverified. Teach-back was attempted and reviewed, with corrections on BM25, absent RRF contributions, evidence-unit denominators, candidate coverage and production defaults. [Phase 5 personal ownership and review](ENGINEERING_JOURNAL.md#phase-5-checkpoint-verification--2026-12-18)

### Phase 6 handoff

Compare one cross-encoder with the original ranking on each pinned dense-only and hybrid candidate set. Include exact-identifier augmentation as an experimental input, record candidate coverage before reranking and compare final rank and context admission with the existing budget. Run context-budget experiments separately on fixed rankings. Preserve the Phase 4, 5 and 5.1 captures and the holdout gate. [Checkpoint handoff](../eval/reports/phase5-checkpoint-verification.md#phase-6-handoff)

## 10. Update procedure

1. After a phase, record the date, scope, Git reference, and current readiness. Separate what changed from proposed work.
2. Link measured results to an execution record. Add environment and input/configuration hashes where they affect reproducibility. Keep old measurements dated as baselines rather than editing their original scope.
3. Update limitations only with updated evidence. Preserve a short rationale for any lifted gate, design change or remaining uncertainty. Keep the tracked baseline and source registry aligned if the corpus is deliberately refreshed.
4. Add a journal entry using its phase template. Label clearly who decided, what was measured, and what is hypothetical. Leave personal exercises and teach-back unchecked until the developer reports completing them.
