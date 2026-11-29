"""Configurable SMTP email delivery service with explicit Demo Mode fallback."""

from email.message import EmailMessage
import logging
import smtplib
from typing import Any, Dict

from app.config import Settings
from app.core.exceptions import AppError

logger = logging.getLogger("eldershield.email")


def send_otp_email(
    *,
    to_email: str,
    full_name: str,
    otp_code: str,
    settings: Settings,
) -> Dict[str, Any]:
    """
    Deliver a 6-digit verification OTP via SMTP when configured.

    In Demo Mode without SMTP credentials, skips network delivery and returns
    a clearly marked `demo` delivery payload without claiming real email delivery.
    Outside Demo Mode, missing SMTP credentials fail with 503.
    """
    if settings.smtp_configured:
        msg = EmailMessage()
        msg["Subject"] = "ElderShield Voice - Email Verification Code"
        msg["From"] = settings.smtp_from
        msg["To"] = to_email
        msg.set_content(
            f"Hello {full_name},\n\n"
            f"Your ElderShield Voice verification code is: {otp_code}\n"
            f"This code expires in {settings.otp_expiry_minutes} minutes.\n\n"
            "If you did not request this code, please ignore this email.\n"
        )

        try:
            if settings.smtp_port == 465 and not settings.smtp_use_tls:
                with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                    server.login(settings.smtp_username, settings.smtp_password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                    if settings.smtp_use_tls:
                        server.starttls()
                    server.login(settings.smtp_username, settings.smtp_password)
                    server.send_message(msg)
            logger.info("Sent OTP verification email via SMTP.")
            return {"delivery": "smtp", "sent": True, "demo_otp": None}
        except Exception as exc:
            logger.error("SMTP OTP delivery failed (%s).", type(exc).__name__)
            raise AppError(
                502,
                "EMAIL_DELIVERY_FAILED",
                "Could not send verification email. Please try again later.",
            ) from exc

    if settings.is_demo_mode:
        logger.info("SMTP not configured; using Demo Mode development OTP flow.")
        return {"delivery": "demo", "sent": False, "demo_otp": otp_code}

    raise AppError(
        503,
        "EMAIL_NOT_CONFIGURED",
        "Email verification service is not configured.",
    )
