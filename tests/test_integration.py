import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

from app import otp_storage, storage, user_storage
from app.auth import hash_password
from app.auth_schemas import UserInDB, UserRole
from main import app


class TestStudentAPIIntegration(unittest.TestCase):
    """End-to-end API integration tests replacing manual Postman verification."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_data_dir = Path(self.temp_dir.name) / "data"
        self.temp_data_file = self.temp_data_dir / "students.json"
        self.temp_users_file = self.temp_data_dir / "users.json"
        self.temp_otps_file = self.temp_data_dir / "otps.json"
        self.temp_data_dir.mkdir(parents=True, exist_ok=True)
        self.temp_data_file.write_text("[]", encoding="utf-8")
        self.temp_users_file.write_text("[]", encoding="utf-8")
        self.temp_otps_file.write_text("[]", encoding="utf-8")

        self.sent_emails: list[tuple[str, otp_storage.OTPPurpose, str]] = []

        def _capture_email(to_email: str, purpose: otp_storage.OTPPurpose, otp: str):
            self.sent_emails.append((to_email, purpose, otp))

        self.patch_dir = patch.object(storage, "DATA_DIR", self.temp_data_dir)
        self.patch_file = patch.object(storage, "DATA_FILE", self.temp_data_file)
        self.patch_users_dir = patch.object(
            user_storage, "DATA_DIR", self.temp_data_dir
        )
        self.patch_users_file = patch.object(
            user_storage, "DATA_FILE", self.temp_users_file
        )
        self.patch_otps_dir = patch.object(
            otp_storage, "DATA_DIR", self.temp_data_dir
        )
        self.patch_otps_file = patch.object(
            otp_storage, "DATA_FILE", self.temp_otps_file
        )
        self.patch_cooldown = patch.object(
            otp_storage, "OTP_RESEND_COOLDOWN_SECONDS", 0
        )
        self.patch_env = patch.dict(
            os.environ,
            {"SMTP_HOST": ""},
            clear=False,
        )
        self.patch_send_email = patch(
            "app.routes.auth.send_otp_email", side_effect=_capture_email
        )

        self.patch_env.start()
        self.patch_dir.start()
        self.patch_file.start()
        self.patch_users_dir.start()
        self.patch_users_file.start()
        self.patch_otps_dir.start()
        self.patch_otps_file.start()
        self.patch_cooldown.start()
        self.patch_send_email.start()

        self.client = TestClient(app)
        admin = UserInDB(
            id="admin-user-id",
            email="admin@example.com",
            full_name="API Admin",
            hashed_password=hash_password("admin-password"),
            role=UserRole.admin,
            is_active=True,
            is_verified=True,
            two_factor_enabled=False,
        )
        user_storage.save_users([admin.model_dump(mode="json")])
        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "admin-password"},
        )
        self.assertEqual(login.status_code, 200)
        self.client.headers["Authorization"] = (
            f"Bearer {login.json()['access_token']}"
        )

    def tearDown(self):
        self.patch_send_email.stop()
        self.patch_cooldown.stop()
        self.patch_otps_file.stop()
        self.patch_otps_dir.stop()
        self.patch_users_file.stop()
        self.patch_users_dir.stop()
        self.patch_file.stop()
        self.patch_dir.stop()
        self.patch_env.stop()
        self.temp_dir.cleanup()

    def _latest_otp(self, email: str, purpose: otp_storage.OTPPurpose) -> str:
        for to_email, msg_purpose, otp in reversed(self.sent_emails):
            if to_email == email and msg_purpose == purpose:
                return otp
        self.fail(f"No OTP captured for {email} ({purpose.value})")

    def _register_and_verify_student(
        self,
        email: str = "Student@Example.com",
        full_name: str = "Student One",
        password: str = "student-password",
    ) -> dict:
        registration = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": full_name,
                "password": password,
            },
        )
        self.assertEqual(registration.status_code, 201)
        body = registration.json()
        self.assertTrue(body["verification_required"])
        user = body["user"]
        self.assertFalse(user["is_verified"])

        otp = self._latest_otp(user["email"], otp_storage.OTPPurpose.verify_email)
        verify = self.client.post(
            "/api/v1/auth/verify-email",
            json={"email": user["email"], "otp": otp},
        )
        self.assertEqual(verify.status_code, 200)
        return user

    def _login_with_2fa(self, email: str, password: str) -> str:
        step1 = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        self.assertEqual(step1.status_code, 200)
        data = step1.json()
        self.assertTrue(data["requires_2fa"])
        challenge_token = data["challenge_token"]

        otp = self._latest_otp(email.casefold(), otp_storage.OTPPurpose.login_2fa)
        step2 = self.client.post(
            "/api/v1/auth/login/verify-otp",
            json={"challenge_token": challenge_token, "otp": otp},
        )
        self.assertEqual(step2.status_code, 200)
        return step2.json()["access_token"]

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

    def test_registration_login_and_role_based_access(self):
        registration = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "Student@Example.com",
                "full_name": "Student One",
                "password": "student-password",
            },
        )
        self.assertEqual(registration.status_code, 201)
        reg_body = registration.json()
        registered = reg_body["user"]
        self.assertEqual(registered["email"], "student@example.com")
        self.assertEqual(registered["role"], "student")
        self.assertFalse(registered["is_verified"])
        self.assertNotIn("hashed_password", registered)

        # Unverified user cannot log in yet
        unverified_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "student@example.com",
                "password": "student-password",
            },
        )
        self.assertEqual(unverified_login.status_code, 403)

        duplicate = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "student@example.com",
                "full_name": "Student One",
                "password": "student-password",
            },
        )
        self.assertEqual(duplicate.status_code, 409)

        role_injection = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "attacker@example.com",
                "full_name": "Role Attacker",
                "password": "student-password",
                "role": "admin",
            },
        )
        self.assertEqual(role_injection.status_code, 422)

        # Verify email via OTP
        verify_otp = self._latest_otp(
            "student@example.com", otp_storage.OTPPurpose.verify_email
        )
        bad_verify = self.client.post(
            "/api/v1/auth/verify-email",
            json={"email": "student@example.com", "otp": "000000" if verify_otp != "000000" else "111111"},
        )
        self.assertEqual(bad_verify.status_code, 400)

        verified = self.client.post(
            "/api/v1/auth/verify-email",
            json={"email": "student@example.com", "otp": verify_otp},
        )
        self.assertEqual(verified.status_code, 200)

        # Step 1 login returns 2FA challenge token (must NOT work as Bearer token)
        login_step1 = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "student@example.com",
                "password": "student-password",
            },
        )
        self.assertEqual(login_step1.status_code, 200)
        step1_body = login_step1.json()
        self.assertTrue(step1_body["requires_2fa"])
        challenge_token = step1_body["challenge_token"]

        challenge_as_bearer = TestClient(app).get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {challenge_token}"},
        )
        self.assertEqual(challenge_as_bearer.status_code, 401)

        # Step 2 verify email 2FA OTP
        login_otp = self._latest_otp(
            "student@example.com", otp_storage.OTPPurpose.login_2fa
        )
        login_step2 = self.client.post(
            "/api/v1/auth/login/verify-otp",
            json={"challenge_token": challenge_token, "otp": login_otp},
        )
        self.assertEqual(login_step2.status_code, 200)
        token = login_step2.json()["access_token"]
        student_headers = {"Authorization": f"Bearer {token}"}

        me = self.client.get("/api/v1/auth/me", headers=student_headers)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["id"], registered["id"])
        self.assertTrue(me.json()["is_verified"])

        profile = self.client.get(
            "/api/v1/student/profile", headers=student_headers
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["role"], "student")

        forbidden = self.client.get(
            "/api/v1/students", headers=student_headers
        )
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(forbidden.json()["detail"], "Admin access required")

        admin_forbidden = self.client.get("/api/v1/student/profile")
        self.assertEqual(admin_forbidden.status_code, 403)

        unauthenticated = TestClient(app).get("/api/v1/students")
        self.assertEqual(unauthenticated.status_code, 401)

    def test_resend_verification_and_login_2fa_resend_with_cooldown(self):
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "resend@example.com",
                "full_name": "Resend User",
                "password": "strong-password",
            },
        )
        self.assertEqual(reg.status_code, 201)

        # Resend verification sends a fresh OTP
        resend = self.client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "resend@example.com"},
        )
        self.assertEqual(resend.status_code, 200)
        otp = self._latest_otp(
            "resend@example.com", otp_storage.OTPPurpose.verify_email
        )
        verify = self.client.post(
            "/api/v1/auth/verify-email",
            json={"email": "resend@example.com", "otp": otp},
        )
        self.assertEqual(verify.status_code, 200)

        # Start 2FA login and resend 2FA OTP
        step1 = self.client.post(
            "/api/v1/auth/login",
            json={"email": "resend@example.com", "password": "strong-password"},
        )
        challenge_token = step1.json()["challenge_token"]

        with patch.object(otp_storage, "OTP_RESEND_COOLDOWN_SECONDS", 60):
            too_fast = self.client.post(
                "/api/v1/auth/login/resend-otp",
                json={"challenge_token": challenge_token},
            )
            self.assertEqual(too_fast.status_code, 429)

        resend_2fa = self.client.post(
            "/api/v1/auth/login/resend-otp",
            json={"challenge_token": challenge_token},
        )
        self.assertEqual(resend_2fa.status_code, 200)
        new_otp = self._latest_otp(
            "resend@example.com", otp_storage.OTPPurpose.login_2fa
        )
        step2 = self.client.post(
            "/api/v1/auth/login/verify-otp",
            json={"challenge_token": challenge_token, "otp": new_otp},
        )
        self.assertEqual(step2.status_code, 200)
        self.assertIn("access_token", step2.json())

    def test_forgot_password_before_login_revokes_existing_tokens(self):
        self._register_and_verify_student(
            email="forgot@example.com",
            full_name="Forgot User",
            password="old-password-123",
        )
        old_token = self._login_with_2fa("forgot@example.com", "old-password-123")
        old_headers = {"Authorization": f"Bearer {old_token}"}
        self.assertEqual(
            self.client.get("/api/v1/auth/me", headers=old_headers).status_code,
            200,
        )

        # Unknown email returns generic 200 without sending email
        count_before = len(self.sent_emails)
        unknown_req = self.client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "nobody@example.com"},
        )
        self.assertEqual(unknown_req.status_code, 200)
        self.assertEqual(len(self.sent_emails), count_before)

        # Existing email receives reset OTP
        forgot_req = self.client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "forgot@example.com"},
        )
        self.assertEqual(forgot_req.status_code, 200)
        reset_otp = self._latest_otp(
            "forgot@example.com", otp_storage.OTPPurpose.forgot_password
        )

        confirm = self.client.post(
            "/api/v1/auth/forgot-password/confirm",
            json={
                "email": "forgot@example.com",
                "otp": reset_otp,
                "new_password": "new-password-456",
            },
        )
        self.assertEqual(confirm.status_code, 200)

        # Old JWT is immediately revoked via token_version increment
        self.assertEqual(
            self.client.get("/api/v1/auth/me", headers=old_headers).status_code,
            401,
        )

        # Old password fails, new password succeeds
        old_pw_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "forgot@example.com", "password": "old-password-123"},
        )
        self.assertEqual(old_pw_login.status_code, 401)

        new_token = self._login_with_2fa("forgot@example.com", "new-password-456")
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {new_token}"},
            ).status_code,
            200,
        )

    def test_reset_password_after_login_with_email_authentication(self):
        self._register_and_verify_student(
            email="reset@example.com",
            full_name="Reset User",
            password="initial-password-123",
        )
        token = self._login_with_2fa("reset@example.com", "initial-password-123")
        student_headers = {"Authorization": f"Bearer {token}"}

        # Requires authentication
        unauth = TestClient(app).post("/api/v1/auth/reset-password/request-otp")
        self.assertEqual(unauth.status_code, 401)

        req_otp = self.client.post(
            "/api/v1/auth/reset-password/request-otp",
            headers=student_headers,
        )
        self.assertEqual(req_otp.status_code, 200)
        otp = self._latest_otp(
            "reset@example.com", otp_storage.OTPPurpose.reset_password
        )

        # Wrong current password rejected
        wrong_pw = self.client.post(
            "/api/v1/auth/reset-password/confirm",
            headers=student_headers,
            json={
                "current_password": "wrong-current-password",
                "otp": otp,
                "new_password": "rotated-password-789",
            },
        )
        self.assertEqual(wrong_pw.status_code, 401)

        # Confirm with valid current password + email OTP
        confirm = self.client.post(
            "/api/v1/auth/reset-password/confirm",
            headers=student_headers,
            json={
                "current_password": "initial-password-123",
                "otp": otp,
                "new_password": "rotated-password-789",
            },
        )
        self.assertEqual(confirm.status_code, 200)
        rotated_token = confirm.json()["access_token"]

        # Old token revoked; rotated token works
        self.assertEqual(
            self.client.get("/api/v1/auth/me", headers=student_headers).status_code,
            401,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {rotated_token}"},
            ).status_code,
            200,
        )

    def test_login_rejects_bad_credentials(self):
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": "missing@example.com", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 401)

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

    def test_global_exception_handlers_format_errors_and_catch_unexpected(self):
        # HTTPException keeps top-level detail, headers, and structured error envelope
        unauth = TestClient(app).get("/api/v1/students")
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(unauth.headers.get("www-authenticate"), "Bearer")
        unauth_body = unauth.json()
        self.assertEqual(unauth_body["detail"], "Could not validate credentials")
        self.assertEqual(
            unauth_body["error"],
            {
                "code": "http_error",
                "status_code": 401,
                "path": "/api/v1/students",
            },
        )

        # RequestValidationError returns 422 with structured validation envelope
        invalid = self.client.post("/api/v1/students", json={})
        self.assertEqual(invalid.status_code, 422)
        invalid_body = invalid.json()
        self.assertIsInstance(invalid_body["detail"], list)
        self.assertEqual(
            invalid_body["error"],
            {
                "code": "validation_error",
                "status_code": 422,
                "path": "/api/v1/students",
            },
        )

        # Unhandled internal exception returns safe 500 JSON without leaking internals
        with (
            patch("app.routes.students.load_data", side_effect=RuntimeError("boom")),
            patch("app.errors.logger.exception") as mock_log,
        ):
            crash_client = TestClient(
                app,
                headers=self.client.headers,
                raise_server_exceptions=False,
            )
            res = crash_client.get("/api/v1/students")

        self.assertEqual(res.status_code, 500)
        self.assertEqual(
            res.json(),
            {
                "detail": "Internal server error",
                "error": {
                    "code": "internal_server_error",
                    "status_code": 500,
                    "path": "/api/v1/students",
                },
            },
        )
        self.assertNotIn("boom", res.text)
        mock_log.assert_called_once()

    def test_logout_revokes_active_jwt_and_allows_relogin(self):
        self._register_and_verify_student(
            email="logout@example.com",
            full_name="Logout User",
            password="logout-password-123",
        )
        token = self._login_with_2fa("logout@example.com", "logout-password-123")
        headers = {"Authorization": f"Bearer {token}"}

        unauth = TestClient(app).post("/api/v1/auth/logout")
        self.assertEqual(unauth.status_code, 401)

        logout_res = self.client.post("/api/v1/auth/logout", headers=headers)
        self.assertEqual(logout_res.status_code, 200)
        self.assertEqual(
            logout_res.json(), {"message": "Logged out successfully."}
        )

        # Revoked token can no longer access protected routes or log out again
        self.assertEqual(
            self.client.get("/api/v1/auth/me", headers=headers).status_code,
            401,
        )
        self.assertEqual(
            self.client.post("/api/v1/auth/logout", headers=headers).status_code,
            401,
        )

        # Logging in again issues a working token with the incremented token_version
        fresh_token = self._login_with_2fa(
            "logout@example.com", "logout-password-123"
        )
        me = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {fresh_token}"},
        )
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["email"], "logout@example.com")


if __name__ == "__main__":
    unittest.main()
