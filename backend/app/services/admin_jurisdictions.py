"""Service layer for Super Admin jurisdiction, boundary, official, and audit management."""

import csv
import io
import json
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.config import demo_boundaries_enabled
from app.errors import ApiError
from app.models.admin_audit_log import AdminAuditLog
from app.models.india_admin import IndiaDistrict, IndiaState
from app.models.institution import Institution
from app.models.jurisdiction import Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.official_profile import OfficialJurisdictionAssignment, OfficialProfile
from app.models.report import Report
from app.models.user import User
from app.security import hash_password
from app.services.geospatial import (
    build_boundary_validation_report,
    detect_overlapping_boundaries,
    normalize_and_validate_geojson,
    simplify_geojson_for_display,
)
from app.services.shapefile_parser import parse_shapefile_zip
from app.services.official_provisioning import (
    allocate_official_ids,
    derive_authority_slug,
    derive_district_code,
)
from app.services.reports import record_event


def log_admin_action(
    db: Session,
    *,
    actor: User,
    action: str,
    target_type: str,
    target_id: uuid.UUID | str,
    details: dict | None = None,
) -> None:
    """Append an immutable entry to admin_audit_logs."""
    db.add(
        AdminAuditLog(
            actor_user_id=actor.id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            details=details or {},
        )
    )


def create_jurisdiction(db: Session, *, actor: User, data: dict) -> Jurisdiction:
    from app.models.india_admin import IndiaDistrict, IndiaState

    if data.get("parent_id") is not None:
        parent = db.get(Jurisdiction, data["parent_id"])
        if parent is None:
            raise ApiError(404, "PARENT_JURISDICTION_NOT_FOUND", "Parent jurisdiction not found.")

    lgd_code = (data.get("lgd_code") or "").strip() or None
    data["lgd_code"] = lgd_code
    if lgd_code and db.scalar(select(Jurisdiction).where(Jurisdiction.lgd_code == lgd_code)) is not None:
        raise ApiError(409, "DUPLICATE_LGD_CODE", f"A jurisdiction with LGD code '{lgd_code}' already exists.")

    if data.get("state_id") is None and data.get("state"):
        st = db.scalar(select(IndiaState).where(func.lower(IndiaState.name) == data["state"].strip().lower()))
        if st is not None:
            data["state_id"] = st.id

    if data.get("district_id") is None and data.get("state_id") is not None and data.get("district"):
        dist = db.scalar(
            select(IndiaDistrict).where(
                IndiaDistrict.state_id == data["state_id"],
                func.lower(IndiaDistrict.name) == data["district"].strip().lower(),
            )
        )
        if dist is None:
            dist = IndiaDistrict(
                state_id=data["state_id"],
                name=data["district"].strip(),
                sub_district_or_tehsil=data.get("sub_district"),
                source_name="Local Authority Registration",
                is_active=True,
            )
            db.add(dist)
            db.flush()
        data["district_id"] = dist.id

    jurisdiction = Jurisdiction(**data)
    db.add(jurisdiction)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "JURISDICTION_CODE_EXISTS", "A jurisdiction with this code or LGD code already exists.") from exc
    if jurisdiction.authority_type == "institution":
        existing_inst = db.scalar(
            select(Institution).where(Institution.jurisdiction_id == jurisdiction.id)
        )
        if existing_inst is None:
            db.add(
                Institution(
                    name=jurisdiction.name,
                    code=jurisdiction.code,
                    institution_type="university",
                    jurisdiction_id=jurisdiction.id,
                    status="active" if jurisdiction.is_active else "inactive",
                )
            )
            db.flush()
    log_admin_action(
        db,
        actor=actor,
        action="jurisdiction_created",
        target_type="jurisdiction",
        target_id=jurisdiction.id,
        details={"code": jurisdiction.code, "name": jurisdiction.name, "authority_type": jurisdiction.authority_type},
    )
    db.commit()
    db.refresh(jurisdiction)
    return jurisdiction


def update_jurisdiction(
    db: Session, *, actor: User, jurisdiction_id: uuid.UUID, updates: dict
) -> Jurisdiction:
    jurisdiction = db.get(Jurisdiction, jurisdiction_id)
    if jurisdiction is None:
        raise ApiError(404, "JURISDICTION_NOT_FOUND", "Jurisdiction not found.")
    if "parent_id" in updates and updates["parent_id"] is not None:
        if updates["parent_id"] == jurisdiction_id:
            raise ApiError(422, "INVALID_PARENT", "A jurisdiction cannot be its own parent.")
        if db.get(Jurisdiction, updates["parent_id"]) is None:
            raise ApiError(404, "PARENT_JURISDICTION_NOT_FOUND", "Parent jurisdiction not found.")

    for key, value in updates.items():
        setattr(jurisdiction, key, value)

    log_admin_action(
        db,
        actor=actor,
        action="jurisdiction_updated",
        target_type="jurisdiction",
        target_id=jurisdiction.id,
        details={"updated_fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(jurisdiction)
    return jurisdiction


def upload_jurisdiction_boundary(
    db: Session,
    *,
    actor: User,
    jurisdiction_id: uuid.UUID,
    raw_geojson: dict,
    source: str | None = None,
    source_crs: str = "EPSG:4326",
    source_id: uuid.UUID | None = None,
    source_url: str | None = None,
    license_terms: str | None = None,
    acquired_at: datetime | None = None,
    commit: bool = True,
) -> JurisdictionBoundary:
    jurisdiction = db.get(Jurisdiction, jurisdiction_id)
    if jurisdiction is None:
        raise ApiError(404, "JURISDICTION_NOT_FOUND", "Jurisdiction not found.")

    normalized_geojson, bbox = normalize_and_validate_geojson(
        raw_geojson, source_crs=source_crs
    )
    min_lat, max_lat, min_lng, max_lng = bbox

    overlaps = detect_overlapping_boundaries(
        db,
        geojson=normalized_geojson,
        bbox=bbox,
        exclude_jurisdiction_id=jurisdiction_id,
    )

    latest_version = db.scalar(
        select(func.max(JurisdictionBoundary.version)).where(
            JurisdictionBoundary.jurisdiction_id == jurisdiction_id
        )
    )
    next_version = (latest_version or 0) + 1

    # Never auto-verify or overwrite an existing active verified boundary.
    validation_report = build_boundary_validation_report(
        normalized_geojson, bbox, source_crs=source_crs
    )
    simplified = simplify_geojson_for_display(normalized_geojson)
    boundary = JurisdictionBoundary(
        jurisdiction_id=jurisdiction_id,
        version=next_version,
        geojson=normalized_geojson,
        geometry_type=normalized_geojson.get("type"),
        validation_report=validation_report,
        simplified_geojson=simplified,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lng=min_lng,
        max_lng=max_lng,
        source=source,
        source_id=source_id,
        source_crs="EPSG:4326",
        source_url=source_url,
        license_terms=license_terms,
        acquired_at=acquired_at,
        verification_status="PENDING",
        geometry_valid=True,
        has_overlap=bool(overlaps),
        overlap_details={"overlaps": overlaps} if overlaps else None,
        is_active=False,
        uploaded_by_user_id=actor.id,
    )
    db.add(boundary)
    db.flush()

    log_admin_action(
        db,
        actor=actor,
        action="boundary_uploaded",
        target_type="boundary",
        target_id=boundary.id,
        details={
            "jurisdiction_id": str(jurisdiction_id),
            "jurisdiction_code": jurisdiction.code,
            "version": next_version,
            "source": source,
            "verification_status": "PENDING",
            "has_overlap": bool(overlaps),
        },
    )
    if commit:
        db.commit()
        db.refresh(boundary)
    return boundary


def create_manual_boundary(
    db: Session,
    *,
    actor: User,
    jurisdiction_id: uuid.UUID,
    raw_geojson: dict,
    source: str | None = None,
    source_crs: str = "EPSG:4326",
    source_method: str = "MANUAL_MAP",
    source_filename: str | None = None,
    extra_audit_details: dict | None = None,
    commit: bool = True,
) -> JurisdictionBoundary:
    """Save a manually drawn/imported boundary as MANUALLY_DEFINED_PENDING_VERIFICATION (never official)."""
    jurisdiction = db.get(Jurisdiction, jurisdiction_id)
    if jurisdiction is None:
        raise ApiError(404, "JURISDICTION_NOT_FOUND", "Jurisdiction not found.")

    normalized_geojson, bbox = normalize_and_validate_geojson(raw_geojson, source_crs=source_crs)
    min_lat, max_lat, min_lng, max_lng = bbox
    # Acquire row lock on active jurisdictions to prevent concurrent overlapping saves
    db.execute(select(Jurisdiction.id).where(Jurisdiction.is_active.is_(True)).with_for_update()).all()
    overlaps = detect_overlapping_boundaries(
        db,
        geojson=normalized_geojson,
        bbox=bbox,
        exclude_jurisdiction_id=jurisdiction_id,
    )
    if overlaps:
        names = ", ".join(o["jurisdiction_name"] for o in overlaps)
        raise ApiError(
            422,
            "BOUNDARY_OVERLAP_CONFLICT",
            f"Boundary overlaps an existing authority: {names}. This area is excluded from the new boundary.",
            details=[
                {
                    "field": "geojson",
                    "message": f"Overlaps {o['jurisdiction_name']} ({o['conflict_reason']}).",
                    **o,
                }
                for o in overlaps
            ],
        )
    latest_version = db.scalar(
        select(func.max(JurisdictionBoundary.version)).where(
            JurisdictionBoundary.jurisdiction_id == jurisdiction_id
        )
    )
    next_version = (latest_version or 0) + 1
    validation_report = build_boundary_validation_report(
        normalized_geojson, bbox, source_crs=source_crs
    )
    validation_report["manually_defined"] = True
    validation_report["source_method"] = source_method
    if source_filename:
        validation_report["source_filename"] = source_filename
    simplified = simplify_geojson_for_display(normalized_geojson)

    boundary = JurisdictionBoundary(
        jurisdiction_id=jurisdiction_id,
        version=next_version,
        geojson=normalized_geojson,
        geometry_type=normalized_geojson.get("type"),
        validation_report=validation_report,
        simplified_geojson=simplified,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lng=min_lng,
        max_lng=max_lng,
        source=source or (f"{source_method}: {source_filename}" if source_filename else f"{source_method} (Pending Verification)"),
        source_type="MANUALLY_DEFINED_PENDING_VERIFICATION",
        source_crs="EPSG:4326",
        license_terms="MANUALLY_DEFINED_PENDING_VERIFICATION",
        verification_status="MANUALLY_DEFINED_PENDING_VERIFICATION",
        geometry_valid=True,
        has_overlap=bool(overlaps),
        overlap_details={"overlaps": overlaps} if overlaps else None,
        is_official=False,
        is_active=False,
        uploaded_by_user_id=actor.id,
    )
    db.add(boundary)
    db.flush()
    log_admin_action(
        db,
        actor=actor,
        action="manual_boundary_drawn",
        target_type="boundary",
        target_id=boundary.id,
        details={
            "jurisdiction_id": str(jurisdiction_id),
            "version": next_version,
            "source_method": source_method,
            "source_filename": source_filename,
            "area_sq_km": validation_report.get("area_sq_km"),
            "perimeter_km": validation_report.get("perimeter_km"),
            "has_overlap": bool(overlaps),
            **(extra_audit_details or {}),
        },
    )
    if commit:
        db.commit()
        db.refresh(boundary)
    return boundary


def parse_and_validate_boundary_preview(
    *,
    db: Session | None = None,
    exclude_jurisdiction_id: uuid.UUID | None = None,
    raw_bytes: bytes | None = None,
    filename: str | None = None,
    raw_geojson: dict | None = None,
    coordinates: list[list[float]] | None = None,
    source_crs: str = "EPSG:4326",
) -> dict:
    """Parse GeoJSON, Shapefile ZIP, Coordinate CSV, or manual coordinates and return validated preview."""
    detected_crs = source_crs or "EPSG:4326"
    source_method = "MANUAL_MAP"

    if raw_bytes is not None:
        fname = (filename or "").strip().lower()
        if fname.endswith(".zip"):
            source_method = "LGD_GIS_UPLOAD"
            records, shp_crs = parse_shapefile_zip(raw_bytes)
            detected_crs = shp_crs or detected_crs
            geoms = [rec["geometry"] for rec in records if rec.get("geometry")]
            if not geoms:
                raise ApiError(422, "SHAPEFILE_EMPTY", "No polygon geometry found in Shapefile ZIP.")
            if len(geoms) == 1:
                raw_geojson = geoms[0]
            else:
                polys = []
                for g in geoms:
                    if g.get("type") == "Polygon":
                        polys.append(g["coordinates"])
                    elif g.get("type") == "MultiPolygon":
                        polys.extend(g["coordinates"])
                raw_geojson = {"type": "MultiPolygon", "coordinates": polys}
        elif fname.endswith(".csv"):
            source_method = "COORDINATE_IMPORT"
            try:
                text_data = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ApiError(422, "INVALID_CSV_ENCODING", "CSV file must be UTF-8 encoded.") from exc
            reader = csv.DictReader(io.StringIO(text_data))
            if not reader.fieldnames:
                raise ApiError(422, "EMPTY_CSV", "Uploaded CSV file is empty or missing headers.")
            fields_norm = {f.strip().lower(): f for f in reader.fieldnames if f}
            lat_col = next((fields_norm[k] for k in ("lat", "latitude", "y") if k in fields_norm), None)
            lng_col = next((fields_norm[k] for k in ("lng", "lon", "longitude", "x") if k in fields_norm), None)
            if not lat_col or not lng_col:
                raise ApiError(
                    422,
                    "LGD_CSV_HAS_NO_GEOMETRY",
                    "LGD administrative CSV contains codes and names without polygon coordinates. Upload a GeoJSON, Shapefile ZIP, or Coordinate CSV, or draw the boundary on the map.",
                )
            ring: list[list[float]] = []
            for idx, row in enumerate(reader, start=2):
                try:
                    lat_v = float(str(row[lat_col]).strip())
                    lng_v = float(str(row[lng_col]).strip())
                except (ValueError, TypeError) as exc:
                    raise ApiError(
                        422,
                        "INVALID_COORDINATE_ROW",
                        f"Invalid latitude/longitude value on CSV row {idx}.",
                    ) from exc
                ring.append([lng_v, lat_v])
            if len(ring) < 3:
                raise ApiError(422, "INVALID_POLYGON", "Coordinate CSV must contain at least 3 points.")
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            raw_geojson = {"type": "Polygon", "coordinates": [ring]}
        else:
            source_method = "LGD_GIS_UPLOAD"
            try:
                raw_geojson = json.loads(raw_bytes.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ApiError(422, "INVALID_GEOJSON", "Uploaded file is not valid GeoJSON or supported GIS data.") from exc
    elif coordinates is not None:
        source_method = "COORDINATE_IMPORT"
        if len(coordinates) < 3:
            raise ApiError(422, "INVALID_POLYGON", "Provide at least 3 coordinate pairs to form a polygon.")
        ring = [[float(lng), float(lat)] for lat, lng in coordinates]
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        raw_geojson = {"type": "Polygon", "coordinates": [ring]}

    if raw_geojson is None:
        raise ApiError(422, "MISSING_GEOMETRY", "Provide a file, GeoJSON, or coordinate pairs.")

    normalized_geojson, bbox = normalize_and_validate_geojson(raw_geojson, source_crs=detected_crs)
    report = build_boundary_validation_report(normalized_geojson, bbox, source_crs=detected_crs)
    overlaps = (
        detect_overlapping_boundaries(
            db,
            geojson=normalized_geojson,
            bbox=bbox,
            exclude_jurisdiction_id=exclude_jurisdiction_id,
        )
        if db is not None
        else []
    )
    overlap_message = (
        f"Boundary overlaps an existing authority: {', '.join(o['jurisdiction_name'] for o in overlaps)}. This area is excluded from the new boundary."
        if overlaps
        else None
    )
    return {
        "valid": not bool(overlaps),
        "has_overlap": bool(overlaps),
        "overlaps": overlaps,
        "overlap_message": overlap_message,
        "geojson": normalized_geojson,
        "geometry_type": normalized_geojson.get("type"),
        "area_sq_km": report.get("area_sq_km"),
        "perimeter_km": report.get("perimeter_km"),
        "vertex_count": report.get("vertex_count"),
        "source_crs": detected_crs,
        "source_method": source_method,
        "source_filename": filename,
    }


def list_locked_boundaries_for_admin(
    db: Session,
    *,
    actor: User,
    exclude_jurisdiction_id: uuid.UUID | None = None,
) -> list[dict]:
    """Return active restricted boundaries visible to this admin for map collision prevention."""
    from app.services.jurisdiction_access import ensure_admin_jurisdiction_scope

    allowed_statuses = ["VERIFIED"]
    if demo_boundaries_enabled():
        allowed_statuses.append("DEMO_ONLY")

    filters: list[ColumnElement[bool]] = [
        Jurisdiction.is_active.is_(True),
        JurisdictionBoundary.is_active.is_(True),
        JurisdictionBoundary.verification_status.in_(allowed_statuses),
        JurisdictionBoundary.geometry_valid.is_(True),
    ]
    if exclude_jurisdiction_id is not None:
        filters.append(Jurisdiction.id != exclude_jurisdiction_id)

    rows = db.execute(
        select(Jurisdiction, JurisdictionBoundary)
        .join(JurisdictionBoundary, JurisdictionBoundary.jurisdiction_id == Jurisdiction.id)
        .where(*filters)
        .order_by(Jurisdiction.name.asc())
    ).all()

    result = []
    for jur, b in rows:
        if not ensure_admin_jurisdiction_scope(actor, jur):
            continue
        result.append(
            {
                "jurisdiction_id": str(jur.id),
                "jurisdiction_name": jur.name,
                "jurisdiction_code": jur.code,
                "authority_type": jur.authority_type,
                "verification_status": b.verification_status,
                "version": b.version,
                "color_hex": jur.color_hex,
                "geojson": b.geojson,
            }
        )
    return result


def verify_boundary(
    db: Session,
    *,
    actor: User,
    boundary_id: uuid.UUID,
    verification_status: str,
    verification_notes: str | None = None,
) -> JurisdictionBoundary:
    boundary = db.get(JurisdictionBoundary, boundary_id)
    if boundary is None:
        raise ApiError(404, "BOUNDARY_NOT_FOUND", "Boundary version not found.")

    if verification_status not in ("VERIFIED", "REJECTED", "OUTDATED", "NEEDS_REVIEW"):
        raise ApiError(422, "INVALID_VERIFICATION_STATUS", "Invalid boundary verification status.")

    now = datetime.now(timezone.utc)
    if verification_status == "VERIFIED":
        if (
            getattr(boundary, "source_type", "OFFICIAL_OR_UPLOADED") == "SYNTHETIC_DEMO"
            or boundary.verification_status == "DEMO_ONLY"
        ):
            raise ApiError(
                400,
                "DEMO_BOUNDARY_CANNOT_BE_OFFICIAL",
                "Synthetic demo boundaries cannot be activated as official production boundaries.",
            )
        # Mark prior verified/active boundary for this jurisdiction as OUTDATED.
        db.execute(
            update(JurisdictionBoundary)
            .where(
                JurisdictionBoundary.jurisdiction_id == boundary.jurisdiction_id,
                JurisdictionBoundary.id != boundary.id,
                JurisdictionBoundary.is_active.is_(True),
            )
            .values(is_active=False, verification_status="OUTDATED")
        )
        boundary.is_active = True
        boundary.is_official = True
        inst = db.scalar(
            select(Institution).where(Institution.jurisdiction_id == boundary.jurisdiction_id)
        )
        if inst is not None:
            inst.campus_boundary_id = boundary.id
    else:
        boundary.is_active = False

    boundary.verification_status = verification_status
    boundary.verification_notes = verification_notes
    boundary.verified_by_user_id = actor.id
    boundary.verified_at = now

    log_admin_action(
        db,
        actor=actor,
        action="boundary_verified" if verification_status == "VERIFIED" else "boundary_verification_updated",
        target_type="boundary",
        target_id=boundary.id,
        details={
            "jurisdiction_id": str(boundary.jurisdiction_id),
            "version": boundary.version,
            "verification_status": verification_status,
            "notes": verification_notes,
        },
    )
    db.commit()
    db.refresh(boundary)
    return boundary


def _validate_jurisdictions_exist(db: Session, jurisdiction_ids: list[uuid.UUID]) -> list[Jurisdiction]:
    unique_ids = list(dict.fromkeys(jurisdiction_ids))
    rows = list(db.scalars(select(Jurisdiction).where(Jurisdiction.id.in_(unique_ids))).all())
    if len(rows) != len(unique_ids):
        raise ApiError(404, "JURISDICTION_NOT_FOUND", "One or more selected jurisdictions do not exist.")
    return rows


def serialize_official_account(db: Session, user: User) -> dict:
    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user.id))
    assignments = db.execute(
        select(OfficialJurisdictionAssignment, Jurisdiction)
        .join(Jurisdiction, Jurisdiction.id == OfficialJurisdictionAssignment.jurisdiction_id)
        .where(
            OfficialJurisdictionAssignment.user_id == user.id,
            OfficialJurisdictionAssignment.is_active.is_(True),
        )
        .order_by(Jurisdiction.name.asc())
    ).all()

    return {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "official_login_id": profile.official_login_id if profile else None,
        "employee_id": profile.employee_id if profile else None,
        "external_employee_id": profile.external_employee_id if profile else None,
        "mobile_number": profile.mobile_number if profile else None,
        "state_code": profile.state_code if profile else None,
        "district_code": profile.district_code if profile else None,
        "designation": profile.designation if profile else user.official_job_title,
        "department": profile.department if profile else user.official_department,
        "approval_status": user.approval_status,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "primary_jurisdiction_id": profile.primary_jurisdiction_id if profile else None,
        "institution_id": profile.institution_id if profile else None,
        "assigned_jurisdictions": [
            _serialize_assigned_jur(db, a, j) for a, j in assignments
        ],
        "created_at": user.created_at,
    }


def _serialize_assigned_jur(db: Session, a: OfficialJurisdictionAssignment, j: Jurisdiction) -> dict:
    allowed = ["VERIFIED", "DEMO_ONLY"] if demo_boundaries_enabled() else ["VERIFIED"]
    b = db.scalar(
        select(JurisdictionBoundary)
        .where(
            JurisdictionBoundary.jurisdiction_id == j.id,
            JurisdictionBoundary.is_active.is_(True),
            JurisdictionBoundary.verification_status.in_(allowed),
        )
        .order_by(JurisdictionBoundary.version.desc())
        .limit(1)
    ) or db.scalar(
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
        "city": j.city,
        "district": j.district,
        "state": j.state,
        "include_children": a.include_children,
        "area_sq_km": b.area_sq_km if b else None,
        "perimeter_km": b.perimeter_km if b else None,
        "boundary_version": b.version if b else None,
        "boundary_source": b.source if b else None,
        "boundary_verification_status": b.verification_status if b else "PENDING",
    }


def _resolve_institution_id_for_jurisdiction(db: Session, jurisdiction_id: uuid.UUID | None) -> uuid.UUID | None:
    if jurisdiction_id is None:
        return None
    inst = db.scalar(select(Institution).where(Institution.jurisdiction_id == jurisdiction_id))
    return inst.id if inst is not None else None


def create_official_account(
    db: Session,
    *,
    actor: User,
    name: str,
    email: str,
    employee_id: str | None = None,
    designation: str,
    department: str | None = None,
    jurisdiction_ids: list[uuid.UUID] | None = None,
    primary_jurisdiction_id: uuid.UUID | None = None,
    expected_authority_type: str | None = None,
    boundary_config: Any | None = None,
    include_children: bool = False,
    temporary_password: str | None = None,
    mobile_number: str | None = None,
    state_code: str | None = None,
    district_code: str | None = None,
    state_lgd_code: str | None = None,
    district_lgd_code: str | None = None,
    authority_code: str | None = None,
    external_employee_id: str | None = None,
    auto_generate_ids: bool = True,
) -> tuple[dict, str]:
    normalized_email = email.strip().lower()
    if db.scalar(select(User).where(func.lower(User.email) == normalized_email)) is not None:
        raise ApiError(409, "EMAIL_TAKEN", "An account with this email already exists.")

    cleaned_jur_ids = list(dict.fromkeys(jurisdiction_ids or []))
    if primary_jurisdiction_id is not None and primary_jurisdiction_id not in cleaned_jur_ids:
        cleaned_jur_ids = [primary_jurisdiction_id, *cleaned_jur_ids]

    primary_id: uuid.UUID | None = primary_jurisdiction_id or (cleaned_jur_ids[0] if cleaned_jur_ids else None)
    primary_jur: Jurisdiction | None = None

    if boundary_config is not None:
        cfg_mode = boundary_config.authority_mode
        cfg_type = boundary_config.authority_type
        expected_authority_type = expected_authority_type or cfg_type
        if cfg_mode == "existing":
            existing_jid = boundary_config.jurisdiction_id
            if existing_jid is None:
                raise ApiError(422, "JURISDICTION_REQUIRED", "Select an existing authority for the boundary.")
            primary_id = existing_jid
            if existing_jid not in cleaned_jur_ids:
                cleaned_jur_ids = [existing_jid, *cleaned_jur_ids]
        elif cfg_mode == "new":
            if not boundary_config.new_authority_name or not boundary_config.new_authority_code:
                raise ApiError(
                    422,
                    "AUTHORITY_DETAILS_REQUIRED",
                    "Authority name and code are required when creating a new authority.",
                )
            st_name = None
            dist_name = None
            if state_lgd_code:
                norm_st = state_lgd_code.strip().zfill(2) if state_lgd_code.strip().isdigit() else state_lgd_code.strip()
                st_obj_lookup = db.scalar(select(IndiaState).where(IndiaState.lgd_code == norm_st))
                if st_obj_lookup is not None:
                    st_name = st_obj_lookup.name
            if district_lgd_code:
                dist_obj_lookup = db.scalar(select(IndiaDistrict).where(IndiaDistrict.lgd_code == district_lgd_code.strip()))
                if dist_obj_lookup is not None:
                    dist_name = dist_obj_lookup.name
            new_jur = create_jurisdiction(
                db,
                actor=actor,
                data={
                    "name": boundary_config.new_authority_name.strip(),
                    "code": boundary_config.new_authority_code.strip().upper(),
                    "lgd_code": (boundary_config.new_authority_lgd_code or "").strip() or None,
                    "authority_type": "institution" if cfg_type == "institution" else "municipal_council",
                    "state": st_name or "Punjab",
                    "district": dist_name or (boundary_config.new_authority_city or district_code or "General").strip(),
                    "city": (boundary_config.new_authority_city or dist_name or "Campus").strip(),
                    "hierarchy_level": 10 if cfg_type == "institution" else 2,
                    "priority": 100 if cfg_type == "institution" else 50,
                    "is_active": True,
                },
            )
            primary_id = new_jur.id
            cleaned_jur_ids = [new_jur.id]

        if primary_id is not None:
            created_b = create_manual_boundary(
                db,
                actor=actor,
                jurisdiction_id=primary_id,
                raw_geojson=boundary_config.geojson,
                source_crs=boundary_config.source_crs,
                source_method=boundary_config.source_method,
                source_filename=boundary_config.source_filename,
                extra_audit_details={"created_during_official_provisioning": True},
                commit=False,
            )
            db.execute(
                update(JurisdictionBoundary)
                .where(
                    JurisdictionBoundary.jurisdiction_id == primary_id,
                    JurisdictionBoundary.id != created_b.id,
                    JurisdictionBoundary.is_active.is_(True),
                )
                .values(is_active=False)
            )
            created_b.verification_status = "VERIFIED"
            created_b.is_active = True

    if primary_id is not None:
        _validate_jurisdictions_exist(db, cleaned_jur_ids)
        primary_jur = db.get(Jurisdiction, primary_id)
        assert primary_jur is not None
        if not primary_jur.is_active:
            raise ApiError(
                422,
                "JURISDICTION_INACTIVE",
                "Selected authority jurisdiction is inactive and cannot be assigned.",
            )
        if expected_authority_type == "institution" and primary_jur.authority_type != "institution":
            raise ApiError(
                422,
                "AUTHORITY_TYPE_MISMATCH",
                f"Expected an Institution / Campus authority, but '{primary_jur.name}' is '{primary_jur.authority_type}'.",
            )
        if expected_authority_type == "municipal" and primary_jur.authority_type == "institution":
            raise ApiError(
                422,
                "AUTHORITY_TYPE_MISMATCH",
                f"Expected a Municipal authority, but '{primary_jur.name}' is an Institution / Campus authority.",
            )

    if state_lgd_code and district_lgd_code:
        norm_st_lgd = state_lgd_code.strip().zfill(2) if state_lgd_code.strip().isdigit() else state_lgd_code.strip()
        st_obj = db.scalar(select(IndiaState).where(IndiaState.lgd_code == norm_st_lgd))
        dist_obj = db.scalar(select(IndiaDistrict).where(IndiaDistrict.lgd_code == district_lgd_code.strip()))
        if st_obj is None or dist_obj is None or dist_obj.state_id != st_obj.id:
            raise ApiError(
                422,
                "DISTRICT_STATE_MISMATCH",
                "Selected district does not belong to the selected State/UT.",
            )
        if primary_jur is not None and primary_jur.state_id is not None and primary_jur.state_id != st_obj.id:
            raise ApiError(
                422,
                "AUTHORITY_STATE_MISMATCH",
                f"Selected authority '{primary_jur.name}' belongs to '{primary_jur.state}', not '{st_obj.name}'.",
            )

    eff_state_code = (state_code or "PB").strip().upper()
    eff_dist_code = (
        district_code or derive_district_code(primary_jur.district if primary_jur else None)
    ).strip().upper()
    eff_auth_code = (
        authority_code or (derive_authority_slug(primary_jur.name) if primary_jur else "unassigned")
    ).strip().lower()

    if auto_generate_ids or not employee_id:
        official_login_id, allocated_emp_id = allocate_official_ids(
            db,
            state_code=eff_state_code,
            district_code=eff_dist_code,
            authority_code=eff_auth_code,
        )
        final_emp_id = employee_id or allocated_emp_id
    else:
        official_login_id = None
        final_emp_id = employee_id

    if db.scalar(select(OfficialProfile).where(OfficialProfile.employee_id == final_emp_id)) is not None:
        raise ApiError(409, "EMPLOYEE_ID_TAKEN", "An official with this employee ID already exists.")

    raw_password = temporary_password or f"Cf!{secrets.token_urlsafe(10)}9"
    now = datetime.now(timezone.utc)

    default_dept = (
        "Campus Administration"
        if primary_jur is not None and primary_jur.authority_type == "institution"
        else ("Municipal Administration" if primary_jur is not None else "Unassigned Official")
    )
    dept_value = (department or "").strip() or default_dept
    resolved_institution_id = (
        _resolve_institution_id_for_jurisdiction(db, primary_id) if primary_id is not None else None
    )
    user = User(
        name=name,
        email=normalized_email,
        password_hash=hash_password(raw_password),
        role="official",
        approval_status="approved",
        official_department=dept_value,
        official_job_title=designation,
        applied_at=now,
        reviewed_at=now,
        reviewed_by_user_id=actor.id,
        review_note="Provisioned by Super Admin",
        email_verified=True,
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()

    profile = OfficialProfile(
        user_id=user.id,
        employee_id=final_emp_id,
        official_login_id=official_login_id,
        mobile_number=mobile_number,
        external_employee_id=external_employee_id,
        state_code=eff_state_code,
        district_code=eff_dist_code,
        designation=designation,
        department=department,
        primary_jurisdiction_id=primary_id,
        institution_id=resolved_institution_id,
        is_active=True,
        created_by_admin_id=actor.id,
    )
    db.add(profile)

    for jid in cleaned_jur_ids:
        db.add(
            OfficialJurisdictionAssignment(
                user_id=user.id,
                jurisdiction_id=jid,
                include_children=include_children,
                is_active=True,
                assigned_by_admin_id=actor.id,
            )
        )

    log_admin_action(
        db,
        actor=actor,
        action="official_created",
        target_type="official",
        target_id=user.id,
        details={
            "email": normalized_email,
            "official_login_id": official_login_id,
            "employee_id": final_emp_id,
            "external_employee_id": external_employee_id,
            "state_code": eff_state_code,
            "district_code": eff_dist_code,
            "designation": designation,
            "jurisdiction_ids": [str(j) for j in cleaned_jur_ids],
        },
    )
    db.commit()
    db.refresh(user)
    return serialize_official_account(db, user), raw_password


def set_official_assignments(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
    jurisdiction_ids: list[uuid.UUID],
    primary_jurisdiction_id: uuid.UUID | None,
    include_children: bool,
    expected_authority_type: str | None = None,
) -> dict:
    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")

    _validate_jurisdictions_exist(db, jurisdiction_ids)
    unique_ids = list(dict.fromkeys(jurisdiction_ids))
    primary_id = primary_jurisdiction_id or (unique_ids[0] if unique_ids else None)
    if primary_id is not None and primary_id not in unique_ids:
        unique_ids.insert(0, primary_id)
    if primary_id is not None:
        primary_jur = db.get(Jurisdiction, primary_id)
        if primary_jur is None or not primary_jur.is_active:
            raise ApiError(422, "JURISDICTION_INACTIVE", "Selected authority jurisdiction is inactive.")
        if expected_authority_type == "institution" and primary_jur.authority_type != "institution":
            raise ApiError(
                422,
                "AUTHORITY_TYPE_MISMATCH",
                f"Expected an Institution / Campus authority, but '{primary_jur.name}' is '{primary_jur.authority_type}'.",
            )
        if expected_authority_type == "municipal" and primary_jur.authority_type == "institution":
            raise ApiError(
                422,
                "AUTHORITY_TYPE_MISMATCH",
                f"Expected a Municipal authority, but '{primary_jur.name}' is an Institution / Campus authority.",
            )

    existing = list(
        db.scalars(
            select(OfficialJurisdictionAssignment).where(
                OfficialJurisdictionAssignment.user_id == user_id
            )
        ).all()
    )
    existing_by_jid = {row.jurisdiction_id: row for row in existing}

    for row in existing:
        if row.jurisdiction_id in unique_ids:
            row.is_active = True
            row.include_children = include_children
            row.assigned_by_admin_id = actor.id
        else:
            row.is_active = False

    for jid in unique_ids:
        if jid not in existing_by_jid:
            db.add(
                OfficialJurisdictionAssignment(
                    user_id=user_id,
                    jurisdiction_id=jid,
                    include_children=include_children,
                    is_active=True,
                    assigned_by_admin_id=actor.id,
                )
            )

    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user_id))
    if profile is not None:
        profile.primary_jurisdiction_id = primary_id
        profile.institution_id = _resolve_institution_id_for_jurisdiction(db, primary_id)

    log_admin_action(
        db,
        actor=actor,
        action="official_assigned",
        target_type="official",
        target_id=user_id,
        details={"jurisdiction_ids": [str(j) for j in unique_ids], "include_children": include_children},
    )
    db.commit()
    return serialize_official_account(db, user)


def transfer_official_assignment(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
    from_jurisdiction_id: uuid.UUID,
    to_jurisdiction_id: uuid.UUID,
    include_children: bool,
) -> dict:
    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")
    _validate_jurisdictions_exist(db, [from_jurisdiction_id, to_jurisdiction_id])

    old_assignment = db.scalar(
        select(OfficialJurisdictionAssignment).where(
            OfficialJurisdictionAssignment.user_id == user_id,
            OfficialJurisdictionAssignment.jurisdiction_id == from_jurisdiction_id,
        )
    )
    if old_assignment is not None:
        old_assignment.is_active = False

    new_assignment = db.scalar(
        select(OfficialJurisdictionAssignment).where(
            OfficialJurisdictionAssignment.user_id == user_id,
            OfficialJurisdictionAssignment.jurisdiction_id == to_jurisdiction_id,
        )
    )
    if new_assignment is not None:
        new_assignment.is_active = True
        new_assignment.include_children = include_children
        new_assignment.assigned_by_admin_id = actor.id
    else:
        db.add(
            OfficialJurisdictionAssignment(
                user_id=user_id,
                jurisdiction_id=to_jurisdiction_id,
                include_children=include_children,
                is_active=True,
                assigned_by_admin_id=actor.id,
            )
        )

    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user_id))
    if profile is not None and profile.primary_jurisdiction_id == from_jurisdiction_id:
        profile.primary_jurisdiction_id = to_jurisdiction_id
        profile.institution_id = _resolve_institution_id_for_jurisdiction(db, to_jurisdiction_id)

    log_admin_action(
        db,
        actor=actor,
        action="official_transferred",
        target_type="official",
        target_id=user_id,
        details={
            "from_jurisdiction_id": str(from_jurisdiction_id),
            "to_jurisdiction_id": str(to_jurisdiction_id),
        },
    )
    db.commit()
    return serialize_official_account(db, user)


def set_official_active_status(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
    is_active: bool,
    note: str | None = None,
) -> dict:
    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")

    user.is_active = is_active
    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user_id))
    if profile is not None:
        profile.is_active = is_active

    log_admin_action(
        db,
        actor=actor,
        action="official_activated" if is_active else "official_deactivated",
        target_type="official",
        target_id=user_id,
        details={"is_active": is_active, "note": note},
    )
    db.commit()
    return serialize_official_account(db, user)


def delete_official_account(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
) -> dict:
    """Permanently delete an official account while preserving all complaints, evidence, and audit history."""
    from sqlalchemy import text

    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")

    evidence_cnt = db.execute(
        text("SELECT count(*) FROM evidence WHERE uploaded_by_user_id = :uid"),
        {"uid": str(user_id)},
    ).scalar() or 0

    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user_id))
    details = {
        "email": user.email,
        "name": user.name,
        "employee_id": profile.employee_id if profile else None,
        "official_login_id": profile.official_login_id if profile else None,
        "reassigned_evidence_count": int(evidence_cnt),
    }

    # Preserve complaints, evidence, human review audits, and event history without cascading deletion
    db.execute(
        text("UPDATE report_events SET actor_user_id = NULL WHERE actor_user_id = :uid"),
        {"uid": str(user_id)},
    )
    if evidence_cnt > 0:
        db.execute(
            text("UPDATE evidence SET uploaded_by_user_id = :actor_id WHERE uploaded_by_user_id = :uid"),
            {"actor_id": str(actor.id), "uid": str(user_id)},
        )
    db.execute(
        text("UPDATE human_review_audits SET actor_user_id = :actor_id WHERE actor_user_id = :uid"),
        {"actor_id": str(actor.id), "uid": str(user_id)},
    )
    db.execute(
        text("UPDATE reports SET human_reviewer_id = NULL WHERE human_reviewer_id = :uid"),
        {"uid": str(user_id)},
    )
    db.execute(
        text("UPDATE reports SET approved_by_user_id = NULL WHERE approved_by_user_id = :uid"),
        {"uid": str(user_id)},
    )
    db.execute(
        text("UPDATE users SET reviewed_by_user_id = NULL WHERE reviewed_by_user_id = :uid"),
        {"uid": str(user_id)},
    )

    db.delete(user)
    log_admin_action(
        db,
        actor=actor,
        action="official_deleted",
        target_type="official",
        target_id=user_id,
        details=details,
    )
    db.commit()
    return {"deleted": True, "user_id": str(user_id), "email": details["email"]}


def reset_official_password(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
) -> str:
    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")

    temp_password = f"Cf!{secrets.token_urlsafe(10)}9"
    user.password_hash = hash_password(temp_password)
    user.must_change_password = True

    log_admin_action(
        db,
        actor=actor,
        action="official_password_reset",
        target_type="official",
        target_id=user_id,
        details={"email": user.email},
    )
    db.commit()
    return temp_password


def route_report_manually(
    db: Session,
    *,
    actor: User,
    report_id: uuid.UUID,
    jurisdiction_id: uuid.UUID,
    note: str | None = None,
) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise ApiError(404, "REPORT_NOT_FOUND", "Report not found.")
    jurisdiction = db.get(Jurisdiction, jurisdiction_id)
    if jurisdiction is None:
        raise ApiError(404, "JURISDICTION_NOT_FOUND", "Jurisdiction not found.")

    prev_jid = report.jurisdiction_id
    routing_note = note or f"Manually routed by Super Admin to {jurisdiction.name}."
    report.jurisdiction_id = jurisdiction.id
    report.routing_status = "MANUALLY_ASSIGNED"
    report.routing_notes = routing_note

    record_event(
        db,
        report,
        "jurisdiction_routed",
        routing_note,
        actor=actor,
        metadata={
            "previous_jurisdiction_id": str(prev_jid) if prev_jid else None,
            "jurisdiction_id": str(jurisdiction.id),
            "routing_status": "MANUALLY_ASSIGNED",
        },
    )
    log_admin_action(
        db,
        actor=actor,
        action="complaint_routed_by_admin",
        target_type="report",
        target_id=report.id,
        details={
            "previous_jurisdiction_id": str(prev_jid) if prev_jid else None,
            "jurisdiction_id": str(jurisdiction.id),
            "jurisdiction_code": jurisdiction.code,
            "note": note,
        },
    )
    db.commit()
    db.refresh(report)
    return report


def get_official_boundary_editor_state(db: Session, *, user_id: uuid.UUID) -> dict:
    """Return the assigned jurisdiction and current/latest boundary for an official (backend-derived)."""
    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")

    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user_id))
    if profile is None or profile.primary_jurisdiction_id is None:
        raise ApiError(
            422,
            "AUTHORITY_NOT_ASSIGNED",
            "No authority is assigned to this official yet. Assign an authority before editing its boundary.",
        )

    jurisdiction = db.get(Jurisdiction, profile.primary_jurisdiction_id)
    if jurisdiction is None:
        raise ApiError(404, "JURISDICTION_NOT_FOUND", "Assigned jurisdiction not found.")

    boundaries = list(
        db.scalars(
            select(JurisdictionBoundary)
            .where(JurisdictionBoundary.jurisdiction_id == jurisdiction.id)
            .order_by(JurisdictionBoundary.version.desc())
        ).all()
    )
    current = boundaries[0] if boundaries else None
    is_demo = (
        jurisdiction.code.startswith("DEMO-")
        or (current is not None and current.verification_status == "DEMO_ONLY")
    )

    return {
        "official_user_id": str(user.id),
        "official_email": user.email,
        "authority": {
            "id": str(jurisdiction.id),
            "name": jurisdiction.name,
            "code": jurisdiction.code,
            "authority_type": jurisdiction.authority_type,
            "is_demo": is_demo,
        },
        "current_boundary": (
            {
                "id": str(current.id),
                "version": current.version,
                "geometry_type": current.geometry_type,
                "verification_status": current.verification_status,
                "is_active": current.is_active,
                "is_official": current.is_official,
                "area_sq_km": current.area_sq_km,
                "perimeter_km": current.perimeter_km,
                "geojson": current.geojson,
                "created_at": current.created_at.isoformat() if current.created_at else None,
            }
            if current is not None
            else None
        ),
        "version_count": len(boundaries),
    }


def save_official_boundary(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
    raw_geojson: dict,
    source_crs: str = "EPSG:4326",
) -> JurisdictionBoundary:
    """Save a new boundary version for the official's backend-verified primary jurisdiction."""
    user = db.get(User, user_id)
    if user is None or user.role != "official":
        raise ApiError(404, "OFFICIAL_NOT_FOUND", "Official account not found.")

    profile = db.scalar(select(OfficialProfile).where(OfficialProfile.user_id == user_id))
    if profile is None or profile.primary_jurisdiction_id is None:
        raise ApiError(
            422,
            "AUTHORITY_NOT_ASSIGNED",
            "No authority is assigned to this official yet. Assign an authority before saving a boundary.",
        )

    boundary = create_manual_boundary(
        db,
        actor=actor,
        jurisdiction_id=profile.primary_jurisdiction_id,
        raw_geojson=raw_geojson,
        source="Interactive Official Boundary Editor",
        source_crs=source_crs,
        extra_audit_details={
            "official_user_id": str(user.id),
            "editor_source": "official_account_edit_boundary",
        },
        commit=False,
    )
    db.execute(
        update(JurisdictionBoundary)
        .where(
            JurisdictionBoundary.jurisdiction_id == profile.primary_jurisdiction_id,
            JurisdictionBoundary.id != boundary.id,
            JurisdictionBoundary.is_active.is_(True),
        )
        .values(is_active=False)
    )
    boundary.verification_status = "VERIFIED"
    boundary.is_active = True
    db.commit()
    db.refresh(boundary)
    return boundary
