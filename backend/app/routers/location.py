"""Endpoints for GPS location verification and Pan-India LGD State/District directory."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.dependencies import AdminUser, AnyUser, CurrentUser, DbSession
from app.errors import ApiError
from app.models.india_admin import IndiaDistrict, IndiaState
from app.schemas.location import LocationVerifyRequest, LocationVerifyResponse
from app.services.india_seed import ensure_india_reference_data, ensure_lgd_districts_loaded
from app.services.location_verification import verify_gps_fix
from app.services.official_provisioning import derive_district_code

router = APIRouter(prefix="/location", tags=["location"])
locations_router = APIRouter(prefix="/locations", tags=["locations"])


@router.post("/verify", response_model=LocationVerifyResponse)
def verify_location(body: LocationVerifyRequest, user: CurrentUser, db: DbSession):
    """Verify a device GPS reading and return a short-lived signed location token."""
    return verify_gps_fix(
        db,
        user,
        latitude=body.latitude,
        longitude=body.longitude,
        accuracy_m=body.accuracy_m,
        captured_at=body.captured_at,
        source=body.source,
    )


@locations_router.get("/states")
def list_india_states(user: AnyUser, db: DbSession):
    """Return all 28 Indian States and 8 Union Territories with LGD codes."""
    ensure_india_reference_data(db)
    ensure_lgd_districts_loaded(db)

    counts = {
        sid: int(cnt)
        for sid, cnt in db.execute(
            select(IndiaDistrict.state_id, func.count(IndiaDistrict.id))
            .where(IndiaDistrict.is_active.is_(True))
            .group_by(IndiaDistrict.state_id)
        ).all()
    }
    states = list(
        db.scalars(
            select(IndiaState).where(IndiaState.is_active.is_(True)).order_by(IndiaState.name.asc())
        ).all()
    )
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "state_type": s.state_type,
            "lgd_code": s.lgd_code,
            "iso_code": s.iso_code,
            "short_code": (s.iso_code or "").replace("IN-", "") or s.lgd_code,
            "district_count": counts.get(s.id, 0),
        }
        for s in states
    ]


@locations_router.get("/districts")
def list_india_districts(
    user: AnyUser,
    db: DbSession,
    state_code: Annotated[str, Query(min_length=1, max_length=20)],
):
    """Return all districts belonging to the requested State/UT (by LGD code or short code)."""
    ensure_india_reference_data(db)
    ensure_lgd_districts_loaded(db)

    raw = state_code.strip()
    norm_lgd = raw.zfill(2) if raw.isdigit() else raw
    norm_iso = f"IN-{raw.upper()}" if len(raw) <= 3 and not raw.upper().startswith("IN-") else raw.upper()

    state = db.scalar(
        select(IndiaState).where(
            (IndiaState.lgd_code == norm_lgd)
            | (func.upper(IndiaState.iso_code) == norm_iso)
        )
    )
    if state is None:
        raise ApiError(404, "STATE_NOT_FOUND", f"State or UT '{state_code}' was not found.")

    districts = list(
        db.scalars(
            select(IndiaDistrict)
            .where(IndiaDistrict.state_id == state.id, IndiaDistrict.is_active.is_(True))
            .order_by(IndiaDistrict.name.asc())
        ).all()
    )
    return [
        {
            "id": str(d.id),
            "state_id": str(state.id),
            "state_name": state.name,
            "state_lgd_code": state.lgd_code,
            "name": d.name,
            "lgd_code": d.lgd_code,
            "short_code": derive_district_code(d.name, d.short_code),
            "source_name": d.source_name,
        }
        for d in districts
    ]


@locations_router.post("/refresh-lgd")
def refresh_lgd_districts(admin: AdminUser, db: DbSession):
    """Controlled Super Admin refresh of LGD States/UTs and Districts from local LGD dataset."""
    return ensure_lgd_districts_loaded(db, force=True)
