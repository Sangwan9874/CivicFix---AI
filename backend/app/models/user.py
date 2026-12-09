"""SQLAlchemy ORM model for CivicFix AI user accounts.

Represents citizen, official, and admin accounts, including official approval
workflow state, admin review metadata, and optional private home coordinates
used for nearby repair verification.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Double, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.choices import APPROVAL_STATUSES, USER_ROLES, sql_list


# --- Section: User Model ---
class User(Base):
    """A citizen, official, or admin account (database-schema.md section 3)."""

    __tablename__ = "users"
    __table_args__ = (
        # Reject empty or whitespace-only values; NOT NULL alone allows "   ".
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("btrim(email) <> ''", name="email_not_blank"),
        CheckConstraint("btrim(password_hash) <> ''", name="password_hash_not_blank"),
        CheckConstraint(f"role IN ({sql_list(USER_ROLES)})", name="role_valid"),
        CheckConstraint(
            f"approval_status IN ({sql_list(APPROVAL_STATUSES)})", name="approval_status_valid"
        ),
        # Citizens and admins are always approved; only officials wait for an admin.
        CheckConstraint(
            "role = 'official' OR approval_status = 'approved'", name="only_officials_unapproved"
        ),
        CheckConstraint(
            "(official_department IS NULL) = (official_job_title IS NULL)",
            name="official_details_complete",
        ),
        CheckConstraint(
            "(reviewed_at IS NULL) = (reviewed_by_user_id IS NULL)", name="review_complete"
        ),
        CheckConstraint("home_latitude BETWEEN -90 AND 90", name="home_latitude_range"),
        CheckConstraint("home_longitude BETWEEN -180 AND 180", name="home_longitude_range"),
        # Half a location is useless for distances: both set, or neither.
        CheckConstraint(
            "(home_latitude IS NULL) = (home_longitude IS NULL)",
            name="home_location_complete",
        ),
        CheckConstraint(
            "admin_scope IN ('national', 'state', 'district')",
            name="user_admin_scope_valid",
        ),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Display name of the user (non-blank, max 100 chars).
    name: Mapped[str] = mapped_column(String(100))
    # Login email address (non-blank, case-insensitively unique via uq_users_email_lower).
    email: Mapped[str] = mapped_column(String(255))
    # Argon2 password hash (non-blank, max 255 chars).
    password_hash: Mapped[str] = mapped_column(String(255))
    # Whether the user's email address has been verified (OTP or OAuth).
    email_verified: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Google OIDC subject identifier ("sub") when linked with Google Sign-In.
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Whether the account is active (admin can deactivate official accounts).
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Whether the user must change their temporary password on first login.
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Account role ('citizen', 'official', or 'admin'); defaults to 'citizen'.
    role: Mapped[str] = mapped_column(String(20), default="citizen", server_default="citizen")
    # Admin approval state ('approved', 'pending', 'rejected'); defaults to 'approved'.
    approval_status: Mapped[str] = mapped_column(
        String(20), default="approved", server_default="approved"
    )
    # Self-declared department for official applicants (paired with official_job_title).
    official_department: Mapped[str | None] = mapped_column(String(150))
    # Self-declared job title for official applicants (paired with official_department).
    official_job_title: Mapped[str | None] = mapped_column(String(100))
    # Timestamp when an official account application was submitted.
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Timestamp of the latest admin approval/rejection decision.
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Foreign key to the admin User who performed the latest review (RESTRICT delete).
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # Optional admin note explaining approval or rejection (max 500 chars).
    review_note: Mapped[str | None] = mapped_column(String(500))
    # The admin behind reviewed_by_user_id, loaded only when used (the admin page).
    reviewed_by: Mapped["User | None"] = relationship(
        foreign_keys=[reviewed_by_user_id], remote_side="User.id"
    )
    # Self-declared, private home latitude in [-90, 90] for nearby repair verification.
    home_latitude: Mapped[float | None] = mapped_column(Double)
    # Self-declared, private home longitude in [-180, 180] for nearby repair verification.
    home_longitude: Mapped[float | None] = mapped_column(Double)
    # Hierarchical admin scope for multi-tier Pan-India governance ('national', 'state', 'district').
    admin_scope: Mapped[str] = mapped_column(
        String(20), default="national", server_default="national"
    )
    managed_state_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("states.id", ondelete="SET NULL"), index=True
    )
    managed_district_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("districts.id", ondelete="SET NULL"), index=True
    )
    # UTC timestamp when the user record was created.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # UTC timestamp automatically updated when the user record is modified.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def reviewed_by_name(self) -> str | None:
        """Return the name of the admin who last approved or rejected this account.

        Returns:
            Admin's display name, or ``None`` if not yet reviewed.
        """
        return self.reviewed_by.name if self.reviewed_by else None


# --- Section: Indexes ---
# Case-insensitive uniqueness: Aarav@example.com and aarav@example.com count as
# the same address. Defined after the class because it needs the email column.
Index("uq_users_email_lower", func.lower(User.email), unique=True)
