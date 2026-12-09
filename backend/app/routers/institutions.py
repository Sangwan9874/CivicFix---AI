"""Routers for Institution directory, University Admin dashboard, and guarded Demo Seed."""

from fastapi import APIRouter
from sqlalchemy import func, or_, select

from app.config import demo_boundaries_enabled
from app.dependencies import AdminUser, CurrentUser, DbSession
from app.errors import ApiError
from app.models.institution import Institution
from app.models.official_profile import OfficialProfile
from app.models.report import Report
from app.schemas.report import ReportOut
from app.services.demo_seed import seed_demo_boundaries_and_authorities
from app.services.jurisdiction_access import get_authorized_jurisdiction_ids

router = APIRouter(tags=["institutions"])


@router.get("/institutions")
def list_active_institutions(db: DbSession):
    """Public/citizen list of active institutions for optional student affiliation."""
    rows = db.scalars(
        select(Institution).where(Institution.status == "active").order_by(Institution.name.asc())
    ).all()
    return [
        {
            "id": str(i.id),
            "name": i.name,
            "code": i.code,
            "institution_type": i.institution_type,
            "jurisdiction_id": str(i.jurisdiction_id) if i.jurisdiction_id else None,
        }
        for i in rows
    ]


@router.get("/university/dashboard")
def university_admin_dashboard(user: CurrentUser, db: DbSession):
    """Dedicated University Admin dashboard strictly scoped to the assigned institution."""
    if user.role != "official" or not user.is_active or user.approval_status != "approved":
        raise ApiError(403, "UNIVERSITY_ACCESS_DENIED", "University Admin account required.")

    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user.id))
    if profile is None or profile.institution_id is None:
        raise ApiError(
            403,
            "UNIVERSITY_ACCESS_DENIED",
            "This official account is not assigned to an institutional campus.",
        )

    inst = db.get(Institution, profile.institution_id)
    if inst is None or inst.status != "active":
        raise ApiError(403, "UNIVERSITY_ACCESS_DENIED", "Assigned institution is inactive.")

    authorized_ids = get_authorized_jurisdiction_ids(db, user)
    if inst.jurisdiction_id is None or inst.jurisdiction_id not in authorized_ids:
        raise ApiError(403, "UNIVERSITY_ACCESS_DENIED", "No active jurisdiction authorization for institution.")

    reports = list(
        db.scalars(
            select(Report)
            .where(
                or_(
                    Report.institution_id == inst.id,
                    Report.jurisdiction_id == inst.jurisdiction_id,
                )
            )
            .order_by(Report.created_at.desc())
        ).all()
    )

    total = len(reports)
    pending = sum(1 for r in reports if r.status in ("reported", "under_review"))
    in_progress = sum(1 for r in reports if r.status in ("in_progress", "awaiting_verification"))
    resolved = sum(1 for r in reports if r.status in ("resolved", "closed"))

    by_category: dict[str, int] = {}
    for r in reports:
        cat = r.category or "other_campus_issues"
        by_category[cat] = by_category.get(cat, 0) + 1

    return {
        "institution": {
            "id": str(inst.id),
            "name": inst.name,
            "code": inst.code,
            "institution_type": inst.institution_type,
            "jurisdiction_id": str(inst.jurisdiction_id),
        },
        "kpis": {
            "total": total,
            "pending": pending,
            "in_progress": in_progress,
            "resolved": resolved,
        },
        "by_category": by_category,
        "reports": [ReportOut.model_validate(r).model_dump() for r in reports],
    }


@router.post("/admin/demo/seed")
def admin_seed_demo_boundaries(admin: AdminUser, db: DbSession):
    """Seed synthetic demo boundaries and 5 demo authority accounts when DEMO_BOUNDARIES_ENABLED=true."""
    if not demo_boundaries_enabled():
        raise ApiError(
            403,
            "DEMO_BOUNDARIES_DISABLED",
            "Demo boundary seeding is disabled in this environment.",
        )
    return seed_demo_boundaries_and_authorities(db, actor=admin)
