import json
from pathlib import Path
from threading import Lock
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / "users.json"

_STORAGE_LOCK = Lock()


def _load_users_unlocked() -> list[dict[str, Any]]:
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


def _save_users_unlocked(users: list[dict[str, Any]]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8") as file:
        json.dump(users, file, indent=4)


def load_users() -> list[dict[str, Any]]:
    """Load user accounts, returning an empty list for unusable storage."""
    with _STORAGE_LOCK:
        return _load_users_unlocked()


def save_users(users: list[dict[str, Any]]) -> None:
    """Persist user accounts to JSON storage."""
    with _STORAGE_LOCK:
        _save_users_unlocked(users)


def find_user_by_email(email: str) -> dict[str, Any] | None:
    """Find a user by normalized, case-insensitive email."""
    normalized_email = email.strip().casefold()
    return next(
        (
            user
            for user in load_users()
            if str(user.get("email", "")).casefold() == normalized_email
        ),
        None,
    )


def find_user_by_id(user_id: str) -> dict[str, Any] | None:
    """Find a user by its UUID string."""
    return next(
        (user for user in load_users() if user.get("id") == user_id),
        None,
    )


def add_user(user: dict[str, Any]) -> None:
    """Append one user account to storage."""
    with _STORAGE_LOCK:
        users = _load_users_unlocked()
        users.append(user)
        _save_users_unlocked(users)


def update_user(user_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Update fields on an existing user record and persist the result."""
    with _STORAGE_LOCK:
        users = _load_users_unlocked()
        for index, existing in enumerate(users):
            if existing.get("id") == user_id:
                updated = {**existing, **updates}
                users[index] = updated
                _save_users_unlocked(users)
                return updated
    return None
