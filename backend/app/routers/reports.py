import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.config import require_gps_verification, require_mapped_jurisdiction
from app.dependencies import CurrentUser, DbSession
from app.errors import ApiError
from app.models import Authority, Institution, Report
from app.models.admin_audit_log import AdminAuditLog
from app.schemas.common import IssueCategory, ReportStatus
from app.schemas.report import (
    ReportCreate,
    ReportList,
    ReportOut,
    ReportUpdate,
    SharingChange,
    StatusChange,
)
from app.services.geospatial import detect_jurisdiction_for_point
from app.services.department_routing import resolve_department_for_report
from app.services.jurisdiction_access import get_authorized_jurisdiction_ids
from app.services.location_verification import validate_location_token_and_geofence
from app.services.nearby import set_sharing
from app.services.reports import (
    change_status,
    ensure_not_closed,
    ensure_not_locked,
    get_owned_report,
    get_visible_report,
    invalidate_approval,
    record_event,
)

router = APIRouter(prefix="/reports", tags=["reports"])

# The draft was written from these fields and for this authority, so changing
# any of them clears an existing approval (database-schema.md section 6).
APPROVAL_SENSITIVE_FIELDS = {
    "title",
    "description",
    "location_text",
    "latitude",
    "longitude",
    "authority_id",
}


def _resolve_jurisdiction_for_complaint(
    db: DbSession,
    *,
    user: CurrentUser,
    latitude: float | None,
    longitude: float | None,
    category: str | None,
) -> tuple[uuid.UUID | None, uuid.UUID | None, str, str | None, str | None, uuid.UUID | None, str | None]:
    """Resolve and strictly enforce jurisdiction routing and department ownership."""
    strict = require_mapped_jurisdiction()
    if latitude is None or longitude is None:
        if strict:
            raise ApiError(
                422,
                "JURISDICTION_NOT_MAPPED",
                "Your selected location is currently outside CivicFix's mapped service areas. Please select a location within a supported jurisdiction.",
            )
        return None, None, "JURISDICTION_UNMAPPED", "No coordinates provided for automated jurisdiction routing.", None, None, None

    jurisdiction, boundary, routing_status, routing_note = detect_jurisdiction_for_point(
        db, latitude=latitude, longitude=longitude
    )

    if routing_status == "AMBIGUOUS" and strict:
        db.add(
            AdminAuditLog(
                actor_user_id=user.id,
                action="ambiguous_jurisdiction_blocked",
                target_type="jurisdiction_routing",
                target_id=f"{latitude:.6f},{longitude:.6f}",
                details={
                    "latitude": latitude,
                    "longitude": longitude,
                    "routing_note": routing_note,
                    "user_id": str(user.id),
                },
            )
        )
        db.commit()
        raise ApiError(
            422,
            "AMBIGUOUS_JURISDICTION",
            "Your selected location falls within an overlapping boundary between multiple authorities. A Super Admin must resolve this boundary conflict before complaints can be registered here.",
        )

    if jurisdiction is None:
        if strict:
            raise ApiError(
                422,
                "JURISDICTION_NOT_MAPPED",
                "Your selected location is currently outside CivicFix's mapped service areas. Please select a location within a supported jurisdiction.",
            )
        return None, None, routing_status, routing_note, None, None, None

    assigned_department = resolve_department_for_report(
        db, jurisdiction=jurisdiction, issue_category=category
    )
    if strict and not assigned_department:
        raise ApiError(
            422,
            "CATEGORY_OWNERSHIP_UNAVAILABLE",
            f"No valid department can own '{category or 'other'}' complaints in {jurisdiction.name}.",
        )

    inst = db.scalar(select(Institution).where(Institution.jurisdiction_id == jurisdiction.id))
    if inst is not None:
        institution_id = inst.id
        authority_type = "INSTITUTION"
    elif jurisdiction.authority_type == "institution":
        institution_id = None
        authority_type = "INSTITUTION"
    else:
        institution_id = None
        authority_type = "MUNICIPAL"

    return (
        jurisdiction.id,
        boundary.id if boundary else None,
        routing_status,
        routing_note,
        assigned_department,
        institution_id,
        authority_type,
    )


@router.post("", response_model=ReportOut, status_code=201)
def create_report(body: ReportCreate, user: CurrentUser, db: DbSession):
    data = body.model_dump()
    location_token = data.pop("location_verification_token", None)

    gps_meta: dict | None = None
    if location_token:
        gps_meta = validate_location_token_and_geofence(
            location_token,
            user=user,
            target_lat=body.latitude,
            target_lng=body.longitude,
        )
    elif require_gps_verification():
        raise ApiError(
            422,
            "LOCATION_VERIFICATION_REQUIRED",
            "GPS location verification is required to submit a complaint.",
        )

    (
        jur_id,
        boundary_id,
        routing_status,
        routing_note,
        assigned_department,
        institution_id,
        authority_type,
    ) = _resolve_jurisdiction_for_complaint(
        db,
        user=user,
        latitude=body.latitude,
        longitude=body.longitude,
        category=body.category,
    )

    report = Report(
        user_id=user.id,
        **data,
        jurisdiction_id=jur_id,
        boundary_version_id=boundary_id,
        routing_status=routing_status,
        routing_notes=routing_note,
        assigned_department=assigned_department,
        institution_id=institution_id,
        authority_type=authority_type,
    )

    db.add(report)
    db.flush()  # assigns report.id, which the event needs
    record_event(
        db,
        report,
        "report_created",
        "Report created.",
        actor=user,
        metadata=gps_meta,
    )
    if report.latitude is not None and report.longitude is not None:
        record_event(
            db,
            report,
            "jurisdiction_routed",
            report.routing_notes or "Jurisdiction routing evaluated.",
            actor=user,
            metadata={
                "routing_status": report.routing_status,
                "jurisdiction_id": str(report.jurisdiction_id) if report.jurisdiction_id else None,
            },
        )
    db.commit()
    db.refresh(report)
    return report


@router.get("", response_model=ReportList)
def list_reports(
    user: CurrentUser,
    db: DbSession,
    status: Annotated[ReportStatus | None, Query()] = None,
    category: Annotated[IssueCategory | None, Query()] = None,
    jurisdiction_id: Annotated[uuid.UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    # Citizens see their own reports; officials see only their authorized jurisdictions.
    if user.role == "official":
        authorized_ids = get_authorized_jurisdiction_ids(db, user)
        if jurisdiction_id is not None:
            if jurisdiction_id not in authorized_ids:
                raise ApiError(
                    403,
                    "JURISDICTION_ACCESS_DENIED",
                    "You are not authorized to access complaints for this jurisdiction.",
                )
            filters = [Report.jurisdiction_id == jurisdiction_id]
        elif not authorized_ids:
            return {"items": [], "page": page, "page_size": page_size, "total": 0}
        else:
            filters = [Report.jurisdiction_id.in_(authorized_ids)]
    else:
        filters = [Report.user_id == user.id]
        if jurisdiction_id is not None:
            filters.append(Report.jurisdiction_id == jurisdiction_id)

    if status is not None:
        filters.append(Report.status == status)
    if category is not None:
        filters.append(Report.category == category)

    total = db.scalar(select(func.count()).select_from(Report).where(*filters))
    items = db.scalars(
        select(Report)
        .where(*filters)
        .order_by(Report.created_at.desc(), Report.id)  # newest first; id breaks ties
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return get_visible_report(db, report_id, user)


@router.post("/{report_id}/status", response_model=ReportOut)
def update_status(report_id: uuid.UUID, body: StatusChange, user: CurrentUser, db: DbSession):
    # Not blocked by the submission lock: the lock protects what was sent to
    # the authority, and officials must still be able to track the work.
    report = get_visible_report(db, report_id, user)
    change_status(db, report, body.status, user, body.note)
    db.commit()
    db.refresh(report)
    return report


@router.put("/{report_id}/sharing", response_model=ReportOut)
def update_sharing(report_id: uuid.UUID, body: SharingChange, user: CurrentUser, db: DbSession):
    # Owner only: officials and other users get 404, like any other change.
    report = get_owned_report(db, report_id, user)
    set_sharing(db, report, user, body.shared, body.show_name)
    return report


@router.patch("/{report_id}", response_model=ReportOut)
def update_report(report_id: uuid.UUID, body: ReportUpdate, user: CurrentUser, db: DbSession):
    report = get_owned_report(db, report_id, user)
    ensure_not_closed(report)
    ensure_not_locked(report)

    # exclude_unset: only the fields the client actually sent.
    requested = body.model_dump(exclude_unset=True)
    location_token = requested.pop("location_verification_token", None)

    if "latitude" in requested or "longitude" in requested:
        target_lat = requested.get("latitude", report.latitude)
        target_lng = requested.get("longitude", report.longitude)
        if location_token:
            validate_location_token_and_geofence(
                location_token,
                user=user,
                target_lat=target_lat,
                target_lng=target_lng,
            )
        elif require_gps_verification():
            raise ApiError(
                422,
                "LOCATION_VERIFICATION_REQUIRED",
                "GPS location verification is required to update complaint coordinates.",
            )
        if (target_lat is not None and target_lng is not None) or require_mapped_jurisdiction():
            (
                jur_id,
                boundary_id,
                routing_status,
                routing_note,
                assigned_department,
                institution_id,
                authority_type,
            ) = _resolve_jurisdiction_for_complaint(
                db,
                user=user,
                latitude=target_lat,
                longitude=target_lng,
                category=requested.get("category", report.category),
            )
            report.jurisdiction_id = jur_id
            report.boundary_version_id = boundary_id
            report.routing_status = routing_status
            report.routing_notes = routing_note
            report.assigned_department = assigned_department
            report.institution_id = institution_id
            report.authority_type = authority_type

    authority_id = requested.get("authority_id")
    if authority_id is not None:
        authority = db.get(Authority, authority_id)
        if authority is None or authority.verification_status != "verified":
            raise ApiError(
                422,
                "VALIDATION_ERROR",
                "The request contains invalid fields.",
                [{"field": "authority_id", "message": "Must be a verified authority."}],
            )

    changed = {field: value for field, value in requested.items() if getattr(report, field) != value}
    if not changed:
        return report

    for field, value in changed.items():
        setattr(report, field, value)
    # Only field names go into metadata, never the citizen's text.
    record_event(
        db, report, "report_updated", "Report updated.", user, {"fields": sorted(changed)}
    )
    if changed.keys() & APPROVAL_SENSITIVE_FIELDS:
        invalidate_approval(db, report, user, reason="report_updated")

    db.commit()
    db.refresh(report)
    return report
