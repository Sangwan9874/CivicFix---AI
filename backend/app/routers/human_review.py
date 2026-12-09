import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.dependencies import DbSession, ReviewerUser
from app.routers.evidence import file_response
from app.schemas.common import IssueCategory
from app.schemas.human_review import (
    HumanReviewApproveIn,
    HumanReviewAuditOut,
    HumanReviewDetailOut,
    HumanReviewFilterStatus,
    HumanReviewItemOut,
    HumanReviewListOut,
    HumanReviewNoteIn,
    HumanReviewRejectIn,
)
from app.services.evidence import get_report_evidence
from app.services.human_review import (
    add_human_review_note,
    approve_human_review,
    get_review_report_or_404,
    list_human_review_history,
    list_human_review_reports,
    reject_human_review,
    serialize_review_item,
)
from app.storage import Storage, get_storage

router = APIRouter(prefix="/human-review", tags=["human-review"])

StorageDep = Annotated[Storage, Depends(get_storage)]


@router.get("/reports", response_model=HumanReviewListOut)
def list_pending_human_reviews(
    reviewer: ReviewerUser,
    db: DbSession,
    status: Annotated[HumanReviewFilterStatus, Query()] = "PENDING",
    category: Annotated[IssueCategory | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return list_human_review_reports(
        db,
        reviewer=reviewer,
        review_status=status,
        category=category,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/reports/{report_id}", response_model=HumanReviewDetailOut)
def get_human_review_detail(report_id: uuid.UUID, reviewer: ReviewerUser, db: DbSession):
    report = get_review_report_or_404(db, report_id, reviewer)
    item = serialize_review_item(db, report)
    history = list_human_review_history(db, report_id)
    return {
        "report": item,
        "evidence": item["evidence"],
        "audit_history": history,
    }


@router.get("/reports/{report_id}/evidence/{evidence_id}/file")
def download_human_review_evidence(
    report_id: uuid.UUID,
    evidence_id: uuid.UUID,
    reviewer: ReviewerUser,
    db: DbSession,
    storage: StorageDep,
):
    report = get_review_report_or_404(db, report_id)
    evidence = get_report_evidence(db, report, evidence_id)
    return file_response(storage, evidence)


@router.post("/reports/{report_id}/approve", response_model=HumanReviewItemOut)
def approve_human_review_report(
    report_id: uuid.UUID,
    reviewer: ReviewerUser,
    db: DbSession,
    body: HumanReviewApproveIn | None = None,
):
    report = approve_human_review(db, report_id, reviewer, body.note if body else None)
    return serialize_review_item(db, report)


@router.post("/reports/{report_id}/reject", response_model=HumanReviewItemOut)
def reject_human_review_report(
    report_id: uuid.UUID,
    body: HumanReviewRejectIn,
    reviewer: ReviewerUser,
    db: DbSession,
):
    report = reject_human_review(
        db, report_id, reviewer, body.rejection_reason, body.note
    )
    return serialize_review_item(db, report)


@router.post("/reports/{report_id}/notes", response_model=HumanReviewItemOut)
def add_review_note(
    report_id: uuid.UUID,
    body: HumanReviewNoteIn,
    reviewer: ReviewerUser,
    db: DbSession,
):
    report = add_human_review_note(db, report_id, reviewer, body.note)
    return serialize_review_item(db, report)


@router.get("/reports/{report_id}/history", response_model=list[HumanReviewAuditOut])
def get_human_review_history(report_id: uuid.UUID, reviewer: ReviewerUser, db: DbSession):
    return list_human_review_history(db, report_id)
