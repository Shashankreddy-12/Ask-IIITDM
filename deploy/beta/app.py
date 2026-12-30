"""Live ASGI entry point for the containerized single-server beta stack."""

import json
import logging
import os
from pathlib import Path
import re
from time import perf_counter

import psycopg
from fastapi import FastAPI
from psycopg.rows import dict_row

from apps.api.app.answering.advanced import (
    AdvancedAnswerService,
    build_tokenizer_estimator,
    load_cleaned_pages,
    load_pinned_tokenizer,
)
from apps.api.app.answering.generation import GroqGenerator
from apps.api.app.answering.quota import GenerationBudget
from apps.api.app.answering.routes import router as answer_router
from apps.api.app.answering.service import AnswerService, answer_service
from apps.api.app.core.config import GroqSettings, PipelineSettings
from apps.api.app.db.readiness import database_ready
from apps.api.app.main import health, ready
from apps.api.app.retrieval.advanced import AdvancedRetrievalService
from apps.api.app.retrieval.database import DatabaseUnavailable
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.routes import router as retrieve_router
from apps.api.app.retrieval.service import RetrievalService, retrieval_service
from deploy.staging.app import Operations

WORK_LIMIT = 3
WORK_TIMEOUT = 30
READER_SECRET = Path("/run/secrets/beta_reader_password")
GROQ_SECRET = Path("/run/secrets/groq_api_key")
logger = logging.getLogger("ask.beta")


def connect_beta():
    """Read-only connection using the isolated beta_reader secret."""
    if os.environ.get("DATABASE_URL"):
        raise DatabaseUnavailable("Unexpected DATABASE_URL in beta container.")
    try:
        password = READER_SECRET.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[a-f0-9]{64}", password):
            raise ValueError("Invalid beta DB credential format.")
        return psycopg.connect(
            host="db",
            dbname="ask_iiitdm_beta",
            user="beta_reader",
            password=password,
            connect_timeout=3,
            options="-c statement_timeout=5000 -c default_transaction_read_only=on",
            autocommit=True,
            row_factory=dict_row,
            application_name="ask-beta-reader",
        )
    except (OSError, ValueError, psycopg.Error):
        raise DatabaseUnavailable("Beta retrieval connection unavailable.") from None


def load_groq_settings() -> GroqSettings:
    """Read Groq API key from the mounted Docker secret file (never log or expose)."""
    try:
        key = GROQ_SECRET.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise RuntimeError(f"Beta Groq secret missing at {GROQ_SECRET}.") from exc
    if not key or key.startswith("REPLACE_"):
        raise RuntimeError("Beta Groq secret is empty or placeholder.")
    confirmed = os.environ.get("GROQ_FREE_TIER_CONFIRMED", "").strip().lower() in ("1", "true", "yes")
    return GroqSettings(_env_file=None, groq_api_key=key, groq_free_tier_confirmed=confirmed)


class _PipelineHeader:
    """Attach X-Ask-Pipeline and X-Ask-Answer-Mode for observable rollback."""

    def __init__(self, app, mode: str, answer_mode: str = "extractive"):
        self.app = app
        self.mode = mode.encode("ascii")
        self.answer_mode = answer_mode.encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def outgoing(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers = [(k, v) for k, v in headers if k.lower() != b"x-ask-generation"]
                headers.append((b"x-ask-pipeline", self.mode))
                headers.append((b"x-ask-answer-mode", self.answer_mode))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, outgoing)


def create_app(
    connection_factory=connect_beta,
    *,
    settings: PipelineSettings | None = None,
    generator_override=None,
    slots: int = WORK_LIMIT,
    deadline: int = WORK_TIMEOUT,
    eager_startup: bool = True,
):
    started = perf_counter()
    cfg = settings or PipelineSettings(_env_file=None)
    embedder = EmbeddingService(cpu_threads=2)
    # On the shared V2 free tier a student submission gets at most one provider call.
    generator = generator_override or GroqGenerator(
        settings_factory=load_groq_settings, retry_transient=cfg.answer_mode != "sections"
    )

    if eager_startup:
        # Fail fast at startup if any required secret or read-only asset is missing or invalid.
        if generator_override is None:
            load_groq_settings()
        embedder.embed_query("startup check")

    if cfg.pipeline_mode == "advanced":
        encoding = load_pinned_tokenizer(cfg.tokenizer_cache_dir)
        estimator = build_tokenizer_estimator(encoding)
        source_pages = load_cleaned_pages(cfg.cleaned_pages_path)
        retriever = AdvancedRetrievalService(
            embedder,
            connection_factory,
            reranker=None,
            promote_exact_identifiers=True,
            prioritize_policies=cfg.answer_mode == "grounded",
            section_context=cfg.answer_mode == "sections",
            bm25_k1=cfg.bm25_k1,
            bm25_b=cfg.bm25_b,
        )
        if cfg.answer_mode in {"grounded", "sections"}:
            from apps.api.app.answering.grounded import EvidencePlan, GroundedAnswerService
            from apps.api.app.answering.sections import SectionAnswerService

            service_class = SectionAnswerService if cfg.answer_mode == "sections" else GroundedAnswerService
            options = {}
            if cfg.answer_mode == "sections" and generator_override is None:
                options["generation_budget"] = GenerationBudget("/var/lib/ask-iiitdm/quota.sqlite3")
            answerer = service_class(
                retriever,
                generator,
                budget_tokens=cfg.context_budget_tokens,
                estimator=build_tokenizer_estimator(encoding, schema=EvidencePlan.model_json_schema()),
                source_pages=source_pages,
                **options,
            )
        else:
            answerer = AdvancedAnswerService(
                retriever,
                generator,
                budget_tokens=cfg.context_budget_tokens,
                estimator=estimator,
                source_pages=source_pages,
            )
    else:
        retriever = RetrievalService(embedder, connection_factory)
        answerer = AnswerService(retriever, generator, budget_tokens=cfg.context_budget_tokens)

    def ready_check():
        try:
            with connection_factory() as connection:
                return connection.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone() is not None
        except (psycopg.Error, DatabaseUnavailable):
            return False

    api = FastAPI(title="Ask-IIITDM beta", docs_url=None, redoc_url=None, openapi_url=None)
    api.add_api_route("/health", health, methods=["GET"])
    api.add_api_route("/ready", ready, methods=["GET"])
    api.include_router(answer_router)
    if cfg.answer_mode != "sections":
        api.include_router(retrieve_router)
    api.dependency_overrides[answer_service] = lambda: answerer
    api.dependency_overrides[retrieval_service] = lambda: retriever
    api.dependency_overrides[database_ready] = ready_check

    logger.info(json.dumps({
        "event": "beta_startup",
        "pipeline_mode": cfg.pipeline_mode,
        "answer_mode": cfg.answer_mode,
        "startup_ms": round((perf_counter() - started) * 1000, 1),
    }, separators=(",", ":")))
    return _PipelineHeader(Operations(api, slots=slots, deadline=deadline), cfg.pipeline_mode, cfg.answer_mode)


if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

app = create_app()
