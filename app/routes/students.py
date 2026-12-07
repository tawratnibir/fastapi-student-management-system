from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.dependencies import require_admin
from app.schemas import (
    Department,
    StudentCreate,
    StudentOut,
    StudentStatus,
    StudentUpdate,
)
from app.storage import load_data, save_data

router = APIRouter(
    prefix="/students",
    tags=["students"],
    dependencies=[Depends(require_admin)],
)


def _find_student_index(students: list[dict], student_id: str) -> Optional[int]:
    """Return the list index for a matching student ID, or None if not found."""
    for index, student in enumerate(students):
        if student.get("id") == student_id:
            return index
    return None


@router.get("", response_model=list[StudentOut])
@router.get("/", response_model=list[StudentOut], include_in_schema=False)
def read_students(
    status: Optional[StudentStatus] = None,
    department: Optional[Department] = None,
    search: Optional[str] = None,
) -> list[dict]:
    """List students with optional filtering by status, department, and search term."""
    students = load_data()

    if status is not None:
        students = [s for s in students if s.get("status") == status.value]

    if department is not None:
        students = [s for s in students if s.get("department") == department.value]

    if search:
        term = search.strip().lower()
        if term:
            students = [
                s
                for s in students
                if term in s.get("first_name", "").lower()
                or term in s.get("last_name", "").lower()
                or term in s.get("email", "").lower()
            ]

    return students


@router.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
@router.post(
    "/",
    response_model=StudentOut,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_student(student: StudentCreate) -> dict:
    """Create a new student record with a server-generated UUID."""
    students = load_data()
    new_student = {"id": str(uuid4()), **student.model_dump(mode="json")}
    students.append(new_student)
    save_data(students)
    return new_student


@router.get("/{student_id}", response_model=StudentOut)
def get_student(student_id: str) -> dict:
    """Retrieve a single student record by ID."""
    students = load_data()
    index = _find_student_index(students, student_id)
    if index is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student not found"
        )
    return students[index]


@router.patch("/{student_id}", response_model=StudentOut)
@router.put("/{student_id}", response_model=StudentOut)
def update_student(student_id: str, student_update: StudentUpdate) -> dict:
    """Update an existing student record partially (PATCH) or fully (PUT)."""
    students = load_data()
    index = _find_student_index(students, student_id)
    if index is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student not found"
        )

    updates = {
        key: value
        for key, value in student_update.model_dump(
            exclude_unset=True, mode="json"
        ).items()
        if value is not None
    }
    updated_student = {**students[index], **updates}
    students[index] = updated_student
    save_data(students)
    return updated_student


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(student_id: str) -> Response:
    """Delete a student record by ID."""
    students = load_data()
    index = _find_student_index(students, student_id)
    if index is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student not found"
        )

    students.pop(index)
    save_data(students)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
