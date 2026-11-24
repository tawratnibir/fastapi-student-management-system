import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from app import storage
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


if __name__ == "__main__":
    unittest.main()
