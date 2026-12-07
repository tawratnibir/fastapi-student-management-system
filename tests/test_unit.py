import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from app import otp_storage, storage, user_storage
from app.auth_schemas import UserRegister, UserRole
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

    def test_registration_normalizes_email_and_has_no_role_input(self):
        registration = UserRegister(
            email="  Student@Example.COM  ",
            full_name="Student One",
            password="student-password",
        )
        self.assertEqual(registration.email, "student@example.com")
        self.assertFalse(hasattr(registration, "role"))
        self.assertEqual(UserRole.student.value, "student")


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


class TestUserStorage(unittest.TestCase):
    """Unit tests for account lookup and JSON persistence."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_data_file = self.temp_data_dir / "users.json"
        self.patch_dir = patch.object(
            user_storage, "DATA_DIR", self.temp_data_dir
        )
        self.patch_file = patch.object(
            user_storage, "DATA_FILE", self.temp_data_file
        )
        self.patch_dir.start()
        self.patch_file.start()

    def tearDown(self):
        self.patch_file.stop()
        self.patch_dir.stop()
        self.temp_dir.cleanup()

    def test_save_and_find_user(self):
        user = {
            "id": "user-123",
            "email": "student@example.com",
            "full_name": "Student One",
            "hashed_password": "hash",
            "role": "student",
            "is_active": True,
        }
        user_storage.save_users([user])

        self.assertEqual(
            user_storage.find_user_by_email("STUDENT@example.com"), user
        )
        self.assertEqual(user_storage.find_user_by_id("user-123"), user)
        self.assertIsNone(user_storage.find_user_by_id("missing"))

    def test_update_user(self):
        user = {
            "id": "user-456",
            "email": "student2@example.com",
            "full_name": "Student Two",
            "hashed_password": "hash",
            "role": "student",
            "is_active": True,
            "is_verified": True,
        }
        user_storage.save_users([user])

        updated = user_storage.update_user("user-456", {"token_version": 2})
        self.assertIsNotNone(updated)
        self.assertEqual(updated["token_version"], 2)
        self.assertIsNone(user_storage.update_user("missing", {"token_version": 1}))


class TestOTPStorage(unittest.TestCase):
    """Unit tests for hashed single-use OTPs, attempt limits, and expiry."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_otps_file = self.temp_data_dir / "otps.json"
        self.patch_dir = patch.object(
            otp_storage, "DATA_DIR", self.temp_data_dir
        )
        self.patch_file = patch.object(
            otp_storage, "DATA_FILE", self.temp_otps_file
        )
        self.patch_dir.start()
        self.patch_file.start()

    def tearDown(self):
        self.patch_file.stop()
        self.patch_dir.stop()
        self.temp_dir.cleanup()

    def test_create_and_verify_otp_single_use_and_hashed(self):
        otp = otp_storage.create_otp_challenge(
            "Student@Example.com", otp_storage.OTPPurpose.verify_email
        )
        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())

        raw_contents = self.temp_otps_file.read_text(encoding="utf-8")
        self.assertNotIn(otp, raw_contents)

        ok, _ = otp_storage.verify_otp_challenge(
            "student@example.com", otp_storage.OTPPurpose.verify_email, otp
        )
        self.assertTrue(ok)

        # Single-use: second verification fails
        ok_again, _ = otp_storage.verify_otp_challenge(
            "student@example.com", otp_storage.OTPPurpose.verify_email, otp
        )
        self.assertFalse(ok_again)

    def test_otp_locks_out_after_max_attempts(self):
        otp = otp_storage.create_otp_challenge(
            "user@example.com", otp_storage.OTPPurpose.login_2fa
        )
        wrong = "000000" if otp != "000000" else "111111"

        for _ in range(otp_storage.MAX_OTP_ATTEMPTS):
            ok, _ = otp_storage.verify_otp_challenge(
                "user@example.com", otp_storage.OTPPurpose.login_2fa, wrong
            )
            self.assertFalse(ok)

        # Even the real OTP is rejected once locked out
        ok_real, _ = otp_storage.verify_otp_challenge(
            "user@example.com", otp_storage.OTPPurpose.login_2fa, otp
        )
        self.assertFalse(ok_real)

    def test_expired_otp_is_rejected(self):
        otp = otp_storage.create_otp_challenge(
            "user@example.com", otp_storage.OTPPurpose.forgot_password
        )
        records = json.loads(self.temp_otps_file.read_text(encoding="utf-8"))
        records[0]["expires_at"] = (
            datetime.now(UTC) - timedelta(minutes=1)
        ).isoformat()
        self.temp_otps_file.write_text(json.dumps(records), encoding="utf-8")

        ok, detail = otp_storage.verify_otp_challenge(
            "user@example.com", otp_storage.OTPPurpose.forgot_password, otp
        )
        self.assertFalse(ok)
        self.assertIn("expired", detail.lower())


if __name__ == "__main__":
    unittest.main()
