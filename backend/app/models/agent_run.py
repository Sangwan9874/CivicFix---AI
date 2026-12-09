"""SQLAlchemy ORM model for AI analysis execution records.

Tracks each AI triage run against a report, storing the input snapshot,
validated JSON result (or sanitized error message), model metadata, and timing.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.choices import RUN_STATUSES, sql_list


# --- Section: AgentRun Model ---
class AgentRun(Base):
    """One AI analysis attempt and its result (database-schema.md section 9)."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(f"status IN ({sql_list(RUN_STATUSES)})", name="status_valid"),
        # "Latest analysis" is found by completed_at, so a completed run needs it.
        CheckConstraint(
            "status <> 'completed' OR (result IS NOT NULL AND completed_at IS NOT NULL)",
            name="completed_has_result",
        ),
        # Lets complaint_drafts check that an AI draft's run is for the same report.
        UniqueConstraint("report_id", "id", name="uq_agent_runs_report_id_id"),
        Index("ix_agent_runs_report_id_started_at", "report_id", "started_at"),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Foreign key to the analyzed Report (RESTRICT delete).
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="RESTRICT")
    )
    # Execution state from RUN_STATUSES ('pending', 'running', 'completed', 'failed').
    status: Mapped[str] = mapped_column(
        String(30), default="pending", server_default="pending"
    )
    # Serialized AnalysisInput snapshot sent to the analyzer (SQL NULL if None).
    input_snapshot: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    # Validated AnalysisOutput JSON dict (required when status='completed').
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    # Sanitized failure summary when status='failed' (never contains secrets or report text).
    error_message: Mapped[str | None] = mapped_column(Text)
    # Identifier of the AI model that executed this run (max 100 chars).
    model_name: Mapped[str | None] = mapped_column(String(100))
    # Prompt template version tag recorded by the backend (max 50 chars).
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    # UTC timestamp when the analysis run started.
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # UTC timestamp when the run completed or failed (required when status='completed').
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
