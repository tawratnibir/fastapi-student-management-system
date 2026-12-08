from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

from app.errors import register_exception_handlers
from app.middleware.timing import timing_middleware
from app.routes.auth import router as auth_router
from app.routes.student import router as student_router
from app.routes.students import router as students_router

app = FastAPI(title="Student Management API", version="0.1.0")
register_exception_handlers(app)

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


app.include_router(auth_router, prefix="/api/v1")
app.include_router(student_router, prefix="/api/v1")
app.include_router(students_router, prefix="/api/v1")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8005, reload=True)
