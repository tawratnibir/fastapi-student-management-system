import time
from starlette.middleware.base import RequestResponseEndpoint
from fastapi import Request, Response


async def timing_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Measure request execution duration and expose it via X-Process-Time header."""
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = time.perf_counter() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.6f}"
    return response
