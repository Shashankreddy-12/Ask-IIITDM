# Ask-IIITDM dataset audit

Measured 2026-12-11 UTC using PyMuPDF 1.28.2. See the [source registry](../data/manifest.json) and [visual inspection notes](../data/inspection_notes.json).

Of 24 candidates, **24 valid PDFs** have **24 distinct SHA-256 hashes** and 581 pages after exact deduplication.

Across all local files, 581 pages yielded 1,140,310 characters. 493 pages were text-rich and 88 sparse. The sparse group includes 11 likely scans and 3 possible blanks. 10 pages remain OCR candidates after review.

Encrypted files: 0. Extraction errors: 0. Opening a file and counting characters do not establish reading order or accuracy.

## Categories

| Category | Candidates | Valid | Pages |
|---|---:|---:|---:|
| calendar | 3 | 3 | 3 |
| circular | 6 | 6 | 16 |
| curriculum | 11 | 11 | 468 |
| faq | 1 | 1 | 12 |
| handbook | 1 | 1 | 21 |
| ordinance | 2 | 2 | 61 |

## Document results

| Document ID | Pages | Characters | Rich | Sparse | Scan | Blank | Recommended action |
|---|---:|---:|---:|---:|---:|---:|---|
| bt-cse-2020 | 44 | 92,596 | 44 | 0 | 0 | 0 | text_ready |
| bt-cse-2025 | 37 | 71,653 | 24 | 13 | 0 | 0 | manual_review |
| bt-cse-ai-2020 | 49 | 102,630 | 48 | 1 | 0 | 1 | text_ready |
| bt-cse-ai-2025 | 38 | 75,253 | 25 | 13 | 0 | 0 | manual_review |
| bt-ece-2020 | 43 | 88,975 | 43 | 0 | 0 | 0 | text_ready |
| bt-me-2020 | 44 | 84,918 | 44 | 0 | 0 | 0 | text_ready |
| bt-me-2025 | 40 | 78,309 | 33 | 7 | 0 | 0 | manual_review |
| bt-sm-2020 | 48 | 93,483 | 47 | 1 | 0 | 1 | text_ready |
| bt-sm-2025 | 44 | 89,855 | 37 | 7 | 0 | 0 | manual_review |
| bt-de-2025 | 39 | 87,131 | 33 | 6 | 0 | 0 | manual_review |
| bt-ep-2025 | 42 | 80,179 | 34 | 8 | 0 | 1 | manual_review |
| btech-ordinance | 30 | 67,785 | 25 | 5 | 0 | 0 | manual_review |
| dd-ordinance | 31 | 75,900 | 27 | 4 | 0 | 0 | manual_review |
| attendance-jul-nov-2026 | 1 | 0 | 0 | 1 | 1 | 0 | ocr_required |
| attendance-jan-may-2026 | 7 | 2,537 | 3 | 4 | 1 | 0 | ocr_required |
| grading-jan-may-2026 | 1 | 0 | 0 | 1 | 1 | 0 | ocr_required |
| academic-misconduct | 4 | 0 | 0 | 4 | 4 | 0 | ocr_required |
| grading-jul-nov-2025 | 1 | 0 | 0 | 1 | 1 | 0 | ocr_required |
| registration-jul-nov-2025 | 2 | 0 | 0 | 2 | 2 | 0 | ocr_required |
| calendar-jul-nov-2026-new | 1 | 2,963 | 1 | 0 | 0 | 0 | manual_review |
| calendar-jul-nov-2026-other | 1 | 3,319 | 1 | 0 | 0 | 0 | manual_review |
| calendar-jan-may-2026 | 1 | 3,088 | 1 | 0 | 0 | 0 | manual_review |
| freshers-handbook-2024 | 21 | 8,874 | 11 | 10 | 1 | 0 | manual_review |
| faq-2025 | 12 | 30,862 | 12 | 0 | 0 | 0 | text_ready |

## Duplicate and download findings

No identical local PDF hashes. Different versions can still share text or pages.

Latest run failures: 0. Earlier failed attempts recorded in local run history: 1.
- calendar-jan-may-2026 — HTTP 404 (failed).

See the [build log](build-log.md) for URL corrections and source evidence.

## Heuristics and review

Rich pages have at least 200 characters after trimming outer whitespace. Shorter pages are sparse. A likely scan has at most 50 characters and one image covering at least 60% of the page. Blank candidates have no extracted text, images, drawings or annotations. These tests can flag photos and miss fragmented images. PDF page numbers start at one.

### Visual findings and metadata caveats

- **bt-cse-2025** — Pages 7, 8 and 13 contain visible course or reference text with little or no usable text layer.
- **bt-cse-ai-2025** — Page 13 shows references despite zero extracted text. Inspect sparse course tables for missing text.
- **bt-me-2025** — Page 13 shows references despite zero extracted text. Inspect sparse course tables for missing text.
- **bt-sm-2025** — Page 13 shows references despite zero extracted text. Inspect sparse course tables for missing text.
- **bt-de-2025** — Page 13 shows references despite zero extracted text. Inspect sparse course tables for missing text.
- **bt-ep-2025** — Page 13 shows references despite zero extracted text. Inspect sparse course tables for missing text.
- **btech-ordinance** — Hindi extraction contains garbled glyphs. Check language fidelity and use PDF page numbers because printed pagination differs.
- **btech-ordinance** — English title on PDF p. 15. Applicable regulation year and supersession unconfirmed.
- **dd-ordinance** — Hindi extraction contains garbled glyphs. Check language fidelity and use PDF page numbers because printed pagination differs.
- **dd-ordinance** — English title on PDF p. 15. Applicable regulation year and supersession unconfirmed.
- **calendar-jul-nov-2026-new** — Calendar grid loses date-to-event alignment in plain text. Verify visually before use.
- **calendar-jul-nov-2026-new** — PDF p. 1 says Aug-Dec 2026. The candidate label and URL say Jul-Nov 2026. Retain the stable ID and confirm term naming before use.
- **calendar-jul-nov-2026-other** — Calendar grid loses date-to-event alignment in plain text. Verify visually before use.
- **calendar-jul-nov-2026-other** — PDF p. 1 says Aug-Dec 2026. The candidate label and URL say Jul-Nov 2026. Retain the stable ID and confirm term naming before use.
- **calendar-jan-may-2026** — Calendar grid loses date-to-event alignment in plain text. Verify visually before use.
- **freshers-handbook-2024** — Page 20 is a campus photograph. Inspect illustrated layouts and reading order.
- **faq-2025** — PDF p. 1 states B.Tech 2025 curriculum. The institute navigation labels the link from 2025 batch. Broader applicability is unconfirmed.

## Next steps

1. Prioritize the following PDF pages for OCR review. No OCR was run.

   - attendance-jul-nov-2026 — 1
   - attendance-jan-may-2026 — 1
   - grading-jan-may-2026 — 1
   - academic-misconduct — 1, 2, 3, 4
   - grading-jul-nov-2025 — 1
   - registration-jul-nov-2025 — 1, 2

2. Check sparse course pages, mixed scripts and calendar layouts against their renderings.
3. Resolve term and version conflicts before treating any historical policy as current. Text-ready describes extraction potential only. Verify permissions before redistribution.
