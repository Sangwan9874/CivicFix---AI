"""SQLAlchemy ORM model for photo evidence metadata attached to reports.

Stores immutable photo metadata and storage keys pointing to files managed by
``app.storage`` (raw image bytes live in local or Supabase object storage).
"""

# --- Section: Imports ---
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.choices import EVIDENCE_CONTENT_TYPES, EVIDENCE_KINDS, sql_list


# --- Section: Evidence Model ---
class Evidence(Base):
    """Metadata about one photo attached to a report (database-schema.md section 11).

    The image itself lives in file storage under ``storage_key``, not in PostgreSQL.
    Rows are never updated or deleted through the API.
    """

    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(f"kind IN ({sql_list(EVIDENCE_KINDS)})", name="kind_valid"),
        CheckConstraint(
            f"content_type IN ({sql_list(EVIDENCE_CONTENT_TYPES)})",
            name="content_type_valid",
        ),
        CheckConstraint("file_size_bytes > 0", name="file_size_positive"),
        CheckConstraint("btrim(file_name) <> ''", name="file_name_not_blank"),
        CheckConstraint("btrim(storage_key) <> ''", name="storage_key_not_blank"),
        # A blank description is stored as NULL, never as empty text.
        CheckConstraint(
            "description IS NULL OR btrim(description) <> ''",
            name="description_not_blank",
        ),
        # Supports "this report's photos, oldest first".
        Index("ix_evidence_report_id_uploaded_at", "report_id", "uploaded_at"),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Foreign key to the parent Report (RESTRICT delete).
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="RESTRICT")
    )
    # Foreign key to the User who uploaded this photo (RESTRICT delete).
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # Evidence role ('report_photo' or 'repair_photo').
    kind: Mapped[str] = mapped_column(String(30))
    # Original uploaded filename for display only (non-blank, never used for paths).
    file_name: Mapped[str] = mapped_column(String(255))
    # Backend-generated unique object key in file storage (unique, non-blank).
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    # Validated MIME type from EVIDENCE_CONTENT_TYPES.
    content_type: Mapped[str] = mapped_column(String(100))
    # Positive file size in bytes.
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    # Optional caption/description (NULL if blank).
    description: Mapped[str | None] = mapped_column(Text)
    # Set in Python on insert so multiple uploads in one transaction get distinct timestamps.
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
