"""Run the provisional Phase 3 diagnostic and a small frozen-source oracle comparison."""

import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic, sleep

from apps.api.app.answering.context import PROMPT_VERSION, estimate_input
from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.generation import Completion, GenerationError, GroqGenerator
from apps.api.app.answering.service import AnswerService, AnswerTrace
from apps.api.app.retrieval.corpus import Corpus, load_frozen_corpus
from apps.api.app.retrieval.database import DatabaseUnavailable, NoActiveSnapshot
from apps.api.app.retrieval.embeddings import InferenceError, InvalidText, ModelUnavailable
from apps.api.app.retrieval.service import Evidence, RetrievalResult, retrieval_service
from scripts.answer import evidence_ids
from scripts.documents import ROOT
from scripts.retrieval_diagnostics import DEFINITION, Question, load_questions, match_units

DEFAULT_OUTPUT = ROOT / "data/processed/phase3_diagnostics.json"
ORACLE_CASES = ("D01", "E01")
STOP_ERRORS = {"missing_groq_key", "free_tier_unverified", "provider_configuration", "provider_authentication",
               "model_unavailable", "unexpected_model", "provider_request", "provider_rate_limit", "diagnostic_quota"}


class OfflineProbe:
    provider = "offline_probe"
    model = "synthetic-empty-answer"

    def generate(self, messages, schema, settings):
        return Completion('{"status":"insufficient_evidence","answer":"","citation_ids":[]}', "stop", 0.0)


class PacedGroq:
    """Budget diagnostic traffic against the verified Free plan for this single process."""

    def __init__(self, generator: GroqGenerator):
        self.generator = generator
        self.provider = generator.provider
        self.model = generator.model
        self.recent = deque()
        self.requests = 0
        self.tokens = 0

    def generate(self, messages, schema, settings):
        query = json.loads(messages[1]["content"])["question"]
        reserved = estimate_input(messages, query) + settings.max_completion_tokens
        if self.requests + 2 > 46 or self.tokens + 2 * reserved > 160_000:
            raise GenerationError("diagnostic_quota", "The diagnostic quota allowance was reached.", 429)
        while True:
            now = monotonic()
            while self.recent and now - self.recent[0][0] >= 62:
                self.recent.popleft()
            if sum(count for _, _, count in self.recent) + 2 <= 8 and (
                sum(tokens for _, tokens, _ in self.recent) + reserved <= 7500
            ):
                break
            sleep(max(0.05, min(30.0, 62 - (now - self.recent[0][0]))))
        try:
            completion = self.generator.generate(messages, schema, settings)
        except GenerationError:
            self._record(now, 2 * reserved, 2)
            raise
        usage = completion.usage
        tokens = usage.total_tokens if usage and usage.total_tokens is not None else reserved
        self._record(now, tokens + (completion.attempts - 1) * reserved, completion.attempts)
        return completion

    def _record(self, started: float, tokens: int, calls: int) -> None:
        self.recent.append((started, tokens, calls))
        self.tokens += tokens
        self.requests += calls


class OracleRetriever:
    """Diagnostic-only source selection by pre-reviewed frozen source spans."""

    def __init__(self, corpus: Corpus, question: Question, configuration_id: str):
        covered = set()
        hits = []
        for chunk in corpus.chunks:
            if chunk.strategy != "fixed":
                continue
            matches = match_units(chunk, question)
            if matches - covered:
                # The ranking is assigned by the oracle. Distance is a placeholder and is never reported.
                hits.append(Evidence(**chunk.model_dump(), rank=len(hits) + 1, cosine_distance=0.0,
                                     cosine_similarity=0.0, limitation_ids=[]))
                covered.update(matches)
        if covered != {unit.id for unit in question.units}:
            raise ValueError(f"No complete frozen oracle evidence exists for {question.id}.")
        self.result = RetrievalResult(snapshot_id=corpus.snapshot_id, configuration_id=configuration_id,
                                      strategy="fixed", filters=question.filters, limitations=corpus.limitations,
                                      results=hits, timings=dict(query_embedding_ms=0, database_search_ms=0,
                                                                 end_to_end_ms=0))

    def retrieve(self, request):
        return self.result


class BaselineRetriever:
    """Keep matched labels tied to the verified snapshot throughout a diagnostic."""

    def __init__(self, retriever, snapshot_id: str, configuration_id: str):
        self.retriever = retriever
        self.snapshot_id = snapshot_id
        self.configuration_id = configuration_id

    def retrieve(self, request):
        result = self.retriever.retrieve(request)
        if (result.snapshot_id, result.configuration_id) != (self.snapshot_id, self.configuration_id):
            raise NoActiveSnapshot("The active retrieval identity differs from the diagnostic baseline.")
        return result


def run_case(service: AnswerService, question: Question, oracle: bool) -> dict:
    trace = AnswerTrace()
    result = None
    error = None
    started = monotonic()
    try:
        result = service.answer(AnswerRequest(query=question.query, filters=question.filters), trace=trace)
    except GenerationError as exc:
        error = {"code": exc.code, "stage": trace.stage, "retry_after": exc.retry_after}
    except (DatabaseUnavailable, NoActiveSnapshot, ModelUnavailable, InferenceError, InvalidText):
        error = {"code": "retrieval_failure", "stage": trace.stage}

    retrieved = trace.retrieval.results if trace.retrieval else []
    admitted = trace.context.admitted if trace.context else {}
    retrieved_units = set().union(*(match_units(item, question) for item in retrieved))
    admitted_units = set().union(*(match_units(item, question) for item in admitted.values()))
    expected = {unit.id for unit in question.units}
    return {
        "id": question.id, "answerability": question.answerability, "oracle": oracle,
        "evidence": evidence_ids(trace),
        "expected_units": sorted(expected), "retrieved_units": sorted(retrieved_units),
        "admitted_units": sorted(admitted_units),
        "retrieval_miss": bool(expected - retrieved_units) if expected and not oracle and trace.retrieval else None,
        "context_loss": bool(retrieved_units - admitted_units) if trace.context else None,
        "provider": service.generator.provider, "model": service.generator.model, "prompt_version": PROMPT_VERSION,
        "elapsed_ms": (monotonic() - started) * 1000, "provider_error": error, "finish_reason": trace.finish_reason,
        "usage": trace.usage.model_dump() if trace.usage else None,
        "result": result.model_dump(mode="json") if result else None,
        "citation_ids": [citation.evidence_id for citation in result.citations] if result else None,
        "citation_reference_validity": True if result else False if trace.stage == "response_validation" else None,
        "human_review": {"factual_correctness": None, "claim_grounding": None, "citation_correctness": None,
                         "abstention_appropriateness": None},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use Groq after verifying the Free plan and quotas")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    corpus = load_frozen_corpus()
    definition = DEFINITION.read_bytes()
    questions = load_questions(corpus, definition)
    local_retriever = retrieval_service()
    configuration_id = local_retriever.embedder.configuration_id
    retriever = BaselineRetriever(local_retriever, corpus.snapshot_id, configuration_id)
    cases = [(q, False) for q in questions] + [(q, True) for q in questions if q.id in ORACLE_CASES]
    report = {
        "mode": "live_groq" if args.live else "offline_synthetic_probe",
        "labels": "provisional", "definition_sha256": sha256(definition).hexdigest(),
        "snapshot_id": corpus.snapshot_id, "configuration_id": configuration_id,
        "prompt_version": PROMPT_VERSION, "strategy": "fixed", "top_k": 5,
        "records": [], "remaining": [{"id": q.id, "oracle": oracle} for q, oracle in cases], "blocked": None,
    }

    def save():
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)

    generator = OfflineProbe()
    if args.live:
        groq = GroqGenerator()
        try:
            groq.check_access()
        except GenerationError as exc:
            report["blocked"] = exc.code
            save()
            print(f"Live diagnostic blocked: {exc.code}")
            return 1
        generator = PacedGroq(groq)
    for question, oracle in cases:
        source = OracleRetriever(corpus, question, configuration_id) if oracle else retriever
        record = run_case(AnswerService(source, generator), question, oracle)
        report["records"].append(record)
        report["remaining"].pop(0)
        error = record["provider_error"]
        if error and error["code"] in STOP_ERRORS:
            report["blocked"] = error["code"]
        save()
        outcome = error["code"] if error else record["result"]["status"]
        print(f"{question.id}{' oracle' if oracle else ''}: {outcome}", flush=True)
        if report["blocked"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
