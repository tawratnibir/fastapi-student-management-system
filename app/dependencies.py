from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError

from app.auth import decode_access_token
from app.auth_schemas import UserInDB, UserRole
from app.user_storage import find_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> UserInDB:
    """Validate the Bearer access token and load its current user account."""
    if credentials is None or not credentials.credentials:
        raise _credentials_exception()

    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("scope") != "access":
            raise _credentials_exception()

        user_id = payload.get("sub")
        if not isinstance(user_id, str):
            raise _credentials_exception()

        stored_user = find_user_by_id(user_id)
        if stored_user is None:
            raise _credentials_exception()
        user = UserInDB.model_validate(stored_user)

        # Invalidates old tokens immediately if role or token_version changes.
        if payload.get("role") != user.role.value:
            raise _credentials_exception()
        if payload.get("tv", 0) != user.token_version:
            raise _credentials_exception()
    except (InvalidTokenError, ValidationError):
        raise _credentials_exception() from None

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified",
        )
    return user


def require_admin(
    current_user: Annotated[UserInDB, Depends(get_current_user)],
) -> UserInDB:
    """Allow only an authenticated admin account."""
    if current_user.role is not UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


def require_student(
    current_user: Annotated[UserInDB, Depends(get_current_user)],
) -> UserInDB:
    """Allow only an authenticated student account."""
    if current_user.role is not UserRole.student:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student access required",
        )
    return current_user
