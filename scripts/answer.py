"""Ask a question using the same validated service as POST /answer."""

import argparse
from dataclasses import asdict
import json
import sys
from typing import get_args

from pydantic import ValidationError

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.generation import GenerationError
from apps.api.app.answering.service import AnswerTrace, answer_service
from apps.api.app.retrieval.database import DatabaseUnavailable, NoActiveSnapshot
from apps.api.app.retrieval.embeddings import InferenceError, InvalidText, ModelUnavailable
from apps.api.app.retrieval.service import MetadataFilters, RetrievalMode


def evidence_ids(trace: AnswerTrace) -> dict:
    """Diagnostic ranking and admission metadata, without raw chunk bodies or prompts."""
    return {
        "stage": trace.stage,
        "retrieved": [dict(rank=item.rank, chunk_id=item.chunk_id, document_id=item.document.document_id,
                           pages=item.pages) for item in trace.retrieval.results] if trace.retrieval else [],
        "admitted": {key: item.chunk_id for key, item in trace.context.admitted.items()} if trace.context else {},
        "excluded": [asdict(item) for item in trace.context.excluded] if trace.context else [],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--strategy", choices=("fixed", "structured"), default="fixed")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--mode", choices=get_args(RetrievalMode), default="dense")
    for key in MetadataFilters.model_fields:
        parser.add_argument("--" + key.replace("_", "-"), type=int if key == "curriculum_year" else str)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--diagnostic", action="store_true", help="Show local rank and admission metadata")
    args = parser.parse_args(argv)
    try:
        request = AnswerRequest(query=args.question, strategy=args.strategy, top_k=args.top_k, mode=args.mode, filters={
            key: getattr(args, key) for key in MetadataFilters.model_fields
        })
        trace = AnswerTrace() if args.diagnostic else None
        result = answer_service().answer(request, trace=trace)
    except ValidationError as exc:
        details = [{"field": ".".join(map(str, item["loc"])), "type": item["type"]}
                   for item in exc.errors(include_input=False, include_context=False, include_url=False)]
        print(json.dumps({"error": "invalid_request", "fields": details}), file=sys.stderr)
        return 1
    except GenerationError as exc:
        print(json.dumps({"error": exc.code, "message": str(exc), "retry_after": exc.retry_after}), file=sys.stderr)
        return 1
    except (DatabaseUnavailable, NoActiveSnapshot, ModelUnavailable, InferenceError):
        print(json.dumps({"error": "retrieval_unavailable"}), file=sys.stderr)
        return 1
    except InvalidText:
        print(json.dumps({"error": "invalid_query", "message": "The query exceeds model input constraints."}),
              file=sys.stderr)
        return 1
    if args.json or args.diagnostic:
        payload = result.model_dump(mode="json")
        if trace is not None:
            payload["diagnostic"] = evidence_ids(trace)
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(f"{result.status}\n{result.answer}")
        for citation in result.citations:
            print(f"[{citation.evidence_id}] {citation.title} | physical pages {citation.pages} | {citation.source_url}")
        for qualification in result.qualifications:
            print(f"Evidence note: {qualification.detail}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
