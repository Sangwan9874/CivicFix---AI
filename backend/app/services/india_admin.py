"""Pan-India administrative hierarchy, bulk CSV/GeoJSON/Shapefile import, and coverage reporting."""

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models.india_admin import DataSource, IndiaDistrict, IndiaState
from app.models.jurisdiction import AUTHORITY_TYPES, Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.user import User
from app.services.admin_jurisdictions import log_admin_action, upload_jurisdiction_boundary
from app.services.geospatial import normalize_and_validate_geojson


def list_states_with_counts(db: Session, *, search: str | None = None) -> list[dict]:
    stmt = select(IndiaState)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(IndiaState.name.ilike(q) | IndiaState.lgd_code.ilike(q))
    states = list(db.scalars(stmt.order_by(IndiaState.state_type.asc(), IndiaState.name.asc())).all())

    district_counts = {
        state_id: count
        for state_id, count in db.execute(
            select(IndiaDistrict.state_id, func.count(IndiaDistrict.id)).group_by(IndiaDistrict.state_id)
        ).all()
    }
    authority_counts = {
        state_id: count
        for state_id, count in db.execute(
            select(Jurisdiction.state_id, func.count(Jurisdiction.id))
            .where(Jurisdiction.state_id.is_not(None))
            .group_by(Jurisdiction.state_id)
        ).all()
    }
    verified_counts = {
        state_id: count
        for state_id, count in db.execute(
            select(Jurisdiction.state_id, func.count(func.distinct(Jurisdiction.id)))
            .join(JurisdictionBoundary, JurisdictionBoundary.jurisdiction_id == Jurisdiction.id)
            .where(
                Jurisdiction.state_id.is_not(None),
                Jurisdiction.is_active.is_(True),
                JurisdictionBoundary.is_active.is_(True),
                JurisdictionBoundary.verification_status == "VERIFIED",
            )
            .group_by(Jurisdiction.state_id)
        ).all()
    }

    return [
        {
            "id": s.id,
            "name": s.name,
            "state_type": s.state_type,
            "lgd_code": s.lgd_code,
            "iso_code": s.iso_code,
            "is_active": s.is_active,
            "district_count": int(district_counts.get(s.id, 0)),
            "authority_count": int(authority_counts.get(s.id, 0)),
            "verified_authority_count": int(verified_counts.get(s.id, 0)),
        }
        for s in states
    ]


def create_district(
    db: Session,
    *,
    actor: User,
    state_id: uuid.UUID,
    name: str,
    lgd_code: str | None = None,
    sub_district_or_tehsil: str | None = None,
    source_name: str | None = None,
) -> IndiaDistrict:
    state = db.get(IndiaState, state_id)
    if state is None:
        raise ApiError(404, "STATE_NOT_FOUND", "State or Union Territory not found.")

    dup = db.scalar(
        select(IndiaDistrict).where(
            IndiaDistrict.state_id == state_id,
            func.lower(IndiaDistrict.name) == name.strip().lower(),
        )
    )
    if dup is not None:
        raise ApiError(409, "DISTRICT_EXISTS", f"District '{name}' already exists in {state.name}.")

    if lgd_code:
        dup_lgd = db.scalar(select(IndiaDistrict).where(IndiaDistrict.lgd_code == lgd_code.strip()))
        if dup_lgd is not None:
            raise ApiError(409, "DUPLICATE_LGD_CODE", f"District LGD code '{lgd_code}' already exists.")

    district = IndiaDistrict(
        state_id=state_id,
        name=name.strip(),
        lgd_code=lgd_code.strip() if lgd_code else None,
        sub_district_or_tehsil=sub_district_or_tehsil.strip() if sub_district_or_tehsil else None,
        source_name=source_name.strip() if source_name else None,
        is_active=True,
    )
    db.add(district)
    db.flush()
    log_admin_action(
        db,
        actor=actor,
        action="district_created",
        target_type="district",
        target_id=district.id,
        details={"state": state.name, "name": district.name, "lgd_code": district.lgd_code},
    )
    db.commit()
    db.refresh(district)
    return district


def bulk_import_administrative_csv(
    db: Session,
    *,
    actor: User,
    csv_text: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate and import Districts + Local Authorities from CSV metadata."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ApiError(422, "INVALID_CSV", "CSV file is empty or missing header row.")

    required_cols = {"state", "district", "authority_name", "authority_type", "code"}
    normalized_fields = {f.strip().lower() for f in reader.fieldnames if f}
    missing_cols = required_cols - normalized_fields
    if missing_cols:
        raise ApiError(
            422,
            "INVALID_CSV_HEADERS",
            f"Missing required CSV columns: {', '.join(sorted(missing_cols))}",
        )

    states_by_name = {s.name.lower(): s for s in db.scalars(select(IndiaState)).all()}
    existing_codes = {c.lower() for c in db.scalars(select(Jurisdiction.code)).all()}
    existing_lgds = {
        c.lower() for c in db.scalars(select(Jurisdiction.lgd_code)).all() if c
    }

    imported = 0
    skipped = 0
    duplicates = 0
    failed = 0
    errors: list[dict[str, Any]] = []
    preview_rows: list[dict[str, Any]] = []

    savepoint = db.begin_nested()
    try:
        for idx, raw_row in enumerate(reader, start=2):
            row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
            state_name = row.get("state", "")
            district_name = row.get("district", "")
            auth_name = row.get("authority_name", "")
            auth_type = row.get("authority_type", "").lower()
            code = row.get("code", "")
            lgd_code = row.get("lgd_code") or None
            sub_district = row.get("sub_district") or None
            city = row.get("city") or district_name
            ward_or_zone = row.get("ward_or_zone") or None

            if not (state_name and district_name and auth_name and code):
                failed += 1
                errors.append({"row": idx, "code": code, "error": "Missing required fields."})
                continue

            if auth_type not in AUTHORITY_TYPES:
                failed += 1
                errors.append({"row": idx, "code": code, "error": f"Invalid authority_type '{auth_type}'."})
                continue

            state_obj = states_by_name.get(state_name.lower())
            if state_obj is None:
                failed += 1
                errors.append({"row": idx, "code": code, "error": f"Unknown Indian State/UT '{state_name}'."})
                continue

            if code.lower() in existing_codes or (lgd_code and lgd_code.lower() in existing_lgds):
                duplicates += 1
                skipped += 1
                errors.append({"row": idx, "code": code, "error": "Duplicate authority code or LGD code."})
                continue

            district_obj = db.scalar(
                select(IndiaDistrict).where(
                    IndiaDistrict.state_id == state_obj.id,
                    func.lower(IndiaDistrict.name) == district_name.lower(),
                )
            )
            if district_obj is None:
                district_obj = IndiaDistrict(
                    state_id=state_obj.id,
                    name=district_name,
                    sub_district_or_tehsil=sub_district,
                    source_name=row.get("source_name") or "Bulk CSV Import",
                    is_active=True,
                )
                db.add(district_obj)
                db.flush()

            jur = Jurisdiction(
                name=auth_name,
                code=code,
                lgd_code=lgd_code,
                authority_type=auth_type,
                state_id=state_obj.id,
                district_id=district_obj.id,
                state=state_obj.name,
                district=district_obj.name,
                sub_district=sub_district,
                city=city,
                ward_or_zone=ward_or_zone,
                is_active=True,
            )
            db.add(jur)
            existing_codes.add(code.lower())
            if lgd_code:
                existing_lgds.add(lgd_code.lower())
            imported += 1
            if len(preview_rows) < 25:
                preview_rows.append(
                    {
                        "state": state_obj.name,
                        "district": district_obj.name,
                        "authority_name": auth_name,
                        "authority_type": auth_type,
                        "code": code,
                        "lgd_code": lgd_code,
                    }
                )

        if dry_run:
            savepoint.rollback()
        else:
            db.flush()
            log_admin_action(
                db,
                actor=actor,
                action="bulk_admin_csv_imported",
                target_type="jurisdiction",
                target_id="bulk",
                details={"imported": imported, "duplicates": duplicates, "failed": failed},
            )
            db.commit()
    except Exception:
        savepoint.rollback()
        raise

    return {
        "dry_run": dry_run,
        "imported": imported,
        "skipped": skipped,
        "duplicates": duplicates,
        "failed": failed,
        "errors": errors,
        "preview": preview_rows,
    }


def bulk_import_boundaries(
    db: Session,
    *,
    actor: User,
    features: list[dict[str, Any]],
    source_crs: str = "EPSG:4326",
    source: str | None = None,
    source_id: uuid.UUID | None = None,
    source_url: str | None = None,
    license_terms: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate and import GeoJSON/Shapefile features as PENDING boundaries."""
    imported = 0
    skipped = 0
    duplicates = 0
    failed = 0
    errors: list[dict[str, Any]] = []
    preview: list[dict[str, Any]] = []

    savepoint = db.begin_nested()
    try:
        for idx, feat in enumerate(features, start=1):
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or feat
            lgd_code = str(props.get("lgd_code") or props.get("LGD_CODE") or "").strip()
            code = str(props.get("code") or props.get("CODE") or props.get("jurisdiction_code") or "").strip()

            jur = None
            if lgd_code:
                jur = db.scalar(select(Jurisdiction).where(Jurisdiction.lgd_code == lgd_code))
            if jur is None and code:
                jur = db.scalar(select(Jurisdiction).where(func.lower(Jurisdiction.code) == code.lower()))
            if jur is None:
                failed += 1
                errors.append(
                    {
                        "feature_index": idx,
                        "identifier": lgd_code or code or "(missing)",
                        "error": "No matching local authority found for lgd_code or code.",
                    }
                )
                continue

            try:
                normalized_geom, bbox = normalize_and_validate_geojson(geom, source_crs=source_crs)
            except ApiError as exc:
                failed += 1
                errors.append({"feature_index": idx, "identifier": jur.code, "error": exc.message})
                continue

            if not dry_run:
                upload_jurisdiction_boundary(
                    db,
                    actor=actor,
                    jurisdiction_id=jur.id,
                    raw_geojson=normalized_geom,
                    source=source,
                    source_crs="EPSG:4326",
                    source_id=source_id,
                    source_url=source_url,
                    license_terms=license_terms,
                    commit=False,
                )
            imported += 1
            if len(preview) < 25:
                preview.append(
                    {
                        "jurisdiction_code": jur.code,
                        "jurisdiction_name": jur.name,
                        "bbox": bbox,
                        "verification_status": "PENDING",
                    }
                )

        if dry_run:
            savepoint.rollback()
        else:
            log_admin_action(
                db,
                actor=actor,
                action="bulk_boundaries_imported",
                target_type="boundary",
                target_id="bulk",
                details={"imported": imported, "failed": failed, "source": source},
            )
            db.commit()
    except Exception:
        savepoint.rollback()
        raise

    return {
        "dry_run": dry_run,
        "imported": imported,
        "skipped": skipped,
        "duplicates": duplicates,
        "failed": failed,
        "errors": errors,
        "preview": preview,
    }


def get_pan_india_coverage_report(db: Session) -> dict[str, Any]:
    """Compute real Pan-India administrative & verified boundary coverage from DB."""
    total_states = db.scalar(select(func.count()).select_from(IndiaState)) or 0
    total_districts = db.scalar(select(func.count()).select_from(IndiaDistrict)) or 0
    total_authorities = (
        db.scalar(select(func.count()).select_from(Jurisdiction).where(Jurisdiction.is_active.is_(True)))
        or 0
    )

    verified_authority_ids = set(
        db.scalars(
            select(func.distinct(JurisdictionBoundary.jurisdiction_id))
            .join(Jurisdiction, Jurisdiction.id == JurisdictionBoundary.jurisdiction_id)
            .where(
                Jurisdiction.is_active.is_(True),
                JurisdictionBoundary.is_active.is_(True),
                JurisdictionBoundary.verification_status == "VERIFIED",
            )
        ).all()
    )
    pending_boundary_count = (
        db.scalar(
            select(func.count())
            .select_from(JurisdictionBoundary)
            .where(JurisdictionBoundary.verification_status.in_(("PENDING", "NEEDS_REVIEW")))
        )
        or 0
    )
    any_boundary_authority_ids = set(
        db.scalars(select(func.distinct(JurisdictionBoundary.jurisdiction_id))).all()
    )

    verified_count = len(verified_authority_ids)
    missing_boundaries = max(0, total_authorities - len(any_boundary_authority_ids))
    coverage_pct = round((verified_count / total_authorities) * 100.0, 2) if total_authorities > 0 else 0.0

    states = list_states_with_counts(db)
    states_with_verified = sum(1 for s in states if s["verified_authority_count"] > 0)

    return {
        "total_states": total_states,
        "states_with_verified_boundaries": states_with_verified,
        "total_districts": total_districts,
        "total_authorities": total_authorities,
        "authorities_with_verified_boundaries": verified_count,
        "authorities_missing_boundaries": missing_boundaries,
        "pending_boundary_verifications": pending_boundary_count,
        "coverage_percentage": coverage_pct,
        "coverage_denominator_note": (
            "Coverage percentage = (Active Local Authorities with at least one VERIFIED & ACTIVE boundary) "
            "/ (Total Active Local Authorities configured in database). "
            "States/Districts without uploaded local-authority boundaries are not counted as covered."
        ),
        "by_state": states,
    }
