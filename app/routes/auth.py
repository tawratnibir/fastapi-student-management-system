from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    status,
)
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError

from app.auth import (
    authenticate_user,
    create_access_token,
    create_challenge_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.auth_schemas import (
    ChallengeTokenRequest,
    EmailOTPVerify,
    EmailRequest,
    ForgotPasswordConfirm,
    Login2FAVerify,
    LoginChallengeResponse,
    LoginRequest,
    MessageResponse,
    RegisterResponse,
    ResetPasswordConfirm,
    Token,
    UserInDB,
    UserOut,
    UserRegister,
    UserRole,
)
from app.dependencies import get_current_user
from app.email_service import send_otp_email
from app.otp_storage import (
    OTPPurpose,
    check_resend_cooldown,
    create_otp_challenge,
    verify_otp_challenge,
)
from app.user_storage import (
    add_user,
    find_user_by_email,
    find_user_by_id,
    update_user,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _load_validated_user_by_email(email: str) -> UserInDB | None:
    stored = find_user_by_email(email)
    if stored is None:
        return None
    try:
        return UserInDB.model_validate(stored)
    except ValidationError:
        return None


def _decode_pending_2fa_user(challenge_token: str) -> UserInDB:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired 2FA challenge token",
    )
    try:
        payload = decode_access_token(challenge_token)
        if payload.get("scope") != "2fa_pending":
            raise credentials_exc
        user_id = payload.get("sub")
        if not isinstance(user_id, str):
            raise credentials_exc
        stored = find_user_by_id(user_id)
        if stored is None:
            raise credentials_exc
        user = UserInDB.model_validate(stored)
        if payload.get("tv", 0) != user.token_version:
            raise credentials_exc
    except (InvalidTokenError, ValidationError):
        raise credentials_exc from None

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


def _enforce_resend_cooldown(subject: str, purpose: OTPPurpose) -> None:
    remaining = check_resend_cooldown(subject, purpose)
    if remaining is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {remaining}s before requesting another code",
        )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    registration: UserRegister,
    background_tasks: BackgroundTasks,
) -> RegisterResponse:
    """Register a public student account and send an email verification OTP."""
    if find_user_by_email(registration.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = UserInDB(
        id=str(uuid4()),
        email=registration.email,
        full_name=registration.full_name,
        hashed_password=hash_password(registration.password),
        role=UserRole.student,
        is_active=True,
        is_verified=False,
        two_factor_enabled=True,
        token_version=0,
    )
    add_user(user.model_dump(mode="json"))

    otp = create_otp_challenge(user.email, OTPPurpose.verify_email)
    background_tasks.add_task(send_otp_email, user.email, OTPPurpose.verify_email, otp)

    return RegisterResponse(
        user=UserOut.model_validate(user),
        verification_required=True,
        message="Account created. Enter the 6-digit verification code sent to your email.",
    )


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(payload: EmailOTPVerify) -> MessageResponse:
    """Verify a newly registered account using its 6-digit email OTP."""
    user = _load_validated_user_by_email(payload.email)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code",
        )

    if user.is_verified:
        return MessageResponse(message="Email is already verified.")

    ok, detail = verify_otp_challenge(
        user.email, OTPPurpose.verify_email, payload.otp
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )

    update_user(user.id, {"is_verified": True})
    return MessageResponse(message="Email verified successfully. You can now log in.")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(
    payload: EmailRequest,
    background_tasks: BackgroundTasks,
) -> MessageResponse:
    """Resend the email verification OTP without leaking account existence."""
    user = _load_validated_user_by_email(payload.email)
    if user is not None and user.is_active and not user.is_verified:
        _enforce_resend_cooldown(user.email, OTPPurpose.verify_email)
        otp = create_otp_challenge(user.email, OTPPurpose.verify_email)
        background_tasks.add_task(
            send_otp_email, user.email, OTPPurpose.verify_email, otp
        )

    return MessageResponse(
        message="If an unverified account exists for that email, a verification code has been sent."
    )


@router.post("/login", response_model=Token | LoginChallengeResponse)
def login(
    credentials: LoginRequest,
    background_tasks: BackgroundTasks,
) -> Token | LoginChallengeResponse:
    """Authenticate email/password credentials and start email 2FA (or issue JWT if 2FA off)."""
    user = authenticate_user(credentials.email, credentials.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please verify your email before logging in.",
        )

    if user.two_factor_enabled:
        otp = create_otp_challenge(user.email, OTPPurpose.login_2fa)
        background_tasks.add_task(
            send_otp_email, user.email, OTPPurpose.login_2fa, otp
        )
        challenge_token = create_challenge_token(user, scope="2fa_pending")
        return LoginChallengeResponse(
            challenge_token=challenge_token,
            message="A 6-digit two-factor authentication code has been sent to your email.",
        )

    return Token(access_token=create_access_token(user))


@router.post("/login/verify-otp", response_model=Token)
def verify_login_otp(payload: Login2FAVerify) -> Token:
    """Verify the email 2FA OTP and issue a full Bearer access token."""
    user = _decode_pending_2fa_user(payload.challenge_token)
    ok, detail = verify_otp_challenge(
        user.email, OTPPurpose.login_2fa, payload.otp
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )
    return Token(access_token=create_access_token(user))


@router.post("/login/resend-otp", response_model=MessageResponse)
def resend_login_otp(
    payload: ChallengeTokenRequest,
    background_tasks: BackgroundTasks,
) -> MessageResponse:
    """Resend the 2FA login OTP for an active login challenge."""
    user = _decode_pending_2fa_user(payload.challenge_token)
    _enforce_resend_cooldown(user.email, OTPPurpose.login_2fa)
    otp = create_otp_challenge(user.email, OTPPurpose.login_2fa)
    background_tasks.add_task(send_otp_email, user.email, OTPPurpose.login_2fa, otp)
    return MessageResponse(
        message="A new two-factor authentication code has been sent to your email."
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: EmailRequest,
    background_tasks: BackgroundTasks,
) -> MessageResponse:
    """Initiate pre-login password recovery by emailing an OTP if the account exists."""
    user = _load_validated_user_by_email(payload.email)
    if (
        user is not None
        and user.is_active
        and check_resend_cooldown(user.email, OTPPurpose.forgot_password) is None
    ):
        otp = create_otp_challenge(user.email, OTPPurpose.forgot_password)
        background_tasks.add_task(
            send_otp_email, user.email, OTPPurpose.forgot_password, otp
        )

    return MessageResponse(
        message="If an account with that email exists, a password reset code has been sent."
    )


@router.post("/forgot-password/confirm", response_model=MessageResponse)
def confirm_forgot_password(payload: ForgotPasswordConfirm) -> MessageResponse:
    """Complete pre-login password reset using email OTP and revoke old tokens."""
    ok, detail = verify_otp_challenge(
        payload.email, OTPPurpose.forgot_password, payload.otp
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )

    user = _load_validated_user_by_email(payload.email)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to reset password for this account",
        )

    update_user(
        user.id,
        {
            "hashed_password": hash_password(payload.new_password),
            "is_verified": True,
            "token_version": user.token_version + 1,
        },
    )
    return MessageResponse(
        message="Password has been reset. You can now log in with your new password."
    )


@router.post("/reset-password/request-otp", response_model=MessageResponse)
def request_reset_password_otp(
    current_user: Annotated[UserInDB, Depends(get_current_user)],
    background_tasks: BackgroundTasks,
) -> MessageResponse:
    """Send an email OTP to authorize an authenticated post-login password reset."""
    _enforce_resend_cooldown(current_user.email, OTPPurpose.reset_password)
    otp = create_otp_challenge(current_user.email, OTPPurpose.reset_password)
    background_tasks.add_task(
        send_otp_email, current_user.email, OTPPurpose.reset_password, otp
    )
    return MessageResponse(
        message="A password reset verification code has been sent to your email."
    )


@router.post("/reset-password/confirm", response_model=Token)
def confirm_reset_password(
    payload: ResetPasswordConfirm,
    current_user: Annotated[UserInDB, Depends(get_current_user)],
) -> Token:
    """Verify current password + email OTP, update password, and rotate session JWT."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect",
        )

    ok, detail = verify_otp_challenge(
        current_user.email, OTPPurpose.reset_password, payload.otp
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )

    updated_dict = update_user(
        current_user.id,
        {
            "hashed_password": hash_password(payload.new_password),
            "token_version": current_user.token_version + 1,
        },
    )
    if updated_dict is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found",
        )
    updated_user = UserInDB.model_validate(updated_dict)
    return Token(access_token=create_access_token(updated_user))


@router.post("/logout", response_model=MessageResponse)
def logout(
    current_user: Annotated[UserInDB, Depends(get_current_user)],
) -> MessageResponse:
    """Revoke active tokens for the authenticated user by incrementing token_version."""
    updated = update_user(
        current_user.id,
        {"token_version": current_user.token_version + 1},
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found",
        )
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=UserOut)
def read_current_user(
    current_user: Annotated[UserInDB, Depends(get_current_user)],
) -> UserInDB:
    """Return safe account information for the token owner."""
    return current_user
