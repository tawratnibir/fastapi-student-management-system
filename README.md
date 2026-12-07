# FastAPI Student Management System

A modular Student Management System API built with **FastAPI**, **Pydantic v2**, JWT authentication, role-based authorization, and JSON file persistence.

## Features

- Student registration, email OTP verification, and 2FA login with expiring JWT access tokens
- Argon2 password hashing; plaintext passwords are never stored
- Admin-only student CRUD under `/api/v1/students`
- Student-only profile endpoint at `/api/v1/student/profile`
- Filtering by `status`, `department`, and case-insensitive `search` (first name, last name, or email)
- Trailing-slash tolerance without `307` redirects
- Request timing middleware exposing `X-Process-Time` with CORS configured
- Path-safe JSON storage (`data/students.json`) resilient to missing, empty, or corrupted files
- Minimal monochrome HTML/JS client (`index.html`)
- Automated `unittest` unit + `TestClient` integration tests (`run_tests.py`)

## Project Structure

```text
fastapi-student-management-system/
├── app/
│   ├── __init__.py
│   ├── auth.py
│   ├── auth_schemas.py
│   ├── dependencies.py
│   ├── middleware/
│   │   ├── __init__.py
│   │   └── timing.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── student.py
│   │   └── students.py
│   ├── schemas.py
│   ├── storage.py
│   └── user_storage.py
├── data/
│   ├── students.json
│   └── users.json
├── tests/
│   ├── __init__.py
│   ├── test_unit.py
│   └── test_integration.py
├── backend.sh
├── create_admin.py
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

Generate a persistent development signing key before starting the API:

```bash
export JWT_SECRET_KEY="$(openssl rand -hex 32)"
```

If this variable is omitted, the application generates a safe temporary key.
Tokens signed with that temporary key stop working when the process restarts.

Create the first administrator (the password prompts are hidden):

```bash
python create_admin.py --email admin@example.com --name "API Admin"
```

Public registration always creates a `student`. Supplying a `role` field is
rejected, so an unauthenticated caller cannot register as an administrator.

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
   - The existing UI does not yet contain a login form; use Postman for the authenticated API flow.

3. **Terminal 3 — Automated Tests**:
   ```bash
   ./test.sh
   ```

## API Endpoints

| Method | Endpoint | Access | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Health check |
| `POST` | `/api/v1/auth/register` | Public | Register a student account |
| `POST` | `/api/v1/auth/login` | Public | Log in and receive a JWT |
| `GET` | `/api/v1/auth/me` | Authenticated | Read the current account |
| `GET` | `/api/v1/student/profile` | Student | Read the student's own account profile |
| `GET` | `/api/v1/students` | Admin | List and filter students |
| `POST` | `/api/v1/students` | Admin | Create a student |
| `GET` | `/api/v1/students/{id}` | Admin | Get a student by ID |
| `PATCH` / `PUT` | `/api/v1/students/{id}` | Admin | Update a student |
| `DELETE` | `/api/v1/students/{id}` | Admin | Delete a student |

## Postman Walkthrough

Start the backend with `./backend.sh`, then use these requests.

### 1. Register a student

`POST http://127.0.0.1:8005/api/v1/auth/register`

Choose **Body → raw → JSON**:

```json
{
  "email": "student@example.com",
  "full_name": "Student One",
  "password": "student-password"
}
```

Expected result: `201 Created`, with role `student` and no password hash.

### 2. Log in

`POST http://127.0.0.1:8005/api/v1/auth/login`

Choose **Body → raw → JSON**:

```json
{
  "email": "student@example.com",
  "password": "student-password"
}
```

Then verify the emailed 2FA OTP at `POST http://127.0.0.1:8005/api/v1/auth/login/verify-otp` with `challenge_token` and `otp`, and copy `access_token` from the response. For protected requests, choose
**Authorization → Bearer Token** and paste that token.

### 3. Check permissions

- Student token + `GET /api/v1/student/profile` → `200 OK`
- Student token + `GET /api/v1/students` → `403 Forbidden`
- No token + `GET /api/v1/students` → `401 Unauthorized`
- Admin token + `GET /api/v1/students` → `200 OK`

Log in with the administrator email/password created by `create_admin.py` to
obtain the admin token. Access tokens expire after 30 minutes by default; set
`ACCESS_TOKEN_EXPIRE_MINUTES` to change that value.
