"""Isolated ASGI entry point for the loopback staging deployment."""

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import psycopg
from fastapi import FastAPI
from psycopg.rows import dict_row
from starlette.responses import JSONResponse

from apps.api.app.answering.generation import Completion
from apps.api.app.answering.routes import router as answer_router
from apps.api.app.answering.service import AnswerService, answer_service
from apps.api.app.db.readiness import database_ready
from apps.api.app.main import health, ready
from apps.api.app.retrieval.database import DatabaseUnavailable
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.routes import router as retrieve_router
from apps.api.app.retrieval.service import RetrievalService, retrieval_service

BODY_LIMIT = 24 * 1024
WORK_LIMIT = 3
BODY_TIMEOUT = 8
WORK_TIMEOUT = 15
ROUTES = {"/health", "/ready", "/answer", "/retrieve"}
RAG_ROUTES = {"/answer", "/retrieve"}
logger = logging.getLogger("ask.staging")


def connect_stage():
    """Only the staging reader secret and the isolated DNS endpoint are accepted."""
    if os.environ.get("GROQ_API_KEY") or os.environ.get("DATABASE_URL"):
        raise DatabaseUnavailable("Unexpected staging credentials.")
    try:
        password = Path("/run/secrets/staging_reader_password").read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[a-f0-9]{64}", password):
            raise ValueError("Invalid staging credential format.")
        return psycopg.connect(
            host="db", dbname="ask_iiitdm_staging", user="staging_reader", password=password,
            connect_timeout=3, options="-c statement_timeout=5000 -c default_transaction_read_only=on",
            autocommit=True, row_factory=dict_row, application_name="ask-staging-reader",
        )
    except (OSError, ValueError, psycopg.Error):
        raise DatabaseUnavailable("Staging retrieval connection unavailable.") from None


class DeterministicGenerator:
    provider = "deterministic-staging"
    model = "first-admitted-fixture"

    def generate(self, messages, schema, settings):
        started = perf_counter()
        first = json.loads(messages[-1]["content"])["evidence"][0]["id"]
        draft = {
            "status": "answered",
            "answer": f"Staging fixture: the service admitted evidence for this request [{first}].",
            "citation_ids": [first],
        }
        return Completion(json.dumps(draft), "stop", (perf_counter() - started) * 1000)


def result_metadata(route, response):
    """Select operational fields from the typed, buffered server response."""
    status = response[0]["status"]
    if status >= 400:
        categories = {404: "route", 405: "method", 422: "validation", 502: "invalid_answer", 503: "retrieval_unavailable"}
        fields = {"error": categories.get(status, "server_error")}
        try:
            payload = json.loads(b"".join(m.get("body", b"") for m in response[1:]))
            detail = payload.get("detail") if isinstance(payload, dict) else None
            if isinstance(detail, dict) and isinstance(detail.get("code"), str):
                fields["error_code"] = detail["code"]
        except (ValueError, TypeError):
            pass
        return fields
    if route not in RAG_ROUTES or status != 200:
        return {}
    payload = json.loads(b"".join(m.get("body", b"") for m in response[1:]))
    if route == "/retrieve":
        return {"retrieval_ms": payload["timings"]["end_to_end_ms"], "retrieved_count": len(payload["results"])}
    return {
        "answer_status": payload["status"], "generator": payload["provider"],
        "retrieval_ms": payload["retrieval_ms"], "generation_ms": payload["generation_ms"],
        "retrieved_count": payload["retrieved_count"], "admitted_count": payload["admitted_count"],
        "provider_usage": payload["usage"],
    }


class Operations:
    """Own the RAG work slots until the synchronous route actually finishes."""

    def __init__(self, app, *, slots=WORK_LIMIT, deadline=WORK_TIMEOUT):
        self.app = app
        self.slots = slots
        self.deadline = deadline
        self.jobs = set()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        route = scope["path"] if scope["path"] in ROUTES else "unknown"
        supplied = dict(scope["headers"]).get(b"x-request-id", b"")
        request_id = supplied.decode("ascii") if re.fullmatch(rb"[a-f0-9]{32}", supplied) else uuid4().hex
        start = perf_counter()

        def log(status, **fields):
            logger.info(json.dumps({
                "event": "api_request", "request_id": request_id, "route": route, "http_status": status,
                "total_ms": round((perf_counter() - start) * 1000, 3), **fields,
            }, separators=(",", ":")))

        async def outgoing(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                headers.extend([(b"x-request-id", request_id.encode()), (b"x-ask-generation", b"deterministic-staging")])
            await send(message)

        async def error(status, category, detail):
            log(status, error=category)
            await JSONResponse({"detail": detail}, status_code=status)(scope, receive, outgoing)

        if route == "unknown":
            return await error(404, "route", "API route not found.")

        if route in RAG_ROUTES and len(self.jobs) >= self.slots:
            return await error(503, "concurrency_limit", "Staging API is busy.")

        async def work():
            response = []
            async def collect(message):
                response.append(message)

            await self.app(scope, read_once, collect)
            return response

        async def buffer_body():
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return None
                body.extend(message.get("body", b""))
                if len(body) > BODY_LIMIT:
                    raise OverflowError
                if not message.get("more_body", False):
                    return bytes(body)

        async def handle():
            body = await asyncio.wait_for(buffer_body(), BODY_TIMEOUT)
            if body is None:
                return None
            if route in RAG_ROUTES and body:
                try:
                    parsed = json.loads(body)
                    filters = parsed.get("filters") if isinstance(parsed, dict) else None
                    if isinstance(filters, dict):
                        active_filters.extend(sorted(k for k, v in filters.items() if v is not None and v != ""))
                except (ValueError, TypeError):
                    pass
            nonlocal buffered_message
            buffered_message = {"type": "http.request", "body": body}
            return await work()

        buffered_message = None
        active_filters = []

        async def read_once():
            nonlocal buffered_message
            if buffered_message is not None:
                message, buffered_message = buffered_message, None
                return message
            return await receive()

        task = asyncio.create_task(handle())
        if route in RAG_ROUTES:
            self.jobs.add(task)

        def finish(job):
            self.jobs.discard(job)
            if not job.cancelled():
                job.exception()  # A timed-out request may have no waiter left.

        task.add_done_callback(finish)
        done, _ = await asyncio.wait({task}, timeout=self.deadline)
        if not done:
            return await error(504, "api_deadline", "Staging API timed out.")
        try:
            response = task.result()
            if response is None:
                log(499, error="disconnected")
                return
            metadata = result_metadata(route, response)
        except OverflowError:
            return await error(413, "body_limit", "Request body is too large.")
        except asyncio.TimeoutError:
            return await error(408, "body_timeout", "Request body timed out.")
        except Exception:
            return await error(500, "server_error", "Staging API request failed.")
        if active_filters:
            metadata["active_filters"] = active_filters
        log(response[0]["status"], **metadata)
        for message in response:
            await outgoing(message)


def create_app(connection_factory=connect_stage, *, slots=WORK_LIMIT, deadline=WORK_TIMEOUT):
    retriever = RetrievalService(EmbeddingService(cpu_threads=2), connection_factory)
    answerer = AnswerService(retriever, DeterministicGenerator())

    def ready_check():
        try:
            with connection_factory() as connection:
                return connection.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone() is not None
        except (psycopg.Error, DatabaseUnavailable):
            return False

    stage = FastAPI(title="Ask-IIITDM deterministic staging", docs_url=None, redoc_url=None, openapi_url=None)
    stage.add_api_route("/health", health, methods=["GET"])
    stage.add_api_route("/ready", ready, methods=["GET"])
    stage.include_router(answer_router)
    stage.include_router(retrieve_router)
    stage.dependency_overrides[answer_service] = lambda: answerer
    stage.dependency_overrides[retrieval_service] = lambda: retriever
    stage.dependency_overrides[database_ready] = ready_check
    return Operations(stage, slots=slots, deadline=deadline)


if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

app = create_app()
