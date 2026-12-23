"""Dry-run tests for scripts/run_phase10_4_hosted.py using a fake SDK client (zero hosted calls)."""

import json
from types import SimpleNamespace

import pytest

from apps.api.app.answering.generation import GROQ_MODEL, MAX_ATTEMPTS
from apps.api.app.core.config import GroqSettings
from apps.api.app.retrieval.service import Evidence, MetadataFilters, RetrievalResult, RetrievalTiming
from scripts.documents import Document
from scripts.preprocessing.models import CleanedPage, Config, Segment, Span
from scripts.run_phase10_4_hosted import TARGET_CASES, run_verification

DIGEST = "a" * 64
DIGEST_B = "b" * 64


class _FakeCase:
    def __init__(self, cid):
        self.id = cid
        self.query = f"What does the 2025 source state for {cid}?"
        self.filters = MetadataFilters()


def _make_item(cid):
    text = f"Verified statement for {cid}. Additional detail for {cid}."
    doc = Document(
        document_id=f"doc-{cid.lower()}",
        title=f"Title {cid}",
        document_type="circular",
        source_url="https://www.iiitdm.ac.in/example.pdf",
        filename=f"{cid.lower()}.pdf",
        department=None,
        programme=None,
        applicable_batches=None,
        curriculum_year=None,
        publication_date=None,
        effective_from=None,
        effective_to=None,
        academic_term=None,
        version_label=None,
        metadata_verification_status="verified",
    )
    ev = Evidence(
        rank=1, chunk_id=DIGEST, sha256=DIGEST, strategy="fixed", embedding_text=text,
        token_count=12, page_start=1, page_end=1, pages=[1], section_path=[],
        sources=[Span(page=1, segment=0, start=0, end=len(text))], methods=["native_text"],
        config=Config(size=400, overlap=50), warnings=[], limitation_ids=[], document=doc,
        cosine_distance=0.1, cosine_similarity=0.9,
    )
    page = CleanedPage(
        document_id=doc.document_id, sha256=DIGEST, page=1, status="ready",
        segments=[Segment(index=0, kind="prose", ready=True, method="native",
                          text=text, warnings=[], bbox=(0.0, 0.0, 100.0, 100.0))],
        warnings=[],
    )
    return ev, (doc.document_id, 1), page


class _FakeRetriever:
    def __init__(self, items):
        self.items = items

    def retrieve(self, request):
        # Match case ID from query text.
        cid = next(k for k in self.items if k in request.query)
        return RetrievalResult(
            snapshot_id=DIGEST, configuration_id=DIGEST_B, strategy="fixed",
            filters=request.filters, limitations={"limitations": []},
            timings=RetrievalTiming(query_embedding_ms=1.0, database_search_ms=1.0, end_to_end_ms=2.0),
            results=[self.items[cid]],
        )


def _fake_sdk_factory(calls_log):
    def factory(*args, **kwargs):
        assert kwargs.get("max_retries") == 0

        def create(**c_kwargs):
            calls_log.append(c_kwargs)
            content = json.dumps({
                "disposition": "respond",
                "selections": [{"part_id": "P1", "excerpt_id": 1}],
                "missing_parts": [],
            })
            return SimpleNamespace(
                model=GROQ_MODEL,
                choices=[SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content=content, tool_calls=None, function_call=None, refusal=None),
                )],
                usage=SimpleNamespace(
                    prompt_tokens=120, completion_tokens=30, total_tokens=150,
                    completion_tokens_details=SimpleNamespace(reasoning_tokens=10),
                ),
            )

        class _Client:
            def __init__(self):
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        return _Client()

    return factory


def test_dry_run_all_5_cases_with_fake_sdk_client(tmp_path):
    cases = [_FakeCase(cid) for cid in TARGET_CASES]
    items = {}
    pages = {}
    for cid in TARGET_CASES:
        ev, key, page = _make_item(cid)
        items[cid] = ev
        pages[key] = page
    calls = []
    ledger = tmp_path / "attempts-r2.jsonl"
    summary = run_verification(
        cases=cases,
        retriever=_FakeRetriever(items),
        estimator=lambda msgs, q: len(json.dumps(msgs)) // 4 + 512,
        source_pages=pages,
        out_dir=tmp_path,
        ledger_path=ledger,
        settings_factory=lambda: GroqSettings(
            _env_file=None, groq_api_key="gsk_fake_test_key_never_sent", groq_free_tier_confirmed=True,
        ),
        base_client_factory=_fake_sdk_factory(calls),
        gap_sleep=lambda _s: None,
        require_no_retry_setting=False,
        commit="a89143f9a712b3b191d05d3f3c25a2a08a7229c4",
    )
    assert summary["stopped_reason"] is None
    assert summary["attempts_completed"] == 5
    assert len(calls) == 5
    assert summary["total_tokens"] == 750
    events = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    kinds = [e["kind"] for e in events]
    # Every case persists attempt_start -> raw_provider_response -> completion_returned -> attempt_validated in order.
    assert kinds == ["attempt_start", "raw_provider_response", "completion_returned", "attempt_validated"] * 5
    saved = json.loads((tmp_path / "results-r2.json").read_text(encoding="utf-8"))
    assert len(saved["records"]) == 5
    assert all(r["status"] == "answered" and r["generation_attempts"] == 1 for r in saved["records"])


def test_live_dispatch_refuses_while_groq_generator_retries_are_hardcoded(tmp_path):
    if MAX_ATTEMPTS == 1:
        pytest.skip("Retries disabled at source.")
    cases = [_FakeCase(TARGET_CASES[0])]
    ev, key, page = _make_item(TARGET_CASES[0])
    with pytest.raises(RuntimeError, match="MAX_ATTEMPTS=2"):
        run_verification(
            cases=cases,
            retriever=_FakeRetriever({TARGET_CASES[0]: ev}),
            estimator=lambda msgs, q: 600,
            source_pages={key: page},
            out_dir=tmp_path,
            ledger_path=tmp_path / "blocked.jsonl",
            require_no_retry_setting=True,
        )


@pytest.mark.parametrize("fault", ["rate_limit_short_retry_after", "timeout", "server_503"])
def test_fault_stops_immediately_with_single_sdk_call_and_ledger_record(tmp_path, fault):
    import groq
    import httpx

    cases = [_FakeCase(cid) for cid in TARGET_CASES]
    items = {}
    pages = {}
    for cid in TARGET_CASES:
        ev, key, page = _make_item(cid)
        items[cid] = ev
        pages[key] = page

    sdk_calls = []

    def failing_factory(*args, **kwargs):
        assert kwargs.get("max_retries") == 0

        def create(**c_kwargs):
            sdk_calls.append(c_kwargs)
            request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
            if fault == "timeout":
                raise groq.APITimeoutError(request=request)
            if fault == "rate_limit_short_retry_after":
                response = httpx.Response(429, headers={"retry-after": "0.5"}, request=request)
                raise groq.APIStatusError("rate limited", response=response, body={"error": {"message": "429"}})
            response = httpx.Response(503, request=request)
            raise groq.APIStatusError("server error", response=response, body={"error": {"message": "503"}})

        class _Client:
            def __init__(self):
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        return _Client()

    ledger = tmp_path / f"fault-{fault}.jsonl"
    summary = run_verification(
        cases=cases,
        retriever=_FakeRetriever(items),
        estimator=lambda msgs, q: len(json.dumps(msgs)) // 4 + 512,
        source_pages=pages,
        out_dir=tmp_path,
        ledger_path=ledger,
        settings_factory=lambda: GroqSettings(
            _env_file=None, groq_api_key="gsk_fake_test_key_never_sent", groq_free_tier_confirmed=True,
        ),
        base_client_factory=failing_factory,
        gap_sleep=lambda _s: None,
        require_no_retry_setting=False,
        commit="a89143f9a712b3b191d05d3f3c25a2a08a7229c4",
    )
    assert len(sdk_calls) == 1
    assert summary["attempts_completed"] == 0
    assert summary["stopped_reason"] is not None
    assert "Retries are disabled" in summary["stopped_reason"]
    events = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert [e["kind"] for e in events] == ["attempt_start", "stopped"]
    assert events[0]["case_id"] == TARGET_CASES[0]
    assert events[1]["reason"] == summary["stopped_reason"]

