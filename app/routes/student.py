from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth_schemas import UserInDB, UserOut
from app.dependencies import require_student

router = APIRouter(prefix="/student", tags=["student"])


@router.get("/profile", response_model=UserOut)
def read_student_profile(
    current_user: Annotated[UserInDB, Depends(require_student)],
) -> UserInDB:
    """Return the authenticated student's own account profile."""
    return current_user
