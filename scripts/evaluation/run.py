"""Run pinned evidence measurements and optional generation outside production."""

from collections import Counter, deque
from dataclasses import asdict
from hashlib import sha1, sha256
import json
from pathlib import Path
from subprocess import CalledProcessError, check_output
from time import monotonic, sleep
from typing import Literal

from pydantic import Field

from apps.api.app.answering import context
from apps.api.app.answering.contracts import AnswerRequest, GenerationSettings
from apps.api.app.answering.generation import GenerationError, GroqGenerator
from apps.api.app.answering.service import AnswerService, AnswerTrace
from apps.api.app.retrieval.database import DatabaseUnavailable, NoActiveSnapshot
from apps.api.app.retrieval.embeddings import InferenceError, InvalidText, ModelUnavailable
from apps.api.app.retrieval.service import (
    Digest, RetrievalRequest, RetrievalResult, Strategy, _evidence, matches_filters,
)
from scripts.answer_diagnostics import BaselineRetriever, STOP_ERRORS
from scripts.documents import ROOT
from .dataset import Case, LabelModel
from .metrics import average, covered_units, score_case, summarize_evidence
from .review import citation_identity, review_case, review_key, summarize_answers

BASELINE = ROOT / "eval/configs/phase3-baseline.json"
BASELINE_NAME = "phase3-production-baseline"
BASELINE_SHA256 = "68b4663667047b6878af2ebb4c8c3a33730a586ed9bb5c1e532a803027ef2354"
PRODUCTION_PATHS = (
    "apps/__init__.py", "apps/api/__init__.py", "apps/api/app", "apps/api/requirements.txt",
    "apps/api/requirements-retrieval.txt", "scripts/__init__.py", "scripts/documents.py",
    "scripts/preprocessing", "scripts/init-vector.sql", "docker-compose.yml",
)
RETRIEVAL_ERRORS = (DatabaseUnavailable, NoActiveSnapshot, ModelUnavailable, InferenceError, InvalidText)


class EvaluationConfig(LabelModel):
    schema_version: Literal[1]
    name: str
    production_commit: str = Field(pattern=r"^[a-f0-9]{40}$")
    snapshot_id: Digest
    embedding_configuration_id: Digest
    strategy: Strategy
    production_top_k: int = Field(ge=1, le=20)
    rank_pool_k: int = Field(ge=10, le=50)
    context_budget: int = Field(ge=1, le=context.MAX_BUDGET)
    context_estimator: Literal["phase3_serialized_utf8"]
    context_source_sha256: Digest
    prompt_sha256: Digest
    schema_sha256: Digest
    provider: str
    model: str
    generation_settings: GenerationSettings
    oracle_cases: list[str]

    def verify_runtime(self, snapshot_id: str, configuration_id: str) -> None:
        source = Path(context.__file__).read_bytes().replace(b"\r\n", b"\n")
        schema = json.dumps(context.RESPONSE_SCHEMA, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if (self.snapshot_id, self.embedding_configuration_id, self.context_source_sha256,
                self.prompt_sha256, self.schema_sha256, self.provider, self.model) != (
                snapshot_id, configuration_id, sha256(source).hexdigest(), context.PROMPT_VERSION,
                sha256(schema.encode()).hexdigest(), GroqGenerator.provider, GroqGenerator.model):
            raise ValueError("Frozen run manifest differs from source, corpus or provider configuration.")
        if self.production_top_k > self.rank_pool_k or self.generation_settings.max_completion_tokens >= self.context_budget:
            raise ValueError("Invalid run limits.")

def load_config(path: Path) -> tuple[EvaluationConfig, str]:
    content = path.read_bytes().replace(b"\r\n", b"\n")
    config = EvaluationConfig.model_validate_json(content)
    digest = sha256(content).hexdigest()
    configuration_kind(config, digest)
    return config, digest


def configuration_kind(config: EvaluationConfig, digest: str) -> str:
    if config.name == BASELINE_NAME and digest != BASELINE_SHA256:
        raise ValueError("The Phase 3 baseline name requires the exact approved configuration.")
    return "phase3_baseline_configuration" if digest == BASELINE_SHA256 else "experiment"


def production_source_differences(commit: str, root: Path = ROOT) -> set[str]:
    """Compare the working files directly with Git blobs, independent of index flags."""
    try:
        tree = check_output(["git", "ls-tree", "-rz", commit, "--", *PRODUCTION_PATHS], cwd=root)
        workspace = check_output(["git", "ls-files", "-z", "--cached", "--others",
                                  "--exclude-standard", "--", *PRODUCTION_PATHS], cwd=root)
    except (CalledProcessError, OSError) as exc:
        raise ValueError("Cannot inspect the configured production commit and workspace.") from exc
    expected = {}
    for entry in tree.decode().split("\0"):
        if entry:
            metadata, path = entry.split("\t", 1)
            _, kind, digest = metadata.split()
            if kind != "blob":
                raise ValueError(f"Unsupported production source entry: {path}")
            expected[path] = digest
    current = {path for path in workspace.decode().split("\0") if path}
    differences = current ^ expected.keys()
    for path, digest in expected.items():
        checked = root / path
        if checked.is_symlink() or not checked.is_file():
            differences.add(path)
            continue
        content = checked.read_bytes()
        normalized = content.replace(b"\r\n", b"\n")
        if not any(sha1(f"blob {len(value)}\0".encode() + value).hexdigest() == digest
                   for value in (content, normalized)):
            differences.add(path)
    if not expected:
        raise ValueError("Production source differs from the configured commit: empty source tree")
    return differences


def verify_production_source(commit: str, root: Path = ROOT) -> None:
    differences = production_source_differences(commit, root)
    if differences:
        raise ValueError("Production source differs from the configured commit: " + ", ".join(sorted(differences)))


class RecordedRetriever:
    def __init__(self, retrieval: RetrievalResult):
        self.retrieval = retrieval

    def retrieve(self, request):
        return self.retrieval


def request_for(case: Case, config: EvaluationConfig) -> AnswerRequest:
    return AnswerRequest(query=case.query, strategy=config.strategy, top_k=config.production_top_k,
                         filters=case.filters, configuration_id=config.embedding_configuration_id)


def retrieve_rankings(retriever, request: AnswerRequest, config: EvaluationConfig):
    base = request.model_dump()
    try:
        production = retriever.retrieve(RetrievalRequest.model_validate(base))
    except RETRIEVAL_ERRORS as exc:
        raise RankingFailure("production_retrieval_unavailable") from exc
    if request.top_k == config.rank_pool_k:
        return production, production
    try:
        expanded = retriever.retrieve(RetrievalRequest.model_validate(base | {"top_k": config.rank_pool_k}))
    except RETRIEVAL_ERRORS as exc:
        raise RankingFailure("expanded_retrieval_unavailable", production) from exc
    if [item.chunk_id for item in production.results] != [
        item.chunk_id for item in expanded.results[:request.top_k]
    ]:
        raise RankingFailure("ranking_prefix_mismatch", production, expanded)
    return production, expanded


class RankingFailure(RuntimeError):
    def __init__(self, code, production=None, expanded=None):
        super().__init__(code)
        self.production = production
        self.expanded = expanded


def oracle_retrieval(case: Case, request: AnswerRequest, corpus, config: EvaluationConfig) -> RetrievalResult:
    """Select complete source units from the freeze, independent of rankings."""
    chosen = []
    uncovered = {unit.id for unit in case.evidence}
    eligible = [chunk for chunk in corpus.chunks if chunk.strategy == request.strategy
                and chunk.document.document_id in case.sources and matches_filters(chunk.document, case.filters)]
    while uncovered and len(chosen) < request.top_k:
        counts = [(chunk, covered_units([chunk], case.evidence, "strict") & uncovered) for chunk in eligible]
        if not counts:
            break
        chunk, covered = min(counts, key=lambda row: (-len(row[1]), row[0].token_count, row[0].chunk_id))
        if not covered:
            break
        uncovered -= covered
        chosen.append(chunk)
    if uncovered or not chosen:
        raise ValueError(f"Oracle requires an independently anchored complete source unit for {case.id}.")
    rows = []
    for chunk in chosen:
        fields = {"chunk_id", "sha256", "strategy", "embedding_text", "token_count"}
        rows.append(chunk.model_dump(include=fields) | {
            "distance": 0.0, "metadata": chunk.document.model_dump(),
            "provenance": chunk.model_dump(exclude=fields | {"document"}),
        })
    return RetrievalResult(snapshot_id=corpus.snapshot_id, configuration_id=config.embedding_configuration_id,
                           strategy=request.strategy, filters=request.filters, limitations=corpus.limitations,
                           results=_evidence(rows, corpus.limitations),
                           timings={"query_embedding_ms": 0, "database_search_ms": 0, "end_to_end_ms": 0})


def chunk_record(item, *, include_text=False) -> dict:
    excluded = set() if include_text else {"embedding_text"}
    return item.model_dump(mode="json", exclude=excluded)


def case_timing(production, expanded, *, elapsed, generation=None, answer=None, quota_wait=0.0):
    retrieval = production.timings.end_to_end_ms if production is not None else None
    replay = answer.total_ms - answer.retrieval_ms if answer is not None else None
    return {
        "evaluation_elapsed_ms": elapsed,
        "production_retrieval_ms": retrieval,
        "expanded_retrieval_ms": expanded.timings.end_to_end_ms if expanded is not None else None,
        "generation_ms": generation,
        "quota_wait_ms": quota_wait,
        "production_end_to_end_estimate_ms": (
            retrieval + max(0.0, replay - quota_wait) if retrieval is not None and replay is not None else None
        ),
    }


def saved_timing(row: dict) -> dict:
    if "timing_ms" in row:
        return row["timing_ms"]
    return {
        "evaluation_elapsed_ms": row.get("elapsed_ms"),
        "production_retrieval_ms": (row.get("retrieval_timing_ms") or {}).get("end_to_end_ms")
        if not row["oracle"] else None,
        "expanded_retrieval_ms": (row.get("expanded_rank_timing_ms") or {}).get("end_to_end_ms"),
        "generation_ms": row.get("generation_ms"),
        "quota_wait_ms": None,
        "production_end_to_end_estimate_ms": None,
    }


def run_case(case: Case, config: EvaluationConfig, retriever, *, generator=None,
             oracle: bool = False, judgments=None) -> dict:
    request = request_for(case, config)
    trace = AnswerTrace()
    row = {"id": case.id, "category": case.category, "oracle": oracle, "answerability": case.answerability,
           "answer": None, "error": None, "evidence": None, "citation_identity": None}
    started = monotonic()
    try:
        production, ranked = ((retriever.retrieve(request),) * 2 if oracle
                              else retrieve_rankings(retriever, request, config))
    except RankingFailure as exc:
        return row | {"error": {"stage": "retrieval", "code": str(exc)},
                      "timing_ms": case_timing(exc.production, exc.expanded, elapsed=(monotonic() - started) * 1000)}
    answer = None
    quota_started = getattr(generator, "quota_wait_ms", 0.0)
    if generator is None:
        trace.retrieval = production
        trace.context = context.build_context(request, production, config.context_budget,
                                              config.generation_settings.max_completion_tokens)
    else:
        try:
            answer = AnswerService(RecordedRetriever(production), generator, budget_tokens=config.context_budget,
                                   settings=config.generation_settings).answer(request, trace=trace)
            row["answer"] = answer.model_dump(mode="json")
            row["citation_identity"] = citation_identity(answer, trace.context.admitted)
        except GenerationError as exc:
            stage = "blocked" if exc.code in STOP_ERRORS or exc.code == "evaluation_blocked" else trace.stage
            row["error"] = {"stage": stage, "code": exc.code}
    context_result = trace.context
    quota_wait = getattr(generator, "quota_wait_ms", 0.0) - quota_started
    row.update({
        "evidence": score_case(case, ranked.results, list(context_result.admitted.values()), judgments,
                               production_k=request.top_k),
        "ranked": [chunk_record(item) for item in ranked.results],
        "production_top_k": request.top_k,
        "admitted": {key: chunk_record(item, include_text=True) for key, item in context_result.admitted.items()},
        "excluded": [asdict(item) for item in context_result.excluded],
        "estimated_input_units": context_result.estimated_input_tokens,
        "retrieval_timing_ms": production.timings.model_dump(),
        "usage": trace.usage.model_dump() if trace.usage else None,
        "retrieved_count": len(production.results),
        "admitted_count": len(context_result.admitted),
        "excluded_count": len(context_result.excluded),
    })
    row["timing_ms"] = case_timing(
        None if oracle else production, ranked if ranked is not production else None,
        elapsed=(monotonic() - started) * 1000, generation=trace.generation_ms,
        answer=answer, quota_wait=quota_wait,
    )
    return row


class PacedGenerator:
    """Conservatively reserve each actual SDK attempt, including retries."""

    provider = GroqGenerator.provider
    model = GroqGenerator.model

    def __init__(self, request_limit: int, token_limit: int, *, clock=monotonic, wait=sleep):
        self.request_limit, self.token_limit = request_limit, token_limit
        self.clock, self.wait = clock, wait
        self.requests = 0
        self.tokens = 0
        self.quota_wait_ms = 0.0
        self.recent = deque()
        self.reserved = 0
        self.blocked = None
        self.driver = GroqGenerator(wait=self._before_retry)

    def _reserve(self):
        if self.requests >= self.request_limit or self.tokens + self.reserved > self.token_limit or self.reserved > 7500:
            raise GenerationError("diagnostic_quota", "Evaluation allocation reached.", 429)
        while True:
            now = self.clock()
            while self.recent and now - self.recent[0][0] >= 62:
                self.recent.popleft()
            if len(self.recent) < 8 and sum(amount for _, amount in self.recent) + self.reserved <= 7500:
                break
            self.wait(max(0.05, min(30.0, 62 - (now - self.recent[0][0]))))
            self.quota_wait_ms += (self.clock() - now) * 1000
        self.recent.append((now, self.reserved))
        self.requests += 1
        self.tokens += self.reserved

    def _before_retry(self, delay: float):
        self.wait(delay)
        self._reserve()

    def generate(self, messages, schema, settings):
        if self.blocked:
            raise GenerationError("evaluation_blocked", "Remaining hosted cases are deferred.", 503)
        query = json.loads(messages[1]["content"])["question"]
        self.reserved = context.estimate_input(messages, query) + settings.max_completion_tokens
        try:
            self._reserve()
            completion = self.driver.generate(messages, schema, settings)
        except GenerationError as exc:
            if exc.code in STOP_ERRORS:
                self.blocked = exc.code
            raise
        if completion.usage and completion.usage.total_tokens is not None:
            started, reserved = self.recent.pop()
            used = completion.usage.total_tokens
            self.recent.append((started, used))
            self.tokens += used - reserved
        return completion


def summarize(rows: list[dict], cases: dict[str, Case], pool_k: int, judgments=None) -> dict:
    judgments = judgments or {}
    regular = [row for row in rows if not row["oracle"]]
    groups = {"overall": regular} | {
        category: [row for row in regular if row["category"] == category]
        for category in sorted({row["category"] for row in regular})
    }
    result = {}
    for key, group in groups.items():
        reviews = [review_case(cases[row["id"]], row, judgments.get(review_key(row))) for row in group]
        result[key] = {
            "evidence": summarize_evidence(
                [row | {"has_expected_units": bool(cases[row["id"]].evidence)} for row in group], pool_k),
            "answers": summarize_answers(group, reviews),
            "production_counts": {field: sum(row.get(field, 0) for row in group)
                                  for field in ("retrieved_count", "admitted_count", "excluded_count")},
            "exclusions": dict(Counter(item["reason"] for row in group for item in row.get("excluded", ()))),
            "estimated_input_units": average(row.get("estimated_input_units") for row in group),
            "timing_ms": {field: average(saved_timing(row).get(field) for row in group)
                          for field in saved_timing({"oracle": False})},
            "reported_tokens": sum((row.get("usage") or {}).get("total_tokens") or 0 for row in group),
        }
    oracle = [row for row in rows if row["oracle"]]
    if oracle:
        result["oracle_answers"] = summarize_answers(
            oracle, [review_case(cases[row["id"]], row, judgments.get(review_key(row))) for row in oracle],
        )
    return result


def pinned_retriever(retriever, config):
    return BaselineRetriever(retriever, config.snapshot_id, config.embedding_configuration_id)
