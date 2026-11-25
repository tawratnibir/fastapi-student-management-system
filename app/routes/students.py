from typing import Optional

from fastapi import APIRouter, Depends, Response, status

from app.domain import StudentDomainService
from app.repository import JsonStudentRepository
from app.schemas import (
    Department,
    StudentCreate,
    StudentOut,
    StudentStatus,
    StudentUpdate,
)

router = APIRouter(prefix="/students", tags=["students"])


def get_student_service() -> StudentDomainService:
    """Provide a StudentDomainService backed by JsonStudentRepository."""
    return StudentDomainService(repository=JsonStudentRepository())


@router.get("", response_model=list[StudentOut])
@router.get("/", response_model=list[StudentOut], include_in_schema=False)
def read_students(
    status: Optional[StudentStatus] = None,
    department: Optional[Department] = None,
    search: Optional[str] = None,
    service: StudentDomainService = Depends(get_student_service),
) -> list[dict]:
    """List students with optional filtering by status, department, and search term."""
    return service.list_students(status=status, department=department, search=search)


@router.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
@router.post(
    "/",
    response_model=StudentOut,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_student(
    student: StudentCreate,
    service: StudentDomainService = Depends(get_student_service),
) -> dict:
    """Create a new student record with domain validation and UUID generation."""
    return service.create_student(student)


@router.get("/{student_id}", response_model=StudentOut)
def get_student(
    student_id: str,
    service: StudentDomainService = Depends(get_student_service),
) -> dict:
    """Retrieve a single student record by ID."""
    return service.get_student(student_id)


@router.patch("/{student_id}", response_model=StudentOut)
@router.put("/{student_id}", response_model=StudentOut)
def update_student(
    student_id: str,
    student_update: StudentUpdate,
    service: StudentDomainService = Depends(get_student_service),
) -> dict:
    """Update an existing student record partially (PATCH) or fully (PUT)."""
    return service.update_student(student_id, student_update)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(
    student_id: str,
    service: StudentDomainService = Depends(get_student_service),
) -> Response:
    """Delete a student record by ID."""
    service.delete_student(student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
