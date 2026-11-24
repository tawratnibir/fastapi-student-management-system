import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

from app import storage
from main import app


class TestStudentAPIIntegration(unittest.TestCase):
    """End-to-end API integration tests replacing manual Postman verification."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_data_file = self.temp_data_dir / "students.json"
        self.temp_data_dir.mkdir(parents=True, exist_ok=True)
        self.temp_data_file.write_text("[]", encoding="utf-8")

        self.patch_dir = patch.object(storage, "DATA_DIR", self.temp_data_dir)
        self.patch_file = patch.object(storage, "DATA_FILE", self.temp_data_file)
        self.patch_dir.start()
        self.patch_file.start()

        self.client = TestClient(app)

    def tearDown(self):
        self.patch_file.stop()
        self.patch_dir.stop()
        self.temp_dir.cleanup()

    def _create_sample_student(self, **overrides):
        payload = {
            "first_name": "Alice",
            "last_name": "Johnson",
            "email": "alice@example.edu",
            "department": "computer_science",
            "status": "active",
        }
        payload.update(overrides)
        response = self.client.post("/api/v1/students", json=payload)
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_root_serves_ui(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers.get("content-type", ""))
        self.assertIn("Student Management", response.text)

    def test_health_check_and_timing_header(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertIn("X-Process-Time", response.headers)
        self.assertGreaterEqual(float(response.headers["X-Process-Time"]), 0.0)

    def test_cors_preflight_and_exposed_headers(self):
        preflight = self.client.options(
            "/api/v1/students",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(preflight.status_code, 200)
        self.assertIn("access-control-allow-origin", preflight.headers)

        cors_get = self.client.get(
            "/api/v1/health", headers={"Origin": "http://localhost:3000"}
        )
        self.assertEqual(cors_get.status_code, 200)
        self.assertIn("access-control-allow-origin", cors_get.headers)
        self.assertIn(
            "X-Process-Time",
            cors_get.headers.get("access-control-expose-headers", ""),
        )

    def test_list_students_and_trailing_slash_tolerance(self):
        created = self._create_sample_student()

        res_no_slash = self.client.get("/api/v1/students", follow_redirects=False)
        res_with_slash = self.client.get("/api/v1/students/", follow_redirects=False)

        self.assertEqual(res_no_slash.status_code, 200)
        self.assertEqual(res_with_slash.status_code, 200)
        self.assertEqual(res_no_slash.json(), [created])
        self.assertEqual(res_with_slash.json(), [created])

        post_with_slash = self.client.post(
            "/api/v1/students/",
            json={
                "first_name": "Clara",
                "last_name": "Oswald",
                "email": "clara@example.edu",
                "department": "business",
            },
            follow_redirects=False,
        )
        self.assertEqual(post_with_slash.status_code, 201)

    def test_filtering_by_status_department_and_search(self):
        alice = self._create_sample_student(
            first_name="Alice",
            last_name="Johnson",
            email="alice@example.edu",
            department="computer_science",
            status="active",
        )
        bob = self._create_sample_student(
            first_name="Bob",
            last_name="Miller",
            email="bob@example.edu",
            department="engineering",
            status="graduated",
        )
        carol = self._create_sample_student(
            first_name="Carol",
            last_name="Davis",
            email="carol@example.edu",
            department="computer_science",
            status="suspended",
        )

        active_res = self.client.get("/api/v1/students?status=active")
        self.assertEqual(active_res.status_code, 200)
        self.assertEqual(active_res.json(), [alice])

        cs_res = self.client.get("/api/v1/students?department=computer_science")
        self.assertEqual(cs_res.status_code, 200)
        self.assertEqual(cs_res.json(), [alice, carol])

        search_res = self.client.get("/api/v1/students?search=alice")
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual(search_res.json(), [alice])

        search_email_res = self.client.get("/api/v1/students?search=BOB@EXAMPLE")
        self.assertEqual(search_email_res.status_code, 200)
        self.assertEqual(search_email_res.json(), [bob])

    def test_create_student_success_and_validation_errors(self):
        response = self.client.post(
            "/api/v1/students",
            json={
                "first_name": "Grace",
                "last_name": "Hopper",
                "email": "grace@example.edu",
                "department": "computer_science",
            },
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        UUID(data["id"])
        self.assertEqual(data["status"], "active")

        persisted = self.client.get(f"/api/v1/students/{data['id']}")
        self.assertEqual(persisted.status_code, 200)
        self.assertEqual(persisted.json(), data)

        empty_res = self.client.post("/api/v1/students", json={})
        self.assertEqual(empty_res.status_code, 422)

        short_res = self.client.post(
            "/api/v1/students",
            json={
                "first_name": "G",
                "last_name": "Hopper",
                "email": "grace@example.edu",
                "department": "computer_science",
            },
        )
        self.assertEqual(short_res.status_code, 422)

    def test_get_student_by_id_and_not_found(self):
        created = self._create_sample_student()

        found = self.client.get(f"/api/v1/students/{created['id']}")
        self.assertEqual(found.status_code, 200)
        self.assertEqual(found.json(), created)

        missing = self.client.get("/api/v1/students/non-existent-id")
        self.assertEqual(missing.status_code, 404)

    def test_patch_student_and_not_found(self):
        created = self._create_sample_student()

        patched = self.client.patch(
            f"/api/v1/students/{created['id']}",
            json={"status": "graduated"},
        )
        self.assertEqual(patched.status_code, 200)
        body = patched.json()
        self.assertEqual(body["status"], "graduated")
        self.assertEqual(body["first_name"], created["first_name"])
        self.assertEqual(body["email"], created["email"])

        missing = self.client.patch(
            "/api/v1/students/non-existent-id",
            json={"status": "graduated"},
        )
        self.assertEqual(missing.status_code, 404)

    def test_delete_student_and_not_found(self):
        created = self._create_sample_student()

        deleted = self.client.delete(f"/api/v1/students/{created['id']}")
        self.assertEqual(deleted.status_code, 204)

        refetch = self.client.get(f"/api/v1/students/{created['id']}")
        self.assertEqual(refetch.status_code, 404)

        missing = self.client.delete("/api/v1/students/non-existent-id")
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
