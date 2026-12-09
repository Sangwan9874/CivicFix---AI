"""Jurisdiction-level authorization helpers for multi-tenant official isolation."""

import uuid
from collections import deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.jurisdiction import Jurisdiction
from app.models.official_profile import OfficialJurisdictionAssignment, OfficialProfile
from app.models.user import User


def get_authorized_jurisdiction_ids(db: Session, user: User) -> set[uuid.UUID]:
    """Return all active Jurisdiction UUIDs this official is authorized to access.

    - Citizens and unapproved/inactive officials get an empty set.
    - Officials only get their explicitly assigned active jurisdictions.
    - Child jurisdictions (wards/zones) are included ONLY when an assignment has
      ``include_children=True``.
    """
    if user.role != "official" or not user.is_active or user.approval_status != "approved":
        return set()

    assignments = db.execute(
        select(OfficialJurisdictionAssignment, Jurisdiction)
        .join(Jurisdiction, Jurisdiction.id == OfficialJurisdictionAssignment.jurisdiction_id)
        .where(
            OfficialJurisdictionAssignment.user_id == user.id,
            OfficialJurisdictionAssignment.is_active.is_(True),
            Jurisdiction.is_active.is_(True),
        )
    ).all()

    authorized: set[uuid.UUID] = set()
    expand_roots: deque[uuid.UUID] = deque()

    for assignment, jurisdiction in assignments:
        authorized.add(jurisdiction.id)
        if assignment.include_children:
            expand_roots.append(jurisdiction.id)

    # Also include active primary jurisdiction from OfficialProfile if set.
    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user.id))
    if profile is not None and profile.is_active and profile.primary_jurisdiction_id is not None:
        primary = db.get(Jurisdiction, profile.primary_jurisdiction_id)
        if primary is not None and primary.is_active:
            authorized.add(primary.id)

    if expand_roots:
        all_active = db.execute(
            select(Jurisdiction.id, Jurisdiction.parent_id).where(Jurisdiction.is_active.is_(True))
        ).all()
        children_by_parent: dict[uuid.UUID, list[uuid.UUID]] = {}
        for jid, pid in all_active:
            if pid is not None:
                children_by_parent.setdefault(pid, []).append(jid)

        while expand_roots:
            curr = expand_roots.popleft()
            for child_id in children_by_parent.get(curr, []):
                if child_id not in authorized:
                    authorized.add(child_id)
                    expand_roots.append(child_id)

    return authorized


def ensure_admin_jurisdiction_scope(admin: User, jurisdiction: Jurisdiction) -> bool:
    """Return True if an admin (national, state, or district scope) may manage the jurisdiction."""
    if admin.role != "admin" or not admin.is_active:
        return False
    scope = getattr(admin, "admin_scope", "national") or "national"
    if scope == "national":
        return True
    if scope == "state":
        return admin.managed_state_id is not None and jurisdiction.state_id == admin.managed_state_id
    if scope == "district":
        return admin.managed_district_id is not None and jurisdiction.district_id == admin.managed_district_id
    return False
