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
