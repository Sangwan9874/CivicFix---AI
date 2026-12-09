"""SQLAlchemy ORM model for community repair verification votes.

Records immutable resident votes (``fixed`` or ``still_broken``) on reports
where an official claimed a repair, scoped to each verification round.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.choices import VERIFICATION_VERDICTS, sql_list


# --- Section: RepairVerification Model ---
class RepairVerification(Base):
    """One resident's vote on a claimed repair (database-schema.md section 12).

    Rows are never updated or deleted: a vote cannot be changed.
    """

    __tablename__ = "repair_verifications"
    __table_args__ = (
        CheckConstraint(f"verdict IN ({sql_list(VERIFICATION_VERDICTS)})", name="verdict_valid"),
        # One vote per person per verification round. The database enforces it,
        # so even two requests at the same moment can't both be saved.
        UniqueConstraint("claim_event_id", "user_id"),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Foreign key to the Report being verified (indexed, RESTRICT delete).
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="RESTRICT"), index=True
    )
    # FK to the ReportEvent that moved the report to awaiting_verification (scopes each round).
    claim_event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("report_events.id", ondelete="RESTRICT")
    )
    # FK to the voting resident User (unique per claim_event_id; never exposed to owner).
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Resident's verdict ('fixed' or 'still_broken').
    verdict: Mapped[str] = mapped_column(String(20))
    # Set in Python on insert so votes in one transaction receive distinct timestamps.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
