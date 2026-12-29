"""Answer API and provider output contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from scripts.preprocessing.models import Span

from ..retrieval.service import Digest, RetrievalRequest

AnswerStatus = Literal["answered", "insufficient_evidence", "conflicting_evidence", "needs_clarification"]
AnswerDisposition = Literal["answer", "clarify", "out_of_scope", "not_found", "conflict"]


class AnswerRequest(RetrievalRequest):
    strategy: Literal["fixed", "structured"] = "fixed"
    top_k: int = Field(default=5, ge=1, le=20)


class ModelAnswer(BaseModel):
    # Keep grounded dispositions on AnswerResult, outside the frozen baseline schema.
    model_config = ConfigDict(extra="forbid", strict=True)

    status: AnswerStatus
    answer: str = Field(description="Answer text with each supporting ID written inline as [S1], [S2], etc. "
                                    "Use an empty string for insufficient evidence or clarification.")
    citation_ids: list[str] = Field(description="Only IDs already written in square brackets in answer, "
                                              "deduplicated in order of first appearance.")


class Citation(BaseModel):
    evidence_id: str
    document_id: str
    document_hash: Digest
    title: str
    source_url: str
    chunk_id: Digest
    pages: list[int]
    sources: list[Span]
    programme: str | None
    applicable_batches: list[str] | None
    version_label: str | None
    curriculum_year: int | None
    academic_term: str | None
    effective_from: str | None
    effective_to: str | None
    warnings: list[str]
    limitation_ids: list[str]
    quotes: list[str] = Field(default_factory=list)


class Qualification(BaseModel):
    id: str
    detail: str


class TokenUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    reasoning_tokens: int | None = None


class GenerationSettings(BaseModel, frozen=True):
    reasoning_effort: Literal["low"] = "low"
    temperature: Literal[0] = 0
    max_completion_tokens: int = Field(default=1024, ge=1, le=1024)


class AnswerResult(BaseModel):
    status: AnswerStatus
    disposition: AnswerDisposition | None = None
    answer: str
    citations: list[Citation]
    qualifications: list[Qualification]
    snapshot_id: Digest
    embedding_configuration_id: Digest
    strategy: Literal["fixed", "structured"]
    provider: str
    model: str
    returned_model: str | None
    generation_settings: GenerationSettings
    generation_attempts: int
    prompt_version: str
    retrieved_count: int
    admitted_count: int
    estimated_input_tokens: int
    context_budget_tokens: int
    retrieval_ms: float
    generation_ms: float | None
    total_ms: float
    usage: TokenUsage | None
