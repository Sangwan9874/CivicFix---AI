"""SQLAlchemy ORM model for append-only report timeline events.

Records every state transition, analysis run, submission update, and repair
verification milestone on a report, ordered deterministically by ``sequence``.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


# --- Section: ReportEvent Model ---
class ReportEvent(Base):
    """One entry in a report's history (database-schema.md section 8).

    Append-only: there is no ``updated_at``, because events are never changed.
    """

    __tablename__ = "report_events"
    __table_args__ = (
        CheckConstraint("btrim(event_type) <> ''", name="event_type_not_blank"),
        CheckConstraint("btrim(description) <> ''", name="description_not_blank"),
        Index("ix_report_events_report_id_created_at", "report_id", "created_at"),
        # Supports "this report's events, oldest first".
        Index("ix_report_events_report_id_sequence", "report_id", "sequence"),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # PostgreSQL identity sequence (1, 2, 3, ...) for deterministic ordering within a transaction.
    sequence: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    # Foreign key to the parent Report (RESTRICT delete).
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="RESTRICT")
    )
    # Optional FK to the User who triggered this event (NULL for system events).
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # Machine-readable event identifier (non-blank, max 50 chars).
    event_type: Mapped[str] = mapped_column(String(50))
    # Human-readable description shown on the report timeline (non-blank).
    description: Mapped[str] = mapped_column(Text)
    # Structured JSONB payload (named event_metadata to avoid SQLAlchemy's reserved 'metadata').
    event_metadata: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    # Uses clock_timestamp() instead of now() so events in one transaction stay ordered.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
