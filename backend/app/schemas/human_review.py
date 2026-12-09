"""Pydantic schemas for the official human authenticity review queue.

Defines request bodies for approving, rejecting, or annotating flagged
reports and response payloads for queue listings, counts, and audit history.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.evidence import EvidenceOut


# --- Section: Request Schemas ---
class HumanReviewApproveIn(BaseModel):
    """Request body for ``POST /human-review/reports/{id}/approve``."""

    model_config = ConfigDict(extra="forbid")

    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class HumanReviewRejectIn(BaseModel):
    """Request body for ``POST /human-review/reports/{id}/reject``."""

    model_config = ConfigDict(extra="forbid")

    rejection_reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)
    ]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class HumanReviewNoteIn(BaseModel):
    """Request body for ``POST /human-review/reports/{id}/notes``."""

    model_config = ConfigDict(extra="forbid")

    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


# --- Section: Response Schemas ---
class HumanReviewAuditOut(BaseModel):
    """Serialized ``HumanReviewAudit`` entry with optional resolved actor name."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    action: str
    previous_authenticity_status: str | None
    new_authenticity_status: str | None
    previous_review_status: str | None
    new_review_status: str | None
    reason: str | None
    notes: str | None
    created_at: datetime


class HumanReviewItemOut(BaseModel):
    """Report summary and evidence payload displayed in the human review queue."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    category: str | None
    status: str
    location_text: str | None
    latitude: float | None
    longitude: float | None
    show_name: bool
    reporter_name: str | None
    authenticity_status: str
    human_review_status: str
    human_review_reason: str | None
    human_reviewer_id: uuid.UUID | None
    human_reviewer_name: str | None = None
    human_reviewed_at: datetime | None
    human_review_notes: str | None
    human_rejection_reason: str | None
    photo_count: int = 0
    evidence: list[EvidenceOut] = []
    created_at: datetime
    updated_at: datetime


class HumanReviewCountsOut(BaseModel):
    """Queue status counts displayed in human review filter tabs."""

    pending: int
    approved: int
    rejected: int


class HumanReviewListOut(BaseModel):
    """Paginated human review queue response with summary counts."""

    items: list[HumanReviewItemOut]
    counts: HumanReviewCountsOut
    page: int
    page_size: int
    total: int


class HumanReviewDetailOut(BaseModel):
    """Full human review detail payload including report, evidence, and audit log."""

    report: HumanReviewItemOut
    evidence: list[EvidenceOut]
    audit_history: list[HumanReviewAuditOut]


# --- Section: Filter Types ---
HumanReviewFilterStatus = Literal["PENDING", "APPROVED", "REJECTED", "all"]
