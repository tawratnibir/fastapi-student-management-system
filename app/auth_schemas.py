from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserRole(str, Enum):
    """Roles supported by the API authorization layer."""

    admin = "admin"
    student = "student"


class EmailNormalizedModel(BaseModel):
    """Base schema that normalizes and validates email addresses."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    email: str = Field(
        ...,
        min_length=5,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.casefold()


class UserRegister(EmailNormalizedModel):
    """Public registration input; the server always assigns the student role."""

    full_name: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(EmailNormalizedModel):
    """Email and password login input."""

    password: str = Field(..., min_length=1, max_length=128)


class EmailRequest(EmailNormalizedModel):
    """Input schema containing only a normalized email address."""


class EmailOTPVerify(EmailNormalizedModel):
    """Verify an email address using a 6-digit OTP code."""

    otp: str = Field(..., pattern=r"^\d{6}$")


class ChallengeTokenRequest(BaseModel):
    """Request referencing a pending 2FA challenge token."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    challenge_token: str = Field(..., min_length=10)


class Login2FAVerify(ChallengeTokenRequest):
    """Complete 2FA login using the challenge token and email OTP."""

    otp: str = Field(..., pattern=r"^\d{6}$")


class ForgotPasswordConfirm(EmailNormalizedModel):
    """Confirm forgot-password flow (before login) using email OTP."""

    otp: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=8, max_length=128)


class ResetPasswordConfirm(BaseModel):
    """Confirm authenticated password reset (after login) with email OTP."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=128)
    otp: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=8, max_length=128)


class UserOut(BaseModel):
    """Safe user representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    is_verified: bool = False
    two_factor_enabled: bool = True


class UserInDB(UserOut):
    """Internal persisted user representation containing credentials and token state."""

    hashed_password: str
    token_version: int = 0


class Token(BaseModel):
    """Bearer access token response."""

    access_token: str
    token_type: str = "bearer"


class LoginChallengeResponse(BaseModel):
    """Intermediate login response when email 2FA OTP verification is required."""

    requires_2fa: Literal[True] = True
    challenge_token: str
    token_type: Literal["2fa_pending"] = "2fa_pending"
    message: str


class RegisterResponse(BaseModel):
    """Registration response indicating whether email verification is required."""

    user: UserOut
    verification_required: bool = True
    message: str


class MessageResponse(BaseModel):
    """Standard status message response."""

    message: str
