"""F02 pre-visit advisor API endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse

from app.api.dependencies import get_advisor_service, get_service_repository
from app.ai.provider import ProviderError
from app.models.advisor import (
    AdvisorErrorResponse, AdvisorRequest, AdvisorResponse,
)
from app.repositories.service_repository import ServiceRepository
from app.security.redaction import new_request_id
from app.services.advisor_service import AdvisorService

router = APIRouter(prefix="/api/v1", tags=["F02 Advisor"])
AdvisorServiceDependency = Annotated[AdvisorService, Depends(get_advisor_service)]
RepositoryDependency = Annotated[
    ServiceRepository, Depends(get_service_repository)
]


def advisor_error(
    code: str, message: str, retryable: bool, status_code: int
) -> JSONResponse:
    """Build a generic error envelope without copying exception/input data."""
    payload = AdvisorErrorResponse(
        request_id=new_request_id(),
        error={"code": code, "message": message, "retryable": retryable},
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.post(
    "/advisor",
    response_model=AdvisorResponse,
    summary="Route a request to an approved government service",
    responses={
        422: {"model": AdvisorErrorResponse, "description": "Invalid advisor request"},
        502: {"model": AdvisorErrorResponse, "description": "AI provider unavailable"},
        503: {"model": AdvisorErrorResponse, "description": "Advisor dependencies unavailable"},
    },
)
async def advise(
    payload: AdvisorRequest,
    response: Response,
    advisor: AdvisorServiceDependency,
    repository: RepositoryDependency,
) -> AdvisorResponse | JSONResponse:
    """Return catalog-enriched guidance for a validated F02 route."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return await advisor.advise(payload, repository)
    except ProviderError:
        return advisor_error(
            "AI_UNAVAILABLE", "The advisor could not process this request.",
            True, status.HTTP_502_BAD_GATEWAY,
        )
