"""Demo-only boundary & five-authority seed service (guarded by DEMO_BOUNDARIES_ENABLED)."""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import app_env, demo_boundaries_enabled
from app.models.india_admin import IndiaDistrict, IndiaState
from app.models.institution import Institution
from app.models.jurisdiction import Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.official_profile import OfficialJurisdictionAssignment, OfficialProfile
from app.models.user import User
from app.security import hash_password
from app.services.geospatial import (
    build_boundary_validation_report,
    normalize_and_validate_geojson,
    simplify_geojson_for_display,
)
from app.services.india_seed import ensure_india_reference_data


def _box_polygon(min_lng: float, min_lat: float, max_lng: float, max_lat: float) -> dict[str, Any]:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lng, min_lat],
                [max_lng, min_lat],
                [max_lng, max_lat],
                [min_lng, max_lat],
                [min_lng, min_lat],
            ]
        ],
    }


# Non-overlapping DEMO-ONLY bounding polygons for the 4 municipalities + Chitkara Campus
DEMO_MUNICIPALITIES: tuple[dict[str, Any], ...] = (
    {
        "name": "Banur Municipal Council (DEMO)",
        "code": "DEMO-PB-BANUR-248404",
        "lgd_code": "248404",
        "authority_type": "municipal_council",
        "state_lgd": "03",
        "district_lgd": "608",
        "district_name": "S.A.S Nagar",
        "city": "Banur",
        "bbox": (76.695, 30.535, 76.745, 30.575),
        "source": "SYNTHETIC_DEMO_BANUR (Non-Official Approximate Polygon)",
    },
    {
        "name": "Rajpura Municipal Council (DEMO)",
        "code": "DEMO-PB-RAJPURA-248403",
        "lgd_code": "248403",
        "authority_type": "municipal_council",
        "state_lgd": "03",
        "district_lgd": "41",
        "district_name": "Patiala",
        "city": "Rajpura",
        "bbox": (76.565, 30.455, 76.625, 30.505),
        "source": "SYNTHETIC_DEMO_RAJPURA (Non-Official Approximate Polygon)",
    },
    {
        "name": "S.A.S.Nagar - Mohali Municipal Corporation (DEMO)",
        "code": "DEMO-PB-MOHALI-248325",
        "lgd_code": "248325",
        "authority_type": "municipal_corporation",
        "state_lgd": "03",
        "district_lgd": "608",
        "district_name": "S.A.S Nagar",
        "city": "Mohali",
        "bbox": (76.670, 30.655, 76.745, 30.725),
        "source": "SYNTHETIC_DEMO_MOHALI (Non-Official Approximate Polygon)",
    },
    {
        "name": "Chandigarh Municipal Corporation (DEMO)",
        "code": "DEMO-CH-CHD-276386",
        "lgd_code": "276386",
        "authority_type": "municipal_corporation",
        "state_lgd": "04",
        "district_lgd": "44",
        "district_name": "Chandigarh",
        "city": "Chandigarh",
        "bbox": (76.750, 30.690, 76.845, 30.785),
        "source": "SYNTHETIC_DEMO_CHANDIGARH (DataMeet Reference / Demo Tagged)",
    },
)

CHITKARA_DEMO_CAMPUS = {
    "institution_code": "CHITKARA_UNIVERSITY",
    "institution_name": "Chitkara University, Punjab (DEMO Campus)",
    "institution_type": "university",
    "jurisdiction_code": "DEMO-INST-CHITKARA",
    "state_lgd": "03",
    "district_lgd": "41",
    "district_name": "Patiala",
    "city": "Rajpura (Jansla)",
    # Centered around Chitkara University NH7 Jansla (30.5157, 76.6592), ~0.64 sq km campus box
    "bbox": (76.654, 30.512, 76.664, 30.519),
    "source": "SYNTHETIC_DEMO_CHITKARA_CAMPUS (Non-Official Approximate Campus Polygon)",
}


def seed_demo_boundaries_and_authorities(
    db: Session,
    *,
    actor: User | None = None,
) -> dict[str, Any]:
    """Create DEMO_ONLY boundaries and 5 authority accounts (never runs in production)."""
    if app_env() == "production" or not demo_boundaries_enabled():
        raise RuntimeError(
            "Demo boundary seeding is disabled. Set DEMO_BOUNDARIES_ENABLED=true in non-production environments only."
        )

    ensure_india_reference_data(db)
    states_by_lgd = {s.lgd_code: s for s in db.scalars(select(IndiaState)).all() if s.lgd_code}

    def _ensure_district(state: IndiaState, dlgd: str, dname: str) -> IndiaDistrict:
        d = db.scalar(select(IndiaDistrict).where(IndiaDistrict.lgd_code == dlgd))
        if d is None:
            d = IndiaDistrict(state_id=state.id, name=dname, lgd_code=dlgd, source_name="DEMO_SEED")
            db.add(d)
            db.flush()
        return d

    def _upsert_demo_boundary(jur: Jurisdiction, raw_geo: dict[str, Any], source: str) -> JurisdictionBoundary:
        existing_demo = db.scalar(
            select(JurisdictionBoundary).where(
                JurisdictionBoundary.jurisdiction_id == jur.id,
                JurisdictionBoundary.verification_status == "DEMO_ONLY",
            )
        )
        if existing_demo is not None:
            existing_demo.is_active = True
            return existing_demo

        norm, bbox = normalize_and_validate_geojson(raw_geo, source_crs="EPSG:4326")
        report = build_boundary_validation_report(norm, bbox, source_crs="EPSG:4326")
        report["is_approximate_demo"] = True
        simplified = simplify_geojson_for_display(norm)
        b = JurisdictionBoundary(
            jurisdiction_id=jur.id,
            version=1,
            geojson=norm,
            geometry_type=norm.get("type"),
            validation_report=report,
            simplified_geojson=simplified,
            min_lat=bbox[0],
            max_lat=bbox[1],
            min_lng=bbox[2],
            max_lng=bbox[3],
            source=source,
            source_type="SYNTHETIC_DEMO",
            source_crs="EPSG:4326",
            license_terms="SYNTHETIC_DEMO_ONLY",
            verification_status="DEMO_ONLY",
            geometry_valid=True,
            is_official=False,
            is_active=True,
            uploaded_by_user_id=actor.id if actor else None,
        )
        db.add(b)
        db.flush()
        return b

    created_authorities: list[dict[str, Any]] = []
    jurisdictions_by_key: dict[str, Jurisdiction] = {}

    for item in DEMO_MUNICIPALITIES:
        st = states_by_lgd[item["state_lgd"]]
        dist = _ensure_district(st, item["district_lgd"], item["district_name"])
        jur = db.scalar(select(Jurisdiction).where(Jurisdiction.lgd_code == item["lgd_code"]))
        if jur is None:
            jur = Jurisdiction(
                name=item["name"],
                code=item["code"],
                lgd_code=item["lgd_code"],
                authority_type=item["authority_type"],
                state_id=st.id,
                district_id=dist.id,
                state=st.name,
                district=dist.name,
                city=item["city"],
                hierarchy_level=1,
                is_active=True,
            )
            db.add(jur)
            db.flush()

        # Use DataMeet Chandigarh polygon when available in test fixtures, tagged DEMO_ONLY
        raw_geo = _box_polygon(*item["bbox"])
        if item["lgd_code"] == "276386":
            fixture = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "chandigarh_datameet.geojson"
            if fixture.exists():
                raw_geo = json.loads(fixture.read_text(encoding="utf-8"))

        b = _upsert_demo_boundary(jur, raw_geo, item["source"])
        jurisdictions_by_key[item["lgd_code"]] = jur
        created_authorities.append(
            {
                "name": jur.name,
                "lgd_code": jur.lgd_code,
                "authority_type": jur.authority_type,
                "area_sq_km_approx": b.area_sq_km,
                "verification_status": b.verification_status,
                "is_official": b.is_official,
            }
        )

    # Chitkara University Institution + Campus Demo Polygon
    st_pb = states_by_lgd[CHITKARA_DEMO_CAMPUS["state_lgd"]]
    dist_pt = _ensure_district(st_pb, CHITKARA_DEMO_CAMPUS["district_lgd"], CHITKARA_DEMO_CAMPUS["district_name"])
    inst = db.scalar(select(Institution).where(Institution.code == CHITKARA_DEMO_CAMPUS["institution_code"]))
    if inst is None:
        inst_jur = Jurisdiction(
            name=CHITKARA_DEMO_CAMPUS["institution_name"],
            code=CHITKARA_DEMO_CAMPUS["jurisdiction_code"],
            lgd_code=None,  # Institutions never get a municipal LGD code
            authority_type="institution",
            state_id=st_pb.id,
            district_id=dist_pt.id,
            state=st_pb.name,
            district=dist_pt.name,
            city=CHITKARA_DEMO_CAMPUS["city"],
            hierarchy_level=10,
            is_active=True,
        )
        db.add(inst_jur)
        db.flush()
        inst = Institution(
            name=CHITKARA_DEMO_CAMPUS["institution_name"],
            code=CHITKARA_DEMO_CAMPUS["institution_code"],
            institution_type=CHITKARA_DEMO_CAMPUS["institution_type"],
            jurisdiction_id=inst_jur.id,
            status="active",
        )
        db.add(inst)
        db.flush()
    else:
        inst_jur = db.get(Jurisdiction, inst.jurisdiction_id)
        assert inst_jur is not None

    inst_b = _upsert_demo_boundary(
        inst_jur,
        _box_polygon(*CHITKARA_DEMO_CAMPUS["bbox"]),
        CHITKARA_DEMO_CAMPUS["source"],
    )
    inst.campus_boundary_id = inst_b.id
    jurisdictions_by_key["CHITKARA_UNIVERSITY"] = inst_jur
    created_authorities.append(
        {
            "name": inst.name,
            "institution_code": inst.code,
            "authority_type": "institution",
            "area_sq_km_approx": inst_b.area_sq_km,
            "verification_status": inst_b.verification_status,
            "is_official": inst_b.is_official,
        }
    )

    # Create 5 official/university accounts with random temporary passwords (force change on first login)
    account_specs = [
        ("Banur MC Official (Demo)", "banur.demo@civicfix.local", "DEMO-EMP-BNR", "Executive Officer", jurisdictions_by_key["248404"], None),
        ("Rajpura MC Official (Demo)", "rajpura.demo@civicfix.local", "DEMO-EMP-RJP", "Executive Officer", jurisdictions_by_key["248403"], None),
        ("Mohali MC Official (Demo)", "mohali.demo@civicfix.local", "DEMO-EMP-MHL", "Municipal Commissioner", jurisdictions_by_key["248325"], None),
        ("Chandigarh MC Official (Demo)", "chandigarh.demo@civicfix.local", "DEMO-EMP-CHD", "Municipal Commissioner", jurisdictions_by_key["276386"], None),
        ("Chitkara University Admin (Demo)", "chitkara.admin.demo@civicfix.local", "DEMO-EMP-CHIT", "Campus Grievance Officer", inst_jur, inst.id),
    ]

    credentials: list[dict[str, Any]] = []
    for name, email, emp_id, desig, jur, inst_id in account_specs:
        user = db.scalar(select(User).where(User.email == email))
        temp_pw: str | None = None
        if user is None:
            temp_pw = secrets.token_urlsafe(12)
            user = User(
                name=name,
                email=email,
                password_hash=hash_password(temp_pw),
                role="official",
                approval_status="approved",
                email_verified=True,
                is_active=True,
                must_change_password=True,
            )
            db.add(user)
            db.flush()
            db.add(
                OfficialProfile(
                    user_id=user.id,
                    employee_id=emp_id,
                    designation=desig,
                    primary_jurisdiction_id=jur.id,
                    institution_id=inst_id,
                    is_active=True,
                    created_by_admin_id=actor.id if actor else None,
                )
            )
            db.add(
                OfficialJurisdictionAssignment(
                    user_id=user.id,
                    jurisdiction_id=jur.id,
                    include_children=False,
                    is_active=True,
                    assigned_by_admin_id=actor.id if actor else None,
                )
            )
        credentials.append(
            {
                "name": name,
                "email": email,
                "employee_id": emp_id,
                "jurisdiction_id": str(jur.id),
                "institution_id": str(inst_id) if inst_id else None,
                "temporary_password": temp_pw,  # None if account already existed
                "must_change_password": user.must_change_password,
            }
        )

    db.commit()
    return {"authorities": created_authorities, "accounts": credentials}
