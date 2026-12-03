
"""Main entry point for the government assistant backend application."""

from contextlib import asynccontextmanager
import logging
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.service_catalog import router as service_catalog_router
from app.api.advisor import advisor_error, router as advisor_router
from app.api import dependencies
from app.api.dependencies import get_advisor_service
from app.config import get_settings

_LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Own the Gemini provider client for the application lifespan."""
    service = None
    if get_settings().ai_provider == "gemini":
        service = get_advisor_service()
    try:
        yield
    finally:
        if service is not None:
            try:
                await service.aclose()
            except Exception:
                _LOGGER.error("Failed to close the AI provider client.")
            finally:
                dependencies.get_advisor_service.cache_clear()


app = FastAPI(
    title="MAGA AI Backend",
    version="0.1.0",
    description="REST API for the government service assistant application.",
    lifespan=lifespan,
)


# Register the versioned government service catalog endpoints.
app.include_router(service_catalog_router)
app.include_router(advisor_router)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, _error: RequestValidationError
) -> JSONResponse:
    """Return a generic request error without echoing invalid input values."""
    if request.url.path == "/api/v1/advisor":
        return advisor_error(
            "INVALID_REQUEST", "The advisor request is invalid.",
            False, 422,
        )
    return JSONResponse(status_code=422, content={"detail": "Invalid request."})


@app.exception_handler(StarletteHTTPException)
async def safe_http_error_handler(
    request: Request, error: StarletteHTTPException
) -> JSONResponse:
    """Hide dependency exception details on F02 while preserving other API errors."""
    if request.url.path == "/api/v1/advisor":
        return advisor_error(
            "ADVISOR_UNAVAILABLE", "The advisor is temporarily unavailable.",
            True, error.status_code,
        )
    return JSONResponse(
        status_code=error.status_code,
        content={"detail": error.detail},
        headers=error.headers,
    )


@app.get("/")
def read_root() -> dict[str, str]:
    """Return the backend application welcome message."""

    return {"message": "Welcome to MAGA AI Backend"}


@app.get("/health")
def read_health() -> dict[str, str]:
    """Report whether the backend application is responding."""

    return {"status": "ok"}
