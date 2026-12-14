import asyncio
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import numpy as np
import pytest

from apps.api.app.main import app
from apps.api.app.retrieval.corpus import CorpusError, load_frozen_corpus
from apps.api.app.retrieval.database import DatabaseUnavailable, NoActiveSnapshot
from apps.api.app.retrieval.embeddings import (
    DIMENSION, QUERY_INSTRUCTION, EmbeddingService, InferenceError, InvalidText, ModelUnavailable,
    format_query, validate_vectors,
)
from apps.api.app.retrieval.service import RetrievalResult, retrieval_service
from scripts.documents import ROOT
from scripts.preprocessing.tokenization import tokenizer


def vector(index=0):
    result = np.zeros(DIMENSION, dtype=np.float32)
    result[index] = 1
    return result


class Tensor:
    """The tokenizer-facing tensor operations used by the service."""
    def __init__(self, values):
        self.values = np.asarray(values)

    def bool(self):
        return self.values.astype(bool)

    def __getitem__(self, key):
        return Tensor(self.values[key])

    def sum(self, *, dim):
        return Tensor(self.values.sum(axis=dim))

    def tolist(self):
        return self.values.tolist()


class FakeTokenizerModel:
    def __init__(self):
        self.inputs = []

    def preprocess(self, texts, *, processing_kwargs):
        assert processing_kwargs == {"text": {"truncation": False, "add_special_tokens": True}}
        self.inputs.extend(texts)
        ids = [tokenizer().encode(text, add_special_tokens=True).ids for text in texts]
        length = max(map(len, ids))
        return {
            "input_ids": Tensor([row + [0] * (length - len(row)) for row in ids]),
            "attention_mask": Tensor([[1] * len(row) + [0] * (length - len(row)) for row in ids]),
        }


def test_lazy_model_load_query_format_and_document_batch_order(monkeypatch):
    service = EmbeddingService(batch_size=2)
    model = FakeTokenizerModel()
    load = Mock(return_value=model)
    monkeypatch.setattr(service, "_load_model", load)
    monkeypatch.setattr(service, "_encode", lambda _, features, count: np.stack([
        vector(row[1] % DIMENSION) for row in features["input_ids"].tolist()
    ]))
    load.assert_not_called()
    texts = [" Alpha ", "Beta", "Gamma"]
    output = service.embed_documents(texts)
    assert model.inputs == texts
    assert len(output) == len(texts)
    for text, embedding in zip(texts, output, strict=True):
        token = tokenizer().encode(text).ids[1]
        np.testing.assert_array_equal(embedding, vector(token % DIMENSION))
    service.embed_query(QUERY_INSTRUCTION * 2 + "Where do I register?")
    assert model.inputs[-1] == QUERY_INSTRUCTION + "Where do I register?"
    load.assert_called_once()
    assert service.configuration_id == EmbeddingService(batch_size=64, cpu_threads=2).configuration_id


@pytest.mark.parametrize("text", ["", " ", "\0", QUERY_INSTRUCTION, "\ud800", None])
def test_invalid_query(text):
    with pytest.raises(InvalidText):
        format_query(text)


def test_length_and_runtime_tokenizer_disagreement(monkeypatch):
    service = EmbeddingService()
    load = Mock(return_value=FakeTokenizerModel())
    monkeypatch.setattr(service, "_load_model", load)
    text = "book " * 505
    with pytest.raises(InvalidText, match="including the instruction"):
        service.embed_query(text)
    load.assert_not_called()
    service.verify_document_tokens([text], [507])
    with pytest.raises(InvalidText, match="512-token"):
        service.verify_document_tokens(["book " * 511], [513])
    with pytest.raises(InferenceError, match="disagree"):
        service.verify_document_tokens(["book"], [4])
    with pytest.raises(InferenceError, match="disagree"):
        service.validate_tokens(["book"], [101, 999, 102], [3], [3])
    with pytest.raises(InvalidText, match="align"):
        service.verify_document_tokens(["book"], [])
    with pytest.raises(InvalidText, match="sequence"):
        service.embed_documents([])


@pytest.mark.parametrize("bad", [
    np.zeros((1, DIMENSION), dtype=np.float32),
    np.full((1, DIMENSION), np.inf, dtype=np.float32),
    np.full((1, DIMENSION), np.nan, dtype=np.float32),
    vector().astype(np.float64)[None, :],
    vector()[None, :-1],
    np.stack([vector(), vector(1)]),
    vector()[None, :] * 0.99,
])
def test_invalid_vectors(bad):
    with pytest.raises(InferenceError):
        validate_vectors(bad, 1)


def test_inference_wraps_model_failure(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))
    model = Mock(side_effect=ValueError("internal error"))
    with pytest.raises(InferenceError, match=r"BGE inference failed \(ValueError\)"):
        EmbeddingService._encode(model, {}, 1)


def test_frozen_loader_rejects_first_changed_input(tmp_path):
    (tmp_path / "data").mkdir()
    baseline = ROOT / "data/preprocessing_baseline.json"
    (tmp_path / "data" / baseline.name).write_bytes(baseline.read_bytes())
    (tmp_path / "data/manifest.json").write_text("[]", encoding="utf-8")
    with pytest.raises(CorpusError, match="hash mismatch: data/manifest.json"):
        load_frozen_corpus(tmp_path)


def request(method, path, payload=None):
    async def call():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=payload)
    return asyncio.run(call())


@pytest.fixture
def mocked_retrieval():
    service = Mock()
    app.dependency_overrides[retrieval_service] = lambda: service
    try:
        yield service
    finally:
        app.dependency_overrides.pop(retrieval_service)


def test_typed_retrieval_and_empty_results(mocked_retrieval):
    def result(payload):
        return RetrievalResult(
            snapshot_id="a" * 64, configuration_id="b" * 64, strategy=payload.strategy,
            filters=payload.filters, limitations={"limitations": []}, results=[],
            timings=dict(query_embedding_ms=1, database_search_ms=2, end_to_end_ms=3),
        )
    mocked_retrieval.retrieve.side_effect = result
    response = request("POST", "/retrieve", {"query": "semester dates", "strategy": "fixed",
                                           "filters": {"programme": " B.Tech "}})
    assert response.status_code == 200
    assert response.json()["results"] == []
    assert response.json()["filters"]["programme"] == "B.Tech"
    assert mocked_retrieval.retrieve.call_args.args[0].top_k == 5


@pytest.mark.parametrize("change", [
    {"query": " "}, {"query": "x" * 8193}, {"strategy": "hybrid"}, {"top_k": 0}, {"top_k": 51},
    {"top_k": "4"}, {"filters": {"unknown": True}}, {"filters": {"cohort": "   "}},
    {"filters": {"programme": "one\ntwo"}}, {"filters": {"curriculum_year": "2025"}},
    {"configuration_id": "unknown"},
])
def test_request_validation_does_not_call_dependencies(change, mocked_retrieval):
    response = request("POST", "/retrieve", {"query": "test", "strategy": "fixed"} | change)
    assert response.status_code == 422
    mocked_retrieval.retrieve.assert_not_called()


@pytest.mark.parametrize(("error", "status", "detail"), [
    (DatabaseUnavailable, 503, "Retrieval database unavailable."),
    (ModelUnavailable, 503, "Local embedding model unavailable."),
    (NoActiveSnapshot, 503, "No active corpus snapshot for the embedding configuration."),
    (InferenceError, 500, "Embedding inference failed."),
    (InvalidText, 422, "Query exceeds the 512-token model limit."),
])
def test_safe_http_errors(mocked_retrieval, error, status, detail):
    mocked_retrieval.retrieve.side_effect = error(detail if error is InvalidText else "sensitive internal details")
    response = request("POST", "/retrieve", {"query": "test", "strategy": "fixed"})
    assert response.status_code == status
    assert response.json() == {"detail": detail}


def test_health_and_readiness_never_load_model(monkeypatch):
    from apps.api.app.db.readiness import database_ready

    load = Mock(side_effect=AssertionError("model should not initialize"))
    monkeypatch.setattr(EmbeddingService, "load_model", load)
    app.dependency_overrides[database_ready] = lambda: True
    try:
        assert request("GET", "/health").json() == {"status": "ok"}
        assert request("GET", "/ready").json() == {"status": "ready"}
    finally:
        app.dependency_overrides.pop(database_ready)
    load.assert_not_called()
