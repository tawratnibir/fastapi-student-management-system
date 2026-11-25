import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import storage
from app.domain import (
    DomainValidationError,
    DuplicateEmailError,
    StudentDomainService,
    StudentEntity,
    StudentNotFoundError,
)
from app.middleware import validation_middleware, verification_middleware
from app.middleware.validation import MAX_BODY_BYTES, MAX_SEARCH_LENGTH
from app.repository import JsonStudentRepository
from app.schemas import Department, StudentCreate, StudentStatus, StudentUpdate


class TestSchemas(unittest.TestCase):
    """Unit tests for Pydantic schemas and Enum constraints."""

    def test_student_create_valid(self):
        student = StudentCreate(
            first_name="Alice",
            last_name="Johnson",
            email="alice@example.edu",
            department=Department.computer_science,
            status=StudentStatus.graduated,
        )
        self.assertEqual(student.first_name, "Alice")
        self.assertEqual(student.last_name, "Johnson")
        self.assertEqual(student.email, "alice@example.edu")
        self.assertEqual(student.department, Department.computer_science)
        self.assertEqual(student.status, StudentStatus.graduated)

    def test_student_create_default_status(self):
        student = StudentCreate(
            first_name="Bob",
            last_name="Smith",
            email="bob@example.edu",
            department=Department.engineering,
        )
        self.assertEqual(student.status, StudentStatus.active)

    def test_student_create_short_names_raise_validation_error(self):
        with self.assertRaises(ValidationError):
            StudentCreate(
                first_name="A",
                last_name="Smith",
                email="a@example.edu",
                department=Department.business,
            )

        with self.assertRaises(ValidationError):
            StudentCreate(
                first_name="Alice",
                last_name="S",
                email="alice@example.edu",
                department=Department.business,
            )

    def test_student_create_invalid_enum_raises_validation_error(self):
        with self.assertRaises(ValidationError):
            StudentCreate(
                first_name="Alice",
                last_name="Smith",
                email="alice@example.edu",
                department="physics",
            )

        with self.assertRaises(ValidationError):
            StudentCreate(
                first_name="Alice",
                last_name="Smith",
                email="alice@example.edu",
                department=Department.mathematics,
                status="enrolled",
            )

    def test_student_update_allows_partial_optional_fields(self):
        update = StudentUpdate(status=StudentStatus.suspended)
        self.assertIsNone(update.first_name)
        self.assertIsNone(update.last_name)
        self.assertIsNone(update.email)
        self.assertIsNone(update.department)
        self.assertEqual(update.status, StudentStatus.suspended)
        self.assertEqual(
            update.model_dump(exclude_unset=True, mode="json"),
            {"status": "suspended"},
        )


class TestStorage(unittest.TestCase):
    """Unit tests for JSON storage resilience and persistence."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_data_file = self.temp_data_dir / "students.json"
        self.patch_dir = patch.object(storage, "DATA_DIR", self.temp_data_dir)
        self.patch_file = patch.object(storage, "DATA_FILE", self.temp_data_file)
        self.patch_dir.start()
        self.patch_file.start()

    def tearDown(self):
        self.patch_file.stop()
        self.patch_dir.stop()
        self.temp_dir.cleanup()

    def test_load_data_missing_file_returns_empty_list(self):
        self.assertFalse(self.temp_data_file.exists())
        self.assertEqual(storage.load_data(), [])

    def test_load_data_empty_file_returns_empty_list(self):
        self.temp_data_dir.mkdir(parents=True, exist_ok=True)
        self.temp_data_file.touch()
        self.assertEqual(self.temp_data_file.stat().st_size, 0)
        self.assertEqual(storage.load_data(), [])

    def test_load_data_corrupted_json_returns_empty_list(self):
        self.temp_data_dir.mkdir(parents=True, exist_ok=True)
        self.temp_data_file.write_text("{corrupted json", encoding="utf-8")
        self.assertEqual(storage.load_data(), [])

    def test_save_data_and_reload(self):
        sample = [
            {
                "id": "123",
                "first_name": "Alice",
                "last_name": "Johnson",
                "email": "alice@example.edu",
                "department": "computer_science",
                "status": "active",
            }
        ]
        storage.save_data(sample)
        self.assertTrue(self.temp_data_file.exists())
        raw_text = self.temp_data_file.read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw_text), sample)
        self.assertEqual(storage.load_data(), sample)


class TestRepository(unittest.TestCase):
    """Unit tests for JsonStudentRepository CRUD and query operations."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_data_file = self.temp_data_dir / "students.json"
        self.patch_dir = patch.object(storage, "DATA_DIR", self.temp_data_dir)
        self.patch_file = patch.object(storage, "DATA_FILE", self.temp_data_file)
        self.patch_dir.start()
        self.patch_file.start()
        self.repo = JsonStudentRepository()

    def tearDown(self):
        self.patch_file.stop()
        self.patch_dir.stop()
        self.temp_dir.cleanup()

    def test_repository_crud_and_queries(self):
        alice = {
            "id": "id-1",
            "first_name": "Alice",
            "last_name": "Johnson",
            "email": "alice@example.edu",
            "department": "computer_science",
            "status": "active",
        }
        bob = {
            "id": "id-2",
            "first_name": "Bob",
            "last_name": "Miller",
            "email": "bob@example.edu",
            "department": "engineering",
            "status": "graduated",
        }
        self.repo.create(alice)
        self.repo.create(bob)

        self.assertEqual(len(self.repo.list_all()), 2)
        self.assertEqual(self.repo.get_by_id("id-1"), alice)
        self.assertIsNone(self.repo.get_by_id("missing"))
        self.assertEqual(self.repo.get_by_email("ALICE@EXAMPLE.EDU"), alice)

        filtered = self.repo.find(
            status=StudentStatus.graduated,
            department=Department.engineering,
            search="miller",
        )
        self.assertEqual(filtered, [bob])

        updated = self.repo.update("id-1", {"status": "suspended"})
        self.assertIsNotNone(updated)
        self.assertEqual(updated["status"], "suspended")
        self.assertIsNone(self.repo.update("missing", {"status": "active"}))

        self.assertTrue(self.repo.delete("id-1"))
        self.assertFalse(self.repo.delete("id-1"))
        self.assertEqual(self.repo.list_all(), [bob])


class TestDomain(unittest.TestCase):
    """Unit tests for StudentEntity and StudentDomainService business rules."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_data_file = self.temp_data_dir / "students.json"
        self.patch_dir = patch.object(storage, "DATA_DIR", self.temp_data_dir)
        self.patch_file = patch.object(storage, "DATA_FILE", self.temp_data_file)
        self.patch_dir.start()
        self.patch_file.start()
        self.service = StudentDomainService(repository=JsonStudentRepository())

    def tearDown(self):
        self.patch_file.stop()
        self.patch_dir.stop()
        self.temp_dir.cleanup()

    def test_student_entity_normalization_and_validation(self):
        entity = StudentEntity(
            id="s-1",
            first_name="  Alice ",
            last_name=" Johnson  ",
            email="  ALICE@Example.EDU ",
            department=Department.computer_science,
            status=StudentStatus.active,
        )
        entity.validate()
        self.assertEqual(entity.full_name, "Alice Johnson")
        self.assertTrue(entity.is_active)
        self.assertEqual(entity.email, "alice@example.edu")

        bad_email = StudentEntity(
            id="s-2",
            first_name="Bob",
            last_name="Smith",
            email="not-an-email",
            department=Department.engineering,
        )
        with self.assertRaises(DomainValidationError):
            bad_email.validate()

        blank_name = StudentEntity(
            id="s-3",
            first_name="   ",
            last_name="Smith",
            email="bob@example.edu",
            department=Department.engineering,
        )
        with self.assertRaises(DomainValidationError):
            blank_name.validate()

    def test_domain_service_deduplicates_email_and_enforces_not_found(self):
        created = self.service.create_student(
            StudentCreate(
                first_name=" Alice ",
                last_name=" Johnson ",
                email="Alice@Example.EDU",
                department=Department.computer_science,
            )
        )
        UUID(created["id"])
        self.assertEqual(created["first_name"], "Alice")
        self.assertEqual(created["email"], "alice@example.edu")

        with self.assertRaises(DuplicateEmailError):
            self.service.create_student(
                StudentCreate(
                    first_name="Alicia",
                    last_name="Keys",
                    email="alice@example.edu",
                    department=Department.business,
                )
            )

        second = self.service.create_student(
            StudentCreate(
                first_name="Bob",
                last_name="Miller",
                email="bob@example.edu",
                department=Department.engineering,
            )
        )

        # Updating own email with different casing succeeds
        updated = self.service.update_student(
            created["id"], StudentUpdate(email="ALICE@example.edu")
        )
        self.assertEqual(updated["email"], "alice@example.edu")

        # Updating to another student's email fails
        with self.assertRaises(DuplicateEmailError):
            self.service.update_student(
                second["id"], StudentUpdate(email="alice@example.edu")
            )

        with self.assertRaises(StudentNotFoundError):
            self.service.get_student("missing-id")

        with self.assertRaises(StudentNotFoundError):
            self.service.update_student("missing-id", StudentUpdate(status=StudentStatus.graduated))

        with self.assertRaises(StudentNotFoundError):
            self.service.delete_student("missing-id")


class TestValidationMiddlewareUnit(unittest.TestCase):
    """Isolated unit tests for validation_middleware."""

    def setUp(self):
        mini_app = FastAPI()
        mini_app.middleware("http")(validation_middleware)

        @mini_app.get("/ui")
        def ui_route():
            return {"ui": True}

        @mini_app.get("/api/v1/items")
        def list_items(search: str = ""):
            return {"search": search}

        @mini_app.post("/api/v1/items")
        async def create_item(request: Request):
            return await request.json()

        self.client = TestClient(mini_app)

    def test_skips_non_api_paths_and_sets_header_on_api(self):
        ui_res = self.client.get("/ui")
        self.assertEqual(ui_res.status_code, 200)
        self.assertNotIn("X-Request-Validated", ui_res.headers)

        api_res = self.client.get("/api/v1/items?search=alice")
        self.assertEqual(api_res.status_code, 200)
        self.assertEqual(api_res.headers.get("X-Request-Validated"), "true")

    def test_rejects_invalid_query_params(self):
        long_search = "a" * (MAX_SEARCH_LENGTH + 1)
        res_len = self.client.get(f"/api/v1/items?search={long_search}")
        self.assertEqual(res_len.status_code, 422)

        res_ctrl = self.client.get("/api/v1/items?search=bad%00value")
        self.assertEqual(res_ctrl.status_code, 400)

    def test_rejects_invalid_content_type_and_payloads(self):
        res_ct = self.client.post(
            "/api/v1/items",
            content="plain text",
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(res_ct.status_code, 415)

        res_empty = self.client.post(
            "/api/v1/items",
            content="   ",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res_empty.status_code, 422)

        res_bad_json = self.client.post(
            "/api/v1/items",
            content="{invalid",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res_bad_json.status_code, 400)

        res_non_obj = self.client.post(
            "/api/v1/items",
            json=["not", "an", "object"],
        )
        self.assertEqual(res_non_obj.status_code, 422)

        oversized = json.dumps({"data": "x" * (MAX_BODY_BYTES + 10)})
        res_large = self.client.post(
            "/api/v1/items",
            content=oversized,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res_large.status_code, 413)


class TestVerificationMiddlewareUnit(unittest.TestCase):
    """Isolated unit tests for verification_middleware."""

    def setUp(self):
        mini_app = FastAPI()
        mini_app.middleware("http")(verification_middleware)

        @mini_app.get("/api/v1/health")
        def health():
            return {"status": "ok"}

        @mini_app.post("/api/v1/echo")
        async def echo(request: Request):
            return {"request_id": request.state.request_id, "body": await request.json()}

        self.client = TestClient(mini_app)

    def test_request_id_generation_echo_and_rejection(self):
        res_auto = self.client.get("/api/v1/health")
        self.assertEqual(res_auto.status_code, 200)
        UUID(res_auto.headers["X-Request-ID"])
        self.assertEqual(res_auto.headers["X-Verification-Status"], "verified")
        self.assertEqual(res_auto.headers["X-Content-Type-Options"], "nosniff")

        res_echo = self.client.get(
            "/api/v1/health", headers={"X-Request-ID": "trace-123_abc"}
        )
        self.assertEqual(res_echo.status_code, 200)
        self.assertEqual(res_echo.headers["X-Request-ID"], "trace-123_abc")

        res_bad = self.client.get(
            "/api/v1/health", headers={"X-Request-ID": "bad id with spaces!"}
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertEqual(res_bad.headers["X-Verification-Status"], "failed")

    def test_rejects_path_traversal(self):
        res = self.client.get("/api/v1/..%2fsecret")
        self.assertIn(res.status_code, (400, 404))
        # Direct segment traversal check
        res_direct = self.client.get("/api/v1/../health")
        self.assertIn(res_direct.status_code, (400, 404))

    def test_checksum_and_optional_token_verification(self):
        payload = json.dumps({"name": "Alice"}).encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()

        res_ok = self.client.post(
            "/api/v1/echo",
            content=payload,
            headers={
                "Content-Type": "application/json",
                "X-Verification-Checksum": digest,
            },
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.json()["body"], {"name": "Alice"})

        res_bad_sum = self.client.post(
            "/api/v1/echo",
            content=payload,
            headers={
                "Content-Type": "application/json",
                "X-Verification-Checksum": "0" * 64,
            },
        )
        self.assertEqual(res_bad_sum.status_code, 400)
        self.assertEqual(res_bad_sum.headers["X-Verification-Status"], "failed")

        with patch.dict(os.environ, {"API_VERIFICATION_TOKEN": "top-secret"}):
            # Health remains open
            self.assertEqual(self.client.get("/api/v1/health").status_code, 200)

            res_missing = self.client.post("/api/v1/echo", json={"a": 1})
            self.assertEqual(res_missing.status_code, 401)

            res_wrong = self.client.post(
                "/api/v1/echo",
                json={"a": 1},
                headers={"X-Verification-Token": "wrong"},
            )
            self.assertEqual(res_wrong.status_code, 403)

            res_auth = self.client.post(
                "/api/v1/echo",
                json={"a": 1},
                headers={"X-Verification-Token": "top-secret"},
            )
            self.assertEqual(res_auth.status_code, 200)


if __name__ == "__main__":
    unittest.main()
