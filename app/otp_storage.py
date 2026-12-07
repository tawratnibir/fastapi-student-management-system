import hashlib
import hmac
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path
from threading import Lock
from typing import Any

from app.auth import JWT_SECRET_KEY

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / "otps.json"

OTP_EXPIRE_MINUTES = int(os.getenv("OTP_EXPIRE_MINUTES", "10"))
MAX_OTP_ATTEMPTS = int(os.getenv("MAX_OTP_ATTEMPTS", "5"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "30"))

_OTP_LOCK = Lock()


class OTPPurpose(str, Enum):
    """Supported single-use email OTP purposes."""

    verify_email = "verify_email"
    login_2fa = "login_2fa"
    forgot_password = "forgot_password"
    reset_password = "reset_password"


def _load_records_unlocked() -> list[dict[str, Any]]:
    if not DATA_FILE.exists():
        return []
    try:
        if DATA_FILE.stat().st_size == 0:
            return []
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_records_unlocked(records: list[dict[str, Any]]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8") as file:
        json.dump(records, file, indent=4)


def _prune_expired(records: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    active: list[dict[str, Any]] = []
    for rec in records:
        exp_raw = rec.get("expires_at")
        if not isinstance(exp_raw, str):
            continue
        try:
            exp_dt = datetime.fromisoformat(exp_raw)
        except ValueError:
            continue
        if exp_dt > now:
            active.append(rec)
    return active


def generate_otp() -> str:
    """Generate a cryptographically random 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_secret_code(subject: str, purpose: OTPPurpose, code: str) -> str:
    """Hash a verification code with HMAC-SHA256 bound to subject and purpose."""
    message = f"{subject.casefold()}:{purpose.value}:{code}".encode("utf-8")
    return hmac.new(
        JWT_SECRET_KEY.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def check_resend_cooldown(subject: str, purpose: OTPPurpose) -> int | None:
    """Return remaining cooldown seconds if an active OTP was just sent."""
    if OTP_RESEND_COOLDOWN_SECONDS <= 0:
        return None
    normalized = subject.strip().casefold()
    now = datetime.now(UTC)
    with _OTP_LOCK:
        records = _prune_expired(_load_records_unlocked(), now)
        for rec in records:
            if rec.get("subject") == normalized and rec.get("purpose") == purpose.value:
                created_raw = rec.get("created_at")
                if isinstance(created_raw, str):
                    try:
                        created_dt = datetime.fromisoformat(created_raw)
                        elapsed = (now - created_dt).total_seconds()
                        remaining = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed)
                        if remaining > 0:
                            return remaining
                    except ValueError:
                        return None
    return None


def create_otp_challenge(subject: str, purpose: OTPPurpose) -> str:
    """Create and persist a single active 6-digit OTP challenge for subject+purpose."""
    normalized = subject.strip().casefold()
    otp = generate_otp()
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=OTP_EXPIRE_MINUTES)
    record = {
        "subject": normalized,
        "purpose": purpose.value,
        "code_hash": hash_secret_code(normalized, purpose, otp),
        "created_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "attempts": 0,
    }
    with _OTP_LOCK:
        records = _prune_expired(_load_records_unlocked(), now)
        records = [
            rec
            for rec in records
            if not (
                rec.get("subject") == normalized and rec.get("purpose") == purpose.value
            )
        ]
        records.append(record)
        _save_records_unlocked(records)
    return otp


def verify_otp_challenge(
    subject: str, purpose: OTPPurpose, code: str
) -> tuple[bool, str]:
    """Verify a single-use OTP challenge, enforcing expiry and attempt limits."""
    normalized = subject.strip().casefold()
    now = datetime.now(UTC)
    candidate_hash = hash_secret_code(normalized, purpose, code.strip())

    with _OTP_LOCK:
        records = _load_records_unlocked()
        match_index: int | None = None
        for idx, rec in enumerate(records):
            if (
                rec.get("subject") == normalized
                and rec.get("purpose") == purpose.value
            ):
                match_index = idx
                break

        if match_index is None:
            _save_records_unlocked(_prune_expired(records, now))
            return False, "Invalid or expired verification code"

        rec = records[match_index]
        try:
            exp_dt = datetime.fromisoformat(str(rec.get("expires_at", "")))
        except ValueError:
            exp_dt = now - timedelta(seconds=1)

        if exp_dt <= now:
            records.pop(match_index)
            _save_records_unlocked(_prune_expired(records, now))
            return False, "Verification code has expired"

        attempts = int(rec.get("attempts", 0))
        if attempts >= MAX_OTP_ATTEMPTS:
            records.pop(match_index)
            _save_records_unlocked(_prune_expired(records, now))
            return False, "Too many invalid attempts; please request a new code"

        stored_hash = str(rec.get("code_hash", ""))
        if not hmac.compare_digest(stored_hash, candidate_hash):
            attempts += 1
            if attempts >= MAX_OTP_ATTEMPTS:
                records.pop(match_index)
                _save_records_unlocked(_prune_expired(records, now))
                return (
                    False,
                    "Too many invalid attempts; please request a new code",
                )
            rec["attempts"] = attempts
            _save_records_unlocked(_prune_expired(records, now))
            return False, "Invalid verification code"

        records.pop(match_index)
        _save_records_unlocked(_prune_expired(records, now))
        return True, "Verified"
