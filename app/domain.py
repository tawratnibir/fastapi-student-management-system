import re
from dataclasses import dataclass
from typing import Any, Optional
from uuid import uuid4

from app.repository import JsonStudentRepository, StudentRepository
from app.schemas import Department, StudentCreate, StudentStatus, StudentUpdate

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DomainError(Exception):
    """Base exception for student domain rule violations."""

    status_code: int = 400

    def __init__(self, detail: str, status_code: Optional[int] = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class StudentNotFoundError(DomainError):
    """Raised when a requested student record cannot be located."""

    status_code = 404


class DuplicateEmailError(DomainError):
    """Raised when a student email conflicts with an existing student."""

    status_code = 409


class DomainValidationError(DomainError):
    """Raised when student data violates domain-level invariants."""

    status_code = 422


def _normalize_name(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 2 or len(cleaned) > 50:
        raise DomainValidationError(
            f"{field_name} must be between 2 and 50 non-whitespace characters"
        )
    return cleaned


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) < 5 or len(cleaned) > 100 or not EMAIL_PATTERN.fullmatch(cleaned):
        raise DomainValidationError("email must be a valid email address")
    return cleaned


def normalize_student_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate student attributes according to domain rules."""
    normalized = dict(fields)
    if "first_name" in normalized and normalized["first_name"] is not None:
        normalized["first_name"] = _normalize_name(
            normalized["first_name"], "first_name"
        )
    if "last_name" in normalized and normalized["last_name"] is not None:
        normalized["last_name"] = _normalize_name(normalized["last_name"], "last_name")
    if "email" in normalized and normalized["email"] is not None:
        normalized["email"] = _normalize_email(normalized["email"])
    return normalized


@dataclass
class StudentEntity:
    """Domain representation of a student record and its core invariants."""

    id: str
    first_name: str
    last_name: str
    email: str
    department: Department
    status: StudentStatus = StudentStatus.active

    @property
    def full_name(self) -> str:
        """Return the student's combined full name."""
        return f"{self.first_name} {self.last_name}"

    @property
    def is_active(self) -> bool:
        """Return True if the student is currently active."""
        return self.status == StudentStatus.active

    def validate(self) -> None:
        """Normalize fields and enforce domain invariants on this entity."""
        normalized = normalize_student_fields(
            {
                "first_name": self.first_name,
                "last_name": self.last_name,
                "email": self.email,
            }
        )
        self.first_name = normalized["first_name"]
        self.last_name = normalized["last_name"]
        self.email = normalized["email"]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StudentEntity":
        """Construct a StudentEntity from a raw persistence dictionary."""
        return cls(
            id=data["id"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            email=data["email"],
            department=Department(data["department"]),
            status=StudentStatus(data["status"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entity to a persistence-ready dictionary."""
        return {
            "id": self.id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "email": self.email,
            "department": self.department.value,
            "status": self.status.value,
        }


class StudentDomainService:
    """Application domain service enforcing business rules over a repository."""

    def __init__(self, repository: Optional[StudentRepository] = None) -> None:
        self.repository: StudentRepository = repository or JsonStudentRepository()

    def list_students(
        self,
        status: Optional[StudentStatus] = None,
        department: Optional[Department] = None,
        search: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """List students matching optional domain filters."""
        return self.repository.find(
            status=status, department=department, search=search
        )

    def get_student(self, student_id: str) -> dict[str, Any]:
        """Fetch a student by ID or raise StudentNotFoundError."""
        student = self.repository.get_by_id(student_id)
        if student is None:
            raise StudentNotFoundError("Student not found")
        return student

    def create_student(self, payload: StudentCreate) -> dict[str, Any]:
        """Validate, deduplicate, and create a new student record."""
        raw_fields = payload.model_dump(mode="json")
        normalized = normalize_student_fields(raw_fields)

        if self.repository.get_by_email(normalized["email"]) is not None:
            raise DuplicateEmailError(
                f"A student with email '{normalized['email']}' already exists"
            )

        entity = StudentEntity(
            id=str(uuid4()),
            first_name=normalized["first_name"],
            last_name=normalized["last_name"],
            email=normalized["email"],
            department=Department(normalized["department"]),
            status=StudentStatus(normalized["status"]),
        )
        entity.validate()
        return self.repository.create(entity.to_dict())

    def update_student(
        self, student_id: str, payload: StudentUpdate
    ) -> dict[str, Any]:
        """Validate and apply partial or full updates to an existing student."""
        existing = self.repository.get_by_id(student_id)
        if existing is None:
            raise StudentNotFoundError("Student not found")

        raw_updates = {
            key: value
            for key, value in payload.model_dump(
                exclude_unset=True, mode="json"
            ).items()
            if value is not None
        }
        updates = normalize_student_fields(raw_updates)

        if "email" in updates:
            owner = self.repository.get_by_email(updates["email"])
            if owner is not None and owner.get("id") != student_id:
                raise DuplicateEmailError(
                    f"A student with email '{updates['email']}' already exists"
                )

        updated = self.repository.update(student_id, updates)
        if updated is None:
            raise StudentNotFoundError("Student not found")
        return updated

    def delete_student(self, student_id: str) -> None:
        """Delete a student by ID or raise StudentNotFoundError."""
        if not self.repository.delete(student_id):
            raise StudentNotFoundError("Student not found")
