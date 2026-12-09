"""SQLAlchemy ORM model for human authenticity review audit logs.

Provides an append-only record of every human review request, approval,
rejection, and reviewer note on flagged civic reports.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.choices import HUMAN_REVIEW_AUDIT_ACTIONS, sql_list

if TYPE_CHECKING:
    from app.models.user import User


# --- Section: HumanReviewAudit Model ---
class HumanReviewAudit(Base):
    """Append-only audit trail for manual human review decisions and notes."""

    __tablename__ = "human_review_audits"
    __table_args__ = (
        CheckConstraint(
            f"action IN ({sql_list(HUMAN_REVIEW_AUDIT_ACTIONS)})",
            name="human_review_audit_action_valid",
        ),
        Index("ix_human_review_audits_report_id_created_at", "report_id", "created_at"),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Foreign key to the reviewed Report (indexed, RESTRICT delete).
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="RESTRICT"), index=True
    )
    # Optional FK to the User who performed the action (NULL for automated escalations).
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # Audit action from HUMAN_REVIEW_AUDIT_ACTIONS ('REQUESTED', 'APPROVED', 'REJECTED', 'NOTE_ADDED').
    action: Mapped[str] = mapped_column(String(30))
    # Report's authenticity_status before this action.
    previous_authenticity_status: Mapped[str | None] = mapped_column(String(40))
    # Report's authenticity_status after this action.
    new_authenticity_status: Mapped[str | None] = mapped_column(String(40))
    # Report's human_review_status before this action.
    previous_review_status: Mapped[str | None] = mapped_column(String(30))
    # Report's human_review_status after this action.
    new_review_status: Mapped[str | None] = mapped_column(String(30))
    # Reason supplied for escalation or rejection.
    reason: Mapped[str | None] = mapped_column(Text)
    # Optional reviewer notes attached to the audit entry.
    notes: Mapped[str | None] = mapped_column(Text)
    # UTC timestamp when the audit entry was recorded (indexed).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        index=True,
    )

    # Eagerly loaded acting user for displaying reviewer attribution in audit history.
    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_user_id], lazy="selectin")  # noqa: F821
