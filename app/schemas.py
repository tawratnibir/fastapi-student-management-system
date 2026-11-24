from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class Department(str, Enum):
    """Supported academic departments."""

    computer_science = "computer_science"
    engineering = "engineering"
    business = "business"
    mathematics = "mathematics"


class StudentStatus(str, Enum):
    """Enrollment status of a student."""

    active = "active"
    graduated = "graduated"
    suspended = "suspended"


class StudentCreate(BaseModel):
    """Schema for creating a new student record."""

    first_name: str = Field(..., min_length=2, max_length=50)
    last_name: str = Field(..., min_length=2, max_length=50)
    email: str = Field(..., min_length=5, max_length=100)
    department: Department
    status: StudentStatus = StudentStatus.active


class StudentUpdate(BaseModel):
    """Schema for partial or full updates to an existing student."""

    first_name: Optional[str] = Field(default=None, min_length=2, max_length=50)
    last_name: Optional[str] = Field(default=None, min_length=2, max_length=50)
    email: Optional[str] = Field(default=None, min_length=5, max_length=100)
    department: Optional[Department] = None
    status: Optional[StudentStatus] = None


class StudentOut(BaseModel):
    """Response schema representing a persisted student record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    first_name: str
    last_name: str
    email: str
    department: Department
    status: StudentStatus
