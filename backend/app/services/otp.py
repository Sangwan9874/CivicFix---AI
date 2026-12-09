"""Cryptographically secure Email OTP generation, hashing, rate-limiting, and verification."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import (
    otp_max_attempts,
    otp_max_requests_per_window,
    otp_rate_window_seconds,
    otp_resend_cooldown_seconds,
    otp_ttl_seconds,
)
from app.errors import ApiError
from app.models.email_otp import EmailOTP
from app.security import SECRET_KEY
from app.services.email import send_otp_email


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _hash_otp(email: str, purpose: str, code: str) -> str:
    payload = f"{_normalize_email(email)}:{purpose}:{code.strip()}".encode("utf-8")
    return hmac.new(SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def generate_otp_code() -> str:
    """Return a 6-digit zero-padded CSPRNG verification code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def check_otp_limits(db: Session, *, email: str, purpose: str) -> None:
    """Enforce resend cooldown and sliding-window request rate limit."""
    normalized = _normalize_email(email)
    now = datetime.now(timezone.utc)

    latest = db.scalar(
        select(EmailOTP)
        .where(func.lower(EmailOTP.email) == normalized, EmailOTP.purpose == purpose)
        .order_by(EmailOTP.created_at.desc())
        .limit(1)
    )
    cooldown = otp_resend_cooldown_seconds()
    if latest is not None and latest.created_at is not None:
        created = (
            latest.created_at.replace(tzinfo=timezone.utc)
            if latest.created_at.tzinfo is None
            else latest.created_at
        )
        elapsed = (now - created).total_seconds()
        if elapsed < cooldown:
            wait = max(1, int(cooldown - elapsed))
            raise ApiError(
                429,
                "OTP_COOLDOWN",
                f"Please wait {wait} seconds before requesting another verification code.",
            )

    window_start = now - timedelta(seconds=otp_rate_window_seconds())
    recent_count = db.scalar(
        select(func.count(EmailOTP.id)).where(
            func.lower(EmailOTP.email) == normalized,
            EmailOTP.created_at >= window_start,
        )
    )
    if (recent_count or 0) >= otp_max_requests_per_window():
        raise ApiError(
            429,
            "OTP_RATE_LIMITED",
            "Too many verification code requests. Please try again later.",
        )


def issue_and_send_otp(
    db: Session,
    *,
    email: str,
    purpose: str,
    deliver: bool = True,
) -> int:
    """Create a hashed single-use OTP and send it via email.

    Returns the resend cooldown in seconds. Never returns or logs the OTP code.
    """
    normalized = _normalize_email(email)
    check_otp_limits(db, email=normalized, purpose=purpose)

    now = datetime.now(timezone.utc)
    # Invalidate any previous unused OTPs for this email & purpose.
    db.execute(
        update(EmailOTP)
        .where(
            func.lower(EmailOTP.email) == normalized,
            EmailOTP.purpose == purpose,
            EmailOTP.used_at.is_(None),
        )
        .values(used_at=now)
    )

    code = generate_otp_code()
    record = EmailOTP(
        email=normalized,
        purpose=purpose,
        code_hash=_hash_otp(normalized, purpose, code),
        attempts=0,
        expires_at=now + timedelta(seconds=otp_ttl_seconds()),
        created_at=now,
    )
    db.add(record)
    db.flush()

    if deliver:
        send_otp_email(recipient=normalized, code=code, purpose=purpose)

    db.commit()
    return otp_resend_cooldown_seconds()


def verify_otp_code(db: Session, *, email: str, purpose: str, code: str) -> None:
    """Verify a 6-digit OTP; enforces expiry, single-use, and attempt limits."""
    normalized = _normalize_email(email)
    cleaned_code = code.strip()
    now = datetime.now(timezone.utc)

    record = db.scalar(
        select(EmailOTP)
        .where(
            func.lower(EmailOTP.email) == normalized,
            EmailOTP.purpose == purpose,
            EmailOTP.used_at.is_(None),
        )
        .order_by(EmailOTP.created_at.desc())
        .limit(1)
    )

    if record is None:
        raise ApiError(
            400,
            "OTP_INVALID_OR_EXPIRED",
            "Verification code is invalid or has expired.",
        )

    expires_at = (
        record.expires_at.replace(tzinfo=timezone.utc)
        if record.expires_at.tzinfo is None
        else record.expires_at
    )
    if expires_at < now:
        record.used_at = now
        db.commit()
        raise ApiError(
            400,
            "OTP_INVALID_OR_EXPIRED",
            "Verification code is invalid or has expired.",
        )

    max_attempts = otp_max_attempts()
    if record.attempts >= max_attempts:
        record.used_at = now
        db.commit()
        raise ApiError(
            429,
            "OTP_TOO_MANY_ATTEMPTS",
            "Too many incorrect attempts. Please request a new verification code.",
        )

    record.attempts += 1
    expected_hash = _hash_otp(normalized, purpose, cleaned_code)
    if not hmac.compare_digest(record.code_hash, expected_hash):
        if record.attempts >= max_attempts:
            record.used_at = now
        db.commit()
        raise ApiError(
            400,
            "OTP_INVALID_OR_EXPIRED",
            "Verification code is invalid or has expired.",
        )

    # Single-use: mark consumed immediately.
    record.used_at = now
    db.flush()
