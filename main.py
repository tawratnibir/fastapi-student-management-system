from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.middleware.timing import timing_middleware
from app.routes.students import router as students_router

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Student Management API", version="0.1.0")

app.middleware("http")(timing_middleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Process-Time"],
)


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
