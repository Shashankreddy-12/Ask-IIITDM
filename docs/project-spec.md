# Ask-IIITDM project specification

## Purpose

Help students, applicants and staff answer questions about IIITDM Kancheepuram using verifiable evidence from public institutional documents. A reader should be able to trace each substantive claim to the applicable source and tell when the evidence is insufficient.

## Phase 0B scope

The current deliverable is a reproducible local Python environment, PostgreSQL with pgvector, API health and readiness probes, and verification tests. The following product requirements describe future work. No RAG schema or retrieval pipeline exists in this phase.

## Phase 1 development freeze

Phase 1 is approved for limited development use, with 14 of 15 original acceptance criteria passed. Unrestricted release readiness remains incomplete. The frozen corpus contains 24 PDFs, 581 physical pages, 492 usable pages, 905 fixed chunks, and 1,417 structured chunks. The offline suite passed 73 tests. The [coverage limitations registry](../data/coverage_limitations.json) records where future answers must abstain or qualify their evidence.

## Mandatory product requirements

1. **Public sources and ingestion.** Accept publicly accessible institutional documents from approved IIITDM sources. Record the source URL, title, publication or effective dates when known, retrieval time, and content hash. Retain provenance when detecting duplicates and revisions. Exclude private records and restricted material.
2. **Structure-aware chunking.** Preserve headings, section hierarchy, page references and table context. Keep exceptions with the rules they qualify. Link each chunk to its document version and exact source location.
3. **Hybrid retrieval.** Use pgvector similarity search for semantic matches and PostgreSQL full-text search (FTS) for terminology, codes and names. Combine the ranked lists using reciprocal rank fusion (RRF), then rerank candidates with a cross-encoder that considers each question and passage together.
4. **Version-aware retrieval.** Apply the relevant academic year, programme and effective date when available. Respect supersession and historical questions. Ask for clarification or disclose uncertainty if applicability cannot be established.
5. **Citations and abstention.** Ground factual answers in the selected passages. Cite the document title, version or date when available, URL and page or section next to supported claims. Abstain when evidence is absent, conflicting or inadequate. Explain what is missing.
6. **Custom evaluation.** Curate institution-specific questions, expected evidence, applicable versions and unanswerable cases. Evaluate retrieval, ranking, answer support, citation accuracy, abstention and latency. Record corpus and system versions with reports in `eval/reports/`. Establish baselines from measured runs before setting targets.
7. **Deployment.** Provide a reproducible release process with managed secrets, least-privilege database access, health checks, monitoring, backups and a documented rollback path. Hosting and model choices remain open.

## Optional enhancements

- OCR for scanned documents when corpus quality warrants it.
- Multilingual queries and responses.
- Feedback collection and source-change notifications.
- A web interface with highlighted evidence and document previews.

These enhancements can be prioritized after evaluating the core assistant. The [Phase 2 diagnostic](../eval/reports/phase2-baseline.md) measures exact dense evidence retrieval. Phase 3 adds a baseline answer service and a provisional diagnostic. The formal golden dataset and broader quality evaluation remain later work. [Phase 3 report](phase3-answering.md)
