import hashlib
import hmac
import os
import re
from typing import Optional
from uuid import uuid4

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

REQUEST_ID_HEADER = "X-Request-ID"
TOKEN_HEADER = "X-Verification-Token"
CHECKSUM_HEADER = "X-Verification-Checksum"
VERIFICATION_STATUS_HEADER = "X-Verification-Status"
VERIFICATION_TOKEN_ENV = "API_VERIFICATION_TOKEN"

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
HEX_SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def get_configured_verification_token() -> Optional[str]:
    """Return the configured API verification token from the environment, if any."""
    token = os.getenv(VERIFICATION_TOKEN_ENV, "").strip()
    return token or None


def _is_unsafe_path(path: str) -> bool:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return True
    return ".." in path.split("/")


def _failure_response(
    status_code: int, detail: str, request_id: Optional[str] = None
) -> JSONResponse:
    headers = {
        "X-Content-Type-Options": "nosniff",
        VERIFICATION_STATUS_HEADER: "failed",
    }
    if request_id:
        headers[REQUEST_ID_HEADER] = request_id
    return JSONResponse(status_code=status_code, content={"detail": detail}, headers=headers)


async def verification_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Verify request integrity, correlation IDs, optional tokens/checksums, and response headers."""
    if _is_unsafe_path(request.url.path):
        return _failure_response(400, "Invalid request path")

    incoming_id = request.headers.get(REQUEST_ID_HEADER)
    if incoming_id is not None:
        if not REQUEST_ID_PATTERN.fullmatch(incoming_id):
            return _failure_response(400, "Invalid X-Request-ID header")
        request_id = incoming_id
    else:
        request_id = str(uuid4())

    request.state.request_id = request_id

    is_protected_api = (
        request.url.path.startswith("/api/")
        and request.method != "OPTIONS"
        and request.url.path != "/api/v1/health"
    )

    if is_protected_api:
        expected_token = get_configured_verification_token()
        if expected_token is not None:
            provided_token = request.headers.get(TOKEN_HEADER)
            if not provided_token:
                return _failure_response(
                    401, f"Missing {TOKEN_HEADER} header", request_id=request_id
                )
            if not hmac.compare_digest(provided_token, expected_token):
                return _failure_response(
                    403, f"Invalid {TOKEN_HEADER} header", request_id=request_id
                )

        provided_checksum = request.headers.get(CHECKSUM_HEADER)
        if provided_checksum is not None:
            if not HEX_SHA256_PATTERN.fullmatch(provided_checksum):
                return _failure_response(
                    400,
                    "Invalid X-Verification-Checksum format",
                    request_id=request_id,
                )
            body = await request.body()
            actual_checksum = hashlib.sha256(body).hexdigest()
            if not hmac.compare_digest(provided_checksum.lower(), actual_checksum):
                return _failure_response(
                    400,
                    "Request body checksum verification failed",
                    request_id=request_id,
                )

    response = await call_next(request)

    verification_status = "verified"
    if (
        request.url.path.startswith("/api/")
        and response.status_code in (200, 201)
        and not response.headers.get("content-type", "").startswith("application/json")
    ):
        verification_status = "warning"

    response.headers[REQUEST_ID_HEADER] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers[VERIFICATION_STATUS_HEADER] = verification_status
    return response
