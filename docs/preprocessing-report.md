# Phase 1 preprocessing report

**Freeze decision, 2026-12-13.** Phase 1 development readiness is approved for limited use. The original acceptance score is **14/15** and unrestricted release readiness remains incomplete. The frozen corpus contains **24 PDFs, 581 physical pages, 492 usable pages, 905 fixed chunks, and 1,417 structured chunks**. The offline suite passed **73 tests**. The B.Tech branch-transfer eligibility rule still requires Institute confirmation. Its reconstructed row and related clauses remain quarantined.

The [coverage limitations registry](../data/coverage_limitations.json) records source references and safe answering behaviour. The [frozen baseline](../data/preprocessing_baseline.json) pins the shared target of 400 tokens, the fixed-window overlap of 50 tokens, 300 DPI, the tokenizer revision and SHA-256, and the four output hashes. The Phase 1.1 and original Phase 1 sections below record historical baselines.

## Phase 1.2 targeted ordinance correction

| Original physical PDF pages | Verified result |
|---|---|
| B.Tech pp. 20–22 | Matched the four R.5.1 columns across the page break. The p. 20 row is Degree Conversion from B.Tech to Dual Degree. The p. 21 row is Branch Transfer and lists From COE, EDM and MDM, with the To groups EDM/MDM, COE/MDM and COE/EDM in corresponding order. Recorded the columns without expanding the eligibility shorthand. Released R.6.1–R.6.4 and R.7.1. The latter is one reviewed unit from pp. 21–22, including the 21–29-credit range, final-semester exception, written approval, deadline and R.8.1 reference. |
| B.Tech pp. 27–28 | Verified compulsory repeat for core U or W and optional repeat for elective U or W. Restored R.25.2 from the rendered fraction. Its numerator sums credit times grade point and its denominator sums credits, including courses graded U or W. The separately reported successful-course CGPA excludes them. Kept 85% attendance, the valid and unauthorized absence provisions, and both printed makeup-rate statements in one reviewed unit spanning pp. 27–28. |
| Dual Degree pp. 27–29 | Preserved the different R.24.1 wording on p. 28. Core W is compulsory to repeat, and the text permits repeating core U or elective W. Reconstructed the p. 28 GPA and CGPA from its own rendered formula. R.26.4–R.26.5 have a separate NSO/SSG unit covering pp. 28–29, including the 85% threshold and two-class makeup rate. Also rejoined the R.23.1 sentence from pp. 27–28 where it crosses onto the corrected page. |

The reviewed regions replace the entire native chunk input on B.Tech pp. 21 and 27 and Dual Degree p. 28. The extracted-page record retains the original native text for comparison. On neighbouring pages, the review replaces only the specific region, preventing retrieval of detached continuation lines. A source hash mismatch withholds the reviewed regions. Both strategies retain all contributing pages on cross-page units.

### Release limitations and affected question categories

- **Branch-transfer eligibility and deadlines.** On B.Tech p. 21, the R.5.1 Eligibility Criterion cell reads “Other criterion as above” immediately below the p. 20 Degree Conversion row. That is the identifiable antecedent. The text does not specify how the conversion-specific conditions apply to Branch Transfer or reconcile the table's end-of-first-year wording with R.5.2's end-of-first-semester consideration. Ask the Institute which of p. 20 criteria (i), (iii), (iv), and the reservation statement carry over, and which timing applies to each step. The reconstructed p. 21 row and R.5.2–R.5.6 remain ineligible. The p. 20 conversion chunk is labelled specifically for Degree Conversion.
- **B.Tech NSS makeup rate.** In the continuation of R.26.5 at the top of p. 28, the printed four-NSO-class statement names NCC/NSS, and the following two-class statement names NSO/NSS. The output preserves the two statements together and carries a warning. Institute clarification is needed before asserting a single rate for an NSS absence. The 85% threshold and the two programmes' separate rules retain their source scope.
- **Curriculum details, Hindi ordinance comparison, and handbook layout.** The remaining Phase 1.1 page holds are retained. They may affect course-specific credit or L/T/P questions, prerequisites, syllabus and reading-list questions, comparison with Hindi wording, and handbook club information. This pass did not repeat the broad inventory review. The applicability of the historical ordinances to a current cohort also remains unverified.

Future answer generation must respect the review gates, warnings, programme and document version, and cite every contributing page. Where the source points to an unresolved condition or gives overlapping wording, the evidence should be presented as incomplete or ambiguous.

### Phase 1.2 execution

Both strategies cover 24 documents and 492 usable physical pages, including 31 ordinance pages, 411 curriculum pages, 16 circular pages, three calendar pages, 12 FAQ pages and 19 handbook pages. All 581 physical pages reconcile to the audit. There are 81 fully quarantined pages, four margin-only exclusions, three blanks and one photograph. Two branch-transfer regions remain ineligible within the otherwise usable B.Tech p. 21. OCR yielded text on all 89 attempted pages.

| Strategy | Chunks | Min | Mean | Median | P95 | Max | Empty / duplicate IDs / over 512 |
|---|---:|---:|---:|---:|---:|---:|---|
| Fixed | 905 | 12 | 375.44 | 400 | 400 | 400 | 0 / 0 / 0 |
| Structured | 1,417 | 6 | 215.61 | 209 | 394 | 496 | 0 / 0 / 0 |

The suite passed 73 tests and retained the pre-existing FastAPI OpenTelemetry deprecation warning. All dependency checks passed. Both live API probes returned HTTP 200. PostgreSQL 16.16 with pgvector 1.0.0 returned distance 5. Independent validation recomputed each original PDF hash and each final token count, checked source slices and policy page ranges, and confirmed that the rest of the earlier quarantine inventory remains in place.

The two full runs took 326.46 s and 305.92 s with the existing OCR cache. All four JSONL outputs matched byte for byte across runs. The on-disk SHA-256 values matched the report records.

| Artifact | SHA-256 |
|---|---|
| extracted_pages.jsonl | `c981d26fbd02efb936a8080acc477aab124ce8373c744f12ad736e60a52019ec` |
| cleaned_pages.jsonl | `f5b9ca25c2813114d1cafdbd8137548d3c74723a918a2cf87e1ea2598f3bfe8c` |
| chunks_fixed.jsonl | `14762dc8260a0ed2312e70a469628726a1aa1a1c64879f8ec38496480fa8f975` |
| chunks_structured.jsonl | `ac0ceb9b755b9e0cd004b3c6396d11bf3335bb62d52f28564576f2cdced846d7` |

### Original Phase 1 acceptance after Phase 1.2

| Criterion | Result |
|---|---|
| Account for 24 PDFs and 581 physical pages | PASS |
| Address or explicitly quarantine known extraction defects | PASS |
| Process OCR candidates or document exclusions | PASS |
| Visually check critical policy and table samples | PASS |
| Produce usable output from both strategies | PASS |
| Validate eligible chunk sources | PASS |
| Zero empty chunks | PASS |
| Zero duplicate IDs within a strategy | PASS |
| Stay within the 512-token model limit | PASS |
| Reproduce outputs with unchanged settings | PASS |
| Pass the full automated suite | PASS |
| Preserve Phase 0B and 0C functionality | PASS |
| Meet usable corpus and document-category thresholds | PASS |
| Document and withhold unresolved critical policy claims | PASS |
| Resolve remaining critical problems for release | FAIL — B.Tech branch-transfer criteria and conflicting source wording require Institute confirmation |

## Phase 1.1 correction

The academic misconduct PDF was rendered and checked cell by cell on physical pages 1–4. The hash-bound review data contains five definitions, five procedure rows and six misconduct rows, plus the governing prose and discretion clause. Original OCR evidence remains local. Only the existing hash-checked opening and the visually checked regions qualify for chunks.

| PDF page and region | Before | After |
|---|---|---|
| p. 1, definitions and procedure row 1 | OCR interleaved labels, definitions and remarks. | The term and definition stay in distinct cells. The reporting step keeps the prescribed form, confiscated material and the remarks in their original columns. |
| p. 2, procedure rows 2–5 | The hearing and administrative remarks appeared out of row order. | Action, description and remarks are represented by row. The prose below the grid retains the condition for continuing the examination and the point at which the answer script may be evaluated. |
| p. 3, misconduct rows 3–4 | Whole-page OCR detached option labels and could cross into neighbouring columns. | Both options and their respective grade consequences stay with the correct misconduct. The p. 4 discretion clause accompanies both rows. |
| pp. 3–4, misconduct row 5, option (b) | The sentence stopped mid-penalty at the foot of p. 3. | One chunk includes the p. 3 start, p. 4 continuation and p. 4 discretion clause. It retains both physical pages and distinguishes one subsequent supplementary round from the subsequent-semester debarment. |
| p. 4, misconduct row 6 | The continuation above row 6 and its own sanction could be confused. | Impersonation has its own row with the two subsequent rounds and two subsequent semesters. It does not inherit row 5's discretionary provision. |

The ordinance grade grids were also compared with their renders. Each R.20.1 mapping forms a source-backed unit across its two physical pages. This restores the Dual Degree W description as a complete row and preserves the differences in activity codes between the two ordinances. The publication dates and applicability of these historical versions remain unverified.

### Review inventory

All 87 prior review entries were examined through their page diagnostics and available extraction. Rendered comparisons concentrated on the policy, grades, and highest-priority unresolved pages. This is targeted review of an inventory.

| Remaining category | PDF pages | Disposition |
|---|---|---|
| Mixed-script ordinances, 26 pages | Both ordinances, pp. 1 and 3–14 | Hindi text and OCR retained. Equivalence to the English provisions remains unestablished. |
| References, six pages | All six 2025 curricula, p. 13 | Primarily bibliographic fragments. OCR detached numbers from entries. |
| Bibliography and course continuation, two pages | CSE and CSE-AI 2025, p. 8 | Includes the Basic Electrical Engineering continuation as well as references. Verify where the syllabus ends and the bibliography begins. |
| Course forms, 45 pages | CSE and CSE-AI 2025 each pp. 5, 7, 9–12 and 14–18. ME, SM and EP 2025 each pp. 5, 10–12, 14 and 18. DE 2025 pp. 5, 10–12 and 14. | OCR indicates recoverable content, but course identifiers, prerequisites, credit or L/T/P values and cross-column associations require visual confirmation. |
| CSE 2020 and handbook layout, two pages | CSE 2020 p. 16; Freshers Handbook p. 14 | Engineering Graphics ME1001 and the start of CS1004 share p. 16. The rendered ME1001 L/T/P/C is 2/0/4/4, while the wider page awaits a full row check. The handbook contains club columns. |
| Critical English ordinance content, three pages | B.Tech Ordinance pp. 21 and 27; Dual Degree Ordinance p. 28 | Retain quarantine pending the checks below. |

- **B.Tech Ordinance p. 21** — check the R.5.1 Branch Transfer row's From, To and Eligibility Criterion cells against the preceding p. 20 row. The source says “Other criterion as above” without naming the exact criteria in that cell. Also reconcile R.5.2–R.6.4 and the R.7.1 credit and course-drop continuation on p. 22.
- **B.Tech Ordinance p. 27** — verify R.24.1 core and elective repetition, the numerator, denominator and U/W treatment in R.25.2, and the attendance and deficiency clauses R.26.4–R.26.5, including the continuation on p. 28.
- **Dual Degree Ordinance p. 28** — check its distinct R.24.1 U/W wording, R.25.2 formula and treatment of U/W, and R.26.4–R.26.5 attendance and deficiency, including the continuation on p. 29.

### Chunk corrections and verification

Reviewed atomic units are shared by both strategies so a token window cannot split a sanction from its continuation or applicable proviso. Both strategies withhold the unit if a required source page is unavailable or the configured budget is too small. The structured strategy suppresses recognized branding headings, carries meaningful headings into substantive chunks, and keeps standalone facts and source titles where useful. The five oversized syllabus rows are eligible for splitting only when the course code, title and contents label can be recovered. Each fragment repeats that context.

The first full corrective run accounted for 24 PDFs and 581 pages. Of these, 489 contributed to both strategies and 84 remained in review. Three were blank, one was a photograph, and four were margin-only exclusions. All 89 OCR-attempted pages yielded text, including the ten Phase 0C candidates. Extraction yielded 595 table segments.

| Strategy | Chunks | Minimum | Mean | Median | P95 | Maximum | Under 20 | Empty / duplicate IDs / over 512 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Fixed | 885 | 12 | 382.60 | 400 | 400 | 400 | 2 | 0 / 0 / 0 |
| Structured | 1,402 | 6 | 217.06 | 211 | 394 | 496 | 17 | 0 / 0 / 0 |

| Source category | Fixed documents / pages | Structured documents / pages |
|---|---:|---:|
| Curriculum | 11 / 411 | 11 / 411 |
| Ordinance | 2 / 28 | 2 / 28 |
| Circular | 6 / 16 | 6 / 16 |
| Calendar | 3 / 3 | 3 / 3 |
| FAQ | 1 / 12 | 1 / 12 |
| Handbook | 1 / 19 | 1 / 19 |

All five formerly withheld rows were recovered into ten chunks. Source slices cover every character of each original row. The BGE tokenizer verified every final chunk. The remaining 17 short structured chunks include titles, reference labels, the six printed Summer placeholders and a few inherited layout fragments. A bare numeric or punctuation fragment is inadequate evidence for an academic value. Heading and row grouping reduced the prior 191 short chunks without adding a blanket minimum length.

The automated suite passed 69 tests with the existing upstream deprecation warning. Both live API probes returned 200, and PostgreSQL 16.16 with pgvector 1.0.0 returned distance 5. Runtime reports, raw sources and secrets remain ignored by Git.

Two runs with the same configuration took 348.04 s and 298.31 s. The hashes below matched across both runs and were checked against the files on disk.

| Artifact | SHA-256 |
|---|---|
| extracted_pages.jsonl | `eff563e47fc6d92ac14beb31ec37b15a90d35e59cea7c55a43c497e745d99b1e` |
| cleaned_pages.jsonl | `cf08afec3fe44a23cb41470aca7755ab7b36ea402fdf1fb2688653c8e43ddd20` |
| chunks_fixed.jsonl | `44397b1d3fda2a715b1ee06ea97bb8aee600809bc08f86e905410c75322ae14b` |
| chunks_structured.jsonl | `a698cbe95980c8ae0d1b62d810a56a22580c295efe7b993efcdbe66d457b2a54` |

### Original acceptance criteria after Phase 1.1

| Criterion | Result |
|---|---|
| Account for all 24 PDFs and 581 physical pages | PASS |
| Address or explicitly quarantine known extraction defects | PASS |
| Process OCR candidates or document exclusions | PASS |
| Visually check critical policy and table samples | PASS |
| Produce usable output from both strategies | PASS |
| Validate source provenance for every eligible chunk | PASS |
| Zero empty chunks | PASS |
| Zero duplicate IDs within each strategy | PASS |
| Respect the 512-token limit | PASS |
| Produce deterministic outputs with unchanged settings | PASS |
| Pass the full automated suite | PASS |
| Preserve Phase 0B and 0C functionality | PASS |
| Meet the usable-corpus threshold and four-category coverage | PASS |
| Document and withhold unresolved critical policy content | PASS |
| Resolve remaining critical extraction problems for release | FAIL — English ordinance content detailed above |

## Original Phase 1 baseline

## Implementation and environment

The CLI validates the manifest, matches each local PDF hash to the Phase 0C audit and checks the page count. It records one row per physical page, including blanks and the campus photograph. Extraction preserves the native text and geometry. PyMuPDF is the primary table extractor and pdfplumber provides a fallback. The calendar parser uses month column groups, day numbers and weekdays. Cleaning normalizes Unicode to NFC, removes frequent short marginal text, and rejoins soft-hyphen line breaks. Ordinary hyphens, case, numbers and punctuation are retained.

The published Pydantic models contain the original manifest metadata and source hash. Each source span points to a page number, segment index and half-open character interval in the cleaned JSONL. Fixed chunks use actual token offsets and can cover adjacent pages. Structured chunks are organized around headings, clauses and table rows. A table row within the model limit may exceed the requested target while remaining whole. Oversized rows are recorded in the runtime report and withheld from the structured stream. The fixed baseline may split rows. Both strategies count the exact final serialized embedding text.

Python 3.10 uses pdfplumber 0.11.10, pytesseract 0.3.13, Pillow 12.3.0 and tokenizers 0.23.3 alongside the existing PyMuPDF 1.28.2. The vendored BGE tokenizer uses BAAI revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a. It counts the BERT special tokens and loads with truncation disabled. [Pinned tokenizer source](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a)

The run used Tesseract 5.5.5 from conda-forge, with English and Hindi available. PyMuPDF renders using the PDF orientation at 300 DPI, then the pipeline converts to grayscale and applies autocontrast. Raster fragments on identified curriculum pages trigger OCR of the image union where possible. Whole-page reviews use the page image. Word confidence, OCR image coordinates and unedited transcript are retained locally. A nonempty OCR result is an extraction result, and a reviewed source and transcript hash controls release of any OCR passage.

## Five-document pilot and sample review

The pilot ran on CSE 2020, CSE 2025, the B.Tech Ordinance, the Jul–Nov 2026 attendance circular and the 2026 new-batch calendar. The numeric checks were visual spot checks. Here, PDF page means the one-based physical page.

| Example | Before preprocessing | Result and visual check |
|---|---|---|
| Attendance Jul–Nov 2026, PDF p. 1 | Empty native text. Tesseract captured 373 words with mean confidence 88.91. | Compared the OCR body with the scan, including 85%, 15%, 10%, 75% and the rule's negation. Corrected Form)E7 to Form E7. The reviewed range is segment 0 and spans cleaned characters 0–1882. Each strategy emits one 390-token chunk from p. 1. |
| CSE 2020, PDF p. 2 | Native text listed the course and L/T/P/C values on separate lines. | The Semester 1 row carries MA1000, Calculus, BSC and 3 / 1 / 0 / 4 together, matching the rendered grid. The continued Semester 5 grid on p. 3 carries its context across the page boundary. Merged cells remain a source of ambiguity. |
| B.Tech Ordinance, PDF p. 17, printed p. 3 | Native extraction contains several numbered clauses on the same page. | A structured chunk has section path O.3 and physical page 17. The rendered clause states a normal duration of eight semesters. |
| Jan–May 2026 calendar, PDF p. 1 | Plain text interleaved months and overlapped weekend markers with E-Summit. | The grid yields separate event rows for January 31 and February 1, 2026. The PDF-bound overrides restore the two labels. The two Aug–Dec grids were also spot-checked against rendered commencement and exam entries. |
| CSE 2020 fixed window, PDF pp. 1–2 | Cover and Semester 1 text occupy separate pages. | The opening 400-token window spans the cover and the next page. Its source spans retain both physical pages. |
| CSE 2020 structured chunk, PDF p. 2 | A long native grid contains multiple semester headings. | A separate group starts with Semester 1, repeats the available column headings and contains complete course rows. |

Additional visual checks compared the ordinance's S → 10 with the 2025 FAQ's A+ → 10, and reviewed the registration dates and course code 25EC5000. The older regulation and newer FAQ retain their source identities and applicability warnings. The cover title and dates identify a document even where policy version metadata remains unknown.

## Review and exclusions

- OCR ran on all six 2025 curriculum page 13 reference fragments and CSE 2025 pages 7 and 8. Plain OCR lost alignment within several cells or detached references from their numbering. The pages remain in the extraction artifacts and are withheld from chunks.
- The reviewed attendance and grading circular bodies are eligible. The academic misconduct opening preserves the checked scope. Its unverified tables on PDF pages 1–4 are withheld. For example, page 2 OCR interleaves a sanction with neighbouring cells, and one sanction continues from page 3 onto page 4.
- The English ordinances contribute usable pages. The Hindi passages have damaged native mappings and pending OCR review. Their equivalence with the English passages is unverified.
- The auditor's campus-photo exception was applied to handbook PDF p. 20 after matching its source hash.
- A small set of otherwise substantive pages is withheld because side-by-side native blocks need reading-order review. Calendar event rows have representative checks. Page-wide certification of every event, continued table or academic value remains outstanding.
- Of the 87 review pages, 56 await OCR or cell validation, 26 await Hindi verification and five await a reading-order check. The five rows that exceed the model limit occur in CSE 2025 PDF pp. 27 and 30 and CSE-AI 2025 PDF pp. 27, 31 and 34.

## Execution results

The final configuration processed **24 PDFs and 581 pages** in 332.67 seconds on the first run and 271.20 seconds on the repeat. Both used the existing local OCR cache. 577 pages yielded native or OCR text. The OCR records contain words for 89 of 89 attempted pages, including all ten Phase 0C candidates.

| Page disposition | Pages |
|---|---:|
| ready | 486 |
| review | 87 |
| blank | 3 |
| photo | 1 |
| excluded | 4 |
| failed | 0 |

Extracted 557 table segments, including separate semester or month groups within a grid. The structured strategy withheld 5 rows whose complete text plus context exceeded the model limit.

| Page extraction methods | Pages |
|---|---:|
| blank | 3 |
| calendar_grid+native+pymupdf_table | 3 |
| native | 104 |
| native+pymupdf_table | 160 |
| pdfplumber_table | 3 |
| photo | 1 |
| pymupdf_table | 244 |
| tesseract | 63 |

| Strategy | Chunks | Min | Mean | Median | P95 | Max | Empty | Duplicate IDs | Above 512 | Usable pages |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed | 865 | 12 | 389.55 | 400 | 400 | 400 | 0 | 0 | 0 | 486 |
| structured | 1688 | 4 | 181.2 | 180.5 | 392 | 496 | 0 | 0 | 0 | 486 |

| Category | Usable documents | Usable pages in structured chunks |
|---|---:|---:|
| calendar | 3 | 3 |
| circular | 6 | 13 |
| curriculum | 11 | 411 |
| faq | 1 | 12 |
| handbook | 1 | 19 |
| ordinance | 2 | 28 |

## Page disposition by document

| Document | Pages | Ready | Review | Blank | Photo | Excluded | OCR with text |
|---|---:|---:|---:|---:|---:|---:|---:|
| bt-cse-2020 | 44 | 43 | 1 | 0 | 0 | 0 | 0 |
| bt-cse-2025 | 37 | 24 | 13 | 0 | 0 | 0 | 13 |
| bt-cse-ai-2020 | 49 | 48 | 0 | 1 | 0 | 0 | 0 |
| bt-cse-ai-2025 | 38 | 25 | 13 | 0 | 0 | 0 | 13 |
| bt-ece-2020 | 43 | 43 | 0 | 0 | 0 | 0 | 0 |
| bt-me-2020 | 44 | 44 | 0 | 0 | 0 | 0 | 0 |
| bt-me-2025 | 40 | 33 | 7 | 0 | 0 | 0 | 7 |
| bt-sm-2020 | 48 | 47 | 0 | 1 | 0 | 0 | 0 |
| bt-sm-2025 | 44 | 37 | 7 | 0 | 0 | 0 | 7 |
| bt-de-2025 | 39 | 33 | 6 | 0 | 0 | 0 | 6 |
| bt-ep-2025 | 42 | 34 | 7 | 1 | 0 | 0 | 7 |
| btech-ordinance | 30 | 13 | 15 | 0 | 0 | 2 | 13 |
| dd-ordinance | 31 | 15 | 14 | 0 | 0 | 2 | 13 |
| attendance-jul-nov-2026 | 1 | 1 | 0 | 0 | 0 | 0 | 1 |
| attendance-jan-may-2026 | 7 | 7 | 0 | 0 | 0 | 0 | 1 |
| grading-jan-may-2026 | 1 | 1 | 0 | 0 | 0 | 0 | 1 |
| academic-misconduct | 4 | 1 | 3 | 0 | 0 | 0 | 4 |
| grading-jul-nov-2025 | 1 | 1 | 0 | 0 | 0 | 0 | 1 |
| registration-jul-nov-2025 | 2 | 2 | 0 | 0 | 0 | 0 | 2 |
| calendar-jul-nov-2026-new | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| calendar-jul-nov-2026-other | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| calendar-jan-may-2026 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| freshers-handbook-2024 | 21 | 19 | 1 | 0 | 1 | 0 | 0 |
| faq-2025 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |

## Verification

The complete suite passed 62 tests with the existing FastAPI OpenTelemetry deprecation warning. All direct pins matched the installed versions and pip check found no broken requirements.

Full input validation reconciled all local PDF hashes against the Phase 0C audit. An independent pass checked each chunk's token count, page range, source hash, exact character slices and eligibility.

Two full runs with identical settings produced byte-for-byte matching extracted, cleaned, fixed and structured JSONL files. The report records run times separately. The per-page runtime report retains review reasons and OCR diagnostics.

| Artifact | SHA-256 |
|---|---|
| chunks_fixed.jsonl | `bba2135e09321fb4ec7f3513c17a430e72e2ec0a177158e7aca86fbb942ec0c0` |
| chunks_structured.jsonl | `e60bee859050971f8884d90dd62c3b787f91a406e63147776bb530dcef494e44` |
| cleaned_pages.jsonl | `b93cf712f1d9a59c401f006fbfd89d10e6030d2b208b405bc0d9f696f7d1996d` |
| extracted_pages.jsonl | `18e2fe748cda37b03b231d25b390e28e806705ca85c3b99e3e77207c16209904` |

Live Phase 0B checks returned HTTP 200 for both probes, PostgreSQL 16.16, pgvector 1.0.0 and vector distance 5. Phase 0C manifest and offline regressions passed. Git ignores the local PDFs, generated text, chunks, OCR cache, runtime reports and credentials.
