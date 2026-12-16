from typing import Annotated

from fastapi import Depends, FastAPI, Response, status

from .answering.routes import router as answer_router
from .db.readiness import database_ready
from .retrieval.routes import router as retrieval_router


app = FastAPI(title="Ask-IIITDM")
app.include_router(retrieval_router)
app.include_router(answer_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get(
    "/ready",
    responses={503: {"description": "Database unavailable or vector missing"}},
)
def ready(
    response: Response, available: Annotated[bool, Depends(database_ready)]
) -> dict[str, str]:
    if not available:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready"}
    return {"status": "ready"}
