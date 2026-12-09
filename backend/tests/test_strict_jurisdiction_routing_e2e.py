"""End-to-end tests for mandatory GPS jurisdiction routing & unmapped complaint blocking (TEST A - TEST L)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.models.admin_audit_log import AdminAuditLog
from app.models.institution import Institution
from app.models.jurisdiction import Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.report import Report
from app.models.user import User
from app.security import create_access_token, hash_password


def _box_geojson(min_lng: float, min_lat: float, max_lng: float, max_lat: float) -> dict:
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


def _seed_authority(
    db,
    *,
    name: str,
    code: str,
    authority_type: str,
    bbox: tuple[float, float, float, float],
    verification_status: str = "VERIFIED",
    is_active_jur: bool = True,
    is_active_boundary: bool = True,
    hierarchy_level: int = 1,
    priority: int = 10,
) -> tuple[Jurisdiction, JurisdictionBoundary, Institution | None, User, dict[str, str]]:
    jur = Jurisdiction(
        name=name,
        code=code,
        authority_type=authority_type,
        state="Punjab" if authority_type != "municipal_corporation" or "Mohali" in name else "Chandigarh",
        district="Patiala" if "Chitkara" in name or "Rajpura" in name else "SAS Nagar",
        city=name.split()[0],
        hierarchy_level=hierarchy_level,
        priority=priority,
        color_hex="#059669",
        is_active=is_active_jur,
    )
    db.add(jur)
    db.flush()

    min_lng, min_lat, max_lng, max_lat = bbox
    boundary = JurisdictionBoundary(
        jurisdiction_id=jur.id,
        version=1,
        geojson=_box_geojson(min_lng, min_lat, max_lng, max_lat),
        geometry_type="Polygon",
        min_lat=min_lat,
        max_lat=max_lat,
        min_lng=min_lng,
        max_lng=max_lng,
        source="Strict E2E Test",
        source_type="OFFICIAL_SURVEY",
        source_crs="EPSG:4326",
        license_terms="Internal",
        verification_status=verification_status,
        geometry_valid=True,
        is_official=verification_status == "VERIFIED",
        is_active=is_active_boundary,
    )
    db.add(boundary)
    db.flush()

    inst = None
    if authority_type == "institution":
        inst = Institution(
            name=name,
            code=f"INST-{uuid.uuid4().hex[:6]}",
            institution_type="university",
            jurisdiction_id=jur.id,
        )
        db.add(inst)
        db.flush()

    official = User(
        name=f"{name} Official",
        email=f"off-{uuid.uuid4().hex[:8]}@gov.test",
        password_hash=hash_password("TestPass123!"),
        role="official",
        approval_status="approved",
        is_active=True,
        must_change_password=False,
    )
    db.add(official)
    db.flush()

    from app.models.official_profile import OfficialJurisdictionAssignment, OfficialProfile

    db.add(
        OfficialProfile(
            user_id=official.id,
            employee_id=f"EMP-{uuid.uuid4().hex[:6]}",
            designation="Officer",
            primary_jurisdiction_id=jur.id,
            is_active=True,
        )
    )
    db.add(
        OfficialJurisdictionAssignment(
            user_id=official.id,
            jurisdiction_id=jur.id,
        )
    )
    db.commit()

    headers = {"Authorization": f"Bearer {create_access_token(official.id)}"}
    return jur, boundary, inst, official, headers


def _verify_gps_token(client, auth_headers, lat: float, lng: float) -> str:
    res = client.post(
        "/api/v1/location/verify",
        headers=auth_headers,
        json={
            "latitude": lat,
            "longitude": lng,
            "accuracy_m": 12.0,
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "source": "browser_gps",
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["location_verification_token"]


def test_strict_jurisdiction_routing_and_blocking_e2e(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setenv("REQUIRE_MAPPED_JURISDICTION", "true")
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "true")
    monkeypatch.setenv("PILOT_MODE_ENABLED", "false")
    monkeypatch.setenv("DEMO_BOUNDARIES_ENABLED", "true")

    # Seed authorities with distinct non-overlapping polygons
    chit_jur, chit_b, chit_inst, _, chit_headers = _seed_authority(
        db_session,
        name="Chitkara University, Punjab",
        code=f"CHIT-{uuid.uuid4().hex[:6]}",
        authority_type="institution",
        bbox=(76.650, 30.510, 76.665, 30.522),
        hierarchy_level=10,
    )
    chd_jur, chd_b, _, _, chd_headers = _seed_authority(
        db_session,
        name="Chandigarh Municipal Corporation",
        code=f"CHD-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_corporation",
        bbox=(76.740, 30.700, 76.840, 30.780),
    )
    bnr_jur, _, _, _, bnr_headers = _seed_authority(
        db_session,
        name="Banur Municipal Council",
        code=f"BNR-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        bbox=(76.690, 30.540, 76.730, 30.570),
    )
    rjp_jur, _, _, _, rjp_headers = _seed_authority(
        db_session,
        name="Rajpura Municipal Council",
        code=f"RJP-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        bbox=(76.570, 30.460, 76.620, 30.500),
    )
    mhl_jur, _, _, _, mhl_headers = _seed_authority(
        db_session,
        name="Mohali Municipal Corporation",
        code=f"MHL-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_corporation",
        bbox=(76.670, 30.650, 76.735, 30.720),
    )

    # TEST A & TEST B: Citizen inside Chitkara campus -> assigned to Chitkara & visible on Chitkara dashboard
    chit_tok = _verify_gps_token(client, auth_headers, 30.516, 76.658)
    cov_chit = client.get(
        "/api/v1/jurisdictions/check-coverage",
        headers=auth_headers,
        params={"latitude": 30.516, "longitude": 76.658},
    )
    assert cov_chit.status_code == 200 and cov_chit.json()["covered"] is True
    assert cov_chit.json()["jurisdiction_id"] == str(chit_jur.id)

    res_chit = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Campus hostel streetlight out",
            "description": "Pole near Omega block not working.",
            "category": "streetlight",
            "location_text": "Omega Block, Chitkara University",
            "latitude": 30.516,
            "longitude": 76.658,
            "location_verification_token": chit_tok,
        },
    )
    assert res_chit.status_code == 201, res_chit.text
    chit_report = res_chit.json()
    assert chit_report["jurisdiction_id"] == str(chit_jur.id)
    assert db_session.get(Report, uuid.UUID(chit_report["id"])).boundary_version_id == chit_b.id
    assert chit_report["institution_id"] == str(chit_inst.id)
    assert chit_report["authority_type"] == "INSTITUTION"
    assert chit_report["routing_status"] == "MATCHED"

    # TEST B: Chitkara official sees the complaint on dashboard
    chit_dash = client.get("/api/v1/reports", headers=chit_headers)
    assert chit_dash.status_code == 200
    assert any(r["id"] == chit_report["id"] for r in chit_dash.json()["items"])

    # TEST C: Citizen inside Chandigarh MC -> assigned to Chandigarh MC
    chd_tok = _verify_gps_token(client, auth_headers, 30.740, 76.780)
    res_chd = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Sector 17 pothole",
            "description": "Deep pothole near plaza.",
            "category": "road_damage",
            "location_text": "Sector 17, Chandigarh",
            "latitude": 30.740,
            "longitude": 76.780,
            "location_verification_token": chd_tok,
        },
    )
    assert res_chd.status_code == 201, res_chd.text
    chd_report = res_chd.json()
    assert chd_report["jurisdiction_id"] == str(chd_jur.id)
    assert db_session.get(Report, uuid.UUID(chd_report["id"])).boundary_version_id == chd_b.id
    assert chd_report["institution_id"] is None
    assert chd_report["authority_type"] == "MUNICIPAL"
    assert any(r["id"] == chd_report["id"] for r in client.get("/api/v1/reports", headers=chd_headers).json()["items"])

    # TEST D: Banur, Rajpura, Mohali routing
    for lat, lng, expected_jur, off_hdr in [
        (30.555, 76.710, bnr_jur, bnr_headers),
        (30.480, 76.595, rjp_jur, rjp_headers),
        (30.690, 76.700, mhl_jur, mhl_headers),
    ]:
        tok = _verify_gps_token(client, auth_headers, lat, lng)
        r = client.post(
            "/api/v1/reports",
            headers=auth_headers,
            json={
                "title": f"Issue in {expected_jur.name}",
                "description": "Road garbage accumulation.",
                "category": "garbage",
                "location_text": expected_jur.name,
                "latitude": lat,
                "longitude": lng,
                "location_verification_token": tok,
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["jurisdiction_id"] == str(expected_jur.id)
        assert any(x["id"] == r.json()["id"] for x in client.get("/api/v1/reports", headers=off_hdr).json()["items"])

    # TEST I & TEST J: Cross-authority isolation
    assert client.get(f"/api/v1/reports/{chit_report['id']}", headers=chd_headers).status_code == 403
    assert client.get(f"/api/v1/reports/{chd_report['id']}", headers=chit_headers).status_code == 403

    # TEST E & TEST F: Inside 2 km GPS radius, but outside all jurisdiction boundaries -> BLOCKED (422 JURISDICTION_NOT_MAPPED)
    before_count = db_session.scalar(select(func.count()).select_from(Report))
    unmapped_tok = _verify_gps_token(client, auth_headers, 30.600, 76.900)
    cov_out = client.get(
        "/api/v1/jurisdictions/check-coverage",
        headers=auth_headers,
        params={"latitude": 30.6005, "longitude": 76.9005},
    )
    assert cov_out.status_code == 200 and cov_out.json()["covered"] is False
    assert cov_out.json()["error_code"] == "JURISDICTION_NOT_MAPPED"

    blocked_unmapped = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Unmapped rural road",
            "description": "Outside all mapped authorities.",
            "category": "road_damage",
            "location_text": "Outside service area",
            "latitude": 30.6005,
            "longitude": 76.9005,
            "location_verification_token": unmapped_tok,
        },
    )
    assert blocked_unmapped.status_code == 422
    assert blocked_unmapped.json()["error"]["code"] == "JURISDICTION_NOT_MAPPED"
    assert db_session.scalar(select(func.count()).select_from(Report)) == before_count

    # TEST G: Point inside Chandigarh boundary, but outside 2 km radius of citizen's GPS (at Chitkara) -> BLOCKED
    far_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Far complaint outside 2 km",
            "description": "Inside Chandigarh but 25 km away from GPS.",
            "category": "road_damage",
            "location_text": "Sector 17",
            "latitude": 30.740,
            "longitude": 76.780,
            "location_verification_token": chit_tok,
        },
    )
    assert far_res.status_code == 422
    assert far_res.json()["error"]["code"] == "LOCATION_OUTSIDE_GEOFENCE"
    assert db_session.scalar(select(func.count()).select_from(Report)) == before_count

    # TEST H: Overlapping equal-priority boundaries -> BLOCKED with AMBIGUOUS_JURISDICTION + audit log
    _seed_authority(
        db_session,
        name="Overlap Authority A",
        code=f"OV-A-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        bbox=(76.850, 30.800, 76.870, 30.820),
        priority=10,
    )
    _seed_authority(
        db_session,
        name="Overlap Authority B",
        code=f"OV-B-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        bbox=(76.855, 30.805, 76.875, 30.825),
        priority=10,
    )
    amb_tok = _verify_gps_token(client, auth_headers, 30.810, 76.860)
    amb_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Overlapping zone issue",
            "description": "Falls in both A and B.",
            "category": "other",
            "location_text": "Border road",
            "latitude": 30.810,
            "longitude": 76.860,
            "location_verification_token": amb_tok,
        },
    )
    assert amb_res.status_code == 422
    assert amb_res.json()["error"]["code"] == "AMBIGUOUS_JURISDICTION"
    assert db_session.scalar(select(func.count()).select_from(Report)) == before_count
    amb_audit = db_session.scalar(
        select(AdminAuditLog).where(AdminAuditLog.action == "ambiguous_jurisdiction_blocked")
    )
    assert amb_audit is not None

    # TEST K: Unverified or inactive boundary is NOT used for routing -> BLOCKED
    _seed_authority(
        db_session,
        name="Unverified Authority",
        code=f"UNV-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        bbox=(76.920, 30.900, 76.940, 30.920),
        verification_status="MANUALLY_DEFINED_PENDING_VERIFICATION",
        is_active_boundary=False,
    )
    unv_citizen = User(
        name="Unverified Zone Citizen",
        email=f"cit-unv-{uuid.uuid4().hex[:8]}@citizen.test",
        password_hash=hash_password("TestPass123!"),
        role="citizen",
        approval_status="approved",
        is_active=True,
    )
    db_session.add(unv_citizen)
    db_session.commit()
    unv_headers = {"Authorization": f"Bearer {create_access_token(unv_citizen.id)}"}
    unv_tok = _verify_gps_token(client, unv_headers, 30.910, 76.930)
    unv_res = client.post(
        "/api/v1/reports",
        headers=unv_headers,
        json={
            "title": "Unverified boundary issue",
            "description": "Should be blocked.",
            "category": "garbage",
            "location_text": "Unverified area",
            "latitude": 30.910,
            "longitude": 76.930,
            "location_verification_token": unv_tok,
        },
    )
    assert unv_res.status_code == 422
    assert unv_res.json()["error"]["code"] == "JURISDICTION_NOT_MAPPED"
    assert db_session.scalar(select(func.count()).select_from(Report)) == before_count
