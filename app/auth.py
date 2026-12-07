import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash
from pydantic import ValidationError

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from app.auth_schemas import UserInDB
from app.user_storage import find_user_by_email

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
# An environment value keeps tokens valid across restarts. The random fallback
# is convenient and safe for a single local development process only.
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or secrets.token_hex(32)

password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash("dummy-password-used-for-timing-only")


def hash_password(password: str) -> str:
    """Hash a plaintext password using pwdlib's recommended algorithm."""
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Safely verify a plaintext password against a stored hash."""
    try:
        return password_hash.verify(password, hashed_password)
    except (TypeError, ValueError):
        return False


def authenticate_user(email: str, password: str) -> UserInDB | None:
    """Return a valid user when the email and password match."""
    stored_user = find_user_by_email(email)
    if stored_user is None:
        verify_password(password, DUMMY_HASH)
        return None

    try:
        user = UserInDB.model_validate(stored_user)
    except ValidationError:
        verify_password(password, DUMMY_HASH)
        return None

    if not user.hashed_password:
        verify_password(password, DUMMY_HASH)
        return None

    if not verify_password(password, user.hashed_password):
        return None
    return user


def create_access_token(user: UserInDB) -> str:
    """Create a signed, expiring access JWT for a verified user account."""
    now = datetime.now(UTC)
    payload = {
        "sub": user.id,
        "role": user.role.value,
        "scope": "access",
        "tv": user.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)


def create_challenge_token(
    user: UserInDB, scope: str = "2fa_pending", expires_minutes: int = 10
) -> str:
    """Create a short-lived scoped token for multi-step auth challenges."""
    now = datetime.now(UTC)
    payload = {
        "sub": user.id,
        "scope": scope,
        "tv": user.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode a JWT and require its identity and expiration claims."""
    return jwt.decode(
        token,
        JWT_SECRET_KEY,
        algorithms=[ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
