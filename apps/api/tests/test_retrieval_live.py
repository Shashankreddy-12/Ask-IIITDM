"""Opt-in live PostgreSQL and offline cached-model checks."""

from dataclasses import replace
import os
from uuid import uuid4

import numpy as np
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
import pytest

from apps.api.app.core.config import Settings
from apps.api.app.retrieval.corpus import Corpus, identity
from apps.api.app.retrieval.database import INGESTION_LOCK, NoActiveSnapshot, connect, migrate, vector_connection
from apps.api.app.retrieval.embeddings import DIMENSION, EmbeddingService, InferenceError, InvalidText, validate_vectors
from apps.api.app.retrieval.ingestion import IngestionError, ingest
from apps.api.app.retrieval.service import MetadataFilters, RetrievalRequest, RetrievalService
from scripts.documents import Document
from scripts.preprocessing.models import Chunk
from scripts.retrieval_diagnostics import Question, match_units, score_evidence


def document(name, programme=None, applicable_batches=None):
    return Document(
        document_id=name, title=name, document_type="ordinance", programme=programme, department=None,
        curriculum_year=None, publication_date=None, effective_from=None, effective_to=None,
        applicable_batches=applicable_batches, academic_term=None, version_label="Test",
        source_url=f"https://www.iiitdm.ac.in/{name}.pdf", filename=f"{name}.pdf",
        metadata_verification_status="partial", verification_notes="Historical applicability unverified.",
    )


def chunk(doc, label, strategy):
    return Chunk(
        chunk_id=identity(label), document=doc, sha256=identity(doc.document_id), strategy=strategy,
        embedding_text=label, pages=[1, 2], page_start=1, page_end=2, section_path=["R.1"],
        sources=[dict(page=1, segment=0, start=0, end=7), dict(page=2, segment=4, start=1, end=8)],
        token_count=3, methods=["visual_review"], config=dict(size=400, overlap=50),
        warnings=["Continued evidence; applicability unverified."],
    )


def fixture_corpus():
    docs = [document("alpha", "B.Tech"), document("beta", "Dual Degree"),
            document("shared", applicable_batches=["All UG, DD and PG batches"]), document("unknown")]
    labels = (("exact", "fixed"), ("tie", "fixed"), ("orthogonal", "fixed"), ("unknown-scope", "fixed"),
              ("structured-exact", "structured"))
    chunks = tuple(chunk(doc, *label) for doc, label in zip(docs + docs[:1], labels, strict=True))
    return Corpus(
        specification={"name": "synthetic", "hashes": {}, "pdf_hashes": {}},
        limitations={"limitations": [{"id": "historical", "sources": [{"document_id": "alpha", "pages": [2]}]}]},
        documents={doc.document_id: (doc, identity(doc.document_id)) for doc in docs},
        chunks=chunks,
    )


class FixtureEmbedder:
    batch_size = 1
    runtime = {"fixture": True}

    def __init__(self, name="fixture", fail_on=None):
        self.configuration = {"model": name, "dimension": DIMENSION}
        self.configuration_id = identity(self.configuration)
        self.fail_on = fail_on
        self.generated = []
        self.token_checked = []

    @staticmethod
    def embed_query(query):
        vector = np.zeros(DIMENSION, dtype=np.float32)
        vector[0] = 1
        return vector

    @staticmethod
    def vector_for(text):
        vector = np.zeros(DIMENSION, dtype=np.float32)
        if text == "orthogonal":
            vector[1] = 1
        elif text == "unknown-scope":
            vector[0], vector[1] = 0.6, 0.8
        else:
            vector[0] = 1
        return vector

    def embed_documents(self, texts, counts):
        if self.fail_on in texts:
            raise InferenceError("Synthetic inference failure.")
        self.generated.extend(texts)
        return np.stack([self.vector_for(text) for text in texts])

    def verify_document_tokens(self, texts, counts):
        self.token_checked.extend(texts)


@pytest.fixture
def live_database():
    if os.environ.get("ASK_IIITDM_LIVE_DB") != "1":
        pytest.skip("Set ASK_IIITDM_LIVE_DB=1 to run an isolated PostgreSQL test database.")
    admin_url = Settings().database_url.get_secret_value()
    name = "iiitdm_phase2_test_" + uuid4().hex
    with connect() as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            def factory():
                return psycopg.connect(admin_url, dbname=name, connect_timeout=3, autocommit=True, row_factory=dict_row)
            with factory() as test:
                test.execute("CREATE EXTENSION vector")
                assert migrate(test)["applied"]
                assert not migrate(test)["applied"]
            yield factory
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def lookup(service, strategy="fixed", top_k=10, **filters):
    return service.retrieve(RetrievalRequest(
        query="query", strategy=strategy, top_k=top_k, filters=MetadataFilters(**filters),
    ))


def test_live_ingest_search_and_scope(live_database):
    corpus, model = fixture_corpus(), FixtureEmbedder()
    service = RetrievalService(model, live_database)
    with pytest.raises(NoActiveSnapshot):
        lookup(service)
    first = ingest(model, corpus_loader=lambda: corpus, connection_factory=live_database)
    repeated = ingest(model, corpus_loader=lambda: corpus, connection_factory=live_database)
    assert first.generated == repeated.reused == 5
    assert first.reused == repeated.generated == 0
    assert len(model.generated) == len(model.token_checked) == 5
    assert first.indexed_counts == repeated.indexed_counts == {"fixed": 4, "structured": 1}
    assert repeated.vector_checks["count"] == 5

    actual = lookup(service)
    with pytest.raises(InvalidText, match="incompatible"):
        service.retrieve(RetrievalRequest(query="query", strategy="fixed", configuration_id="c" * 64))
    query = model.embed_query("q").astype(np.float64)
    expected = []
    for c in corpus.chunks:
        if c.strategy == "fixed":
            v = model.vector_for(c.embedding_text).astype(np.float64)
            expected.append((1 - np.dot(v, query) / (np.linalg.norm(v) * np.linalg.norm(query)), c.chunk_id))
    expected.sort()
    assert [h.chunk_id for h in actual.results] == [key for _, key in expected]
    np.testing.assert_allclose([h.cosine_distance for h in actual.results], [d for d, _ in expected], atol=1e-6)
    assert [h.rank for h in actual.results] == [1, 2, 3, 4]
    assert lookup(service, top_k=1).results == actual.results[:1]
    assert {h.strategy for h in lookup(service, strategy="structured").results} == {"structured"}
    assert [h.document.document_id for h in lookup(service, programme="B.Tech").results] == ["alpha"]
    assert not lookup(service, programme="Tech").results
    assert not lookup(service, programme="B.Tech", cohort="All UG, DD and PG batches").results
    assert not lookup(service, cohort="UG").results
    assert [h.document.document_id for h in lookup(service, cohort="All UG, DD and PG batches").results] == ["shared"]
    assert not lookup(service, document_id="unknown", cohort="All UG, DD and PG batches").results
    assert not lookup(service, version_label="Missing").results
    assert len(lookup(service, version_label="Test", document_type="ordinance").results) == 4
    assert not lookup(service, curriculum_year=2025).results
    hit = lookup(service, document_id="alpha").results[0]
    assert hit.model_dump(include=set(Chunk.model_fields)) == corpus.chunks[0].model_dump()
    assert hit.limitation_ids == ["historical"]
    assert actual.limitations == corpus.limitations

    with vector_connection(live_database) as connection:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            connection.execute("INSERT INTO retrieval.snapshot_chunks VALUES (%s, %s)",
                               (corpus.snapshot_id, "c" * 64))
        with pytest.raises(psycopg.errors.UniqueViolation):
            connection.execute("INSERT INTO retrieval.snapshot_chunks VALUES (%s, %s)",
                               (corpus.snapshot_id, hit.chunk_id))
        with pytest.raises(psycopg.errors.CheckViolation):
            connection.execute("""
                UPDATE retrieval.embeddings SET embedding = %s
                WHERE configuration_id = %s AND chunk_id = %s
            """, (np.zeros(DIMENSION, dtype=np.float32), model.configuration_id, hit.chunk_id))
        assert connection.execute("SELECT count(*) AS n FROM retrieval.embeddings").fetchone()["n"] == 5


def test_live_isolation_and_failure_recovery(live_database, monkeypatch):
    from apps.api.app.retrieval import ingestion

    original, model = fixture_corpus(), FixtureEmbedder()
    alternate = FixtureEmbedder("alternate")
    first_service, second_service = (RetrievalService(e, live_database) for e in (model, alternate))
    ingest(model, corpus_loader=lambda: original, connection_factory=live_database)
    with pytest.raises(NoActiveSnapshot):
        lookup(second_service)
    assert ingest(alternate, corpus_loader=lambda: original, connection_factory=live_database).generated == 5
    doc = original.chunks[0].document
    revision = replace(original, specification=original.specification | {"name": "new"},
                       chunks=original.chunks[1:] + (chunk(doc, "new", "fixed"), chunk(doc, "failure", "fixed")))
    broken = FixtureEmbedder(fail_on="failure")
    with pytest.raises(IngestionError, match="Synthetic inference failure"):
        ingest(broken, corpus_loader=lambda: revision, connection_factory=live_database)
    assert broken.generated == ["new"]
    assert lookup(first_service).snapshot_id == original.snapshot_id

    def reject_publication(*args, **kwargs):
        raise IngestionError("Publication validation failed after writes.")

    with monkeypatch.context() as patch:
        patch.setattr(ingestion, "_verify_publication", reject_publication)
        with pytest.raises(IngestionError, match="Publication validation failed after writes"):
            ingest(model, corpus_loader=lambda: revision, connection_factory=live_database)
    with live_database() as connection:
        assert connection.execute("SELECT count(*) AS n FROM retrieval.snapshots").fetchone()["n"] == 1
        assert connection.execute("SELECT count(*) AS n FROM retrieval.embeddings").fetchone()["n"] == 10
        connection.execute("SELECT pg_advisory_lock(%s)", (INGESTION_LOCK,))
        with pytest.raises(IngestionError, match="already running"):
            ingest(model, corpus_loader=lambda: revision, connection_factory=live_database)

    report = ingest(model, corpus_loader=lambda: revision, connection_factory=live_database)
    assert report.removed_from_previous == report.inactive_embeddings == 1
    assert report.generated == 2 and report.reused == 4
    latest = lookup(first_service)
    assert latest.snapshot_id == revision.snapshot_id
    assert original.chunks[0].chunk_id not in {h.chunk_id for h in latest.results}
    assert lookup(second_service).snapshot_id == original.snapshot_id
    assert original.chunks[0].chunk_id in {h.chunk_id for h in lookup(second_service).results}


@pytest.mark.skipif(os.environ.get("ASK_IIITDM_LIVE_MODEL") != "1", reason="Requires the cached BGE checkpoint.")
def test_cached_real_model():
    service = EmbeddingService(batch_size=1)
    documents = ["Check attendance for end-semester exams.", "Course registration dates"]
    vectors = service.embed_documents(documents)
    validate_vectors(vectors, 2)
    assert not np.array_equal(vectors[0], vectors[1])
    query = service.embed_query(documents[0])
    validate_vectors(query[None, :], 1)
    assert not np.array_equal(query, vectors[0])
    np.testing.assert_allclose(query, service.embed_query(documents[0]), rtol=1e-5, atol=1e-6)
    edge = service.embed_documents(["book " * 510], [512])
    validate_vectors(edge, 1)
    with pytest.raises(InvalidText, match="512-token"):
        service.embed_documents(["book " * 511], [513])


def test_evidence_offsets_exclude_same_page_distractors_and_deduplicate():
    sample = fixture_corpus().chunks[0]
    question = Question.model_validate(dict(
        id="unit", query="sample", category="multi_page", filters={}, answerability="answerable",
        limitation_id=None, justification="fixture",
        source=dict(document_id="alpha", pages=[1, 2], programme="B.Tech", cohort=None, version=None,
                    curriculum_year=None),
        units=[dict(id="continued", spans=[
            dict(page=1, segment=0, start=2, end=5, anchor="abc"),
            dict(page=2, segment=4, start=2, end=5, anchor="def"),
        ])],
    ))
    distractor = sample.model_copy(update={"sources": [sample.sources[0]]})
    assert not match_units(distractor, question)
    assert score_evidence([distractor, sample, sample], question)["recall_at_k"][3] == 1
    assert score_evidence([distractor, sample, sample], question)["reciprocal_rank_at_10"] == 0.5
