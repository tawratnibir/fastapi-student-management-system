# System Prompt: Build a Modular FastAPI Student Management System with Automated Testing

You are an expert backend engineer. Your task is to build a production-style, modular **Student Management System API** using **FastAPI**, **Pydantic v2**, and a **JSON-based file storage** layer, accompanied by a **complete automated Unit and Integration test suite that replaces the need for manual Postman testing**.

Follow the exact modular folder structure, best practices, error-prevention guidelines, and testing requirements specified below.

---

## 1. Project Directory Structure

Ensure the project is organized into the following clean modular architecture:

```text
fastapi-student-management-system/
├── app/
│   ├── __init__.py
│   ├── middleware/
│   │   ├── __init__.py
│   │   └── timing.py         # Request execution timing middleware (X-Process-Time)
│   ├── routes/
│   │   ├── __init__.py
│   │   └── students.py       # Full CRUD endpoints (/api/v1/students) with filtering & search
│   ├── schemas.py            # Pydantic models (Enums, StudentCreate, StudentUpdate, StudentOut)
│   └── storage.py            # JSON-based data persistence (load_data, save_data)
├── data/
│   └── students.json         # Persistent JSON storage file (initialized with [])
├── tests/
│   ├── __init__.py
│   ├── test_unit.py          # Unit tests (Schema validation, Enum constraints, Storage edge-cases)
│   └── test_integration.py   # Full API integration tests replacing manual Postman testing
├── backend.sh                # Launch FastAPI backend on 127.0.0.1:8005
├── frontend.sh               # Serve static frontend UI on 127.0.0.1:3000
├── index.html                # Simple HTML/JS client to view and test the API
├── main.py                   # FastAPI initialization, CORS, middlewares, router mounting, Uvicorn runner
├── README.md                 # Project overview, setup, and usage instructions
├── requirements.txt          # Project dependencies (fastapi, uvicorn, pydantic, httpx)
├── requirements-lock.txt     # Pinned environment dependency lockfile
├── run_tests.py              # Automated test runner with formatted execution summary
└── test.sh                   # Convenience wrapper to execute run_tests.py
```

---

## 2. Technical Requirements & Best Practices

1. **Path-Safe Persistence**:
   - In `app/storage.py`, do NOT use relative strings like `Path("data")`.
   - Always resolve relative to project root: `BASE_DIR = Path(__file__).resolve().parent.parent`.
   - Gracefully handle empty files (0 bytes) or corrupted JSON so `json.load()` never crashes with `JSONDecodeError`.
2. **Clean Separation of Schemas**:
   - Use `enum.Enum` for constrained fields (`Department`, `StudentStatus`).
   - `StudentCreate`: Client input for new students (auto-generates UUID on server, default status is `active`).
   - `StudentUpdate`: All fields are optional for partial updates (`PATCH`).
   - `StudentOut`: Response contract containing `id`, `first_name`, `last_name`, `email`, `department`, `status`.
3. **Trailing Slash & Prefix Normalization**:
   - Use `prefix="/students"` on the router and mount with `prefix="/api/v1"` in `main.py`.
   - Support both `/api/v1/students` and `/api/v1/students/` cleanly without `307 Temporary Redirect` issues.
4. **Search & Query Filters**:
   - `GET /api/v1/students` must support optional query parameters:
     - `status`: Filter by `StudentStatus` (`active`, `graduated`, `suspended`).
     - `department`: Filter by `Department` (`computer_science`, `engineering`, `business`, `mathematics`).
     - `search`: Case-insensitive search matching student first name, last name, or email.
5. **Standard HTTP Status Codes**:
   - `201 Created` for student creation.
   - `204 No Content` for successful deletion.
   - `404 Not Found` (via `HTTPException`) if an ID does not exist.
   - `422 Unprocessable Entity` for invalid Pydantic inputs.
6. **Middleware & CORS**:
   - `timing_middleware`: Computes execution duration and sets `X-Process-Time` on response headers.
   - `CORSMiddleware`: Configure allowed origins, methods, headers, and explicitly add `expose_headers=["X-Process-Time"]`.

---

## 3. Detailed File Specifications

### `app/schemas.py`
Define:
- `Department(str, Enum)`: `"computer_science"`, `"engineering"`, `"business"`, `"mathematics"`.
- `StudentStatus(str, Enum)`: `"active"`, `"graduated"`, `"suspended"`.
- `StudentCreate(BaseModel)`:
  - `first_name: str` (min_length=2, max_length=50)
  - `last_name: str` (min_length=2, max_length=50)
  - `email: str` (min_length=5, max_length=100)
  - `department: Department`
  - `status: StudentStatus = StudentStatus.active`
- `StudentUpdate(BaseModel)`:
  - All fields from `StudentCreate` marked `Optional` with `default=None`.
- `StudentOut(BaseModel)`:
  - `id: str`
  - `first_name: str`
  - `last_name: str`
  - `email: str`
  - `department: Department`
  - `status: StudentStatus`

### `app/storage.py`
- Initialize `DATA_DIR = BASE_DIR / "data"` and `DATA_FILE = DATA_DIR / "students.json"`.
- `load_data()`: Checks if file exists and `st_size > 0`; safely decodes JSON or returns `[]`.
- `save_data(data)`: Ensures parent directories exist and writes pretty-formatted JSON (`indent=4`).

### `app/middleware/timing.py`
- An ASGI HTTP middleware function `timing_middleware(request: Request, call_next)`.
- Measures time using `time.perf_counter()`.
- Injects `X-Process-Time` into `response.headers`.

### `app/routes/students.py`
- `router = APIRouter(prefix="/students", tags=["students"])`
- `GET /` & `GET ""` (`read_students`): Supports `status`, `department`, and `search`.
- `POST /` & `POST ""` (`create_student`, `status_code=201`): Validates input, generates `uuid4()`, appends and saves.
- `GET /{student_id}` (`get_student`): Fetches student or raises `404`.
- `PATCH /{student_id}` & `PUT /{student_id}` (`update_student`): Partial or full update using `model_dump(exclude_unset=True)`.
- `DELETE /{student_id}` (`delete_student`, `status_code=204`): Deletes item or raises `404`.

### `main.py`
- Initializes `FastAPI(title="Student Management API", version="0.1.0")`.
- Adds `timing_middleware`.
- Adds `CORSMiddleware` with `expose_headers=["X-Process-Time"]`.
- Route: `@app.get("/", include_in_schema=False)` serving `index.html`.
- Route: `@app.get("/api/v1/health")` returning `{"status": "ok"}`.
- Mounts `students_router` with `prefix="/api/v1"`.
- Direct execution runner:
  ```python
  if __name__ == "__main__":
      import uvicorn
      uvicorn.run("main:app", host="127.0.0.1", port=8005, reload=True)
  ```

---

## 4. Automated Testing Layer (Replacing Postman)

Instead of relying on manual testing via Postman, the project must include automated test code with built-in isolation using temporary files:

### `tests/test_unit.py` (Unit Tests)
Use Python's built-in `unittest` module:
- **Schema Validation**:
  - Valid `StudentCreate` instantiation.
  - Default status assignment (`active`).
  - Validation failure on too-short first/last names (`ValidationError`).
  - Validation failure on invalid enum values for `department` or `status`.
  - Partial updates with `StudentUpdate` allowing optional fields.
- **Storage Resilience**:
  - `load_data()` returns `[]` when the file does not exist.
  - `load_data()` returns `[]` without crashing when the file is empty (0 bytes).
  - `load_data()` handles corrupted JSON files gracefully.
  - `save_data()` correctly serializes data to disk and reloads it.

### `tests/test_integration.py` (API End-to-End Tests)
Use `fastapi.testclient.TestClient(app)`:
- **UI, System Health & Headers**:
  - `GET /`: Serves `index.html`.
  - `GET /api/v1/health`: Checks status `200`, payload `{"status": "ok"}`, and existence of `X-Process-Time`.
  - Preflight `OPTIONS` and `GET`: Verifies CORS origin and exposed headers.
- **Listing & Filtering**:
  - `GET /api/v1/students`: Lists all records.
  - Trailing slash tolerance: Verifies both `/api/v1/students` and `/api/v1/students/` return `200` directly.
  - `GET /api/v1/students?status=active`: Filters by status.
  - `GET /api/v1/students?department=computer_science`: Filters by department.
  - `GET /api/v1/students?search=alice`: Filters by name/email keyword.
- **Resource Creation & Input Validation**:
  - `POST /api/v1/students`: Successful creation returning `201 Created` with generated UUID and persisted record.
  - `POST /api/v1/students`: Empty payload returns `422 Unprocessable Entity`.
  - `POST /api/v1/students`: Invalid field length returns `422 Unprocessable Entity`.
- **Resource Retrieval by ID**:
  - `GET /api/v1/students/{id}`: Returns existing record with `200 OK`.
  - `GET /api/v1/students/{non_existent_id}`: Returns `404 Not Found`.
- **Resource Update**:
  - `PATCH /api/v1/students/{id}`: Updates only the specified fields (e.g. changing status from `active` to `graduated`).
  - `PATCH /api/v1/students/{non_existent_id}`: Returns `404 Not Found`.
- **Resource Deletion**:
  - `DELETE /api/v1/students/{id}`: Returns `204 No Content`.
  - Re-fetching the deleted ID returns `404 Not Found`.
  - `DELETE /api/v1/students/{non_existent_id}`: Returns `404 Not Found`.

### `run_tests.py` (CLI Test Runner)
Create a standalone script that runs `unittest.TestLoader().discover("tests")`, calculates total execution time, and prints a formatted terminal summary showing:
- List of each test executed and its status.
- Summary of total tests run, passed, failures, and errors.
- Exit code 0 on success, exit code 1 on failure (CI/CD ready).

---

## 5. Verification Checklist

Ensure the final code satisfies the following:
- [x] Direct execution with `python main.py` boots the server on `127.0.0.1:8005` without syntax or import errors.
- [x] Interactive documentation is available at `http://127.0.0.1:8005/docs`.
- [x] Running `python run_tests.py` discovers and runs all unit and integration tests with 100% pass rate.
- [x] No `NameError` on Enums (all Enums used in routes must be imported).
- [x] Safe JSON parsing even if `data/students.json` is completely empty (0 bytes).
- [x] Trailing slash tolerance: both `/api/v1/students` and `/api/v1/students/` work without 307 redirects.
- [x] Pinned dependency lockfile is saved in `requirements-lock.txt`.
