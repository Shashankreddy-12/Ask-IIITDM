"""Orchestrate retrieval, context, safety, generation, and citation resolution."""

from dataclasses import dataclass
from time import perf_counter

from ..retrieval.service import RetrievalRequest, RetrievalResult, RetrievalService, retrieval_service
from .context import DEFAULT_BUDGET, MAX_BUDGET, PROMPT_VERSION, RESPONSE_SCHEMA, Context, build_context
from .contracts import AnswerRequest, AnswerResult, GenerationSettings, TokenUsage
from .coverage import CLARIFY, CURRENT_UNKNOWN, EMPTY, Decision, assess_coverage
from .generation import Generator, GroqGenerator
from .public_context import provider_messages, public_qualifications
from .validation import resolve_citations, validate_completion


@dataclass
class AnswerTrace:
    """Caller-owned diagnostics. Never included in ordinary API responses."""

    retrieval: RetrievalResult | None = None
    context: Context | None = None
    stage: str = "retrieval"
    finish_reason: str | None = None
    usage: TokenUsage | None = None
    generation_ms: float | None = None


class AnswerService:
    def __init__(self, retriever: RetrievalService, generator: Generator, *, budget_tokens: int = DEFAULT_BUDGET,
                 settings: GenerationSettings | None = None):
        if not 1 <= budget_tokens <= MAX_BUDGET:
            raise ValueError("Answer budget is out of range.")
        self.retriever = retriever
        self.generator = generator
        self.budget_tokens = budget_tokens
        self.settings = settings or GenerationSettings()

    def answer(self, request: AnswerRequest, *, trace: AnswerTrace | None = None) -> AnswerResult:
        start = perf_counter()
        retrieval = self.retriever.retrieve(RetrievalRequest.model_validate(request.model_dump()))
        retrieval_ms = (perf_counter() - start) * 1000
        if trace is not None:
            trace.retrieval, trace.stage = retrieval, "context"
        context = build_context(request, retrieval, self.budget_tokens, self.settings.max_completion_tokens)
        if trace is not None:
            trace.context, trace.stage = context, "safety"
        coverage = assess_coverage(request, retrieval, context.admitted)
        decision = coverage.decision
        completion = None
        if decision is None:
            if trace is not None:
                trace.stage = "generation"
            messages = provider_messages(request, retrieval.limitations, context.admitted)
            completion = self.generator.generate(messages, RESPONSE_SCHEMA, self.settings)
            if trace is not None:
                trace.stage = "response_validation"
                trace.finish_reason = completion.finish_reason
                trace.usage = completion.usage
                trace.generation_ms = completion.elapsed_ms
            draft = validate_completion(completion, context.admitted)
            if draft.status == "insufficient_evidence":
                decision = Decision(draft.status, EMPTY)
            elif draft.status == "needs_clarification":
                decision = Decision(draft.status, CLARIFY)
            else:
                historical = any(context.admitted[key].document.document_id in coverage.historical_documents
                                 for key in draft.citation_ids)
                if historical and coverage.current_applicability_requested:
                    decision = Decision("insufficient_evidence", CURRENT_UNKNOWN)
                else:
                    text = draft.answer.strip()
                    if historical:
                        text = "The cited ordinance is historical. Its current applicability is unverified.\n\n" + text
                    decision = Decision(draft.status, text, tuple(draft.citation_ids))
            if trace is not None:
                trace.stage = "validated"
        return AnswerResult(
            status=decision.status, answer=decision.answer,
            citations=resolve_citations(list(decision.citations), context.admitted),
            qualifications=public_qualifications(coverage.qualifications), snapshot_id=retrieval.snapshot_id,
            embedding_configuration_id=retrieval.configuration_id, strategy=request.strategy,
            provider=self.generator.provider, model=self.generator.model,
            returned_model=completion.model if completion else None, generation_settings=self.settings,
            generation_attempts=completion.attempts if completion else 0, prompt_version=PROMPT_VERSION,
            retrieved_count=len(retrieval.results), admitted_count=len(context.admitted),
            estimated_input_tokens=context.estimated_input_tokens, context_budget_tokens=self.budget_tokens,
            retrieval_ms=retrieval_ms, generation_ms=completion.elapsed_ms if completion else None,
            total_ms=(perf_counter() - start) * 1000, usage=completion.usage if completion else None,
        )


def answer_service() -> AnswerService:
    from ..core.config import PipelineSettings

    settings = PipelineSettings()
    if settings.pipeline_mode == "advanced":
        from .advanced import build_advanced_answer_service

        return build_advanced_answer_service(settings)  # type: ignore[return-value]
    return AnswerService(retrieval_service(), GroqGenerator())
