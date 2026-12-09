"""Evidence photo rules (database-schema.md section 11, api-contract.md section 10).

Like app/services/reports.py, these helpers work on the caller's session, but
add_report_photo and add_repair_photo commit themselves: the file in storage
and the row must succeed or fail together.
"""

import logging
import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import Evidence, Report, User
from app.services import images
from app.services.reports import (
    ensure_not_closed,
    ensure_not_locked,
    record_event,
    repair_photos_this_round,
)
from app.storage import Storage, StorageError
from app.vision.authenticity.blocking import check_evidence_blocking

logger = logging.getLogger(__name__)

MAX_REPORT_PHOTOS = 5
MAX_REPAIR_PHOTOS_PER_ROUND = 5


def storage_unavailable() -> ApiError:
    return ApiError(503, "STORAGE_UNAVAILABLE", "File storage is unavailable. Try again later.")


def display_name(file_name: str | None, extension: str) -> str:
    """The uploaded file's name without any folders, e.g. C:\\fakepath\\a.jpg -> a.jpg."""
    name = re.split(r"[\\/]", file_name or "")[-1].strip()[:255]
    return name or f"photo.{extension}"


def add_report_photo(
    db: Session,
    report: Report,
    user: User,
    storage: Storage,
    data: bytes,
    file_name: str | None,
    description: str | None,
    *,
    human_review_fallback: bool = False,
    human_review_reason: str | None = None,
) -> Evidence:
    """Check and store a citizen's photo, then record it. Commits.

    The caller has already checked that the user owns the report.
    """
    # Lock the report row until the commit, so two uploads at once can't both
    # pass the photo limit, and a submission can't lock the report midway.
    db.refresh(report, with_for_update=True)
    ensure_not_closed(report)
    ensure_not_locked(report)

    photo_count = (
        db.scalar(
            select(func.count())
            .select_from(Evidence)
            .where(Evidence.report_id == report.id, Evidence.kind == "report_photo")
        )
        or 0
    )
    if photo_count >= MAX_REPORT_PHOTOS:
        raise ApiError(
            409,
            "EVIDENCE_LIMIT_REACHED",
            f"A report can have at most {MAX_REPORT_PHOTOS} photos.",
        )
    return _store_photo(
        db,
        report,
        user,
        storage,
        data,
        file_name,
        description,
        "report_photo",
        "Photo added.",
        allow_heif=True,
        human_review_fallback=human_review_fallback,
        human_review_reason=human_review_reason,
    )


def add_repair_photo(
    db: Session,
    report: Report,
    user: User,
    storage: Storage,
    data: bytes,
    file_name: str | None,
    description: str | None,
) -> Evidence:
    """Check and store an official's after-repair photo, then record it. Commits.

    The caller has already checked that the user may see the report. The
    submission lock does not apply: the repair happens after submission.
    """
    if user.role != "official":
        raise ApiError(
            403, "REPAIR_PHOTO_FORBIDDEN", "Only an official can add repair photos."
        )
    # Lock the report row until the commit, so the status can't change midway
    # and two uploads at once can't both pass the limit.
    db.refresh(report, with_for_update=True)
    if report.status != "in_progress":
        raise ApiError(
            409,
            "REPORT_NOT_IN_PROGRESS",
            "Repair photos can only be added while the report is in progress.",
        )
    if repair_photos_this_round(db, report) >= MAX_REPAIR_PHOTOS_PER_ROUND:
        raise ApiError(
            409,
            "EVIDENCE_LIMIT_REACHED",
            f"At most {MAX_REPAIR_PHOTOS_PER_ROUND} repair photos can be added per repair round.",
        )
    return _store_photo(
        db, report, user, storage, data, file_name, description,
        "repair_photo", "Repair photo added by an official.",
    )


def _store_photo(
    db: Session,
    report: Report,
    user: User,
    storage: Storage,
    data: bytes,
    file_name: str | None,
    description: str | None,
    kind: str,
    event_description: str,
    *,
    allow_heif: bool = False,
    human_review_fallback: bool = False,
    human_review_reason: str | None = None,
    commit: bool = True,
) -> Evidence:
    """Validate the image, save the file, then save the row and its event. Commits.

    The caller has already applied the rules for this kind of photo.
    """
    if len(data) > images.MAX_UPLOAD_BYTES:
        raise ApiError(413, "FILE_TOO_LARGE", "The file is larger than 5 MB.")
    try:
        image = images.clean_image(data, allow_heif=allow_heif)
    except images.UnsupportedImage:
        message = (
            "The file must be a JPEG, PNG, WebP, or HEIC/HEIF image."
            if allow_heif
            else "The file must be a JPEG, PNG, or WebP image."
        )
        raise ApiError(415, "UNSUPPORTED_FILE_TYPE", message)

    # Enforce Multi-Detector AI-Image Blocking Policy
    blocking = check_evidence_blocking(
        db=db,
        data=data,
        filename=file_name or "photo.jpg",
        content_type=image.content_type,
        report_id=report.id,
    )
    if blocking.upload_blocked:
        logger.warning(
            "Evidence upload blocked for report %s: AI detected by %s",
            report.id,
            blocking.triggered_by,
        )
        raise ApiError(
            422,
            "AI_DETECTED",
            "This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.",
            details=[blocking.to_dict()],
        )
    fallback_reason: str | None = None
    if blocking.rate_limited:
        if kind == "report_photo" and human_review_fallback:
            fallback_reason = (
                (human_review_reason or "").strip()
                or "API rate limit / quota exceeded during photo verification"
            )
        else:
            logger.warning(
                "Evidence upload blocked for report %s: verification API rate limit reached",
                report.id,
            )
            raise ApiError(
                429,
                "RATE_LIMITED",
                "API limit reached. Your image cannot be verified and you cannot continue.",
                details=[blocking.to_dict()],
            )
    elif blocking.verification_unavailable:
        if kind == "report_photo" and human_review_fallback:
            fallback_reason = (
                (human_review_reason or "").strip()
                or "Verification service temporarily unavailable"
            )
        else:
            logger.warning(
                "Evidence upload blocked for report %s: verification service unavailable",
                report.id,
            )
            raise ApiError(
                503,
                "VERIFICATION_UNAVAILABLE",
                "Image authenticity verification is currently unavailable. Your image cannot be verified and you cannot continue.",
                details=[blocking.to_dict()],
            )

    evidence_id = uuid.uuid4()
    # Built only from IDs the backend made, never from the uploaded file name.
    storage_key = f"reports/{report.id}/{evidence_id}.{image.extension}"
    try:
        storage.save(storage_key, image.data, image.content_type)
    except StorageError:
        logger.warning("Saving evidence %s failed.", evidence_id, exc_info=True)
        raise storage_unavailable()

    evidence = Evidence(
        id=evidence_id,
        report_id=report.id,
        uploaded_by_user_id=user.id,
        kind=kind,
        file_name=display_name(file_name, image.extension),
        storage_key=storage_key,
        content_type=image.content_type,
        file_size_bytes=len(image.data),
        description=(description or "").strip() or None,  # blank -> None
    )
    try:
        db.add(evidence)
        record_event(
            db,
            report,
            "evidence_added",
            event_description,
            user,
            {"evidence_id": str(evidence_id), "kind": kind},
        )
        if fallback_reason is not None:
            from app.services.human_review import request_human_review

            request_human_review(db, report, user, fallback_reason)
        elif kind == "report_photo" and report.human_review_status == "NOT_REQUIRED":
            dda_detector = blocking.detectors.get("dda") or {}
            dda_cal = bool(dda_detector.get("calibrated", False))
            dda_status = str(dda_detector.get("status") or "").upper()
            if dda_status == "AI_GENERATION_SUSPECTED" and not dda_cal:
                from app.services.human_review import request_human_review

                request_human_review(
                    db,
                    report,
                    user,
                    "Operational DDA classification flagged potential AI-generated image (uncalibrated)",
                )
            else:
                report.authenticity_status = "VERIFIED" if dda_cal else "INCONCLUSIVE"
        if commit:
            db.commit()
    except Exception:
        # The row wasn't saved, so remove the file too: no file without a row.
        db.rollback()
        try:
            storage.delete(storage_key)
        except StorageError:
            logger.warning("Could not remove orphaned file %s.", storage_key, exc_info=True)
        raise
    if commit:
        db.refresh(evidence)
    return evidence


def claim_repair_with_photos(
    db: Session,
    report: Report,
    user: User,
    storage: Storage,
    uploads: list[tuple[bytes, str | None]],
    note: str | None = None,
) -> tuple[Report, list[Evidence]]:
    """Atomically store official after-repair photos and mark the complaint resolved.

    If any photo fails validation, AI blocking, or storage, the transaction is rolled
    back and any written files are deleted so the complaint is never resolved without
    valid saved after-repair evidence.
    """
    if user.role != "official":
        raise ApiError(
            403, "REPAIR_PHOTO_FORBIDDEN", "Only an official can claim a repair."
        )
    if not uploads:
        raise ApiError(
            422,
            "REPAIR_PHOTO_REQUIRED",
            "Upload at least one after-repair photo before submitting a repair claim.",
        )
    if len(uploads) > MAX_REPAIR_PHOTOS_PER_ROUND:
        raise ApiError(
            409,
            "EVIDENCE_LIMIT_REACHED",
            f"At most {MAX_REPAIR_PHOTOS_PER_ROUND} repair photos can be added per repair round.",
        )

    db.refresh(report, with_for_update=True)
    if report.human_review_status == "REJECTED":
        raise ApiError(
            409,
            "HUMAN_REVIEW_REJECTED",
            "Complaints rejected during human review cannot proceed into municipal work.",
        )
    if report.human_review_status == "PENDING":
        raise ApiError(
            409,
            "HUMAN_REVIEW_PENDING",
            "This complaint is awaiting human review approval before municipal processing can begin.",
        )
    if report.status == "resolved":
        raise ApiError(
            409,
            "ALREADY_RESOLVED",
            "This complaint has already been resolved.",
        )
    if report.status not in {"reported", "under_review", "in_progress"}:
        raise ApiError(
            409,
            "INVALID_STATUS_TRANSITION",
            f"A report can't claim repair from {report.status}.",
        )

    clean_note = (note or "").strip() or None
    saved_evidence: list[Evidence] = []
    try:
        for data, file_name in uploads:
            if not data:
                raise ApiError(
                    422,
                    "REPAIR_PHOTO_REQUIRED",
                    "Uploaded after-repair photo is empty.",
                )
            ev = _store_photo(
                db,
                report,
                user,
                storage,
                data,
                file_name,
                clean_note,
                "repair_photo",
                "After-repair photo added by an official.",
                allow_heif=True,
                commit=False,
            )
            saved_evidence.append(ev)

        old_status = report.status
        report.status = "resolved"
        description = f"Status changed from {old_status} to resolved."
        if clean_note:
            description += f" Note: {clean_note}"
        record_event(
            db,
            report,
            "report_status_changed",
            description,
            user,
            {
                "from": old_status,
                "to": "resolved",
                "decided_by": "official_claim_repair",
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        for ev in saved_evidence:
            try:
                storage.delete(ev.storage_key)
            except StorageError:
                logger.warning("Could not remove orphaned file %s.", ev.storage_key, exc_info=True)
        raise

    db.refresh(report)
    for ev in saved_evidence:
        db.refresh(ev)
    return report, saved_evidence


def report_photo_descriptions(db: Session, report: Report) -> list[str]:
    """The citizen's photo descriptions, oldest first, for the AI input."""
    rows = db.scalars(
        select(Evidence.description)
        .where(
            Evidence.report_id == report.id,
            Evidence.kind == "report_photo",
            Evidence.description.is_not(None),
        )
        .order_by(Evidence.uploaded_at, Evidence.id)
    )
    return [desc for desc in rows if desc is not None]


def get_report_evidence(db: Session, report: Report, evidence_id: uuid.UUID) -> Evidence:
    """One evidence item of this report, or 404."""
    evidence = db.get(Evidence, evidence_id)
    if evidence is None or evidence.report_id != report.id:
        raise ApiError(404, "EVIDENCE_NOT_FOUND", "The evidence does not exist.")
    return evidence


def load_file(storage: Storage, evidence: Evidence) -> bytes:
    try:
        return storage.load(evidence.storage_key)
    except StorageError:
        logger.warning("Reading evidence %s failed.", evidence.id, exc_info=True)
        raise storage_unavailable()
