"""SQLAlchemy ORM model for citizen-submitted civic issue reports.

Central domain entity tracking issue metadata, geolocation, authority routing,
complaint draft approval, external submission status, community sharing, and
image authenticity / human review state.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.choices import (
    AUTHENTICITY_STATUSES,
    HUMAN_REVIEW_STATUSES,
    ISSUE_CATEGORIES,
    REPORT_STATUSES,
    SUBMISSION_STATUSES,
    sql_list,
)

if TYPE_CHECKING:
    from app.models.jurisdiction import Jurisdiction
    from app.models.user import User


# --- Section: Report Model ---
class Report(Base):
    """A civic issue recorded by a citizen (database-schema.md section 4)."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("btrim(title) <> ''", name="title_not_blank"),
        CheckConstraint("btrim(description) <> ''", name="description_not_blank"),
        CheckConstraint(
            f"category IS NULL OR category IN ({sql_list(ISSUE_CATEGORIES)})",
            name="category_valid",
        ),
        CheckConstraint(f"status IN ({sql_list(REPORT_STATUSES)})", name="status_valid"),
        CheckConstraint(
            f"submission_status IN ({sql_list(SUBMISSION_STATUSES)})",
            name="submission_status_valid",
        ),
        CheckConstraint(
            f"authenticity_status IN ({sql_list(AUTHENTICITY_STATUSES)})",
            name="authenticity_status_valid",
        ),
        CheckConstraint(
            f"human_review_status IN ({sql_list(HUMAN_REVIEW_STATUSES)})",
            name="human_review_status_valid",
        ),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        # Only a confirmed submission may carry a reference or submission time.
        CheckConstraint(
            "submission_status = 'confirmed'"
            " OR (external_reference IS NULL AND submitted_at IS NULL)",
            name="submission_details_only_when_confirmed",
        ),
        # The three approval columns are filled only while an approval is valid.
        CheckConstraint(
            "(approved_draft_id IS NULL AND approved_at IS NULL AND approved_by_user_id IS NULL)"
            " OR (approved_draft_id IS NOT NULL AND approved_at IS NOT NULL"
            " AND approved_by_user_id IS NOT NULL)",
            name="approval_all_or_nothing",
        ),
        # The approved draft must belong to this report. use_alter=True because
        # reports and complaint_drafts reference each other: the key is added
        # after both tables exist.
        ForeignKeyConstraint(
            ["id", "approved_draft_id"],
            ["complaint_drafts.report_id", "complaint_drafts.id"],
            name="fk_reports_approved_draft_same_report",
            ondelete="RESTRICT",
            use_alter=True,
        ),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Foreign key to the citizen User who created this report (indexed, RESTRICT delete).
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # Short summary title of the civic issue (non-blank, max 200 chars).
    title: Mapped[str] = mapped_column(String(200))
    # Detailed citizen description of the issue (non-blank).
    description: Mapped[str] = mapped_column(Text)
    # Issue category from ISSUE_CATEGORIES, or NULL if not yet categorized (indexed).
    category: Mapped[str | None] = mapped_column(String(50), index=True)
    # Workflow lifecycle status from REPORT_STATUSES; defaults to 'reported' (indexed).
    status: Mapped[str] = mapped_column(
        String(30), default="reported", server_default="reported", index=True
    )
    # Human-readable address or landmark description (optional, max 500 chars).
    location_text: Mapped[str | None] = mapped_column(String(500))
    # Issue latitude in [-90, 90] (optional).
    latitude: Mapped[float | None] = mapped_column(Double)
    # Issue longitude in [-180, 180] (optional).
    longitude: Mapped[float | None] = mapped_column(Double)
    # Foreign key to the target civic Authority (optional, indexed, RESTRICT delete).
    authority_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("authorities.id", ondelete="RESTRICT"), index=True
    )
    # Foreign key to the routed Jurisdiction (nullable for legacy/unmapped reports).
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="RESTRICT"), index=True
    )
    # Exact boundary version used when this report was automatically routed.
    boundary_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdiction_boundaries.id", ondelete="SET NULL")
    )
    # Jurisdiction routing state ('MAPPED', 'JURISDICTION_UNMAPPED', 'MANUALLY_ASSIGNED').
    routing_status: Mapped[str] = mapped_column(
        String(30),
        default="JURISDICTION_UNMAPPED",
        server_default="JURISDICTION_UNMAPPED",
        index=True,
    )
    # Optional routing notes from automated detection or Super Admin resolution.
    routing_notes: Mapped[str | None] = mapped_column(String(500))
    # Department responsible for handling the routed complaint (e.g. Sanitation & SWM).
    assigned_department: Mapped[str | None] = mapped_column(String(150))
    # Institution routing & optional student affiliation metadata.
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL"), index=True
    )
    authority_type: Mapped[str | None] = mapped_column(String(30))
    reported_institution_code: Mapped[str | None] = mapped_column(String(60))
    student_affiliation: Mapped[str | None] = mapped_column(String(120))
    # UUID of the approved ComplaintDraft belonging to this report (composite FK).
    approved_draft_id: Mapped[uuid.UUID | None]
    # UTC timestamp when the complaint draft was approved.
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Foreign key to the User who approved the draft (RESTRICT delete).
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # External authority submission status from SUBMISSION_STATUSES.
    submission_status: Mapped[str] = mapped_column(
        String(30), default="not_submitted", server_default="not_submitted"
    )
    # External portal/ticket reference ID, populated only when submission_status='confirmed'.
    external_reference: Mapped[str | None] = mapped_column(String(255))
    # UTC timestamp when submission was confirmed (NULL unless confirmed).
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Timestamp while shared with residents within 2 km; NULL means private.
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Whether the owner's name is visible to others (False = anonymous by default).
    show_name: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Latest photo authenticity status from AUTHENTICITY_STATUSES (indexed).
    authenticity_status: Mapped[str] = mapped_column(
        String(40), default="INCONCLUSIVE", server_default="INCONCLUSIVE", index=True
    )
    # Human review queue status from HUMAN_REVIEW_STATUSES (indexed).
    human_review_status: Mapped[str] = mapped_column(
        String(30), default="NOT_REQUIRED", server_default="NOT_REQUIRED", index=True
    )
    # Short machine/automated reason explaining why human review was requested.
    human_review_reason: Mapped[str | None] = mapped_column(String(255))
    # Foreign key to the official User assigned/acting as human reviewer (indexed).
    human_reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # UTC timestamp when a human reviewer completed their decision.
    human_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Reviewer's explanatory notes recorded during human review.
    human_review_notes: Mapped[str | None] = mapped_column(Text)
    # Reviewer's rejection reason if human_review_status='REJECTED'.
    human_rejection_reason: Mapped[str | None] = mapped_column(Text)
    # UTC timestamp when the report was created (indexed).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    # UTC timestamp automatically updated on any report modification.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # The owner, loaded with one extra query for a whole list ("selectin"),
    # only to show their name when show_name is true.
    owner: Mapped["User"] = relationship(foreign_keys=[user_id], lazy="selectin")  # noqa: F821
    human_reviewer: Mapped["User | None"] = relationship(  # noqa: F821
        foreign_keys=[human_reviewer_id], lazy="selectin"
    )
    jurisdiction: Mapped["Jurisdiction | None"] = relationship(  # noqa: F821
        foreign_keys=[jurisdiction_id], lazy="selectin"
    )

    @property
    def reporter_name(self) -> str | None:
        """Return the owner's name if ``show_name`` is true, else ``None``.

        Returns:
            Reporter's display name or ``None`` for anonymous reports.
        """
        return self.owner.name if self.show_name else None

    @property
    def jurisdiction_name(self) -> str | None:
        return self.jurisdiction.name if self.jurisdiction else None

    @property
    def jurisdiction_code(self) -> str | None:
        return self.jurisdiction.code if self.jurisdiction else None
