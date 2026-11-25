from abc import ABC, abstractmethod
from typing import Any, Optional

from app import storage
from app.schemas import Department, StudentStatus


class StudentRepository(ABC):
    """Abstract repository interface for student persistence operations."""

    @abstractmethod
    def list_all(self) -> list[dict[str, Any]]:
        """Return all persisted student records."""

    @abstractmethod
    def find(
        self,
        status: Optional[StudentStatus] = None,
        department: Optional[Department] = None,
        search: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Return student records matching optional filter criteria."""

    @abstractmethod
    def get_by_id(self, student_id: str) -> Optional[dict[str, Any]]:
        """Return a student record by ID, or None if not found."""

    @abstractmethod
    def get_by_email(self, email: str) -> Optional[dict[str, Any]]:
        """Return a student record matching the given email (case-insensitive), or None."""

    @abstractmethod
    def create(self, student: dict[str, Any]) -> dict[str, Any]:
        """Persist a new student record and return it."""

    @abstractmethod
    def update(
        self, student_id: str, updates: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        """Update an existing student record by ID and return it, or None if missing."""

    @abstractmethod
    def delete(self, student_id: str) -> bool:
        """Delete a student record by ID, returning True if deleted or False if missing."""


class JsonStudentRepository(StudentRepository):
    """JSON file-backed implementation of StudentRepository."""

    @staticmethod
    def _find_index(students: list[dict[str, Any]], student_id: str) -> Optional[int]:
        for index, student in enumerate(students):
            if student.get("id") == student_id:
                return index
        return None

    def list_all(self) -> list[dict[str, Any]]:
        return storage.load_data()

    def find(
        self,
        status: Optional[StudentStatus] = None,
        department: Optional[Department] = None,
        search: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        students = self.list_all()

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

    def get_by_id(self, student_id: str) -> Optional[dict[str, Any]]:
        students = self.list_all()
        index = self._find_index(students, student_id)
        return students[index] if index is not None else None

    def get_by_email(self, email: str) -> Optional[dict[str, Any]]:
        normalized = email.strip().lower()
        for student in self.list_all():
            if student.get("email", "").strip().lower() == normalized:
                return student
        return None

    def create(self, student: dict[str, Any]) -> dict[str, Any]:
        students = self.list_all()
        record = dict(student)
        students.append(record)
        storage.save_data(students)
        return record

    def update(
        self, student_id: str, updates: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        students = self.list_all()
        index = self._find_index(students, student_id)
        if index is None:
            return None

        updated_student = {**students[index], **updates}
        students[index] = updated_student
        storage.save_data(students)
        return updated_student

    def delete(self, student_id: str) -> bool:
        students = self.list_all()
        index = self._find_index(students, student_id)
        if index is None:
            return False

        students.pop(index)
        storage.save_data(students)
        return True
