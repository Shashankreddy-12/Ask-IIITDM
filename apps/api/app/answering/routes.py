"""HTTP entry point for the shared synchronous answer service."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..retrieval.database import DatabaseUnavailable, NoActiveSnapshot
from ..retrieval.embeddings import InferenceError, InvalidText, ModelUnavailable
from .contracts import AnswerRequest, AnswerResult
from .generation import GenerationError
from .service import AnswerService, answer_service

router = APIRouter()


@router.post("/answer", responses={
    429: {"description": "Generation rate limit reached"},
    502: {"description": "Generation failed or returned an invalid response"},
    503: {"description": "A required dependency is unavailable"},
    504: {"description": "Generation timed out"},
})
def answer(request: AnswerRequest, service: Annotated[AnswerService, Depends(answer_service)]) -> AnswerResult:
    try:
        return service.answer(request)
    except InvalidText as exc:
        raise HTTPException(422, str(exc)) from None
    except (DatabaseUnavailable, NoActiveSnapshot, ModelUnavailable):
        raise HTTPException(503, "Retrieval dependencies are unavailable.") from None
    except InferenceError:
        raise HTTPException(500, "Embedding inference failed.") from None
    except GenerationError as exc:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
        raise HTTPException(exc.http_status, {"code": exc.code, "message": str(exc)}, headers=headers) from None
