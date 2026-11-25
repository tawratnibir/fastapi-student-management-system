# FastAPI Student Management System

A modular Student Management System API built with **FastAPI**, **Pydantic v2**, and **JSON file persistence**, paired with a lightweight monochrome web UI and an automated unit + integration test suite.

## Features

- Full student CRUD (`GET`, `POST`, `GET /{id}`, `PATCH`/`PUT /{id}`, `DELETE /{id}`) under `/api/v1/students`
- Layered architecture separating HTTP routes, domain rules (`app/domain.py`), repository persistence (`app/repository.py`), and JSON storage (`app/storage.py`)
- Filtering by `status`, `department`, and case-insensitive `search` (first name, last name, or email)
- Trailing-slash tolerance without `307` redirects
- Timing (`X-Process-Time`), request validation (`X-Request-Validated`), and verification (`X-Request-ID`, `X-Verification-Status`, optional `API_VERIFICATION_TOKEN` & `X-Verification-Checksum`) middlewares with CORS configured
- Path-safe JSON storage (`data/students.json`) resilient to missing, empty, or corrupted files
- Minimal monochrome HTML/JS client (`index.html`)
- Automated `unittest` unit + `TestClient` integration tests (`run_tests.py`)

## Project Structure

```text
fastapi-student-management-system/
├── app/
│   ├── __init__.py
│   ├── domain.py
│   ├── middleware/
│   │   ├── __init__.py
│   │   ├── timing.py
│   │   ├── validation.py
│   │   └── verification.py
│   ├── repository.py
│   ├── routes/
│   │   ├── __init__.py
│   │   └── students.py
│   ├── schemas.py
│   └── storage.py
├── data/
│   └── students.json
├── tests/
│   ├── __init__.py
│   ├── test_unit.py
│   └── test_integration.py
├── backend.sh
├── frontend.sh
├── test.sh
├── index.html
├── main.py
├── prompt.md
├── requirements.txt
├── requirements-lock.txt
└── run_tests.py
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
```

## Quick Start (Multi-Terminal)

Make sure the scripts are executable (`chmod +x backend.sh frontend.sh test.sh`), then run them in separate terminals:

1. **Terminal 1 — Backend API (`127.0.0.1:8005`)**:
   ```bash
   ./backend.sh
   ```
   - API docs: `http://127.0.0.1:8005/docs`
   - Health check: `http://127.0.0.1:8005/api/v1/health`

2. **Terminal 2 — Frontend UI (`127.0.0.1:3000`)**:
   ```bash
   ./frontend.sh
   ```
   - Open `http://127.0.0.1:3000` (or open `http://127.0.0.1:8005/` directly, as FastAPI also serves `index.html`).

3. **Terminal 3 — Automated Tests**:
   ```bash
   ./test.sh
   ```

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Health check (`{"status": "ok"}`) |
| `GET` | `/api/v1/students` | List students (`?status=`, `?department=`, `?search=`) |
| `POST` | `/api/v1/students` | Create a student (`201 Created`) |
| `GET` | `/api/v1/students/{id}` | Get student by ID |
| `PATCH` / `PUT` | `/api/v1/students/{id}` | Update student fields |
| `DELETE` | `/api/v1/students/{id}` | Delete a student (`204 No Content`) |
