"""Phase 10.4 unit and live-DB scope tests for the opt-in advanced pipeline."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from apps.api.app.answering.advanced import (
    ADVANCED_PROMPT,
    ADVANCED_PROMPT_VERSION,
    AdvancedAnswerService,
    ExcerptUnit,
    asks_current_applicability,
    build_advanced_answer_service,
    build_excerpts,
    load_cleaned_pages,
    load_pinned_tokenizer,
    merge_adjacent_excerpts,
    segment_units,
)
from apps.api.app.answering.contracts import AnswerRequest, AnswerResult
from apps.api.app.answering.generation import Completion, GenerationError
from apps.api.app.answering.service import AnswerService, answer_service
from apps.api.app.core.config import PipelineSettings
from apps.api.app.retrieval.advanced import (
    BM25Index,
    AdvancedRetrievalService,
    course_codes,
    promote_identifier_matches,
    prioritize_sources,
    select_identifier_additions,
)
from apps.api.app.retrieval.service import Evidence, MetadataFilters, RetrievalRequest, RetrievalResult, RetrievalTiming
from scripts.documents import Document
from scripts.preprocessing.models import CleanedPage, Config, Segment, Span

DIGEST = "a" * 64
DIGEST_B = "b" * 64


def _doc(doc_id="attendance-jan-may-2026", title="Attendance Circular (Jan-May 2026)",
         doc_type="circular", programme=None, term="Jan-May 2026", status="verified", batches=None):
    return Document(
        document_id=doc_id,
        title=title,
        document_type=doc_type,
        source_url="https://www.iiitdm.ac.in/example.pdf",
        filename=f"{doc_id}.pdf",
        department=None,
        programme=programme,
        applicable_batches=batches,
        curriculum_year=None,
        publication_date=None,
        effective_from=None,
        effective_to=None,
        academic_term=term,
        version_label=None,
        metadata_verification_status=status,
    )


def _evidence(rank, chunk_id, text, doc=None, pages=None, sources=None, warnings=None, lims=None):
    doc = doc or _doc()
    pages = pages or [1]
    sources = sources or [Span(page=p, segment=0, start=0, end=len(text)) for p in pages]
    sorted_pages = sorted({s.page for s in sources})
    return Evidence(
        rank=rank,
        chunk_id=chunk_id,
        sha256=DIGEST,
        strategy="fixed",
        embedding_text=text,
        token_count=max(1, len(text.split())),
        page_start=sorted_pages[0],
        page_end=sorted_pages[-1],
        pages=sorted_pages,
        sources=sources,
        section_path=[],
        methods=["native_text"],
        config=Config(size=400, overlap=50),
        warnings=warnings or [],
        limitation_ids=lims or [],
        document=doc,
        cosine_distance=0.1,
        cosine_similarity=0.9,
    )


def _pages_for(items, *, kind="prose"):
    pages = {}
    for item in items:
        for span in item.sources:
            key = (item.document.document_id, span.page)
            pages[key] = CleanedPage(
                document_id=item.document.document_id,
                sha256=item.sha256,
                page=span.page,
                status="ready",
                segments=[Segment(
                    index=span.segment, kind=kind, ready=True, method="native",
                    text=item.embedding_text, warnings=[], bbox=(0.0, 0.0, 100.0, 100.0),
                )],
                warnings=[],
            )
    return pages


def _stub_estimator(messages, question):
    return len(json.dumps(messages)) // 4 + len(question) // 4 + 512


def _retrieval(items, limitations=None):
    return RetrievalResult(
        snapshot_id=DIGEST,
        configuration_id=DIGEST_B,
        strategy="fixed",
        filters=MetadataFilters(),
        limitations=limitations or {"limitations": []},
        timings=RetrievalTiming(query_embedding_ms=1.0, database_search_ms=2.0, end_to_end_ms=3.0),
        results=items,
    )


class _StubRetriever:
    def __init__(self, result):
        self._result = result

    def retrieve(self, request):
        return self._result


class _StubGenerator:
    provider = "stub"
    model = "stub-model"

    def __init__(self, content):
        self._content = content
        self.messages = None

    def generate(self, messages, schema, settings):
        self.messages = messages
        return Completion(json.dumps(self._content), "stop", 5.0)


def test_policy_priority_respects_scope_and_preserves_hybrid_rows():
    def chunk(cid, doc, text):
        return {"chunk_id": cid, "metadata": {"document_id": doc}, "embedding_text": text}

    old = chunk("old", "btech-ordinance", "Attendance rule")
    notice = chunk("notice", "attendance-term", "Attendance, Leave and On-Duty Applications")
    corpus = {"notice": notice, "old": old}
    ranked = [old | {"lexical_score": 0.5}]
    assert prioritize_sources("attendance", ranked, ["old"], corpus) == ranked
    assert prioritize_sources("library hours", ranked, list(corpus), corpus) == ranked
    results = prioritize_sources("attendance", ranked, list(corpus), corpus)
    assert results[0]["chunk_id"] == "notice"
    assert results[1:] == ranked
    assert prioritize_sources("attendance", results, list(corpus), corpus) == results


def test_receipt_lookup_excludes_medical_receipts_and_keeps_fee_evidence():
    form = {"chunk_id": "a", "metadata": {"document_id": "attendance-term"}, "embedding_text": "Medical receipt"}
    fee = {"chunk_id": "b", "metadata": {"document_id": "freshers-guide"}, "embedding_text": "Institute Fee:"}
    corpus = {"a": form, "b": fee}
    results = prioritize_sources("missing fee payment receipt", [form], list(corpus), corpus)
    assert [row["chunk_id"] for row in results] == ["b"]


def test_discourse_grouping_keeps_premise_and_consequence_together_on_generic_policy():
    text = (
        "Subject: Library borrowing limits.\n"
        "A borrower may hold up to 6 books during a standard semester. "
        "Two additional books are available for thesis work with supervisor approval. "
        "Therefore, a borrower may never hold more than 8 books at once."
    )
    units = segment_units(text, table=False)
    quotes = [text[s:e] for s, e in units]
    assert len(quotes) == 2
    assert quotes[0].startswith("Subject: Library")
    assert "up to 6 books" in quotes[1]
    assert "supervisor approval" in quotes[1]
    assert "Therefore, a borrower may never hold more than 8 books" in quotes[1]


def test_discourse_grouping_prevents_isolated_hence_selection_on_real_dd03_circular():
    cleaned = Path("data/processed/cleaned_pages.jsonl")
    if not cleaned.is_file():
        pytest.skip("Frozen cleaned_pages.jsonl not available.")
    page_text = None
    for line in cleaned.read_text(encoding="utf-8").splitlines():
        page = json.loads(line)
        if page["document_id"] == "attendance-jan-may-2026" and page["page"] == 1:
            page_text = page["segments"][0]["text"]
            break
    assert page_text is not None
    units = segment_units(page_text, table=False)
    matching = [page_text[s:e] for s, e in units if "75% attendance" in page_text[s:e]]
    assert len(matching) == 1
    unit = matching[0]
    assert "Ref: Ordinance" not in unit
    assert "at least 85% attendance" in unit
    assert "15% waiver" in unit
    assert "additional 10% leave" in unit
    assert "minimum of 75% attendance" in unit


def test_discourse_grouping_does_not_cross_blank_line_paragraph_break():
    text = (
        "Standard registration requires at least 16 credits.\n\n"
        "However, graduating seniors may register for fewer credits."
    )
    units = segment_units(text, table=False)
    assert len(units) == 2
    assert "16 credits" in text[units[0][0]:units[0][1]]
    assert "graduating seniors" in text[units[1][0]:units[1][1]]


def test_adjacent_whitespace_merge_closes_sentence_split_gap():
    text = "Prior approval is a must. Form E7 must be submitted before departure."
    s1_end = text.index("must.") + len("must.")
    s2_start = text.index("Form E7")
    ex1 = ExcerptUnit("E1", "S1", "doc", DIGEST, 1, 0, 0, s1_end, text[0:s1_end])
    ex2 = ExcerptUnit("E2", "S1", "doc", DIGEST, 1, 0, s2_start, len(text), text[s2_start:])
    merged = merge_adjacent_excerpts([ex1, ex2], lambda ex: text)
    assert len(merged) == 1
    assert merged[0].start == 0
    assert merged[0].end == len(text)
    assert merged[0].quote == text


def test_build_excerpts_requires_source_pages_and_isolates_same_doc_chunks():
    doc = _doc(doc_id="faq-2025", title="FAQ 2025", doc_type="faq", term=None)
    e1 = _evidence(1, "1" * 64, "First chunk sentence one. First chunk sentence two.", doc=doc, pages=[1])
    e2 = _evidence(2, "2" * 64, "Second chunk sentence one. Second chunk sentence two.", doc=doc, pages=[2])
    with pytest.raises(ValueError, match="source_pages"):
        build_excerpts({"S1": e1}, source_pages=None)
    excerpts, text_store = build_excerpts({"S1": e1, "S2": e2}, source_pages=_pages_for([e1, e2]))
    assert len(excerpts) == 4
    assert text_store[("S1", "faq-2025", DIGEST, 1, 0)].startswith("First chunk")
    assert text_store[("S2", "faq-2025", DIGEST, 2, 0)].startswith("Second chunk")


def test_advanced_prompt_has_baseline_vs_exception_and_minimal_selection_rules():
    assert "usual, or default requirements" in ADVANCED_PROMPT
    assert "conditional floor" in ADVANCED_PROMPT
    assert "minimal excerpts strictly necessary" in ADVANCED_PROMPT
    assert len(ADVANCED_PROMPT_VERSION) == 64


def test_advanced_answer_service_returns_api_compatible_result_and_merges_dn03_gap():
    text = "In the case of ON-DUTY, prior approval is a must. The soft copy must be uploaded prior to OD."
    doc = _doc(doc_id="attendance-jul-nov-2026", title="Attendance (Jul-Nov 2026)", term="Jul-Nov 2026")
    item = _evidence(1, "c" * 64, text, doc=doc)
    retriever = _StubRetriever(_retrieval([item]))
    generator = _StubGenerator({
        "disposition": "respond",
        "selections": [{"part_id": "P1", "excerpt_id": 1}, {"part_id": "P1", "excerpt_id": 2}],
        "missing_parts": [],
    })
    service = AdvancedAnswerService(
        retriever, generator, estimator=_stub_estimator, source_pages=_pages_for([item]),
    )
    req = AnswerRequest(query="What paperwork is needed for ON-DUTY in Jul-Nov 2026?", strategy="fixed")
    result = service.answer(req)
    assert isinstance(result, AnswerResult)
    assert result.status == "answered"
    assert text in result.answer
    assert len(result.citations) == 1
    assert result.citations[0].evidence_id == "S1"
    assert result.prompt_version == ADVANCED_PROMPT_VERSION


def test_advanced_answer_service_rejects_unknown_excerpt_id():
    doc = _doc()
    item = _evidence(1, "c" * 64, "A student must attend lectures.", doc=doc)
    retriever = _StubRetriever(_retrieval([item]))
    generator = _StubGenerator({
        "disposition": "respond",
        "selections": [{"part_id": "P1", "excerpt_id": 99}],
        "missing_parts": [],
    })
    service = AdvancedAnswerService(
        retriever, generator, estimator=_stub_estimator, source_pages=_pages_for([item]),
    )
    with pytest.raises(GenerationError) as exc:
        service.answer(AnswerRequest(query="What is attendance policy?", strategy="fixed"))
    assert exc.value.http_status == 502


def test_advanced_answer_service_returns_answered_for_named_source_fact():
    doc = _doc(doc_id="faq-2025", title="FAQ 2025", doc_type="faq", term=None)
    item = _evidence(1, "c" * 64, "NPTEL credit cap is 9 credits.", doc=doc)
    retriever = _StubRetriever(_retrieval([item]))
    generator = _StubGenerator({
        "disposition": "respond",
        "selections": [{"part_id": "P1", "excerpt_id": 1}],
        "missing_parts": [],
    })
    service = AdvancedAnswerService(
        retriever, generator, estimator=_stub_estimator, source_pages=_pages_for([item]),
    )
    result = service.answer(AnswerRequest(query="What does the 2025 FAQ say about NPTEL?", strategy="fixed"))
    assert result.status == "answered"
    assert result.citations[0].document_id == "faq-2025"


def test_asks_current_applicability_distinguishes_named_source_from_present_rule():
    named = AnswerRequest(query="What does the B.Tech 2025 FAQ say about credit shortfall?", strategy="fixed")
    present = AnswerRequest(query="Does historical B.Tech R.7.1 still set the credit load for my current cohort?", strategy="fixed")
    assert asks_current_applicability(named) is False
    assert asks_current_applicability(present) is True


def test_advanced_answer_service_preserves_nss_conflict_guard():
    registry = {"limitations": [{
        "id": "btech_nss_makeup_rate",
        "limitation": "Conflicting NSS makeup rules.",
        "sources": [{"document_id": "btech-ordinance", "pages": [27, 28]}],
    }]}
    text = (
        "Each NSS class missed requires four NSO classes to make up. "
        "NSS students must attend two classes for each class missed."
    )
    doc = _doc(doc_id="btech-ordinance", title="B.Tech Ordinance", doc_type="ordinance",
               programme="B.Tech", term=None, status="partial")
    item = _evidence(1, "d" * 64, text, doc=doc, pages=[27, 28], lims=["btech_nss_makeup_rate"])
    retriever = _StubRetriever(_retrieval([item], limitations=registry))
    generator = _StubGenerator({"disposition": "respond", "selections": [], "missing_parts": ["P1"]})
    service = AdvancedAnswerService(
        retriever, generator, estimator=_stub_estimator, source_pages=_pages_for([item]),
    )
    result = service.answer(AnswerRequest(query="How many makeup classes for a missed B.Tech NSS class?", strategy="fixed"))
    assert result.status == "conflicting_evidence"
    assert generator.messages is None
    assert "four NSO classes" in result.answer
    assert "two classes for each class missed" in result.answer


def test_advanced_mode_fails_fast_on_missing_or_corrupted_pinned_assets(tmp_path):
    with pytest.raises(RuntimeError, match="cleaned_pages.jsonl"):
        load_cleaned_pages(tmp_path / "missing.jsonl")
    bad_cleaned = tmp_path / "cleaned_pages.jsonl"
    bad_cleaned.write_text("tampered\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        load_cleaned_pages(bad_cleaned)
    # Tokenizer loader rejects missing cache or mismatched version (never silently falls back).
    with pytest.raises(RuntimeError, match="tiktoken|vocabulary"):
        load_pinned_tokenizer(tmp_path)
    with pytest.raises(RuntimeError):
        build_advanced_answer_service(
            PipelineSettings(_env_file=None, pipeline_mode="advanced", cleaned_pages_path=tmp_path / "missing.jsonl"),
        )


def test_bm25_and_exact_identifier_helpers():
    index = BM25Index({
        "c1": {"compil": 2, "design": 1, "25cs3001": 1},
        "c2": {"databas": 3, "system": 2},
    })
    ranked = index.rank(["25cs3001", "compil"], ["c1", "c2"])
    assert ranked and ranked[0][0] == "c1"
    assert course_codes(["25cs3001", "compil", "btech"]) == ["25cs3001"]
    added = select_identifier_additions(["c0"], {"c0": ["25cs3001"], "c3": ["25cs3001"], "c4": ["25cs3005"]})
    assert added == ["c3", "c4"]
    rows = [{"chunk_id": "a"}, {"chunk_id": "b"}, {"chunk_id": "c"}, {"chunk_id": "d"}]
    promoted = promote_identifier_matches(rows, {"c": ["25cs3001"], "b": ["25cs3001"]})
    assert [r["chunk_id"] for r in promoted] == ["b", "c", "a", "d"]


def test_pipeline_default_is_baseline_and_advanced_defaults_to_no_reranker():
    with patch.dict("os.environ", {}, clear=False):
        cfg = PipelineSettings(_env_file=None)
        assert cfg.pipeline_mode == "baseline"
        assert cfg.reranker_device == "disabled"
    with patch.dict("os.environ", {"ASK_IIITDM_PIPELINE_MODE": "advanced"}):
        assert PipelineSettings(_env_file=None).pipeline_mode == "advanced"
    with patch.dict("os.environ", {"ASK_IIITDM_PIPELINE_MODE": "baseline"}):
        assert isinstance(answer_service(), AnswerService)


@pytest.mark.skipif(os.environ.get("ASK_IIITDM_LIVE_DB") != "1", reason="Requires ASK_IIITDM_LIVE_DB=1.")
def test_live_scope_filters_apply_to_bm25_and_exact_identifiers():
    from apps.api.app.retrieval.advanced import EXACT_IDENTIFIER_SQL, SCOPE_IDS_SQL, course_codes
    from apps.api.app.retrieval.corpus import load_frozen_corpus
    from apps.api.app.retrieval.database import retrieval_connection
    from apps.api.app.retrieval.embeddings import EmbeddingService
    from apps.api.app.retrieval.service import LEXICAL_CONFIG, matches_filters

    chunks = {c.chunk_id: c for c in load_frozen_corpus().chunks if c.strategy == "fixed"}
    svc = AdvancedRetrievalService(EmbeddingService(cpu_threads=2), reranker=None)
    cases = [
        ("25CS3001 Compiler Design", MetadataFilters(programme="B.Tech in Computer Science and Engineering")),
        ("25CS3001 Compiler Design", MetadataFilters(programme="B.Tech in Mechanical Engineering")),
        ("attendance leave on-duty", MetadataFilters(academic_term="Jul-Nov 2026")),
        ("attendance leave on-duty", MetadataFilters(academic_term="Jan-May 2026")),
        ("attendance leave on-duty", MetadataFilters(cohort="UG/DD 2026")),
        ("attendance leave on-duty", MetadataFilters(cohort="All UG, DD and PG batches except UG/DD 2026")),
        ("25CS3005 Reinforcement Learning", MetadataFilters(cohort="UG/DD 2026")),
    ]
    for query, flt in cases:
        res = svc.retrieve(RetrievalRequest(query=query, strategy="fixed", top_k=10, filters=flt))
        for item in res.results:
            assert matches_filters(item.document, flt), (query, flt, item.document.document_id)
        # Verify raw dense AND BM25 candidate pools contain zero out-of-scope chunks.
        assert res.hybrid_candidates is not None
        for cid in res.hybrid_candidates.dense + res.hybrid_candidates.lexical:
            assert matches_filters(chunks[cid].document, flt), (query, flt, cid)
        # Verify BM25 scope SQL AND exact-identifier SQL directly against PostgreSQL.
        with retrieval_connection() as conn, conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            scope = flt.model_dump() | {"snapshot_id": res.snapshot_id, "strategy": "fixed"}
            bm25_ids = [r["chunk_id"] for r in conn.execute(SCOPE_IDS_SQL, scope)]
            assert all(matches_filters(chunks[cid].document, flt) for cid in bm25_ids)
            lexemes = conn.execute(
                "SELECT tsvector_to_array(to_tsvector(%s::regconfig, %s)) AS terms",
                (LEXICAL_CONFIG.text_search_configuration, query),
            ).fetchone()["terms"]
            ids = course_codes(lexemes)
            if ids:
                exact_rows = conn.execute(EXACT_IDENTIFIER_SQL, scope | {"identifiers": ids}).fetchall()
                assert all(matches_filters(chunks[r["chunk_id"]].document, flt) for r in exact_rows)
                if flt.programme == "B.Tech in Mechanical Engineering":
                    assert exact_rows == []
        if flt.programme == "B.Tech in Computer Science and Engineering":
            assert any("25CS3001" in item.embedding_text for item in res.results) or any(
                "25CS3001" in chunks[cid].embedding_text for cid in res.hybrid_candidates.lexical
            )
        if flt.programme == "B.Tech in Mechanical Engineering":
            assert all("25CS3001" not in item.embedding_text for item in res.results)
        if flt.academic_term:
            assert all(item.document.academic_term == flt.academic_term for item in res.results)
        if flt.cohort:
            assert all(flt.cohort in (item.document.applicable_batches or []) for item in res.results)


def test_nptel_grade_and_limit_have_separate_slots():
    def faq(cid, text):
        return {"chunk_id": cid, "metadata": {"document_id": "faq-2025"}, "embedding_text": text}

    rows = [faq("a", "Honors"), faq("b", "A maximum of only 9 credits can be transferred from NPTEL."),
            faq("c", "Only credits earned from NPTEL courses will be transferred.")]
    corpus = {row["chunk_id"]: row for row in rows}
    result = prioritize_sources("NPTEL credits and CGPA?", rows[:1], list(corpus), corpus)
    assert [x["chunk_id"] for x in result] == ["c", "b", "a"]
