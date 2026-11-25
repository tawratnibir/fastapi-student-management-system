# System Prompt: Build a Modular FastAPI Student Management System with Automated Testing

You are an expert backend engineer. Your task is to build a production-style, layered **Student Management System API** using **FastAPI**, **Pydantic v2**, and a **JSON-based file storage** layer, accompanied by **Domain**, **Repository**, **Timing**, **Validation**, and **Verification** layers/middlewares and a **complete automated Unit and Integration test suite that replaces the need for manual Postman testing**.

Follow the exact modular folder structure, best practices, error-prevention guidelines, and testing requirements specified below.

---

## 1. Project Directory Structure

Ensure the project is organized into the following clean modular architecture:

```text
fastapi-student-management-system/
├── app/
│   ├── __init__.py
│   ├── domain.py             # Domain entities, exceptions, and StudentDomainService business rules
│   ├── repository.py         # Abstract StudentRepository & JsonStudentRepository persistence adapter
│   ├── schemas.py            # Pydantic models (Enums, StudentCreate, StudentUpdate, StudentOut)
│   ├── storage.py            # JSON-based data persistence (load_data, save_data)
│   ├── middleware/
│   │   ├── __init__.py       # Exports timing, validation, and verification middlewares
│   │   ├── timing.py         # Request execution timing middleware (X-Process-Time)
│   │   ├── validation.py     # Request query, Content-Type, and JSON object payload validation
│   │   └── verification.py   # Request ID, path safety, optional token/checksum & response verification
│   └── routes/
│       ├── __init__.py
│       └── students.py       # Full CRUD endpoints (/api/v1/students) delegating to StudentDomainService
├── data/
│   └── students.json         # Persistent JSON storage file (initialized with [])
├── tests/
│   ├── __init__.py
│   ├── test_unit.py          # Unit tests (Schemas, Storage, Repository, Domain, Validation & Verification middlewares)
│   └── test_integration.py   # Full API integration tests replacing manual Postman testing
├── backend.sh                # Launch FastAPI backend via Uvicorn on 127.0.0.1:8005
├── frontend.sh               # Serve static frontend UI on 127.0.0.1:3000
├── index.html                # Simple monochrome HTML/JS client to view and test the API
├── main.py                   # FastAPI initialization, CORS, middlewares, DomainError handler, router mounting
├── README.md                 # Project overview, setup, and usage instructions
├── requirements.txt          # Top-level project dependencies (fastapi, uvicorn, pydantic, httpx)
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
2. **Layered Domain & Repository Separation**:
   - **Repository (`app/repository.py`)**: Define an abstract `StudentRepository` interface and `JsonStudentRepository` backed by `app.storage` (`load_data`, `save_data`) so routes and domain logic never manipulate JSON files directly.
   - **Domain (`app/domain.py`)**: Define `DomainError` subclasses (`StudentNotFoundError`, `DuplicateEmailError`, `DomainValidationError`), `StudentEntity`, field normalization (trimming names, lowercasing email, validating email syntax), and `StudentDomainService` enforcing unique student emails case-insensitively.
3. **Clean Separation of Schemas**:
   - Use `enum.Enum` for constrained fields (`Department`, `StudentStatus`).
   - `StudentCreate`: Client input for new students (auto-generates UUID on server, default status is `active`).
   - `StudentUpdate`: All fields are optional for partial updates (`PATCH`).
   - `StudentOut`: Response contract containing `id`, `first_name`, `last_name`, `email`, `department`, `status`.
4. **Trailing Slash & Prefix Normalization**:
   - Use `prefix="/students"` on the router and mount with `prefix="/api/v1"` in `main.py`.
   - Support both `/api/v1/students` and `/api/v1/students/` cleanly without `307 Temporary Redirect` issues.
5. **Search & Query Filters**:
   - `GET /api/v1/students` must support optional query parameters:
     - `status`: Filter by `StudentStatus` (`active`, `graduated`, `suspended`).
     - `department`: Filter by `Department` (`computer_science`, `engineering`, `business`, `mathematics`).
     - `search`: Case-insensitive search matching student first name, last name, or email.
6. **Standard HTTP Status Codes**:
   - `201 Created` for student creation.
   - `204 No Content` for successful deletion.
   - `400 Bad Request` for malformed JSON, control characters, invalid `X-Request-ID`, path traversal, or checksum mismatch.
   - `401 Unauthorized` / `403 Forbidden` when `API_VERIFICATION_TOKEN` is configured and `X-Verification-Token` is missing or invalid.
   - `404 Not Found` if an ID does not exist.
   - `409 Conflict` when creating or updating a student with an email already belonging to another student.
   - `413 Content Too Large` when request body exceeds `MAX_BODY_BYTES`.
   - `415 Unsupported Media Type` for non-JSON write payloads.
   - `422 Unprocessable Entity` for invalid Pydantic inputs, domain validation errors, empty/non-object JSON payloads, or oversized `search` queries.
7. **Middleware & CORS**:
   - `timing_middleware`: Computes execution duration and sets `X-Process-Time` on response headers.
   - `verification_middleware`: Verifies path safety, correlation `X-Request-ID`, optional `API_VERIFICATION_TOKEN` (`X-Verification-Token`), optional `X-Verification-Checksum` (SHA-256), and sets `X-Request-ID`, `X-Content-Type-Options`, and `X-Verification-Status`.
   - `validation_middleware`: Validates `/api/` query parameters, `Content-Type: application/json`, body size, and valid JSON object payloads on `POST`/`PUT`/`PATCH`, setting `X-Request-Validated`.
   - `CORSMiddleware`: Configure allowed origins, methods, headers, and explicitly add `expose_headers=["X-Process-Time", "X-Request-ID", "X-Request-Validated", "X-Verification-Status"]`.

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

### `app/repository.py`
- `StudentRepository(ABC)`: Defines `list_all`, `find`, `get_by_id`, `get_by_email`, `create`, `update`, `delete`.
- `JsonStudentRepository(StudentRepository)`: Implements persistence using `app.storage.load_data()` and `app.storage.save_data()`.

### `app/domain.py`
- Exceptions: `DomainError`, `StudentNotFoundError` (`404`), `DuplicateEmailError` (`409`), `DomainValidationError` (`422`).
- `StudentEntity`: Dataclass representing a student with `full_name`, `is_active`, `validate()`, `from_dict()`, `to_dict()`.
- `StudentDomainService`: Orchestrates repository calls, field normalization, email format checks, and case-insensitive email uniqueness.

### `app/middleware/timing.py`
- An ASGI HTTP middleware function `timing_middleware(request: Request, call_next)`.
- Measures time using `time.perf_counter()` and injects `X-Process-Time` into `response.headers`.

### `app/middleware/validation.py`
- An ASGI HTTP middleware function `validation_middleware(request: Request, call_next)`.
- Validates `/api/` requests (excluding `OPTIONS`): rejects control characters in query params (`400`), enforces `MAX_SEARCH_LENGTH` (`422`), requires `application/json` on `POST`/`PUT`/`PATCH` (`415`), enforces `MAX_BODY_BYTES` (`413`), rejects empty bodies (`422`), malformed JSON (`400`), and non-object JSON (`422`), and sets `X-Request-Validated: true`.

### `app/middleware/verification.py`
- An ASGI HTTP middleware function `verification_middleware(request: Request, call_next)`.
- Rejects `..` path traversal or control characters (`400`), validates/generates `X-Request-ID` (`400` if invalid), enforces `API_VERIFICATION_TOKEN` via `X-Verification-Token` when configured (`401`/`403`, excluding `/api/v1/health`), verifies optional `X-Verification-Checksum` SHA-256 digest (`400` on mismatch), and attaches `X-Request-ID`, `X-Content-Type-Options: nosniff`, and `X-Verification-Status`.

### `app/routes/students.py`
- `router = APIRouter(prefix="/students", tags=["students"])`
- Uses `Depends(get_student_service)` returning `StudentDomainService(repository=JsonStudentRepository())`.
- `GET /` & `GET ""` (`read_students`): Supports `status`, `department`, and `search`.
- `POST /` & `POST ""` (`create_student`, `status_code=201`): Delegates to `service.create_student(student)`.
- `GET /{student_id}` (`get_student`): Delegates to `service.get_student(student_id)`.
- `PATCH /{student_id}` & `PUT /{student_id}` (`update_student`): Delegates to `service.update_student(student_id, student_update)`.
- `DELETE /{student_id}` (`delete_student`, `status_code=204`): Delegates to `service.delete_student(student_id)`.

### `main.py`
- Initializes `FastAPI(title="Student Management API", version="0.1.0")`.
- Registers `validation_middleware`, `verification_middleware`, and `timing_middleware`.
- Adds `CORSMiddleware` with `expose_headers=["X-Process-Time", "X-Request-ID", "X-Request-Validated", "X-Verification-Status"]`.
- Registers `@app.exception_handler(DomainError)` returning `JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})`.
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
  - Valid `StudentCreate` instantiation and default status (`active`).
  - `ValidationError` on too-short names or invalid `Department` / `StudentStatus` enums.
  - Partial updates with `StudentUpdate`.
- **Storage Resilience**:
  - `load_data()` handles missing files, empty files (0 bytes), and corrupted JSON gracefully.
  - `save_data()` serializes data and reloads it accurately.
- **Repository Layer (`JsonStudentRepository`)**:
  - CRUD lifecycle (`create`, `list_all`, `get_by_id`, `get_by_email` case-insensitivity, `find` filters, `update`, `delete`).
- **Domain Layer (`StudentEntity` & `StudentDomainService`)**:
  - Field normalization (whitespace trimming, email lowercasing) and `DomainValidationError` on blank names or invalid email format.
  - `DuplicateEmailError` on duplicate email creation or update, and `StudentNotFoundError` for missing IDs.
- **Validation & Verification Middlewares**:
  - Isolated ASGI unit tests covering query validation, `415`/`413`/`422`/`400` payload validation, `X-Request-ID` generation/validation, path traversal rejection, SHA-256 `X-Verification-Checksum`, and optional `API_VERIFICATION_TOKEN` (`401`/`403`/`200`).

### `tests/test_integration.py` (API End-to-End Tests)
Use `fastapi.testclient.TestClient(app)`:
- **UI, Health & Headers**:
  - `GET /`: Serves `index.html`.
  - `GET /api/v1/health`: Checks status `200`, `{"status": "ok"}`, `X-Process-Time`, `X-Request-ID`, `X-Request-Validated`, `X-Verification-Status`, and `X-Content-Type-Options`.
  - Preflight `OPTIONS` and `GET` CORS headers.
- **Listing & Filtering**:
  - `GET /api/v1/students` and `/api/v1/students/` return `200` without redirects.
  - Filters by `status`, `department`, and case-insensitive `search`.
- **Resource Creation, Domain Rules & Validation**:
  - `POST /api/v1/students`: Returns `201 Created` with generated UUID, normalized fields, and persisted record.
  - Empty payload, invalid field lengths, invalid email format, and JSON array payloads return `422`.
  - Wrong `Content-Type` returns `415`; malformed JSON returns `400`; duplicate email returns `409`.
- **Resource Retrieval, Update & Deletion**:
  - `GET /api/v1/students/{id}` (`200` or `404`).
  - `PATCH /api/v1/students/{id}` (`200`, `409` on duplicate email, or `404`).
  - `DELETE /api/v1/students/{id}` (`204`, subsequent `GET` returns `404`, missing ID returns `404`).
- **Middleware End-to-End Verification**:
  - Request ID echo, checksum validation (`201` on valid SHA-256, `400` on mismatch), and `API_VERIFICATION_TOKEN` enforcement (`401`/`403`/`200`).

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
- [x] Domain, Repository, Timing, Validation, and Verification layers/middlewares are modularly separated and tested.
- [x] Safe JSON parsing even if `data/students.json` is completely empty (0 bytes).
- [x] Trailing slash tolerance: both `/api/v1/students` and `/api/v1/students/` work without 307 redirects.
- [x] Pinned dependency lockfile is saved in `requirements-lock.txt`.
