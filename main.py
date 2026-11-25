from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.domain import DomainError
from app.middleware import (
    timing_middleware,
    validation_middleware,
    verification_middleware,
)
from app.routes.students import router as students_router

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Student Management API", version="0.1.0")

app.middleware("http")(validation_middleware)
app.middleware("http")(verification_middleware)
app.middleware("http")(timing_middleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Process-Time",
        "X-Request-ID",
        "X-Request-Validated",
        "X-Verification-Status",
    ],
)


@app.exception_handler(DomainError)
async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
    """Translate domain layer exceptions into structured HTTP JSON responses."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/", include_in_schema=False)
def serve_ui() -> FileResponse:
    """Serve the monochrome frontend client."""
    return FileResponse(BASE_DIR / "index.html")


@app.get("/api/v1/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


app.include_router(students_router, prefix="/api/v1")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8005, reload=True)
