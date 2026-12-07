import logging
import os
import smtplib
from email.message import EmailMessage

from app.otp_storage import OTP_EXPIRE_MINUTES, OTPPurpose

logger = logging.getLogger("app.email")

_PURPOSE_COPY: dict[OTPPurpose, tuple[str, str]] = {
    OTPPurpose.verify_email: (
        "Verify your Student Management email",
        "Use this verification code to activate your account",
    ),
    OTPPurpose.login_2fa: (
        "Your Student Management 2FA login code",
        "Use this one-time code to complete your sign-in",
    ),
    OTPPurpose.forgot_password: (
        "Reset your Student Management password",
        "Use this one-time code to reset your forgotten password",
    ),
    OTPPurpose.reset_password: (
        "Confirm your Student Management password change",
        "Use this one-time code to authorize your password reset",
    ),
}


def send_email(to_email: str, subject: str, body: str) -> None:
    """Send an email via configured SMTP or print to dev console when unconfigured."""
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    email_from = os.getenv("EMAIL_FROM", "noreply@student-management.local").strip()

    if not smtp_host:
        logger.info("Dev email fallback to %s | %s\n%s", to_email, subject, body)
        print(
            f"[EMAIL DEV] To: {to_email} | Subject: {subject}\n{body}",
            flush=True,
        )
        return

    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    use_ssl = os.getenv("SMTP_USE_SSL", "").strip().lower() in {"1", "true", "yes"}

    message = EmailMessage()
    message["From"] = email_from
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)

    if use_ssl:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
            if smtp_user:
                server.login(smtp_user, smtp_password)
            server.send_message(message)
        return

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
        server.starttls()
        if smtp_user:
            server.login(smtp_user, smtp_password)
        server.send_message(message)


def send_otp_email(to_email: str, purpose: OTPPurpose, otp: str) -> None:
    """Format and send a 6-digit OTP email for the given authentication purpose."""
    subject, intro = _PURPOSE_COPY.get(
        purpose,
        ("Student Management verification code", "Use this verification code"),
    )
    body = (
        f"{intro}:\n\n"
        f"    {otp}\n\n"
        f"This code expires in {OTP_EXPIRE_MINUTES} minutes. "
        "If you did not request this, you can safely ignore this email."
    )
    send_email(to_email=to_email, subject=subject, body=body)
