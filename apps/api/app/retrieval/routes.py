"""HTTP mapping for the shared synchronous retrieval service."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from .database import DatabaseUnavailable, NoActiveSnapshot
from .embeddings import InferenceError, InvalidText, ModelUnavailable
from .public import PublicRetrievalResult, public_retrieval
from .service import RetrievalRequest, RetrievalService, retrieval_service

router = APIRouter()


@router.post("/retrieve", responses={
    503: {"description": "Model, database, or active snapshot unavailable"},
    500: {"description": "Retrieval inference failed"},
})
def retrieve(request: RetrievalRequest,
             service: Annotated[RetrievalService, Depends(retrieval_service)]) -> PublicRetrievalResult:
    try:
        return public_retrieval(service.retrieve(request))
    except InvalidText as exc:
        raise HTTPException(422, str(exc)) from None
    except NoActiveSnapshot:
        raise HTTPException(503, "No active corpus snapshot for the embedding configuration.") from None
    except DatabaseUnavailable:
        raise HTTPException(503, "Retrieval database unavailable.") from None
    except ModelUnavailable:
        raise HTTPException(503, "Local embedding model unavailable.") from None
    except InferenceError:
        raise HTTPException(500, "Embedding inference failed.") from None
