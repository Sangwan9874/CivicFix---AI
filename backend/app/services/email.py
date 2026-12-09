"""Transactional email delivery for CivicFix AI authentication OTPs (Resend primary, SMTP fallback)."""

import html
import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.config import (
    app_env,
    resend_api_key,
    resend_from,
    smtp_from,
    smtp_host,
    smtp_password,
    smtp_port,
    smtp_use_ssl,
    smtp_use_tls,
    smtp_user,
)
from app.errors import ApiError

logger = logging.getLogger(__name__)

RESEND_EMAILS_URL = "https://api.resend.com/emails"

_PURPOSE_SUBJECTS = {
    "login": "Your CivicFix AI sign-in code",
    "register": "Verify your CivicFix AI account",
    "reset": "Reset your CivicFix AI password",
}

_PURPOSE_INTROS = {
    "login": "Use this 6-digit code to sign in to your CivicFix AI account:",
    "register": "Use this 6-digit code to verify your email and activate your CivicFix AI citizen account:",
    "reset": "Use this 6-digit code to reset your CivicFix AI password:",
}


def _send_via_resend(*, recipient: str, subject: str, intro: str, code: str, purpose: str) -> None:
    api_key = resend_api_key()
    sender = resend_from()
    if not sender:
        logger.warning("RESEND_API_KEY is set, but RESEND_FROM is not configured.")
        raise ApiError(
            503,
            "EMAIL_DELIVERY_UNAVAILABLE",
            "Email verification sender address is not configured on this server.",
        )

    text_body = (
        f"{intro}\n\n"
        f"{code}\n\n"
        "This code expires in 5 minutes and can only be used once.\n"
        "If you did not request this code, you can safely ignore this email.\n"
    )
    html_body = (
        "<div style=\"font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
        "max-width: 480px; margin: 0 auto; padding: 24px; color: #181a20;\">"
        "<h2 style=\"margin: 0 0 12px; color: #047857;\">CivicFix AI</h2>"
        f"<p style=\"margin: 0 0 16px; line-height: 1.5;\">{html.escape(intro)}</p>"
        f"<div style=\"font-size: 28px; font-weight: 800; letter-spacing: 6px; "
        f"padding: 14px 20px; background: #ecfdf5; border: 1px solid #a7f3d0; "
        f"border-radius: 12px; text-align: center; color: #065f46; margin-bottom: 16px;\">"
        f"{html.escape(code)}</div>"
        "<p style=\"margin: 0; font-size: 13px; color: #5c5549; line-height: 1.5;\">"
        "This code expires in 5 minutes and can only be used once. "
        "If you did not request this code, you can safely ignore this email.</p>"
        "</div>"
    )

    try:
        response = httpx.post(
            RESEND_EMAILS_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": sender,
                "to": [recipient],
                "subject": subject,
                "text": text_body,
                "html": html_body,
            },
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        logger.error("Resend delivery failed (%s, purpose=%s).", type(exc).__name__, purpose)
        raise ApiError(
            503,
            "EMAIL_DELIVERY_FAILED",
            "Could not send verification email right now. Please try again shortly.",
        ) from exc

    if response.status_code == 403 and app_env() == "development":
        if smtp_host():
            logger.warning("Resend sandbox (403) in development; falling back to SMTP (purpose=%s).", purpose)
            _send_via_smtp(
                recipient=recipient,
                subject=subject,
                intro=intro,
                code=code,
                purpose=purpose,
            )
            return
        logger.warning(
            "Resend sandbox (403) blocked email to %s in development (sender=%s); dev OTP for purpose=%s is: %s",
            recipient,
            sender,
            purpose,
            code,
        )
        return

    if response.status_code not in (200, 201, 202):
        logger.error(
            "Resend API rejected OTP email (status=%s, purpose=%s).",
            response.status_code,
            purpose,
        )
        raise ApiError(
            503,
            "EMAIL_DELIVERY_FAILED",
            "Could not send verification email right now. Please try again shortly.",
        )

    message_id = None
    try:
        message_id = response.json().get("id")
    except ValueError:
        pass
    logger.info("OTP email queued via Resend (purpose=%s, id=%s).", purpose, message_id or "unknown")


def _send_via_smtp(*, recipient: str, subject: str, intro: str, code: str, purpose: str) -> None:
    host = smtp_host()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_from()
    msg["To"] = recipient
    msg.set_content(
        f"{intro}\n\n"
        f"{code}\n\n"
        "This code expires in 5 minutes and can only be used once.\n"
        "If you did not request this code, you can safely ignore this email.\n"
    )

    port = smtp_port()
    user = smtp_user()
    password = smtp_password()

    try:
        if smtp_use_ssl():
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                if smtp_use_tls():
                    server.starttls()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to send OTP email via SMTP (%s, purpose=%s).", type(exc).__name__, purpose)
        raise ApiError(
            503,
            "EMAIL_DELIVERY_FAILED",
            "Could not send verification email right now. Please try again shortly.",
        ) from exc

    logger.info("OTP email sent via SMTP (purpose=%s).", purpose)


def send_otp_email(*, recipient: str, code: str, purpose: str) -> None:
    """Send a 6-digit OTP email via Resend (primary) or SMTP (fallback).

    Never logs the OTP code or API keys. Raises ``ApiError(503, ...)`` if no
    email provider is configured or if delivery fails.
    """
    subject = _PURPOSE_SUBJECTS.get(purpose, "Your CivicFix AI verification code")
    intro = _PURPOSE_INTROS.get(purpose, "Use this 6-digit verification code:")

    if resend_api_key():
        _send_via_resend(
            recipient=recipient,
            subject=subject,
            intro=intro,
            code=code,
            purpose=purpose,
        )
        return

    if smtp_host():
        _send_via_smtp(
            recipient=recipient,
            subject=subject,
            intro=intro,
            code=code,
            purpose=purpose,
        )
        return

    logger.warning("Neither RESEND_API_KEY nor SMTP_HOST is configured; cannot deliver OTP email.")
    raise ApiError(
        503,
        "EMAIL_DELIVERY_UNAVAILABLE",
        "Email verification service is not configured on this server.",
    )
