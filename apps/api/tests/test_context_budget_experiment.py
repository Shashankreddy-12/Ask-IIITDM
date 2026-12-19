"""Isolated contracts and the opt-in Phase 3 tokenizer cache check."""

import json
import os

import pytest

from apps.api.app.answering import context
from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.validation import resolve_citations
from apps.api.tests.test_answering import Retriever, evidence
from scripts import evaluate_context_budget as experiment
from scripts.evaluation.context_budget import load_tokenizer, model_input_estimate, replay_context


def test_tokenizer_estimates_the_complete_serialized_payload():
    request = AnswerRequest(query='Who asked "हाँ"?', filters={"document_id": "faq-2025"})
    retrieval = Retriever(evidence(1, text="Keep <|end|> as evidence.")).retrieve(request)
    messages = context.build_messages(request, retrieval.limitations, {"S1": retrieval.results[0]})

    class Encoder:
        def encode_ordinary(self, serialized):
            data = json.loads(serialized)
            assert data == {"messages": messages, "schema": context.RESPONSE_SCHEMA}
            user = json.loads(data["messages"][1]["content"])
            assert user["coverage_registry"] == retrieval.limitations
            assert user["scope_filters"] == {"document_id": "faq-2025"}
            assert user["question"] == request.query
            assert user["evidence"][0]["text"] == "Keep <|end|> as evidence."
            return [0, 1, 2]

    assert model_input_estimate(messages, request.query, Encoder()) == (
        3 + (len(request.query.encode("utf-8")) + 1) // 2 + 512
    )


def evidence_length(messages, _question):
    payload = json.loads(messages[1]["content"])
    return 100 + sum(len(item["text"]) for item in payload["evidence"])


def test_exact_cap_and_oversized_items_preserve_rank_order_and_whole_citations():
    first = evidence(1, text="First", warnings=["retain this warning"])
    oversized = evidence(2, text="x" * 10_000)
    last = evidence(3, text="Third", pages=(2,))
    request = AnswerRequest(query="What applies?")
    retrieval = Retriever(first, oversized, last).retrieve(request)
    fit = replay_context(request, retrieval, 1134, 1024, evidence_length)
    short = replay_context(request, retrieval, 1133, 1024, evidence_length)
    assert list(fit.context.admitted) == ["S1", "S2"]
    assert fit.context.admitted["S1"] is first and fit.context.admitted["S2"] is last
    assert fit.context.estimated_input_tokens + 1024 == fit.context.budget_tokens
    assert [row["trial_with_completion"] for row in fit.trials] == [1129, 11129, 1134]
    assert [row["exclusion"] for row in fit.trials] == [None, "context_budget", None]
    assert list(short.context.admitted.values()) == [first]
    assert [row["exclusion"] for row in short.trials] == [None, "context_budget", "context_budget"]
    citations = resolve_citations(["S2"], fit.context.admitted)
    assert citations[0].sources == last.sources and citations[0].pages == last.pages
    assert citations[0].chunk_id == last.chunk_id and citations[0].document_hash == last.sha256
    assert json.loads(fit.context.messages[1]["content"])["evidence"][0]["warnings"] == first.warnings


def test_repeated_replay_keeps_the_existing_exact_repeat_and_guard_policy():
    request = AnswerRequest(query="Can I make up missed NSS?")
    first = evidence(1, doc="btech-ordinance", pages=(27, 28),
                     text="NSS: four NSO classes. NSS: two classes for each class missed.",
                     limitation_ids=["btech_nss_makeup_rate"])
    repeat = first.model_copy(update={"rank": 2})
    distinct = evidence(3, doc="faq-2025", text=first.embedding_text)
    retrieval = Retriever(first, repeat, distinct).retrieve(request)
    original_estimator = context.estimate_input
    one = replay_context(request, retrieval, 6500, 1024, evidence_length)
    two = replay_context(request, retrieval, 6500, 1024, evidence_length)
    assert one == two and context.estimate_input is original_estimator
    assert one.trials[1]["exclusion"] == "duplicate" and one.trials[1]["trial_input_units"] is None
    assert list(one.context.admitted.values()) == [first, distinct]
    guard = experiment.assess_coverage(request, retrieval, one.context.admitted)
    assert guard.decision.status == "conflicting_evidence" and guard.decision.citations == ("S1",)


def test_failed_estimator_restores_production_estimator():
    request = AnswerRequest(query="What applies?")
    retrieval = Retriever(evidence(1)).retrieve(request)
    original_estimator = context.estimate_input

    def fail(*_):
        raise ValueError("Estimator fixture failure")

    with pytest.raises(ValueError, match="fixture failure"):
        replay_context(request, retrieval, 6500, 1024, fail)
    assert context.estimate_input is original_estimator


def test_experiment_has_no_holdout_option(monkeypatch):
    monkeypatch.setattr(experiment, "run", lambda *_: pytest.fail("Unexpected evaluation input."))
    with pytest.raises(SystemExit, match="2"):
        experiment.main(["--output", "unused.json", "--split", "holdout"])


def test_cached_tokenizer_reproducible_at_phase3_cost():
    if os.getenv("ASK_IIITDM_LIVE_CONTEXT_TOKENIZER") != "1":
        pytest.skip("Use the existing Phase 3 tokenizer overlay and set ASK_IIITDM_LIVE_CONTEXT_TOKENIZER=1.")
    encoding = load_tokenizer(experiment.LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
    assert encoding.name == "o200k_harmony"
    assert encoding.encode_ordinary("Hello, world!") == [13225, 11, 2375, 0]
    request = AnswerRequest(query="What applies?")
    messages = context.build_messages(request, {"limitations": []}, {})
    expected = len(encoding.encode_ordinary(context._json({"messages": messages, "schema": context.RESPONSE_SCHEMA})))
    assert model_input_estimate(messages, request.query, encoding) == expected + 519
