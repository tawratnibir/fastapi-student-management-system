import json
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

MAX_BODY_BYTES = 1_048_576  # 1 MiB
MAX_SEARCH_LENGTH = 100
BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


async def validation_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Validate incoming API query parameters, Content-Type, and JSON object payloads."""
    if not request.url.path.startswith("/api/") or request.method == "OPTIONS":
        return await call_next(request)

    for key, val in request.query_params.multi_items():
        if _has_control_chars(key) or _has_control_chars(val):
            return JSONResponse(
                status_code=400,
                content={
                    "detail": f"Invalid control character in query parameter '{key}'"
                },
            )
        if key == "search" and len(val) > MAX_SEARCH_LENGTH:
            return JSONResponse(
                status_code=422,
                content={
                    "detail": (
                        f"Search query exceeds maximum length of {MAX_SEARCH_LENGTH} characters"
                    )
                },
            )

    if request.method in BODY_METHODS:
        content_type = request.headers.get("content-type", "")
        media_type = content_type.split(";")[0].strip().lower()
        if media_type != "application/json":
            return JSONResponse(
                status_code=415,
                content={"detail": "Content-Type must be application/json"},
            )

        body = await request.body()
        if len(body) > MAX_BODY_BYTES:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body exceeds maximum allowed size"},
            )
        if not body.strip():
            return JSONResponse(
                status_code=422,
                content={"detail": "Request body must not be empty"},
            )

        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JSONResponse(
                status_code=400,
                content={"detail": "Malformed JSON request body"},
            )

        if not isinstance(payload, dict):
            return JSONResponse(
                status_code=422,
                content={"detail": "Request body must be a JSON object"},
            )

    response = await call_next(request)
    response.headers["X-Request-Validated"] = "true"
    return response
