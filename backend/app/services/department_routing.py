"""Department responsibility resolution for Pan-India civic grievance routing."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.department_rule import DepartmentResponsibilityRule
from app.models.jurisdiction import Jurisdiction

DEFAULT_DEPARTMENT_BY_CATEGORY: dict[str, str] = {
    "road_damage": "Engineering & Roads Wing",
    "garbage": "Sanitation & Solid Waste Management",
    "streetlight": "Electrical & Streetlighting Wing",
    "other": "General Civic Grievance Cell",
}


def resolve_department_for_report(
    db: Session,
    *,
    jurisdiction: Jurisdiction | None,
    issue_category: str | None,
    asset_type: str | None = None,
) -> str | None:
    """Resolve the responsible department from explicit rules or national category defaults."""
    if jurisdiction is None:
        return None
    category = issue_category or "other"

    rules = list(
        db.scalars(
            select(DepartmentResponsibilityRule)
            .where(
                DepartmentResponsibilityRule.is_active.is_(True),
                DepartmentResponsibilityRule.issue_category == category,
            )
            .order_by(DepartmentResponsibilityRule.priority.desc())
        ).all()
    )

    # 1. Exact jurisdiction + optional asset_type match
    for r in rules:
        if r.jurisdiction_id == jurisdiction.id and (r.asset_type is None or r.asset_type == asset_type):
            return r.department_name

    # 2. State + authority_type match
    for r in rules:
        if (
            r.jurisdiction_id is None
            and r.state_id == jurisdiction.state_id
            and (r.authority_type is None or r.authority_type == jurisdiction.authority_type)
        ):
            return r.department_name

    # 3. National authority_type rule
    for r in rules:
        if r.jurisdiction_id is None and r.state_id is None and r.authority_type == jurisdiction.authority_type:
            return r.department_name

    return DEFAULT_DEPARTMENT_BY_CATEGORY.get(category, "General Civic Grievance Cell")
