"""SQLAlchemy ORM model for civic authorities in the CivicFix AI directory.

Represents municipal departments and public agencies to which citizen
complaints can be routed, along with supported issue categories and
verification status.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.choices import ISSUE_CATEGORIES, VERIFICATION_STATUSES, sql_list


# --- Section: Authority Model ---
class Authority(Base):
    """An entry in the maintained authority directory (database-schema.md section 7)."""

    __tablename__ = "authorities"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("btrim(region) <> ''", name="region_not_blank"),
        CheckConstraint(
            f"verification_status IN ({sql_list(VERIFICATION_STATUSES)})",
            name="verification_status_valid",
        ),
        # "<@" means "is contained by": every element must be a known category.
        CheckConstraint(
            f"supported_categories <@ ARRAY[{sql_list(ISSUE_CATEGORIES)}]::varchar[]",
            name="supported_categories_valid",
        ),
        # A record cannot be labeled verified without a verification date.
        CheckConstraint(
            "verification_status <> 'verified' OR last_verified_at IS NOT NULL",
            name="verified_has_date",
        ),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Official authority or department name (non-blank, max 200 chars).
    name: Mapped[str] = mapped_column(String(200))
    # Geographic jurisdiction or city/district name (non-blank, max 200 chars).
    region: Mapped[str] = mapped_column(String(200))
    # PostgreSQL text array of ISSUE_CATEGORIES handled by this authority.
    supported_categories: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), default=list, server_default=text("'{}'")
    )
    # Optional public contact or complaint portal URL (max 500 chars).
    contact_url: Mapped[str | None] = mapped_column(String(500))
    # Directory verification state ('verified' or 'unverified'); defaults to 'unverified'.
    verification_status: Mapped[str] = mapped_column(
        String(30), default="unverified", server_default="unverified"
    )
    # UTC timestamp when this authority record was last verified (required if verified).
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # UTC timestamp when the authority record was created.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # UTC timestamp automatically updated on modification.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
