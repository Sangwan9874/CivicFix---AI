"""Business logic for the Human Review workflow (manual photo verification)."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import Evidence, HumanReviewAudit, Report, User
from app.services.jurisdiction_access import get_authorized_jurisdiction_ids
from app.services.reports import record_event


def _append_note(existing: str | None, new_note: str | None) -> str | None:
    cleaned = (new_note or "").strip()
    if not cleaned:
        return existing
    if not existing or not existing.strip():
        return cleaned
    return f"{existing.strip()}\n---\n{cleaned}"


def request_human_review(
    db: Session,
    report: Report,
    actor: User,
    reason: str,
) -> None:
    """Place a report into PENDING_HUMAN_REVIEW when automated verification is unavailable."""
    prev_auth = report.authenticity_status
    prev_rev = report.human_review_status
    cleaned_reason = (reason or "").strip()[:255] or "Verification service unavailable"

    report.authenticity_status = "PENDING_HUMAN_REVIEW"
    report.human_review_status = "PENDING"
    report.human_review_reason = cleaned_reason
    report.human_rejection_reason = None

    db.add(
        HumanReviewAudit(
            report_id=report.id,
            actor_user_id=actor.id,
            action="REQUESTED",
            previous_authenticity_status=prev_auth,
            new_authenticity_status="PENDING_HUMAN_REVIEW",
            previous_review_status=prev_rev,
            new_review_status="PENDING",
            reason=cleaned_reason,
        )
    )
    record_event(
        db,
        report,
        "human_review_requested",
        "Complaint submitted for manual human review because automated verification was unavailable.",
        actor,
        {"reason": cleaned_reason},
    )


def get_review_report_or_404(
    db: Session, report_id: uuid.UUID, reviewer: User | None = None
) -> Report:
    report = db.get(Report, report_id)
    if report is None or (
        report.human_review_status == "NOT_REQUIRED"
        and report.authenticity_status
        not in ("PENDING_HUMAN_REVIEW", "HUMAN_VERIFIED", "HUMAN_REJECTED")
    ):
        raise ApiError(404, "REVIEW_NOT_FOUND", "The human review item does not exist.")
    if reviewer is not None and reviewer.role == "official":
        authorized_ids = get_authorized_jurisdiction_ids(db, reviewer)
        if report.jurisdiction_id is None or report.jurisdiction_id not in authorized_ids:
            raise ApiError(
                403,
                "JURISDICTION_ACCESS_DENIED",
                "You are not authorized to review complaints outside your assigned jurisdiction.",
            )
    return report


def approve_human_review(
    db: Session,
    report_id: uuid.UUID,
    reviewer: User,
    note: str | None = None,
) -> Report:
    """Atomically approve a pending human-review complaint."""
    report = get_review_report_or_404(db, report_id, reviewer)
    db.refresh(report, with_for_update=True)

    if report.human_review_status != "PENDING":
        raise ApiError(
            409,
            "INVALID_REVIEW_STATE",
            f"This complaint has already been reviewed ({report.human_review_status}).",
        )

    prev_auth = report.authenticity_status
    prev_rev = report.human_review_status
    cleaned_note = (note or "").strip() or None

    report.authenticity_status = "HUMAN_VERIFIED"
    report.human_review_status = "APPROVED"
    report.human_reviewer_id = reviewer.id
    report.human_reviewed_at = datetime.now(timezone.utc)
    report.human_rejection_reason = None
    report.human_review_notes = _append_note(report.human_review_notes, cleaned_note)

    db.add(
        HumanReviewAudit(
            report_id=report.id,
            actor_user_id=reviewer.id,
            action="APPROVED",
            previous_authenticity_status=prev_auth,
            new_authenticity_status="HUMAN_VERIFIED",
            previous_review_status=prev_rev,
            new_review_status="APPROVED",
            notes=cleaned_note,
        )
    )
    record_event(
        db,
        report,
        "human_review_approved",
        "Complaint passed manual verification and is now eligible for municipal processing.",
        reviewer,
    )
    db.commit()
    db.refresh(report)
    return report


def reject_human_review(
    db: Session,
    report_id: uuid.UUID,
    reviewer: User,
    rejection_reason: str,
    note: str | None = None,
) -> Report:
    """Atomically reject a pending human-review complaint without deleting evidence."""
    report = get_review_report_or_404(db, report_id, reviewer)
    db.refresh(report, with_for_update=True)

    if report.human_review_status != "PENDING":
        raise ApiError(
            409,
            "INVALID_REVIEW_STATE",
            f"This complaint has already been reviewed ({report.human_review_status}).",
        )

    cleaned_reason = rejection_reason.strip()
    if len(cleaned_reason) < 3:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "A rejection reason of at least 3 characters is required.",
        )

    prev_auth = report.authenticity_status
    prev_rev = report.human_review_status
    cleaned_note = (note or "").strip() or None

    report.authenticity_status = "HUMAN_REJECTED"
    report.human_review_status = "REJECTED"
    report.human_reviewer_id = reviewer.id
    report.human_reviewed_at = datetime.now(timezone.utc)
    report.human_rejection_reason = cleaned_reason
    report.human_review_notes = _append_note(report.human_review_notes, cleaned_note)

    db.add(
        HumanReviewAudit(
            report_id=report.id,
            actor_user_id=reviewer.id,
            action="REJECTED",
            previous_authenticity_status=prev_auth,
            new_authenticity_status="HUMAN_REJECTED",
            previous_review_status=prev_rev,
            new_review_status="REJECTED",
            reason=cleaned_reason,
            notes=cleaned_note,
        )
    )
    record_event(
        db,
        report,
        "human_review_rejected",
        "Complaint was rejected during manual human review.",
        reviewer,
    )
    db.commit()
    db.refresh(report)
    return report


def add_human_review_note(
    db: Session,
    report_id: uuid.UUID,
    reviewer: User,
    note: str,
) -> Report:
    """Add an internal official review note (never exposed to citizens)."""
    report = get_review_report_or_404(db, report_id, reviewer)
    db.refresh(report, with_for_update=True)

    cleaned_note = note.strip()
    report.human_review_notes = _append_note(report.human_review_notes, cleaned_note)

    db.add(
        HumanReviewAudit(
            report_id=report.id,
            actor_user_id=reviewer.id,
            action="NOTE_ADDED",
            previous_authenticity_status=report.authenticity_status,
            new_authenticity_status=report.authenticity_status,
            previous_review_status=report.human_review_status,
            new_review_status=report.human_review_status,
            notes=cleaned_note,
        )
    )
    db.commit()
    db.refresh(report)
    return report


def list_human_review_reports(
    db: Session,
    *,
    reviewer: User | None = None,
    review_status: str = "PENDING",
    category: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Return paginated human review complaints along with summary counts."""
    jurisdiction_filter = []
    if reviewer is not None and reviewer.role == "official":
        authorized_ids = get_authorized_jurisdiction_ids(db, reviewer)
        if not authorized_ids:
            return {
                "items": [],
                "counts": {"pending": 0, "approved": 0, "rejected": 0},
                "page": page,
                "page_size": page_size,
                "total": 0,
            }
        jurisdiction_filter = [Report.jurisdiction_id.in_(authorized_ids)]

    pending_filter = or_(
        Report.human_review_status == "PENDING",
        Report.authenticity_status == "PENDING_HUMAN_REVIEW",
    )
    approved_filter = or_(
        Report.human_review_status == "APPROVED",
        Report.authenticity_status == "HUMAN_VERIFIED",
    )
    rejected_filter = or_(
        Report.human_review_status == "REJECTED",
        Report.authenticity_status == "HUMAN_REJECTED",
    )

    counts = {
        "pending": db.scalar(select(func.count()).select_from(Report).where(*jurisdiction_filter, pending_filter)) or 0,
        "approved": db.scalar(select(func.count()).select_from(Report).where(*jurisdiction_filter, approved_filter)) or 0,
        "rejected": db.scalar(select(func.count()).select_from(Report).where(*jurisdiction_filter, rejected_filter)) or 0,
    }

    filters = [
        *jurisdiction_filter,
        or_(
            Report.human_review_status != "NOT_REQUIRED",
            Report.authenticity_status.in_(
                ("PENDING_HUMAN_REVIEW", "HUMAN_VERIFIED", "HUMAN_REJECTED")
            ),
        ),
    ]
    if review_status == "PENDING":
        filters.append(pending_filter)
    elif review_status == "APPROVED":
        filters.append(approved_filter)
    elif review_status == "REJECTED":
        filters.append(rejected_filter)
    if category is not None:
        filters.append(Report.category == category)
    if search and search.strip():
        q = f"%{search.strip()}%"
        filters.append(
            or_(
                Report.title.ilike(q),
                Report.description.ilike(q),
                Report.location_text.ilike(q),
                Report.human_review_reason.ilike(q),
            )
        )

    total = db.scalar(select(func.count()).select_from(Report).where(*filters)) or 0
    reports = list(
        db.scalars(
            select(Report)
            .where(*filters)
            .order_by(Report.created_at.desc(), Report.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )

    items = [serialize_review_item(db, r) for r in reports]
    return {
        "items": items,
        "counts": counts,
        "page": page,
        "page_size": page_size,
        "total": total,
    }


def serialize_review_item(db: Session, report: Report) -> dict:
    evidence = list(
        db.scalars(
            select(Evidence)
            .where(Evidence.report_id == report.id, Evidence.kind == "report_photo")
            .order_by(Evidence.uploaded_at, Evidence.id)
        ).all()
    )
    return {
        "id": report.id,
        "title": report.title,
        "description": report.description,
        "category": report.category,
        "status": report.status,
        "location_text": report.location_text,
        "latitude": report.latitude,
        "longitude": report.longitude,
        "show_name": report.show_name,
        "reporter_name": report.reporter_name,
        "authenticity_status": report.authenticity_status,
        "human_review_status": report.human_review_status,
        "human_review_reason": report.human_review_reason,
        "human_reviewer_id": report.human_reviewer_id,
        "human_reviewer_name": report.human_reviewer.name if report.human_reviewer else None,
        "human_reviewed_at": report.human_reviewed_at,
        "human_review_notes": report.human_review_notes,
        "human_rejection_reason": report.human_rejection_reason,
        "photo_count": len(evidence),
        "evidence": evidence,
        "created_at": report.created_at,
        "updated_at": report.updated_at,
    }


def list_human_review_history(db: Session, report_id: uuid.UUID) -> list[dict]:
    get_review_report_or_404(db, report_id)
    audits = list(
        db.scalars(
            select(HumanReviewAudit)
            .where(HumanReviewAudit.report_id == report_id)
            .order_by(HumanReviewAudit.created_at.asc(), HumanReviewAudit.id.asc())
        ).all()
    )
    return [
        {
            "id": a.id,
            "report_id": a.report_id,
            "actor_user_id": a.actor_user_id,
            "actor_name": a.actor.name if a.actor else None,
            "action": a.action,
            "previous_authenticity_status": a.previous_authenticity_status,
            "new_authenticity_status": a.new_authenticity_status,
            "previous_review_status": a.previous_review_status,
            "new_review_status": a.new_review_status,
            "reason": a.reason,
            "notes": a.notes,
            "created_at": a.created_at,
        }
        for a in audits
    ]
