"""Email OTP verification codes (hashed, single-use, time-limited)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class EmailOTP(Base):
    """Hashed 6-digit OTP record for email login, registration, and password reset."""

    __tablename__ = "email_otps"
    __table_args__ = (
        CheckConstraint(
            "purpose in ('login', 'register', 'reset')",
            name="valid_email_otp_purpose",
        ),
        CheckConstraint("attempts >= 0", name="non_negative_otp_attempts"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


Index(
    "ix_email_otps_email_purpose_created",
    func.lower(EmailOTP.email),
    EmailOTP.purpose,
    EmailOTP.created_at,
)
