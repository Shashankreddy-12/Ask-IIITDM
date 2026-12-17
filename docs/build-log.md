# Build log

## 2026-12-11 · Phase 0B

The working tree initially contained only Git metadata on `main`. Created the repository layout, root virtual environment, local configuration, Compose database, API probes, SQL checks and tests. No commit was created.

### Environment

- Windows PowerShell, Python 3.10.11, Git 2.52.0.windows.1.
- Docker Engine 29.9.2 and Docker Compose v5.6.1. Docker Desktop was initially stopped and was started for verification.
- Node.js v24.21.0 and npm 12.2.0 were present. No frontend packages were installed.
- The sandbox could not resolve PyPI or reach the Docker engine and host database. Package installation and live service checks succeeded with host access.

### Observed verification

| Check | Result |
| --- | --- |
| Dependency installation and `pip check` | Six direct requirements pinned in [requirements.txt](../apps/api/requirements.txt). No broken requirements. |
| Compose configuration and startup | Configuration valid, database healthy and bound to `127.0.0.1:5432`. |
| `pg_isready` | Accepting connections. |
| `SELECT version()` | PostgreSQL 16.16 (Debian 16.16-1.pgdg13+1), x86_64, 64-bit. |
| Extension catalog | pgvector 1.0.0 installed. |
| Euclidean distance from [1, 2, 3] to [4, 6, 3] | 5. |
| Settings resolution | A host Python check changed working directory to `apps/api` and reached the database using the root settings file. |
| Live HTTP on `127.0.0.1:8000` | `GET /health` returned 200 with `{"status":"ok"}`. `GET /ready` returned 200 with `{"status":"ready"}`. |
| Isolated unavailable database check | A separate in-process HTTPX check pointed psycopg at an unavailable loopback port. Health remained 200 and readiness returned 503 with `{"status":"not_ready"}`. No live configuration was changed. |
| `.\.venv\Scripts\python.exe -m pytest -q` | Five tests passed. Covered independent health, ready success, missing extension, sanitized connection failure and cleanup on query failure. |

The initial test client raised an HTTPX deprecation warning. The final tests use HTTPX's ASGI transport directly. One upstream FastAPI warning remains for the deprecated `opentelemetry._logs` import. No warnings were suppressed.

[Setup and verification commands](../README.md) reproduce these checks for a fresh checkout. Versions above reflect this run. No documents were processed and no model quality metrics were measured.

## 2026-12-11 · Phase 0C

All five Phase 0B tests passed before changes. Installed PyMuPDF 1.28.2 and requests 2.34.2 in the existing virtual environment with no changes to the six prior pins. The sandbox could not resolve PyPI. Installation and official website requests succeeded with host access. `pip check` found no broken requirements.

### Collection and correction

The initial 24-candidate run saved 23 documents. Candidate 22 returned HTTP 404 at `https://old.iiitdm.ac.in/img/academics/Academic_Calendar/Academic_Calender-JanMay2026-Final.pdf`. The web reader could not open the [official calendar listing](https://www.iiitdm.ac.in/students/existing-students/academic-calendar), so the listing was checked directly over HTTPS. Its link uses a different path and spelling. Only the HTTPS form of the published path was fetched, [Academic_Calendar-JanMay2026-Final.pdf](https://old.iiitdm.ac.in/img/academics/Academic_Calendar-JanMay2026-Final.pdf). It returned 200 and the heading confirms Jan-May 2026 for all UG, DD and PG batches. The corrected run downloaded one file and skipped 23. Two subsequent no-refresh runs each skipped all 24. Local history retains the failed URL and the successful replacement.

Cross-checked the [programme listing](https://www.iiitdm.ac.in/academics/study-at-iiitdm), [curriculum information](https://www.iiitdm.ac.in/students/existing-students/curriculum-info) and [e-notice board](https://iiitdm.ac.in/students/existing-students/e-notice-board) against titles and representative PDF content. The 2020 CSE-AI cover says specialization and the 2025 cover says major. Preserved that distinction. The academic misconduct circular carries a Jan-May 2026 reference. Both grading notices refer to a revision from Jul-Nov 2025. Printed issue dates are recorded in notes without guessing publication or exact effective dates.

The two odd-semester calendar filenames indicate Jul-Nov 2026 but their printed headings say Aug-Dec 2026. Retained the existing IDs, used the printed term, separated the UG/DD 2026 cohort from the other batches and flagged the discrepancy. Ordinance versions remain uncertain. The FAQ heading establishes B.Tech 2025 curriculum scope, without establishing applicability to all later cohorts.

### Quality and regression checks

Reviewed rendered pages from curricula, ordinances, all six circulars, calendars and the handbook. Poppler reported missing display fonts for Symbol and ArialUnicode on some previews. The English ordinance heading was readable, while Hindi extraction showed garbled glyphs. Calendar grids lose alignment. Page 13 of each 2025 curriculum contains visible references despite yielding no text. A full-page photograph in the handbook triggered a scan flag. Hash-bound observations keep that photograph out of the OCR queue.

The [audit](dataset-audit.md) found 24 distinct valid PDFs, 581 pages, 493 rich and 88 sparse pages, 11 likely scans, 3 possible blanks, 10 OCR candidates after review and no extraction exceptions. No OCR was run. These are extraction diagnostics, not a validation of every page's content.

The full offline suite passed 41 tests with the existing upstream OpenTelemetry deprecation warning. Live health and readiness returned HTTP 200. The database still reported PostgreSQL 16.16, pgvector 1.0.0 and distance 5. No schema or API changes were made.

## Phase 1 · Document preprocessing and chunking

The 41 baseline tests passed before editing. Added pdfplumber, pytesseract, Pillow and tokenizers to the existing environment. The Windows machine-wide Tesseract installer reported that the operation was canceled, and WinGet offered no user-scope installer. A project-local conda-forge Tesseract 5.5.5 installation provided English and Hindi. The BGE tokenizer definition is vendored at BAAI revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` and verified on load.

The first five-document pilot exposed a continued curriculum table that needed its preceding semester context. It also surfaced OCR errors in form codes, ordinals and a course code. Visually checked corrections require matching PDF and OCR hashes. Calendar parsing pairs a date and event inside the same month columns and compares the computed weekday to the grid. In the January-May 2026 calendar, two E-Summit labels overprint weekend markers. Their reviewed dates are bound to that PDF hash.

Targeted OCR recovered text from the fragmented images on the sparse 2025 curriculum pages. Several course and reference grids still need cell-by-cell checking. The misconduct scan illustrates the same failure on a critical policy. Its verified opening passage can be chunked, while the definitions, procedure and sanction grids retain their review warnings. The two ordinances have unresolved Hindi text and use a different source scope from the 2025 FAQ. See [the preprocessing report](preprocessing-report.md) for exact execution results and the release verdict.

Live regression checks after starting Docker Desktop returned HTTP 200 on both endpoints, PostgreSQL 16.16, pgvector 1.0.0 and Euclidean distance 5.

The final two runs took 332.67 and 271.20 seconds with the OCR cache. All four JSONL hashes matched. The suite passed 62 tests with the pre-existing upstream warning, and the measured corpus contained 486 usable pages. Phase 1 remains incomplete pending review of the critical misconduct tables.

## Phase 1.1 · Targeted preprocessing correction

Re-rendered academic misconduct pp. 1–4 and checked the definitions, procedure and sanctions by cell. The existing PDF hash review registry now contains the verified cells and their page regions. A reviewed chunk keeps cross-page sanction 5 together, including both original pages and the governing p. 4 proviso. The same proviso accompanies sanctions 3 and 4. The raw OCR evidence is retained for comparison.

Reviewed both ordinance grade grids, including the wrapped Dual Degree W cell. Investigated all 87 prior review entries, the 39 distinct texts among the 191 short structured chunks and the five withheld syllabus rows. The short-chunk changes focus on recurring branding and heading context. The long-row correction uses the recovered course and contents labels while keeping source offsets. The three English ordinance pages detailed in the preprocessing report continue to gate the overall Phase 1 verdict.

The test suite passed 69 tests with the existing upstream deprecation warning, and pip check passed. The unchanged Phase 0B service returned HTTP 200 from both probes, PostgreSQL 16.16, pgvector 1.0.0 and vector distance 5.

The two full corrective runs took 348.04 s and 298.31 s and produced byte-identical page and chunk files. Both strategies cover 489 pages and all 24 documents. The 885 fixed and 1,402 structured chunks had no empty content, duplicate IDs or token-limit violations. The original PDFs match their audited hashes. The release verdict remains incomplete pending the identified English ordinance checks.

## Phase 1.2 · Targeted ordinance correction

Reviewed original B.Tech physical pp. 20–22 and 27–28 and Dual Degree pp. 27–29. Cropped the R.5.1 table and both fractions at high resolution. Added hash-bound regions for B.Tech registration, the programme-specific repetition rules, GPA/CGPA, and extracurricular attendance. Atomic reviewed units preserve the adjoining pages for R.7.1, both R.26.5 continuations, and Dual Degree R.23.1. The three targeted pages add usable material. The B.Tech branch-transfer regions remain withheld because the conversion cross-reference and timing are unresolved. The B.Tech NSS makeup wording retains both statements and carries an explicit clarification warning.

The complete test suite passed 73 tests and pip check passed. The live API and PostgreSQL/pgvector checks matched the previous baseline. Phase 0C source hashes and all page identities matched. This correction retained every other held page and did not expand the scope to curriculum, Hindi or handbook review.

The two full runs took 326.46 s and 305.92 s with the OCR cache. Extracted, cleaned, fixed and structured JSONL hashes matched across the two runs and on disk. Both strategies cover 492 physical pages from 24 PDFs. The fixed strategy produced 905 chunks and the structured strategy produced 1,417 chunks, with zero empty chunks, duplicate IDs or model-limit violations. Phase 1 remains incomplete because the source leaves the B.Tech branch-transfer eligibility scope and timing unresolved.

## 2026-12-13 · Phase 1 limited development freeze

Approved Phase 1 for limited development use. The original acceptance score is 14/15 and unrestricted release readiness remains incomplete. Froze the existing corpus of 24 PDFs, 581 physical pages, 492 usable pages, 905 fixed chunks and 1,417 structured chunks. The offline regression suite passed 73 tests with the existing upstream deprecation warning.

Recorded the source references and safe answering behaviour in the [coverage limitations registry](../data/coverage_limitations.json). The [frozen baseline](../data/preprocessing_baseline.json) records the configuration, tokenizer, input and output hashes. Git attributes preserve the exact hashed bytes of the tokenizer and tracked inputs across checkouts. This freeze is a documentation and repository change. The existing preprocessing outputs are the frozen artifacts.

## 2026-12-13 · Phase 2 review candidate

The clean starting checkout was `55296b9`, with the frozen implementation at `7ec56ee`. Phase 1 hashes and 73 pre-existing tests passed before editing. The first dense ingestion published all 2,322 vectors in 287.23 seconds. The immediate repeat reused all vectors in 13.59 seconds. PostgreSQL 16.16 with pgvector 1.0.0 returned the same top-ten orders as independent cosine calculations over both strategies. The isolated suite passed 109 tests with three opt-in checks skipped. The complete run passed 112 tests with live PostgreSQL and cached BGE enabled.

The paired diagnostic measured Hit@10 of 16/17 fixed and 13/17 structured. The source-checked labels remain provisional. See the [execution report](phase2-retrieval.md) and [benchmark](../eval/reports/phase2-baseline.md) for coverage limits, per-question results and evidence. Phase review and the final checkpoint remain pending.

## 2026-12-14 · Phase 2 checkpoint verification

Verified all 34 frozen hashes, the unchanged Phase 1 tracked paths, and a clean dependency check. The isolated suite passed 109 tests with three opt-in skips. With live PostgreSQL and the cached BGE model enabled, all 112 tests passed. PostgreSQL 16.16 and pgvector 1.0.0 were healthy on the existing Compose volume.

The repeat ingestion took 42.51 seconds, reused all 2,322 embeddings, and preserved the publication timestamp and counts of 905 fixed and 1,417 structured members. A structured FAQ query returned identical evidence and limitations through the CLI and live loopback HTTP API. After source review, the mentor recommended continued development and the developer approved the Phase 2 Git checkpoint for that scope. [Final verification record](phase2-retrieval.md#checkpoint-verification--2026-12-14)

## 2026-12-14 · Phase 3 baseline answering review candidate

Confirmed clean starting commit `d6a4efc`, all 34 frozen hashes, 2,322 active 384-dimensional vectors, and 112 starting tests with live dependencies. Added a shared answer service with whole-chunk context budgeting, prompted strict output, registry guards and backend citation resolution. The Groq console verified the Free plan and the GPT-OSS 20B quotas before the live checks.

The first live completion supplied a citation ID without the required inline reference. Validation rejected it. The system prompt and schema descriptions now show the reference format, and the diagnostic runner captures retrieval, admission, generation and validation outcomes separately. The original Phase 2 corpus and diagnostic remain frozen. [Phase 3 execution and acceptance evidence](phase3-answering.md)

The original isolated and local-integration suites passed 161 and 164 tests, respectively. The separate hosted test and the live CLI and HTTP registration smokes passed. The paced Free-plan run completed 20 questions and two oracle cases in 19 hosted requests with 42,661 reported tokens. Both oracle cases answered, including the Compiler Design case missed by standard retrieval. Four answerable cases lost labeled evidence under the context budget. [Measured diagnostic](../eval/reports/phase3-baseline.md)

## 2026-12-15 · Phase 3 targeted review and checkpoint verification

Mixed B.Tech and Dual Degree questions now preserve the B.Tech branch-transfer and NSS safeguards. All four regressions and both Dual Degree-only controls passed. The offline GPT-OSS tokenizer replay improved admission from 14/20 to 18/20 labeled units on the answerable cases under the original 6,500-unit cap. The production estimator, original diagnostic and reported failures remain intact.

The final isolated run passed 166 tests and the local integration run passed 169. All 34 frozen hashes matched. The active dataset still has 2,322 384-dimensional vectors, and the dependency check passed. Both local mixed-scope smokes returned their intended decisions with zero hosted requests. After reconfirming the Free plan, two separate one-request API smokes returned cited answers to the registration question. The captured follow-up date was confirmed offline. This was a post-correction smoke rather than a new diagnostic run. The mentor approves continued development subject to verification. Developer checkpoint approval remains pending, and Phase 4 implementation has not started. [Final verification](phase3-answering.md#final-checkpoint-verification--2026-12-15)

## 2026-12-16 · Phase 3 checkpoint approval

The developer approved the verified Phase 3 checkpoint and its explicit 25-file staging list. Phase 4 implementation awaits separate authorization. [Project state](PROJECT_STATE.md)

## 2026-12-16 · Phase 4 evaluation candidate

Started from clean Phase 3 checkpoint `0978ede8c814a9617dd76eb209b0d7016bdc1c30`. All 34 frozen hashes matched. Added 50 provisional source-anchored questions, versioned split and run manifests, and a CLI for stage-specific metrics and independent human review. Measured 30 development cases and two offline oracle contexts. Strict Hit@5 was 21/25, MRR@10 was 0.5963, and the unchanged context budget admitted 17 of 30 expected units. The four original budget losses and Compiler Design miss reproduced. The holdout remains reserved. [Evaluation report](../eval/reports/phase4-baseline.md)

## 2026-12-17 · Phase 4 baseline verified

The offline replay reproduced the rankings and admission decisions across all 32 cases. The paced Groq Free-plan run completed all 30 development and two oracle outcomes with 28 provider requests and 62,763 reported tokens. All 17 citation identities verified. There were zero provider errors, validation failures and blocked cases. Phase 4 remains an uncommitted review candidate pending independent label and semantic review. The isolated suite passed 179 tests and the local integration suite passed 182. [Final evidence](../eval/reports/phase4-baseline.md)

## 2026-12-17 · Phase 4 final review corrections

Verified production sources against the pinned checkpoint inside the evaluator. The corrected paired development replay measured all 30 regular cases on both sides, with zero retrieval failures and zero Hit@5 delta across 25 eligible pairs. Preserved the original hosted trace in the ignored local archive, generated 30 label and 32 answer review rows, and bound review inputs to the saved trace and configuration. The final suites passed 189 isolated and 192 local integration tests. All 34 frozen hashes, dependency and whitespace checks passed. [Correction details and remaining review](../eval/reports/phase4-baseline.md#final-review-corrections--2026-12-17)

## Phase 4 checkpoint approval

The developer approved the corrected Phase 4 engineering checkpoint and its explicit 20-file staging list for continued development. The 50 labels remain provisional, semantic quality remains unscored, and the holdout remains unevaluated. [Project state](PROJECT_STATE.md)
