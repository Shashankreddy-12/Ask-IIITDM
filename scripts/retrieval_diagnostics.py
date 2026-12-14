"""Compare fixed and structured evidence retrieval under the same live configuration."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import mean, median
from typing import Literal

from pydantic import BaseModel, Field

from apps.api.app.retrieval.corpus import Corpus, load_frozen_corpus
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.service import (
    Evidence, MetadataFilters, RetrievalRequest, RetrievalService, matches_filters,
)
from scripts.documents import ROOT
from scripts.preprocessing.models import Chunk, CleanedPage, Span

DEFINITION = ROOT / "eval/phase2_diagnostics.json"
KS = (1, 3, 5, 10)
STRATEGIES = ("fixed", "structured")
WARMUP = "When does semester course registration open?"


class Anchor(Span):
    anchor: str = Field(min_length=1)


class Unit(BaseModel):
    id: str
    spans: list[Anchor] = Field(min_length=1)


class Source(BaseModel):
    document_id: str
    pages: list[int]
    programme: str | None
    cohort: list[str] | None
    version: str | None
    curriculum_year: int | None


class Question(BaseModel):
    id: str
    category: Literal["direct", "paraphrase", "exact_term", "programme", "multi_page", "limitation"]
    query: str
    filters: MetadataFilters
    source: Source
    answerability: Literal["answerable", "conflicting", "withheld"]
    limitation_id: str | None
    justification: str
    units: list[Unit]


class Dataset(BaseModel):
    schema_version: Literal[1]
    questions: list[Question]


def load_questions(corpus: Corpus, definition: bytes) -> list[Question]:
    questions = Dataset.model_validate_json(definition).questions
    cleaned = ROOT / "data/processed/cleaned_pages.jsonl"
    data = cleaned.read_bytes()
    if sha256(data).hexdigest() != corpus.specification["hashes"]["data/processed/cleaned_pages.jsonl"]:
        raise ValueError("Diagnostic source offsets require the frozen cleaned page artifact.")
    pages = {(page.document_id, page.page): page for page in map(CleanedPage.model_validate_json, data.splitlines())}
    registry = {row["id"] for row in corpus.limitations["limitations"]}
    if len(questions) != len({question.id for question in questions}):
        raise ValueError("Duplicate diagnostic question ID.")
    for question in questions:
        scope = question.source
        document, _ = corpus.documents[scope.document_id]
        if (scope.programme, scope.cohort, scope.version, scope.curriculum_year) != (
            document.programme, document.applicable_batches, document.version_label, document.curriculum_year,
        ) or not matches_filters(document, question.filters):
            raise ValueError(f"Scope mismatch in {question.id}.")
        if ((question.answerability == "answerable") != (question.category != "limitation")
                or (question.answerability != "withheld") != bool(question.units)
                or (question.category == "limitation" and question.limitation_id not in registry)
                or len(question.units) != len({unit.id for unit in question.units})):
            raise ValueError(f"Inconsistent evidence or limitation label in {question.id}.")
        all_anchor_pages = sorted({span.page for unit in question.units for span in unit.spans})
        if question.units and scope.pages != all_anchor_pages:
            raise ValueError(f"Expected physical pages disagree in {question.id}.")
        for page in scope.pages:
            if (scope.document_id, page) not in pages:
                raise ValueError(f"Unknown source page in {question.id}.")
        for unit in question.units:
            for span in unit.spans:
                page = pages[scope.document_id, span.page]
                segment = page.segments[span.segment]
                if (page.status != "ready" or not segment.ready or span.end > len(segment.text)
                        or segment.text[span.start:span.end] != span.anchor):
                    raise ValueError(f"Evidence anchor mismatch in {question.id}/{unit.id}.")
    return questions


def match_units(hit: Chunk, question: Question) -> set[str]:
    if hit.document.document_id != question.source.document_id:
        return set()
    return {
        unit.id for unit in question.units
        if all(any((span.page, span.segment) == (anchor.page, anchor.segment)
                   and span.start <= anchor.start and span.end >= anchor.end for span in hit.sources)
               for anchor in unit.spans)
    }


def score_evidence(hits: list[Evidence], question: Question) -> dict:
    matched_at_rank = [match_units(hit, question) for hit in hits[:KS[-1]]]
    first = next((index for index, units in enumerate(matched_at_rank, 1) if units), None)
    covered = [set().union(*matched_at_rank[:k]) for k in KS]
    return {
        "first_rank": first,
        "hit_at_k": {k: bool(units) for k, units in zip(KS, covered, strict=True)},
        "recall_at_k": {k: len(units) / len(question.units) for k, units in zip(KS, covered, strict=True)},
        "reciprocal_rank_at_10": 1 / first if first else 0,
        "matched_units_at_10": sorted(covered[-1]),
    }


def _measurements(rows: list[dict]) -> dict:
    timing = {}
    for metric in ("query_embedding_ms", "database_search_ms", "end_to_end_ms"):
        values = sorted(run[metric] for row in rows for run in row["timings"])
        # Nearest-rank percentile.
        timing[metric] = {"median": median(values), "p95": values[(95 * len(values) - 1) // 100]}
    return timing


def summarize(rows: list[dict]) -> dict:
    answerable = [row for row in rows if row["answerability"] == "answerable"]
    return {
        "answerable": len(answerable),
        "hit_rate_at_k": {k: mean(row["evidence"]["hit_at_k"][k] for row in answerable) for k in KS},
        "mean_recall_at_k": {k: mean(row["evidence"]["recall_at_k"][k] for row in answerable) for k in KS},
        "mrr_at_10": mean(row["evidence"]["reciprocal_rank_at_10"] for row in answerable),
        "hit_at_10_by_category": {
            category: {"hit": sum(row["evidence"]["hit_at_k"][10] for row in answerable
                                  if row["category"] == category), "count": count}
            for category, count in Counter(row["category"] for row in answerable).items()
        },
        "timings": _measurements(rows),
        "scope_filter_violations": sum(row["scope_filter_violations"] for row in rows),
        "provenance_mismatches": sum(row["provenance_mismatches"] for row in rows),
        "registry_mismatches": sum(row["registry_mismatches"] for row in rows),
    }


def evaluate(service: RetrievalService, corpus: Corpus, questions: list[Question], runs: int) -> dict:
    frozen = {chunk.chunk_id: chunk.model_dump() for chunk in corpus.chunks}
    configuration_id = service.embedder.configuration_id
    records = {strategy: [] for strategy in STRATEGIES}
    for strategy in STRATEGIES:
        service.retrieve(RetrievalRequest(query=WARMUP, strategy=strategy, top_k=KS[-1],
                                          configuration_id=configuration_id))
    for index, question in enumerate(questions):
        by_strategy = {strategy: [] for strategy in STRATEGIES}
        for run in range(runs):
            order = STRATEGIES if (index + run) % 2 == 0 else STRATEGIES[::-1]
            for strategy in order:
                result = service.retrieve(RetrievalRequest(
                    query=question.query, strategy=strategy, filters=question.filters, top_k=KS[-1],
                    configuration_id=configuration_id,
                ))
                if result.snapshot_id != corpus.snapshot_id:
                    raise RuntimeError("Active snapshot changed or differs from the verified diagnostic corpus.")
                by_strategy[strategy].append(result)
        for strategy, results in by_strategy.items():
            hits = results[0].results
            if any([h.chunk_id for h in result.results] != [h.chunk_id for h in hits] for result in results):
                raise RuntimeError(f"Repeated ranks differ for {question.id}/{strategy}.")
            row = {
                "id": question.id, "category": question.category, "answerability": question.answerability,
                "timings": [result.timings.model_dump() for result in results],
                "scope_filter_violations": sum(
                    hit.strategy != strategy or not matches_filters(hit.document, question.filters)
                    for result in results for hit in result.results
                ),
                "provenance_mismatches": sum(
                    frozen.get(hit.chunk_id) != hit.model_dump(include=set(Chunk.model_fields))
                    for result in results for hit in result.results
                ),
                "registry_mismatches": sum(result.limitations != corpus.limitations for result in results),
                "hits": [{
                    "rank": hit.rank, "chunk_id": hit.chunk_id, "document_id": hit.document.document_id,
                    "pages": hit.pages, "distance": hit.cosine_distance, "similarity": hit.cosine_similarity,
                    "units": sorted(match_units(hit, question)), "limitation_ids": hit.limitation_ids,
                    "warnings": hit.warnings,
                } for hit in hits],
            }
            if question.answerability == "answerable":
                row["evidence"] = score_evidence(hits, question)
            else:
                row["limitation"] = {
                    "id": question.limitation_id,
                    "in_registry": any(entry["id"] == question.limitation_id
                                       for entry in results[0].limitations["limitations"]),
                    "linked_hit_ranks": [hit.rank for hit in hits if question.limitation_id in hit.limitation_ids],
                    "conflict_evidence_ranks": [hit.rank for hit in hits if match_units(hit, question)],
                }
            records[strategy].append(row)
    return {strategy: {"summary": summarize(rows), "questions": rows} for strategy, rows in records.items()}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/retrieval_diagnostics.json")
    args = parser.parse_args()
    corpus = load_frozen_corpus()
    definition = DEFINITION.read_bytes()
    questions = load_questions(corpus, definition)
    embedder = EmbeddingService()
    results = evaluate(RetrievalService(embedder), corpus, questions, args.runs)
    report = {
        "dataset_sha256": sha256(definition).hexdigest(), "runs": args.runs, "ks": KS,
        "warmup_query_per_strategy": WARMUP, "snapshot_id": corpus.snapshot_id, "corpus": corpus.specification,
        "configuration_id": embedder.configuration_id, "model": embedder.configuration, "runtime": embedder.runtime,
        "host": {"platform": platform.platform(), "processor": platform.processor(), "logical_cpus": os.cpu_count()},
        "results": results,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({strategy: results[strategy]["summary"] for strategy in STRATEGIES}, indent=2))
    print(f"Full per-question results: {args.output}")


if __name__ == "__main__":
    main()
