"""Idempotent reference data for all 28 Indian States, 8 Union Territories, and GIS Data Sources."""

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.india_admin import DataSource, IndiaDistrict, IndiaState
from app.services.official_provisioning import derive_district_code

# Official 28 States & 8 Union Territories of India with LGD State Codes & ISO 3166-2:IN codes.
INDIA_STATES_AND_UTS: list[tuple[str, str, str, str]] = [
    ("Andhra Pradesh", "state", "28", "IN-AP"),
    ("Arunachal Pradesh", "state", "12", "IN-AR"),
    ("Assam", "state", "18", "IN-AS"),
    ("Bihar", "state", "10", "IN-BR"),
    ("Chhattisgarh", "state", "22", "IN-CG"),
    ("Goa", "state", "30", "IN-GA"),
    ("Gujarat", "state", "24", "IN-GJ"),
    ("Haryana", "state", "06", "IN-HR"),
    ("Himachal Pradesh", "state", "02", "IN-HP"),
    ("Jharkhand", "state", "20", "IN-JH"),
    ("Karnataka", "state", "29", "IN-KA"),
    ("Kerala", "state", "32", "IN-KL"),
    ("Madhya Pradesh", "state", "23", "IN-MP"),
    ("Maharashtra", "state", "27", "IN-MH"),
    ("Manipur", "state", "14", "IN-MN"),
    ("Meghalaya", "state", "17", "IN-ML"),
    ("Mizoram", "state", "15", "IN-MZ"),
    ("Nagaland", "state", "13", "IN-NL"),
    ("Odisha", "state", "21", "IN-OD"),
    ("Punjab", "state", "03", "IN-PB"),
    ("Rajasthan", "state", "08", "IN-RJ"),
    ("Sikkim", "state", "11", "IN-SK"),
    ("Tamil Nadu", "state", "33", "IN-TN"),
    ("Telangana", "state", "36", "IN-TS"),
    ("Tripura", "state", "16", "IN-TR"),
    ("Uttar Pradesh", "state", "09", "IN-UP"),
    ("Uttarakhand", "state", "05", "IN-UK"),
    ("West Bengal", "state", "19", "IN-WB"),
    # 8 Union Territories
    ("Andaman and Nicobar Islands", "union_territory", "35", "IN-AN"),
    ("Chandigarh", "union_territory", "04", "IN-CH"),
    ("Dadra and Nagar Haveli and Daman and Diu", "union_territory", "38", "IN-DH"),
    ("Delhi", "union_territory", "07", "IN-DL"),
    ("Jammu and Kashmir", "union_territory", "01", "IN-JK"),
    ("Ladakh", "union_territory", "37", "IN-LA"),
    ("Lakshadweep", "union_territory", "31", "IN-LD"),
    ("Puducherry", "union_territory", "34", "IN-PY"),
]

AUTHORITATIVE_DATA_SOURCES: list[dict] = [
    {
        "name": "Local Government Directory (LGD)",
        "source_type": "official_government",
        "url": "https://lgdirectory.gov.in/",
        "license_terms": "Government of India Open Data / Official LGD Registry",
        "coverage_notes": "Authoritative codes and hierarchy for States, Districts, Sub-Districts, Urban Local Bodies, and Panchayats.",
        "requires_manual_verification": True,
    },
    {
        "name": "Survey of India",
        "source_type": "official_government",
        "url": "https://surveyofindia.gov.in/",
        "license_terms": "Survey of India Geospatial Policy & Official Boundary Terms",
        "coverage_notes": "Official national administrative boundaries (State/District); municipal boundaries vary by state.",
        "requires_manual_verification": True,
    },
    {
        "name": "Bharat Maps",
        "source_type": "official_government",
        "url": "https://bharatmaps.gov.in/",
        "license_terms": "NIC / Government of India Geospatial Portal Terms",
        "coverage_notes": "National GIS layers; requires portal export/verification before municipal routing use.",
        "requires_manual_verification": True,
    },
    {
        "name": "DataMeet Municipal Spatial Data",
        "source_type": "third_party",
        "url": "https://github.com/datameet/Municipal_Spatial_Data",
        "license_terms": "Open Data / Community-contributed (CC-BY / ODbL; verify per city)",
        "coverage_notes": "Partial city coverage (select municipal corporations/wards). Never auto-activate without verification.",
        "requires_manual_verification": True,
    },
    {
        "name": "State GIS & Municipal Corporation Portal",
        "source_type": "state_gis",
        "url": "https://lgdirectory.gov.in/",
        "license_terms": "Respective State Urban Development / Municipal Corporation Terms",
        "coverage_notes": "Official ward/zone/city GeoJSON or Shapefile published by state or ULB portals.",
        "requires_manual_verification": True,
    },
]


def ensure_india_reference_data(db: Session) -> dict[str, int]:
    """Idempotently populate the 28 States, 8 Union Territories, and Data Source Registry."""
    existing_states = {
        s.name.lower(): s for s in db.scalars(select(IndiaState)).all()
    }
    states_added = 0
    for name, state_type, lgd_code, iso_code in INDIA_STATES_AND_UTS:
        if name.lower() not in existing_states:
            db.add(
                IndiaState(
                    name=name,
                    state_type=state_type,
                    lgd_code=lgd_code,
                    iso_code=iso_code,
                    source_name="Local Government Directory (LGD)",
                    is_active=True,
                )
            )
            states_added += 1

    existing_sources = {
        ds.name.lower(): ds for ds in db.scalars(select(DataSource)).all()
    }
    sources_added = 0
    for src in AUTHORITATIVE_DATA_SOURCES:
        if src["name"].lower() not in existing_sources:
            db.add(DataSource(**src))
            sources_added += 1

    if states_added or sources_added:
        db.commit()

    return {
        "states_added": states_added,
        "sources_added": sources_added,
        "total_states": db.scalar(select(func.count()).select_from(IndiaState)) or 0,
        "total_sources": db.scalar(select(func.count()).select_from(DataSource)) or 0,
    }


def ensure_lgd_districts_loaded(db: Session, *, force: bool = False) -> dict[str, int]:
    """Idempotently load official LGD districts for all 28 States and 8 UTs."""
    ensure_india_reference_data(db)
    existing_count = db.scalar(select(func.count()).select_from(IndiaDistrict)) or 0
    if existing_count >= 790 and not force:
        return {"districts_added": 0, "total_districts": existing_count}

    data_path = Path(__file__).resolve().parents[1] / "data" / "lgd_districts.json"
    if not data_path.exists():
        return {"districts_added": 0, "total_districts": existing_count}

    payload = json.loads(data_path.read_text(encoding="utf-8"))
    source_label = f"{payload.get('source', 'Official LGD')} (v{payload.get('dataset_version', '2026-12-07')})"

    all_states = list(db.scalars(select(IndiaState)).all())
    states_by_lgd = {s.lgd_code: s for s in all_states if s.lgd_code}
    states_by_name = {s.name.strip().lower(): s for s in all_states if s.name}
    existing_by_lgd = {d.lgd_code: d for d in db.scalars(select(IndiaDistrict)).all() if d.lgd_code}
    existing_by_state_name = {
        (d.state_id, d.name.strip().lower()): d for d in db.scalars(select(IndiaDistrict)).all()
    }

    added = 0
    for rec in payload.get("districts", []):
        raw_sc = str(rec.get("state_code", "")).strip()
        st = states_by_lgd.get(raw_sc.zfill(2)) if raw_sc else None
        if st is None:
            st = states_by_name.get(str(rec.get("state_name", "")).strip().lower())
        if st is None:
            continue
        dc = str(rec.get("district_code", "")).strip()
        dn = str(rec.get("district_name", "")).strip()
        if not dc or not dn:
            continue
        if dc in existing_by_lgd:
            continue
        by_sn = existing_by_state_name.get((st.id, dn.lower()))
        if by_sn is not None:
            if not by_sn.lgd_code:
                by_sn.lgd_code = dc
                existing_by_lgd[dc] = by_sn
            continue
        d_obj = IndiaDistrict(
            state_id=st.id,
            name=dn,
            lgd_code=dc,
            short_code=derive_district_code(dn),
            source_name=source_label,
            is_active=True,
        )
        db.add(d_obj)
        existing_by_lgd[dc] = d_obj
        existing_by_state_name[(st.id, dn.lower())] = d_obj
        added += 1

    if added:
        imported_at = datetime.now(timezone.utc).isoformat()
        lgd_src = db.scalar(
            select(DataSource).where(DataSource.name == "Local Government Directory (LGD)")
        )
        total = db.scalar(select(func.count()).select_from(IndiaDistrict)) or 0
        if lgd_src is not None:
            lgd_src.coverage_notes = (
                f"36 States/UTs (28 States, 8 UTs), {total} Districts · "
                f"Dataset v{payload.get('dataset_version', '2026-12-07')} · Imported {imported_at}"
            )
        db.commit()

    total = db.scalar(select(func.count()).select_from(IndiaDistrict)) or 0
    return {
        "districts_added": added,
        "total_districts": total,
        "dataset_version": payload.get("dataset_version", "2026-12-07"),
        "source": payload.get("source", "Official LGD"),
    }
