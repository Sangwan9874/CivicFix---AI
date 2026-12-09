"""Routers for jurisdiction management, GeoJSON boundaries, official provisioning, analytics, and audit logs."""

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Body, File, Form, Query, UploadFile
from sqlalchemy import String, and_, case, cast, exists, func, or_, select
from sqlalchemy.orm import aliased

from app.config import demo_boundaries_enabled
from app.dependencies import AdminUser, AnyUser, CurrentUser, DbSession
from app.errors import ApiError
from app.models.admin_audit_log import AdminAuditLog
from app.models.india_admin import DataSource, IndiaDistrict, IndiaState
from app.models.jurisdiction import Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.official_profile import OfficialJurisdictionAssignment
from app.models.report import Report
from app.models.user import User
from app.schemas.jurisdiction import (
    AdminAnalyticsOut,
    AdminAuditLogOut,
    AdminOfficialAccountOut,
    AdminOfficialAssignmentsIn,
    AdminOfficialCreateIn,
    AdminOfficialCreateOut,
    AdminOfficialPasswordResetOut,
    AdminOfficialStatusIn,
    AdminOfficialTransferIn,
    AdminReportRouteIn,
    BoundaryOut,
    BoundaryUploadIn,
    BoundaryVerifyIn,
    BulkImportResultOut,
    CsvImportIn,
    DataSourceOut,
    IndiaDistrictCreateIn,
    IndiaDistrictOut,
    IndiaStateOut,
    IndiaStateUpdateIn,
    JurisdictionCreate,
    JurisdictionMapFeatureOut,
    JurisdictionOut,
    JurisdictionUpdate,
    LgdBatchImportOut,
    LgdParquetImportIn,
    LgdParquetImportOut,
    PanIndiaCoverageOut,
    PendingBoundaryItemOut,
)
from app.schemas.report import ReportList, ReportOut
from app.services import admin_jurisdictions as svc
from app.services import india_admin as india_svc
from app.services.india_seed import ensure_india_reference_data
from app.services.jurisdiction_access import get_authorized_jurisdiction_ids
from app.services.lgd_csv import import_lgd_csv_files
from app.services.lgd_parquet import import_lgd_parquet_dataset
from app.services.official_provisioning import (
    derive_district_code,
    ensure_default_designations,
    preview_official_ids,
)
from app.services.shapefile_parser import parse_shapefile_zip

router = APIRouter(tags=["jurisdictions"])


def _serialize_jurisdiction(db: DbSession, j: Jurisdiction) -> dict:
    allowed_statuses = ["VERIFIED"]
    if demo_boundaries_enabled():
        allowed_statuses.append("DEMO_ONLY")
    active_boundary = db.scalar(
        select(JurisdictionBoundary).where(
            JurisdictionBoundary.jurisdiction_id == j.id,
            JurisdictionBoundary.is_active.is_(True),
            JurisdictionBoundary.verification_status.in_(allowed_statuses),
        )
    )
    latest_boundary = active_boundary or db.scalar(
        select(JurisdictionBoundary)
        .where(JurisdictionBoundary.jurisdiction_id == j.id)
        .order_by(JurisdictionBoundary.version.desc())
        .limit(1)
    )
    return {
        "id": j.id,
        "name": j.name,
        "code": j.code,
        "lgd_code": j.lgd_code,
        "authority_type": j.authority_type,
        "state_id": j.state_id,
        "district_id": j.district_id,
        "state": j.state,
        "district": j.district,
        "sub_district": j.sub_district,
        "city": j.city,
        "ward_or_zone": j.ward_or_zone,
        "parent_id": j.parent_id,
        "hierarchy_level": j.hierarchy_level,
        "priority": j.priority,
        "color_hex": j.color_hex,
        "is_active": j.is_active,
        "has_active_boundary": active_boundary is not None,
        "boundary_version": latest_boundary.version if latest_boundary else None,
        "boundary_verification_status": latest_boundary.verification_status if latest_boundary else None,
        "created_at": j.created_at,
        "updated_at": j.updated_at,
    }


# ---------------------------------------------------------------------------
# Authenticated Map & Official Jurisdiction Discovery
# ---------------------------------------------------------------------------

@router.get("/jurisdictions/mine", response_model=list[JurisdictionOut])
def list_my_jurisdictions(user: CurrentUser, db: DbSession):
    """Return active jurisdictions assigned to the authenticated official (empty for citizens)."""
    if user.role != "official":
        return []
    authorized_ids = get_authorized_jurisdiction_ids(db, user)
    if not authorized_ids:
        return []
    rows = list(
        db.scalars(
            select(Jurisdiction)
            .where(Jurisdiction.id.in_(authorized_ids), Jurisdiction.is_active.is_(True))
            .order_by(Jurisdiction.hierarchy_level.asc(), Jurisdiction.name.asc())
        ).all()
    )
    return [_serialize_jurisdiction(db, j) for j in rows]


@router.get("/jurisdictions/boundaries/map", response_model=list[JurisdictionMapFeatureOut])
def list_boundary_map_features(user: AnyUser, db: DbSession):
    """Return active GeoJSON boundary features for map visualization.

    Officials only receive boundaries for their authorized jurisdictions;
    citizens and admins receive all active configured municipal boundaries.
    """
    allowed_statuses = ["VERIFIED"]
    if demo_boundaries_enabled():
        allowed_statuses.append("DEMO_ONLY")

    filters = [
        Jurisdiction.is_active.is_(True),
        JurisdictionBoundary.is_active.is_(True),
        JurisdictionBoundary.verification_status.in_(allowed_statuses),
    ]
    if user.role == "official":
        authorized_ids = get_authorized_jurisdiction_ids(db, user)
        if not authorized_ids:
            return []
        filters.append(Jurisdiction.id.in_(authorized_ids))

    rows = db.execute(
        select(Jurisdiction, JurisdictionBoundary)
        .join(JurisdictionBoundary, JurisdictionBoundary.jurisdiction_id == Jurisdiction.id)
        .where(*filters)
        .order_by(Jurisdiction.hierarchy_level.asc(), Jurisdiction.name.asc())
    ).all()

    counts_by_jur = {
        jid: int(cnt)
        for jid, cnt in db.execute(
            select(Report.jurisdiction_id, func.count(Report.id))
            .where(Report.jurisdiction_id.is_not(None))
            .group_by(Report.jurisdiction_id)
        ).all()
    }

    return [
        {
            "jurisdiction_id": j.id,
            "name": j.name,
            "code": j.code,
            "lgd_code": j.lgd_code,
            "authority_type": j.authority_type,
            "city": j.city,
            "district": j.district,
            "state": j.state,
            "color_hex": j.color_hex,
            "hierarchy_level": j.hierarchy_level,
            "boundary_version": b.version,
            "area_sq_km": b.area_sq_km,
            "source": b.source,
            "verification_status": b.verification_status,
            "mapped_complaints_count": counts_by_jur.get(j.id, 0),
            "geojson": b.geojson,
            "min_lat": b.min_lat,
            "max_lat": b.max_lat,
            "min_lng": b.min_lng,
            "max_lng": b.max_lng,
        }
        for j, b in rows
    ]


@router.get("/jurisdictions/check-coverage")
def check_point_coverage(
    user: AnyUser,
    db: DbSession,
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
):
    """Check whether (latitude, longitude) falls inside a unique eligible authority boundary."""
    from app.services.geospatial import detect_jurisdiction_for_point

    jurisdiction, boundary, routing_status, routing_note = detect_jurisdiction_for_point(
        db, latitude=latitude, longitude=longitude
    )
    if routing_status == "AMBIGUOUS":
        return {
            "covered": False,
            "status": "AMBIGUOUS",
            "error_code": "AMBIGUOUS_JURISDICTION",
            "jurisdiction_id": None,
            "jurisdiction_name": None,
            "authority_type": None,
            "message": "Your selected location falls within an overlapping boundary between multiple authorities. A Super Admin must resolve this boundary conflict before complaints can be registered here.",
        }
    if jurisdiction is None:
        return {
            "covered": False,
            "status": routing_status,
            "error_code": "JURISDICTION_NOT_MAPPED",
            "jurisdiction_id": None,
            "jurisdiction_name": None,
            "authority_type": None,
            "message": "Your selected location is currently outside CivicFix's mapped service areas. Please select a location within a supported jurisdiction.",
        }
    return {
        "covered": True,
        "status": routing_status,
        "error_code": None,
        "jurisdiction_id": str(jurisdiction.id),
        "jurisdiction_name": jurisdiction.name,
        "authority_type": jurisdiction.authority_type,
        "boundary_version": boundary.version if boundary else None,
        "message": routing_note,
    }


# ---------------------------------------------------------------------------
# Super Admin: Jurisdictions & GeoJSON Boundaries
# ---------------------------------------------------------------------------

@router.get("/admin/jurisdictions", response_model=list[JurisdictionOut])
def admin_list_jurisdictions(
    admin: AdminUser,
    db: DbSession,
    active_only: Annotated[bool, Query()] = False,
):
    stmt = select(Jurisdiction)
    if active_only:
        stmt = stmt.where(Jurisdiction.is_active.is_(True))
    rows = list(db.scalars(stmt.order_by(Jurisdiction.state.asc(), Jurisdiction.name.asc())).all())
    return [_serialize_jurisdiction(db, j) for j in rows]


@router.post("/admin/jurisdictions", response_model=JurisdictionOut, status_code=201)
def admin_create_jurisdiction(body: JurisdictionCreate, admin: AdminUser, db: DbSession):
    j = svc.create_jurisdiction(db, actor=admin, data=body.model_dump())
    return _serialize_jurisdiction(db, j)


@router.patch("/admin/jurisdictions/{jurisdiction_id}", response_model=JurisdictionOut)
def admin_update_jurisdiction(
    jurisdiction_id: uuid.UUID, body: JurisdictionUpdate, admin: AdminUser, db: DbSession
):
    updates = body.model_dump(exclude_unset=True)
    j = svc.update_jurisdiction(db, actor=admin, jurisdiction_id=jurisdiction_id, updates=updates)
    return _serialize_jurisdiction(db, j)


@router.get("/admin/jurisdictions/{jurisdiction_id}/boundaries", response_model=list[BoundaryOut])
def admin_list_jurisdiction_boundaries(
    jurisdiction_id: uuid.UUID, admin: AdminUser, db: DbSession
):
    return list(
        db.scalars(
            select(JurisdictionBoundary)
            .where(JurisdictionBoundary.jurisdiction_id == jurisdiction_id)
            .order_by(JurisdictionBoundary.version.desc())
        ).all()
    )


@router.post(
    "/admin/jurisdictions/{jurisdiction_id}/boundaries",
    response_model=BoundaryOut,
    status_code=201,
)
def admin_upload_jurisdiction_boundary(
    jurisdiction_id: uuid.UUID,
    body: BoundaryUploadIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.upload_jurisdiction_boundary(
        db,
        actor=admin,
        jurisdiction_id=jurisdiction_id,
        raw_geojson=body.geojson,
        source=body.source,
        source_crs=body.source_crs,
        source_id=body.source_id,
        source_url=body.source_url,
        license_terms=body.license_terms,
    )


@router.post("/admin/boundaries/{boundary_id}/verify", response_model=BoundaryOut)
def admin_verify_boundary(
    boundary_id: uuid.UUID,
    body: BoundaryVerifyIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.verify_boundary(
        db,
        actor=admin,
        boundary_id=boundary_id,
        verification_status=body.verification_status,
        verification_notes=body.verification_notes,
    )


# ---------------------------------------------------------------------------
# Super Admin: Pan-India Hierarchy, Bulk Imports & Coverage Report
# ---------------------------------------------------------------------------

@router.get("/admin/india/states", response_model=list[IndiaStateOut])
def admin_list_india_states(
    admin: AdminUser,
    db: DbSession,
    search: Annotated[str | None, Query()] = None,
):
    ensure_india_reference_data(db)
    return india_svc.list_states_with_counts(db, search=search)


@router.patch("/admin/india/states/{state_id}", response_model=IndiaStateOut)
def admin_update_india_state(
    state_id: uuid.UUID,
    body: IndiaStateUpdateIn,
    admin: AdminUser,
    db: DbSession,
):
    st = db.get(IndiaState, state_id)
    if st is None:
        raise ApiError(404, "STATE_NOT_FOUND", "State or Union Territory not found.")
    st.is_active = body.is_active
    svc.log_admin_action(
        db,
        actor=admin,
        action="state_status_updated",
        target_type="state",
        target_id=st.id,
        details={"name": st.name, "is_active": st.is_active},
    )
    db.commit()
    rows = india_svc.list_states_with_counts(db, search=st.name)
    return next(r for r in rows if r["id"] == st.id)


@router.get("/admin/india/states/{state_id}/districts", response_model=list[IndiaDistrictOut])
def admin_list_state_districts(state_id: uuid.UUID, admin: AdminUser, db: DbSession):
    return list(
        db.scalars(
            select(IndiaDistrict)
            .where(IndiaDistrict.state_id == state_id)
            .order_by(IndiaDistrict.name.asc())
        ).all()
    )


@router.post("/admin/india/districts", response_model=IndiaDistrictOut, status_code=201)
def admin_create_district(body: IndiaDistrictCreateIn, admin: AdminUser, db: DbSession):
    return india_svc.create_district(
        db,
        actor=admin,
        state_id=body.state_id,
        name=body.name,
        lgd_code=body.lgd_code,
        sub_district_or_tehsil=body.sub_district_or_tehsil,
        source_name=body.source_name,
    )


@router.get("/admin/india/data-sources", response_model=list[DataSourceOut])
def admin_list_data_sources(admin: AdminUser, db: DbSession):
    ensure_india_reference_data(db)
    return list(db.scalars(select(DataSource).order_by(DataSource.source_type.asc(), DataSource.name.asc())).all())


@router.post("/admin/india/import-csv", response_model=BulkImportResultOut)
def admin_bulk_import_csv(body: CsvImportIn, admin: AdminUser, db: DbSession):
    ensure_india_reference_data(db)
    return india_svc.bulk_import_administrative_csv(
        db, actor=admin, csv_text=body.csv_text, dry_run=body.dry_run
    )


@router.post("/admin/india/import-boundaries", response_model=BulkImportResultOut)
async def admin_bulk_import_boundaries(
    admin: AdminUser,
    db: DbSession,
    file: UploadFile = File(...),
    source: str | None = Form(default=None),
    source_crs: str = Form(default="EPSG:4326"),
    source_url: str | None = Form(default=None),
    license_terms: str | None = Form(default=None),
    dry_run: bool = Form(default=False),
):
    raw_bytes = await file.read()
    filename = (file.filename or "").lower()
    detected_crs = source_crs

    if filename.endswith(".zip"):
        features, detected_crs = parse_shapefile_zip(raw_bytes)
    else:
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise ApiError(422, "INVALID_GEOJSON", "Uploaded boundary file is not valid GeoJSON or ZIP Shapefile.") from exc
        if payload.get("type") == "FeatureCollection":
            features = payload.get("features") or []
        elif payload.get("type") == "Feature":
            features = [payload]
        else:
            raise ApiError(422, "INVALID_GEOJSON", "Bulk boundary GeoJSON must be a FeatureCollection or Feature.")

    return india_svc.bulk_import_boundaries(
        db,
        actor=admin,
        features=features,
        source_crs=detected_crs,
        source=source,
        source_url=source_url,
        license_terms=license_terms,
        dry_run=dry_run,
    )


@router.get("/admin/india/boundaries/pending", response_model=list[PendingBoundaryItemOut])
def admin_list_pending_boundaries(admin: AdminUser, db: DbSession):
    rows = db.execute(
        select(JurisdictionBoundary, Jurisdiction)
        .join(Jurisdiction, Jurisdiction.id == JurisdictionBoundary.jurisdiction_id)
        .where(JurisdictionBoundary.verification_status.in_(("PENDING", "NEEDS_REVIEW")))
        .order_by(JurisdictionBoundary.created_at.desc())
    ).all()
    return [
        {
            "id": b.id,
            "jurisdiction_id": j.id,
            "jurisdiction_name": j.name,
            "jurisdiction_code": j.code,
            "state": j.state,
            "district": j.district,
            "version": b.version,
            "source": b.source,
            "source_crs": b.source_crs,
            "license_terms": b.license_terms,
            "verification_status": b.verification_status,
            "has_overlap": b.has_overlap,
            "overlap_details": b.overlap_details,
            "area_sq_km": b.area_sq_km,
            "created_at": b.created_at,
        }
        for b, j in rows
    ]


@router.get("/admin/india/coverage", response_model=PanIndiaCoverageOut)
def admin_pan_india_coverage(admin: AdminUser, db: DbSession):
    ensure_india_reference_data(db)
    return india_svc.get_pan_india_coverage_report(db)


@router.post("/admin/india/import-lgd-batch", response_model=LgdBatchImportOut)
async def admin_import_lgd_batch(
    admin: AdminUser,
    db: DbSession,
    files: list[UploadFile] = File(...),
    dry_run: bool = Form(default=False),
):
    ensure_india_reference_data(db)
    loaded: list[tuple[str, str]] = []
    for f in files:
        raw = await f.read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        loaded.append((f.filename or "upload.csv", text))
    return import_lgd_csv_files(db, actor=admin, files=loaded, dry_run=dry_run)


@router.post("/admin/india/import-lgd-parquet", response_model=LgdParquetImportOut)
def admin_import_lgd_parquet(
    body: LgdParquetImportIn,
    admin: AdminUser,
    db: DbSession,
):
    try:
        return import_lgd_parquet_dataset(
            db,
            actor=admin,
            parquet_dir=body.parquet_dir,
            dry_run=body.dry_run,
            include_pri=body.include_pri,
            include_tlb=body.include_tlb,
            include_ulb_wards=body.include_ulb_wards,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise ApiError(400, "invalid_parquet_dataset", str(exc)) from exc


@router.get("/admin/india/import-history", response_model=list[AdminAuditLogOut])
def admin_import_history(admin: AdminUser, db: DbSession):
    rows = db.execute(
        select(AdminAuditLog, User.name)
        .outerjoin(User, User.id == AdminAuditLog.actor_user_id)
        .where(
            AdminAuditLog.action.in_(
                ("lgd_csv_batch_imported", "bulk_admin_csv_imported", "bulk_boundaries_imported")
            )
        )
        .order_by(AdminAuditLog.created_at.desc())
        .limit(30)
    ).all()
    return [
        {
            "id": log.id,
            "actor_user_id": log.actor_user_id,
            "actor_name": actor_name,
            "action": log.action,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "details": log.details or {},
            "created_at": log.created_at,
        }
        for log, actor_name in rows
    ]


# ---------------------------------------------------------------------------
# Super Admin: Official Account Provisioning & Assignments
# ---------------------------------------------------------------------------

@router.get("/admin/provisioning/metadata")
def admin_provisioning_metadata(admin: AdminUser, db: DbSession):
    """Return configurable States, Districts, and Designations for official provisioning."""
    ensure_india_reference_data(db)
    designations = ensure_default_designations(db)
    db.commit()

    states = list(
        db.scalars(
            select(IndiaState).where(IndiaState.is_active.is_(True)).order_by(IndiaState.name.asc())
        ).all()
    )
    districts = list(
        db.scalars(
            select(IndiaDistrict).where(IndiaDistrict.is_active.is_(True)).order_by(IndiaDistrict.name.asc())
        ).all()
    )
    return {
        "states": [
            {
                "id": str(s.id),
                "name": s.name,
                "iso_code": (s.iso_code or "").replace("IN-", "") or s.lgd_code,
                "lgd_code": s.lgd_code,
            }
            for s in states
        ],
        "districts": [
            {
                "id": str(d.id),
                "state_id": str(d.state_id),
                "name": d.name,
                "short_code": derive_district_code(d.name, d.short_code),
                "lgd_code": d.lgd_code,
            }
            for d in districts
        ],
        "designations": [
            {
                "id": str(des.id),
                "name": des.name,
                "description": des.description,
            }
            for des in designations
            if des.is_active
        ],
    }


@router.get("/admin/provisioning/preview-ids")
def admin_preview_official_ids(
    admin: AdminUser,
    db: DbSession,
    state_code: Annotated[str, Query(min_length=1, max_length=10)],
    district_code: Annotated[str, Query(min_length=1, max_length=10)],
    authority_code: Annotated[str, Query(min_length=1, max_length=40)],
):
    return preview_official_ids(
        db,
        state_code=state_code,
        district_code=district_code,
        authority_code=authority_code,
    )


@router.get("/admin/boundaries/locked")
def admin_list_locked_boundaries(
    admin: AdminUser,
    db: DbSession,
    exclude_jurisdiction_id: uuid.UUID | None = Query(default=None),
):
    return svc.list_locked_boundaries_for_admin(
        db,
        actor=admin,
        exclude_jurisdiction_id=exclude_jurisdiction_id,
    )


@router.post("/admin/boundaries/parse-preview")
async def admin_parse_boundary_preview(
    admin: AdminUser,
    db: DbSession,
    file: UploadFile | None = File(default=None),
    geojson_json: str | None = Form(default=None),
    coordinates_json: str | None = Form(default=None),
    exclude_jurisdiction_id: uuid.UUID | None = Form(default=None),
    source_crs: str = Form(default="EPSG:4326"),
):
    raw_bytes = await file.read() if file is not None else None
    filename = file.filename if file is not None else None
    raw_geojson = json.loads(geojson_json) if geojson_json else None
    coordinates = json.loads(coordinates_json) if coordinates_json else None
    return svc.parse_and_validate_boundary_preview(
        db=db,
        exclude_jurisdiction_id=exclude_jurisdiction_id,
        raw_bytes=raw_bytes,
        filename=filename,
        raw_geojson=raw_geojson,
        coordinates=coordinates,
        source_crs=source_crs,
    )


@router.post(
    "/admin/jurisdictions/{jurisdiction_id}/manual-boundary",
    response_model=BoundaryOut,
    status_code=201,
)
def admin_create_manual_boundary(
    jurisdiction_id: uuid.UUID,
    body: BoundaryUploadIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.create_manual_boundary(
        db,
        actor=admin,
        jurisdiction_id=jurisdiction_id,
        raw_geojson=body.geojson,
        source=body.source,
        source_crs=body.source_crs,
    )


@router.get("/admin/official-accounts", response_model=list[AdminOfficialAccountOut])
def admin_list_official_accounts(admin: AdminUser, db: DbSession):
    users = list(
        db.scalars(
            select(User).where(User.role == "official").order_by(User.created_at.desc())
        ).all()
    )
    return [svc.serialize_official_account(db, u) for u in users]


@router.post("/admin/official-accounts", response_model=AdminOfficialCreateOut, status_code=201)
def admin_create_official_account(
    body: AdminOfficialCreateIn, admin: AdminUser, db: DbSession
):
    official_dict, temp_password = svc.create_official_account(
        db,
        actor=admin,
        name=body.name,
        email=body.email,
        employee_id=body.employee_id,
        designation=body.designation,
        department=body.department,
        jurisdiction_ids=body.jurisdiction_ids,
        primary_jurisdiction_id=body.primary_jurisdiction_id,
        expected_authority_type=body.expected_authority_type,
        boundary_config=body.boundary_config,
        include_children=body.include_children,
        temporary_password=body.temporary_password,
        mobile_number=body.mobile_number,
        state_code=body.state_code,
        district_code=body.district_code,
        state_lgd_code=body.state_lgd_code,
        district_lgd_code=body.district_lgd_code,
        authority_code=body.authority_code,
        external_employee_id=body.external_employee_id,
        auto_generate_ids=body.auto_generate_ids,
    )
    return {"official": official_dict, "temporary_password": temp_password}


@router.put("/admin/official-accounts/{user_id}/assignments", response_model=AdminOfficialAccountOut)
def admin_set_official_assignments(
    user_id: uuid.UUID,
    body: AdminOfficialAssignmentsIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.set_official_assignments(
        db,
        actor=admin,
        user_id=user_id,
        jurisdiction_ids=body.jurisdiction_ids,
        primary_jurisdiction_id=body.primary_jurisdiction_id,
        expected_authority_type=body.expected_authority_type,
        include_children=body.include_children,
    )


@router.post("/admin/official-accounts/{user_id}/transfer", response_model=AdminOfficialAccountOut)
def admin_transfer_official(
    user_id: uuid.UUID,
    body: AdminOfficialTransferIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.transfer_official_assignment(
        db,
        actor=admin,
        user_id=user_id,
        from_jurisdiction_id=body.from_jurisdiction_id,
        to_jurisdiction_id=body.to_jurisdiction_id,
        include_children=body.include_children,
    )


@router.get("/admin/official-accounts/{user_id}/boundary")
def admin_get_official_boundary(
    user_id: uuid.UUID,
    admin: AdminUser,
    db: DbSession,
):
    return svc.get_official_boundary_editor_state(db, user_id=user_id)


@router.post("/admin/official-accounts/{user_id}/boundary", response_model=BoundaryOut, status_code=201)
def admin_save_official_boundary(
    user_id: uuid.UUID,
    body: BoundaryUploadIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.save_official_boundary(
        db,
        actor=admin,
        user_id=user_id,
        raw_geojson=body.geojson,
        source_crs=body.source_crs,
    )


@router.patch("/admin/official-accounts/{user_id}/status", response_model=AdminOfficialAccountOut)
def admin_set_official_status(
    user_id: uuid.UUID,
    body: AdminOfficialStatusIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.set_official_active_status(
        db,
        actor=admin,
        user_id=user_id,
        is_active=body.is_active,
        note=body.note,
    )


@router.delete("/admin/official-accounts/{user_id}")
def admin_delete_official_account(
    user_id: uuid.UUID,
    admin: AdminUser,
    db: DbSession,
):
    return svc.delete_official_account(db, actor=admin, user_id=user_id)


@router.post(
    "/admin/official-accounts/{user_id}/reset-password",
    response_model=AdminOfficialPasswordResetOut,
)
def admin_reset_official_password(user_id: uuid.UUID, admin: AdminUser, db: DbSession):
    temp_password = svc.reset_official_password(db, actor=admin, user_id=user_id)
    return {
        "user_id": user_id,
        "temporary_password": temp_password,
        "must_change_password": True,
    }


# ---------------------------------------------------------------------------
# Super Admin: Cross-Jurisdiction Complaints, Unmapped Routing, Analytics & Audit
# ---------------------------------------------------------------------------

@router.get("/admin/reports", response_model=ReportList)
def admin_list_reports(
    admin: AdminUser,
    db: DbSession,
    routing_status: Annotated[str | None, Query()] = None,
    jurisdiction_id: Annotated[uuid.UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    filters = []
    if routing_status == "UNMAPPED_QUEUE":
        filters.append(
            Report.routing_status.in_(
                ("UNMAPPED", "AMBIGUOUS", "NEEDS_REVIEW", "JURISDICTION_UNMAPPED", "PILOT_OUT_OF_COVERAGE")
            )
        )
    elif routing_status is not None:
        filters.append(Report.routing_status == routing_status)
    if jurisdiction_id is not None:
        filters.append(Report.jurisdiction_id == jurisdiction_id)

    total = db.scalar(select(func.count()).select_from(Report).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Report)
            .where(*filters)
            .order_by(Report.created_at.desc(), Report.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.post("/admin/reports/{report_id}/route", response_model=ReportOut)
def admin_route_report(
    report_id: uuid.UUID,
    body: AdminReportRouteIn,
    admin: AdminUser,
    db: DbSession,
):
    return svc.route_report_manually(
        db,
        actor=admin,
        report_id=report_id,
        jurisdiction_id=body.jurisdiction_id,
        note=body.note,
    )


@router.get("/admin/analytics", response_model=AdminAnalyticsOut)
def admin_analytics(admin: AdminUser, db: DbSession):
    total_reports = db.scalar(select(func.count()).select_from(Report)) or 0
    unmapped_reports = (
        db.scalar(
            select(func.count())
            .select_from(Report)
            .where(
                Report.routing_status.in_(
                    ("UNMAPPED", "AMBIGUOUS", "NEEDS_REVIEW", "JURISDICTION_UNMAPPED", "PILOT_OUT_OF_COVERAGE")
                )
            )
        )
        or 0
    )
    mapped_reports = total_reports - unmapped_reports
    has_official_or_boundary = or_(
        exists(
            select(1)
            .select_from(OfficialJurisdictionAssignment)
            .join(User, User.id == OfficialJurisdictionAssignment.user_id)
            .where(
                OfficialJurisdictionAssignment.jurisdiction_id == Jurisdiction.id,
                User.role == "official",
            )
        ),
        exists(
            select(1).where(
                JurisdictionBoundary.jurisdiction_id == Jurisdiction.id,
                JurisdictionBoundary.is_active.is_(True),
            )
        ),
    )

    active_jurisdictions = (
        db.scalar(
            select(func.count())
            .select_from(Jurisdiction)
            .where(Jurisdiction.is_active.is_(True), has_official_or_boundary)
        )
        or 0
    )
    active_officials = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "official", User.is_active.is_(True), User.approval_status == "approved")
        )
        or 0
    )

    report_alias = aliased(Report)
    grouped = db.execute(
        select(
            Jurisdiction.id,
            Jurisdiction.name,
            Jurisdiction.code,
            func.count(Report.id).label("total"),
            func.sum(
                case((Report.status.in_(("reported", "under_review", "in_progress", "awaiting_verification")), 1), else_=0)
            ).label("open_count"),
            func.sum(
                case((Report.status == "resolved", 1), else_=0)
            ).label("resolved_count"),
        )
        .select_from(Jurisdiction)
        .outerjoin(Report, Report.jurisdiction_id == Jurisdiction.id)
        .where(
            or_(
                and_(Jurisdiction.is_active.is_(True), has_official_or_boundary),
                exists(select(1).where(report_alias.jurisdiction_id == Jurisdiction.id)),
            )
        )
        .group_by(Jurisdiction.id, Jurisdiction.name, Jurisdiction.code)
        .order_by(func.count(Report.id).desc(), Jurisdiction.name.asc())
    ).all()

    by_authority = [
        {
            "jurisdiction_id": jid,
            "jurisdiction_name": name,
            "code": code,
            "total_reports": int(total or 0),
            "open_reports": int(open_count or 0),
            "resolved_reports": int(resolved_count or 0),
        }
        for jid, name, code, total, open_count, resolved_count in grouped
    ]
    if unmapped_reports > 0:
        by_authority.append(
            {
                "jurisdiction_id": None,
                "jurisdiction_name": "Unmapped (Pending Super Admin)",
                "code": "JURISDICTION_UNMAPPED",
                "total_reports": unmapped_reports,
                "open_reports": unmapped_reports,
                "resolved_reports": 0,
            }
        )

    return {
        "total_reports": total_reports,
        "mapped_reports": mapped_reports,
        "unmapped_reports": unmapped_reports,
        "active_jurisdictions": active_jurisdictions,
        "active_officials": active_officials,
        "by_authority": by_authority,
    }


@router.get("/admin/audit-logs", response_model=list[AdminAuditLogOut])
def admin_list_audit_logs(
    admin: AdminUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    target_user = aliased(User)
    rows = db.execute(
        select(AdminAuditLog, User.name)
        .outerjoin(User, User.id == AdminAuditLog.actor_user_id)
        .where(
            AdminAuditLog.action != "official_deleted",
            or_(
                AdminAuditLog.target_type != "official",
                exists(
                    select(1).where(
                        cast(target_user.id, String) == AdminAuditLog.target_id,
                        target_user.role == "official",
                    )
                ),
            ),
            or_(
                AdminAuditLog.target_type != "boundary",
                exists(
                    select(1).where(
                        cast(JurisdictionBoundary.id, String) == AdminAuditLog.target_id
                    )
                ),
            ),
            or_(
                AdminAuditLog.target_type != "jurisdiction",
                exists(
                    select(1).where(
                        cast(Jurisdiction.id, String) == AdminAuditLog.target_id
                    )
                ),
            ),
        )
        .order_by(AdminAuditLog.created_at.desc())
        .limit(limit)
    ).all()

    return [
        {
            "id": log.id,
            "actor_user_id": log.actor_user_id,
            "actor_name": actor_name,
            "action": log.action,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "details": log.details or {},
            "created_at": log.created_at,
        }
        for log, actor_name in rows
    ]
