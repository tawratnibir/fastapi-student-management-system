import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


class AppError(Exception):
    """Optional base exception for structured domain errors."""

    def __init__(
        self,
        detail: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "app_error",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.detail = detail
        self.status_code = status_code
        self.code = code
        self.headers = headers
        super().__init__(detail)


def _build_error_payload(
    detail: Any,
    code: str,
    status_code: int,
    path: str,
) -> dict[str, Any]:
    """Build a consistent error JSON payload keeping top-level 'detail'."""
    return {
        "detail": detail,
        "error": {
            "code": code,
            "status_code": status_code,
            "path": path,
        },
    }


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Handle custom structured domain exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content=_build_error_payload(
            detail=exc.detail,
            code=exc.code,
            status_code=exc.status_code,
            path=request.url.path,
        ),
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Format FastAPI/Starlette HTTP exceptions uniformly."""
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content=_build_error_payload(
            detail=exc.detail,
            code="http_error",
            status_code=exc.status_code,
            path=request.url.path,
        ),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Format Pydantic request validation failures with status 422."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=_build_error_payload(
            detail=jsonable_encoder(exc.errors()),
            code="validation_error",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            path=request.url.path,
        ),
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Catch unexpected errors, log details server-side, and return safe 500 JSON."""
    logger.exception(
        "Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_build_error_payload(
            detail="Internal server error",
            code="internal_server_error",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            path=request.url.path,
        ),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers to the FastAPI application."""
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
