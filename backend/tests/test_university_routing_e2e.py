"""End-to-end integration tests for Institution/Campus provisioning, routing, and dashboard isolation."""

from __future__ import annotations

import io
import json
import struct
import uuid
import zipfile

from app.models.department_rule import DepartmentResponsibilityRule
from app.models.institution import Institution
from app.models.jurisdiction import Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.official_profile import OfficialJurisdictionAssignment, OfficialProfile
from app.models.report import Report
from app.models.user import User
from app.security import create_access_token, hash_password
from app.services.demo_seed import seed_demo_boundaries_and_authorities

CHITKARA_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [
            [76.6557, 30.5132],
            [76.6626, 30.5132],
            [76.6626, 30.5184],
            [76.6557, 30.5184],
            [76.6557, 30.5132],
        ]
    ],
}

MUNICIPAL_WRAPPER_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [
            [76.6400, 30.5000],
            [76.6800, 30.5000],
            [76.6800, 30.5350],
            [76.6400, 30.5350],
            [76.6400, 30.5000],
        ]
    ],
}


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def _make_user(
    db,
    *,
    email: str,
    role: str = "citizen",
    name: str = "Test User",
) -> User:
    user = User(
        name=name,
        email=email,
        password_hash=hash_password("StrongPass!123"),
        role=role,
        approval_status="approved",
        email_verified=True,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _provision_chitkara_via_admin(client, admin_headers: dict[str, str]):
    """Simulate full Super Admin provisioning: Institution -> Manual Polygon -> Verify -> Official."""
    jur_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Chitkara University Punjab",
            "code": "INST-CHITKARA-TEST",
            "authority_type": "institution",
            "state": "Punjab",
            "district": "Patiala",
            "city": "Rajpura",
            "hierarchy_level": 10,
            "priority": 100,
            "is_active": True,
        },
    )
    assert jur_res.status_code == 201, jur_res.text
    jur_data = jur_res.json()

    draw_res = client.post(
        f"/api/v1/admin/jurisdictions/{jur_data['id']}/manual-boundary",
        headers=admin_headers,
        json={"geojson": CHITKARA_POLYGON, "source": "Manual Campus Map"},
    )
    assert draw_res.status_code == 201, draw_res.text
    boundary_id = draw_res.json()["id"]

    verify_res = client.post(
        f"/api/v1/admin/boundaries/{boundary_id}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED", "verification_notes": "Verified campus boundary"},
    )
    assert verify_res.status_code == 200, verify_res.text
    assert verify_res.json()["is_active"] is True
    assert verify_res.json()["verification_status"] == "VERIFIED"

    off_res = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Chitkara Campus Officer",
            "email": "chitkara.officer.test@chitkara.edu.in",
            "designation": "Campus Grievance Officer",
            "jurisdiction_ids": [jur_data["id"]],
            "primary_jurisdiction_id": jur_data["id"],
            "state_code": "PB",
            "district_code": "PAT",
            "auto_generate_ids": True,
        },
    )
    assert off_res.status_code == 201, off_res.text
    return jur_data, boundary_id, off_res.json()


def test_a_b_c_d_university_provisioning_routing_and_isolation(client, db_session):
    """TEST A, B, C, D: Full Citizen -> GPS Routing -> DB -> Chitkara Official Dashboard & Isolation."""
    admin = _make_user(db_session, email="superadmin.uni@civicfix.local", role="admin", name="Super Admin")
    citizen = _make_user(db_session, email="student.uni@civicfix.local", role="citizen", name="Student Citizen")
    admin_headers = _auth_headers(admin)

    # Provision Chitkara without LGD code, draw & verify manual boundary, create official
    chitkara_jur, boundary_id, off_payload = _provision_chitkara_via_admin(client, admin_headers)
    official_info = off_payload["official"]
    temp_password = off_payload["temporary_password"]
    assert official_info["institution_id"] is not None

    # Official logs in with generated login ID + temp password and changes password
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": official_info["official_login_id"], "password": temp_password},
    )
    assert login_res.status_code == 200, login_res.text
    off_token = login_res.json()["access_token"]

    pwd_res = client.put(
        "/api/v1/auth/me/password",
        headers={"Authorization": f"Bearer {off_token}"},
        json={"current_password": temp_password, "new_password": "NewCampusPass!2026"},
    )
    assert pwd_res.status_code == 204, pwd_res.text

    # Re-login with new password
    relogin_res = client.post(
        "/api/v1/auth/login",
        json={"email": official_info["official_login_id"], "password": "NewCampusPass!2026"},
    )
    assert relogin_res.status_code == 200, relogin_res.text
    chitkara_headers = {"Authorization": f"Bearer {relogin_res.json()['access_token']}"}

    # Also create a surrounding Municipal jurisdiction + official
    muni_jur = Jurisdiction(
        name="Rajpura Municipal Council",
        code="MC-RAJPURA-TEST",
        lgd_code="251153",
        authority_type="municipal_council",
        state="Punjab",
        district="Patiala",
        city="Rajpura",
        hierarchy_level=2,
        priority=50,
        is_active=True,
    )
    db_session.add(muni_jur)
    db_session.flush()
    db_session.add(
        JurisdictionBoundary(
            jurisdiction_id=muni_jur.id,
            version=1,
            geojson=MUNICIPAL_WRAPPER_POLYGON,
            geometry_type="Polygon",
            min_lat=30.5000,
            max_lat=30.5350,
            min_lng=76.6400,
            max_lng=76.6800,
            source="Official Municipal Boundary",
            source_type="OFFICIAL_OR_UPLOADED",
            verification_status="VERIFIED",
            geometry_valid=True,
            is_official=True,
            is_active=True,
        )
    )
    muni_official = _make_user(db_session, email="muni.rajpura.test@civicfix.local", role="official", name="Muni Officer")
    db_session.add(
        OfficialProfile(
            user_id=muni_official.id,
            employee_id="PB-PAT-MUNI-0099",
            designation="Municipal Officer",
            primary_jurisdiction_id=muni_jur.id,
            is_active=True,
        )
    )
    db_session.add(
        OfficialJurisdictionAssignment(
            user_id=muni_official.id,
            jurisdiction_id=muni_jur.id,
            include_children=False,
            is_active=True,
        )
    )
    db_session.flush()
    muni_headers = _auth_headers(muni_official)

    # TEST A: Citizen submits complaint inside Chitkara campus polygon
    campus_report_res = client.post(
        "/api/v1/reports",
        headers=_auth_headers(citizen),
        json={
            "title": "Campus hostel pathway broken",
            "description": "Large cavity near academic block.",
            "category": "road_damage",
            "latitude": 30.5150,
            "longitude": 76.6590,
        },
    )
    assert campus_report_res.status_code == 201, campus_report_res.text
    campus_report = campus_report_res.json()
    assert campus_report["jurisdiction_id"] == chitkara_jur["id"]
    campus_row = db_session.get(Report, uuid.UUID(campus_report["id"]))
    assert campus_row is not None
    assert str(campus_row.boundary_version_id) == boundary_id
    assert campus_report["routing_status"] == "MATCHED"
    assert campus_report["authority_type"] == "INSTITUTION"
    assert campus_report["institution_id"] == official_info["institution_id"]

    # Citizen also submits complaint outside campus (in municipal wrapper)
    muni_report_res = client.post(
        "/api/v1/reports",
        headers=_auth_headers(citizen),
        json={
            "title": "Highway drainage clogged",
            "description": "Water logging outside campus gate.",
            "category": "other",
            "latitude": 30.5050,
            "longitude": 76.6450,
        },
    )
    assert muni_report_res.status_code == 201, muni_report_res.text
    muni_report = muni_report_res.json()
    assert muni_report["jurisdiction_id"] == str(muni_jur.id)
    assert muni_report["authority_type"] == "MUNICIPAL"

    # TEST B: Chitkara official sees campus complaint in BOTH /reports and /university/dashboard
    list_res = client.get("/api/v1/reports", headers=chitkara_headers)
    assert list_res.status_code == 200
    assert [item["id"] for item in list_res.json()["items"]] == [campus_report["id"]]

    uni_dash_res = client.get("/api/v1/university/dashboard", headers=chitkara_headers)
    assert uni_dash_res.status_code == 200, uni_dash_res.text
    assert uni_dash_res.json()["kpis"]["total"] == 1
    assert [r["id"] for r in uni_dash_res.json()["reports"]] == [campus_report["id"]]

    # TEST C: Municipal official CANNOT see Chitkara-only complaint
    muni_list_res = client.get("/api/v1/reports", headers=muni_headers)
    assert muni_list_res.status_code == 200
    muni_ids = [item["id"] for item in muni_list_res.json()["items"]]
    assert campus_report["id"] not in muni_ids
    assert muni_report["id"] in muni_ids
    assert client.get(f"/api/v1/reports/{campus_report['id']}", headers=muni_headers).status_code in (403, 404)
    assert client.get("/api/v1/university/dashboard", headers=muni_headers).status_code == 403

    # TEST D: Chitkara official CANNOT see municipal complaint outside campus
    assert client.get(f"/api/v1/reports/{muni_report['id']}", headers=chitkara_headers).status_code in (403, 404)


def test_e_outside_polygon_not_assigned_to_chitkara_by_affiliation(client, db_session):
    """TEST E: Citizen with Chitkara email submits complaint outside campus -> NOT assigned to Chitkara."""
    admin = _make_user(db_session, email="superadmin.e@civicfix.local", role="admin")
    chitkara_jur, _, _ = _provision_chitkara_via_admin(client, _auth_headers(admin))

    affiliated_student = _make_user(
        db_session,
        email="affiliated.student@chitkara.edu.in",
        role="citizen",
    )

    outside_res = client.post(
        "/api/v1/reports",
        headers=_auth_headers(affiliated_student),
        json={
            "title": "Outside city streetlight out",
            "description": "Far from university polygon.",
            "category": "streetlight",
            "latitude": 30.7333,
            "longitude": 76.7794,
        },
    )
    assert outside_res.status_code == 201, outside_res.text
    outside = outside_res.json()
    assert outside["jurisdiction_id"] != chitkara_jur["id"]
    assert outside["institution_id"] is None


def test_f_unverified_or_inactive_boundary_does_not_match(client, db_session):
    """TEST F: Unverified / inactive manual campus boundary yields non-matched routing status."""
    admin = _make_user(db_session, email="superadmin.f@civicfix.local", role="admin")
    citizen = _make_user(db_session, email="citizen.f@civicfix.local", role="citizen")
    admin_headers = _auth_headers(admin)

    jur_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Unverified Campus",
            "code": "INST-UNVERIFIED-TEST",
            "authority_type": "institution",
            "state": "Punjab",
            "district": "Patiala",
            "city": "Rajpura",
            "hierarchy_level": 10,
            "priority": 100,
            "is_active": True,
        },
    )
    assert jur_res.status_code == 201
    jur_id = jur_res.json()["id"]

    # Draw boundary but do NOT verify/activate it
    draw_res = client.post(
        f"/api/v1/admin/jurisdictions/{jur_id}/manual-boundary",
        headers=admin_headers,
        json={"geojson": CHITKARA_POLYGON},
    )
    assert draw_res.status_code == 201
    assert draw_res.json()["is_active"] is False
    assert draw_res.json()["verification_status"] == "MANUALLY_DEFINED_PENDING_VERIFICATION"

    res = client.post(
        "/api/v1/reports",
        headers=_auth_headers(citizen),
        json={
            "title": "Inside unverified polygon",
            "description": "Should not match inactive unverified boundary.",
            "category": "garbage",
            "latitude": 30.5150,
            "longitude": 76.6590,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["jurisdiction_id"] is None
    assert body["routing_status"] in ("UNMAPPED", "PILOT_OUT_OF_COVERAGE")
    assert body["routing_notes"]


def test_g_existing_municipal_demo_routing_unaffected(client, db_session, monkeypatch):
    """TEST G: Banur, Rajpura, Mohali, and Chandigarh routing remains unaffected."""
    monkeypatch.setenv("DEMO_BOUNDARIES_ENABLED", "true")
    admin = _make_user(db_session, email="superadmin.g@civicfix.local", role="admin")
    citizen = _make_user(db_session, email="citizen.g@civicfix.local", role="citizen")
    seed_demo_boundaries_and_authorities(db_session, actor=admin)

    pilot_points = [
        ("Banur", 30.555, 76.718, "DEMO-PB-BANUR-248404"),
        ("Rajpura", 30.480, 76.595, "DEMO-PB-RAJPURA-248403"),
        ("Mohali", 30.705, 76.715, "DEMO-PB-MOHALI-248325"),
        ("Chandigarh", 30.735, 76.780, "DEMO-CH-CHD-276386"),
    ]
    for city, lat, lng, expected_code in pilot_points:
        res = client.post(
            "/api/v1/reports",
            headers=_auth_headers(citizen),
            json={
                "title": f"{city} civic test",
                "description": f"Testing {city} routing.",
                "category": "road_damage",
                "latitude": lat,
                "longitude": lng,
            },
        )
        assert res.status_code == 201, res.text
        jur = db_session.get(Jurisdiction, uuid.UUID(res.json()["jurisdiction_id"]))
        assert jur is not None
        assert jur.code == expected_code


def test_h_department_ownership_rules_respected_inside_campus(client, db_session):
    """TEST H: Custom DepartmentResponsibilityRule for institution/category is respected."""
    admin = _make_user(db_session, email="superadmin.h@civicfix.local", role="admin")
    citizen = _make_user(db_session, email="citizen.h@civicfix.local", role="citizen")
    chitkara_jur, _, _ = _provision_chitkara_via_admin(client, _auth_headers(admin))

    db_session.add(
        DepartmentResponsibilityRule(
            jurisdiction_id=uuid.UUID(chitkara_jur["id"]),
            issue_category="streetlight",
            department_name="Campus Electrical & Maintenance Cell",
            priority=200,
            is_active=True,
        )
    )
    db_session.flush()

    res = client.post(
        "/api/v1/reports",
        headers=_auth_headers(citizen),
        json={
            "title": "Hostel road lamp flickering",
            "description": "Dark walkway near girls hostel.",
            "category": "streetlight",
            "latitude": 30.5150,
            "longitude": 76.6590,
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["assigned_department"] == "Campus Electrical & Maintenance Cell"


def test_provisioning_safeguards_reject_missing_and_mismatched_authority(client, db_session):
    """Regression: reject missing authority, mismatched authority_type, and verify municipal vs institution provisioning."""
    admin = _make_user(db_session, email="superadmin.safeguard@civicfix.local", role="admin")
    admin_headers = _auth_headers(admin)

    # Create Chitkara institution & Chandigarh municipal corporation
    chitkara_jur, _, off_payload = _provision_chitkara_via_admin(client, admin_headers)
    assert off_payload["official"]["primary_jurisdiction_id"] == chitkara_jur["id"]
    assert off_payload["official"]["institution_id"] is not None

    chd_jur_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Chandigarh Municipal Corporation Test",
            "code": f"MC-CHD-SAFEGUARD-{uuid.uuid4().hex[:5]}",
            "lgd_code": f"99{uuid.uuid4().hex[:6]}",
            "authority_type": "municipal_corporation",
            "state": "Chandigarh",
            "district": "Chandigarh",
            "city": "Chandigarh",
            "hierarchy_level": 2,
            "priority": 50,
            "is_active": True,
        },
    )
    assert chd_jur_res.status_code == 201, chd_jur_res.text
    chd_jur = chd_jur_res.json()

    # 1. Leaving authority unselected (empty jurisdiction_ids) creates an unassigned official (no default Chandigarh)
    missing_res = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Missing Auth",
            "email": "missing.auth@civicfix.example.com",
            "designation": "Municipal Officer",
            "jurisdiction_ids": [],
        },
    )
    assert missing_res.status_code == 201, missing_res.text
    assert missing_res.json()["official"]["primary_jurisdiction_id"] is None
    assert missing_res.json()["official"]["institution_id"] is None
    assert missing_res.json()["official"]["assigned_jurisdictions"] == []

    # 2. Mismatched expected_authority_type ('institution' with Chandigarh MC) must be rejected
    mismatch_inst = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Mismatch Inst",
            "email": "mismatch.inst@civicfix.example.com",
            "designation": "Campus Grievance Officer",
            "jurisdiction_ids": [chd_jur["id"]],
            "primary_jurisdiction_id": chd_jur["id"],
            "expected_authority_type": "institution",
        },
    )
    assert mismatch_inst.status_code == 422, mismatch_inst.text
    assert mismatch_inst.json()["error"]["code"] == "AUTHORITY_TYPE_MISMATCH", mismatch_inst.text

    # 3. Mismatched expected_authority_type ('municipal' with Chitkara) must be rejected
    mismatch_muni = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Mismatch Muni",
            "email": "mismatch.muni@civicfix.example.com",
            "designation": "Municipal Officer",
            "jurisdiction_ids": [chitkara_jur["id"]],
            "primary_jurisdiction_id": chitkara_jur["id"],
            "expected_authority_type": "municipal",
        },
    )
    assert mismatch_muni.status_code == 422
    assert mismatch_muni.json()["error"]["code"] == "AUTHORITY_TYPE_MISMATCH"

    # 4. Provisioning Chandigarh municipal official succeeds with municipal assignment (institution_id=None)
    chd_off = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Chandigarh Safeguard Officer",
            "email": "chd.safeguard@civicfix.example.com",
            "designation": "Municipal Officer",
            "jurisdiction_ids": [chd_jur["id"]],
            "primary_jurisdiction_id": chd_jur["id"],
            "expected_authority_type": "municipal",
            "state_code": "CH",
            "district_code": "CHD",
        },
    )
    assert chd_off.status_code == 201, chd_off.text
    assert chd_off.json()["official"]["primary_jurisdiction_id"] == chd_jur["id"]
    assert chd_off.json()["official"]["institution_id"] is None


def test_unassigned_official_creation_separate_assignment_and_boundary_editor(client, db_session):
    """Test 1-15: Create unassigned official, authenticate, assign authority separately, and edit boundary with versioning."""
    admin = _make_user(db_session, email="superadmin.edit@civicfix.example.com", role="admin")
    citizen = _make_user(db_session, email="citizen.edit@civicfix.example.com", role="citizen")
    admin_headers = _auth_headers(admin)

    # Create Chitkara institution + v1 verified boundary (without creating official yet)
    jur_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Chitkara University Editor Test",
            "code": "INST-CHITKARA-EDIT",
            "authority_type": "institution",
            "state": "Punjab",
            "district": "Patiala",
            "city": "Rajpura",
            "hierarchy_level": 10,
            "priority": 100,
            "is_active": True,
        },
    )
    assert jur_res.status_code == 201, jur_res.text
    chitkara_jur = jur_res.json()

    v1_draw = client.post(
        f"/api/v1/admin/jurisdictions/{chitkara_jur['id']}/manual-boundary",
        headers=admin_headers,
        json={"geojson": CHITKARA_POLYGON},
    )
    assert v1_draw.status_code == 201
    v1_id = v1_draw.json()["id"]
    v1_verify = client.post(
        f"/api/v1/admin/boundaries/{v1_id}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED"},
    )
    assert v1_verify.status_code == 200
    v1_area = v1_verify.json()["area_sq_km"]

    # 1-3. Create official WITHOUT Primary Jurisdiction
    off_create = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Unassigned Campus Officer",
            "email": "unassigned.officer@chitkara.edu.in",
            "designation": "Campus Grievance Officer",
            "state_code": "PB",
            "district_code": "PAT",
            "jurisdiction_ids": [],
            "primary_jurisdiction_id": None,
        },
    )
    assert off_create.status_code == 201, off_create.text
    off_data = off_create.json()["official"]
    temp_pw = off_create.json()["temporary_password"]
    off_user_id = off_data["user_id"]
    assert off_data["primary_jurisdiction_id"] is None
    assert off_data["institution_id"] is None
    assert off_data["assigned_jurisdictions"] == []

    # 4. Unassigned official can authenticate and change password
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": off_data["official_login_id"], "password": temp_pw},
    )
    assert login_res.status_code == 200
    tok1 = login_res.json()["access_token"]
    assert client.put(
        "/api/v1/auth/me/password",
        headers={"Authorization": f"Bearer {tok1}"},
        json={"current_password": temp_pw, "new_password": "UnassignedPass!2026"},
    ).status_code == 204
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": off_data["official_login_id"], "password": "UnassignedPass!2026"},
    )
    assert relogin.status_code == 200
    off_headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}

    # 5. Unassigned official cannot access authority-specific dashboards
    assert client.get("/api/v1/reports", headers=off_headers).json()["total"] == 0
    assert client.get("/api/v1/university/dashboard", headers=off_headers).status_code == 403

    # Edit Boundary before authority assignment must be rejected cleanly
    pre_edit = client.get(f"/api/v1/admin/official-accounts/{off_user_id}/boundary", headers=admin_headers)
    assert pre_edit.status_code == 422
    assert pre_edit.json()["error"]["code"] == "AUTHORITY_NOT_ASSIGNED"

    # 6-7. Super Admin separately assigns Chitkara authority (links institution_id)
    assign_res = client.put(
        f"/api/v1/admin/official-accounts/{off_user_id}/assignments",
        headers=admin_headers,
        json={
            "jurisdiction_ids": [chitkara_jur["id"]],
            "primary_jurisdiction_id": chitkara_jur["id"],
            "expected_authority_type": "institution",
            "include_children": False,
        },
    )
    assert assign_res.status_code == 200, assign_res.text
    assert assign_res.json()["primary_jurisdiction_id"] == chitkara_jur["id"]
    assert assign_res.json()["institution_id"] is not None

    # 9. Edit Boundary opens the exact Chitkara boundary (v1)
    editor_state = client.get(
        f"/api/v1/admin/official-accounts/{off_user_id}/boundary",
        headers=admin_headers,
    )
    assert editor_state.status_code == 200, editor_state.text
    assert editor_state.json()["authority"]["id"] == chitkara_jur["id"]
    assert editor_state.json()["current_boundary"]["version"] == 1

    # 10-13. Modify vertices (expand polygon) & save -> creates v2, recalculates area, preserves v1
    expanded_polygon = {
        "type": "Polygon",
        "coordinates": [
            [
                [76.6550, 30.5125],
                [76.6640, 30.5125],
                [76.6640, 30.5195],
                [76.6550, 30.5195],
                [76.6550, 30.5125],
            ]
        ],
    }
    save_v2 = client.post(
        f"/api/v1/admin/official-accounts/{off_user_id}/boundary",
        headers=admin_headers,
        json={"geojson": expanded_polygon, "source_crs": "EPSG:4326"},
    )
    assert save_v2.status_code == 201, save_v2.text
    v2_data = save_v2.json()
    assert v2_data["version"] == 2
    assert v2_data["verification_status"] == "VERIFIED"
    assert v2_data["is_active"] is True
    assert v2_data["area_sq_km"] > v1_area

    # Previous v1 boundary is preserved in history and deactivated
    v1_after = db_session.get(JurisdictionBoundary, uuid.UUID(v1_id))
    assert v1_after is not None and v1_after.is_active is False

    # 14. Unauthorized users (citizen & official) cannot read or edit boundaries
    assert client.get(f"/api/v1/admin/official-accounts/{off_user_id}/boundary", headers=off_headers).status_code == 403
    assert client.post(
        f"/api/v1/admin/official-accounts/{off_user_id}/boundary",
        headers=off_headers,
        json={"geojson": expanded_polygon},
    ).status_code == 403
    assert client.post(
        f"/api/v1/admin/official-accounts/{off_user_id}/boundary",
        headers=_auth_headers(citizen),
        json={"geojson": expanded_polygon},
    ).status_code == 403

    # 15. Complaint inside verified v1 boundary still routes to Chitkara & appears on university dashboard
    rep_res = client.post(
        "/api/v1/reports",
        headers=_auth_headers(citizen),
        json={
            "title": "Post-edit routing check",
            "description": "Inside verified Chitkara boundary.",
            "category": "road_damage",
            "latitude": 30.5150,
            "longitude": 76.6590,
        },
    )
    assert rep_res.status_code == 201
    uni_dash = client.get("/api/v1/university/dashboard", headers=off_headers)
    assert uni_dash.status_code == 200
    assert uni_dash.json()["kpis"]["total"] == 1


def _build_minimal_polygon_shapefile_zip() -> bytes:
    """Build a valid in-memory ZIP containing .shp, .shx, .dbf, and .prj for a WGS84 polygon."""
    pts = [
        (76.6557, 30.5132),
        (76.6626, 30.5132),
        (76.6626, 30.5184),
        (76.6557, 30.5184),
        (76.6557, 30.5132),
    ]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)

    # Polygon record content: shape_type(5), bbox(4d), num_parts(1), num_points(5), parts[0], points...
    rec_body = struct.pack("<i4d2ii", 5, min_x, min_y, max_x, max_y, 1, len(pts), 0)
    for x, y in pts:
        rec_body += struct.pack("<2d", x, y)
    rec_header = struct.pack(">2i", 1, len(rec_body) // 2)
    shp_total_words = (100 + len(rec_header) + len(rec_body)) // 2

    shp_hdr = struct.pack(
        ">7i", 9994, 0, 0, 0, 0, 0, shp_total_words
    ) + struct.pack("<2i8d", 1000, 5, min_x, min_y, max_x, max_y, 0.0, 0.0, 0.0, 0.0)
    shp_bytes = shp_hdr + rec_header + rec_body

    shx_hdr = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, 54) + struct.pack(
        "<2i8d", 1000, 5, min_x, min_y, max_x, max_y, 0.0, 0.0, 0.0, 0.0
    )
    shx_bytes = shx_hdr + struct.pack(">2i", 50, len(rec_body) // 2)

    dbf_bytes = struct.pack("<4B1I2H20x", 3, 26, 12, 8, 0, 33, 1) + b"\x0D"
    prj_bytes = b'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]'

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("campus.shp", shp_bytes)
        zf.writestr("campus.shx", shx_bytes)
        zf.writestr("campus.dbf", dbf_bytes)
        zf.writestr("campus.prj", prj_bytes)
    return buf.getvalue()


def test_boundary_parse_preview_and_provisioning_with_boundary_config(client, db_session):
    """Part 2-4 & 8: GeoJSON, Shapefile ZIP, Coordinate CSV, LGD CSV rejection, invalid geometry, and provisioning with boundary_config."""
    admin = _make_user(db_session, email="superadmin.parse@civicfix.example.com", role="admin")
    admin_headers = _auth_headers(admin)

    # 1. GeoJSON upload
    geojson_bytes = json.dumps(CHITKARA_POLYGON).encode("utf-8")
    gj_res = client.post(
        "/api/v1/admin/boundaries/parse-preview",
        headers=admin_headers,
        files={"file": ("campus.geojson", geojson_bytes, "application/geo+json")},
    )
    assert gj_res.status_code == 200, gj_res.text
    assert gj_res.json()["valid"] is True
    assert gj_res.json()["area_sq_km"] > 0
    assert gj_res.json()["source_method"] == "LGD_GIS_UPLOAD"

    # 2. Shapefile ZIP upload
    shp_zip = _build_minimal_polygon_shapefile_zip()
    shp_res = client.post(
        "/api/v1/admin/boundaries/parse-preview",
        headers=admin_headers,
        files={"file": ("campus_shp.zip", shp_zip, "application/zip")},
    )
    assert shp_res.status_code == 200, shp_res.text
    assert shp_res.json()["valid"] is True
    assert shp_res.json()["area_sq_km"] > 0

    # 3. LGD CSV without geometry must NOT be treated as polygon
    lgd_csv = b"state_code,district_code,lgd_code,name\n03,PAT,251153,Rajpura\n"
    lgd_res = client.post(
        "/api/v1/admin/boundaries/parse-preview",
        headers=admin_headers,
        files={"file": ("lgd_directory.csv", lgd_csv, "text/csv")},
    )
    assert lgd_res.status_code == 422
    assert lgd_res.json()["error"]["code"] == "LGD_CSV_HAS_NO_GEOMETRY"

    # 4. Coordinate CSV import works
    coord_csv = b"latitude,longitude\n30.5132,76.6557\n30.5132,76.6626\n30.5184,76.6626\n30.5184,76.6557\n"
    csv_res = client.post(
        "/api/v1/admin/boundaries/parse-preview",
        headers=admin_headers,
        files={"file": ("coords.csv", coord_csv, "text/csv")},
    )
    assert csv_res.status_code == 200, csv_res.text
    assert csv_res.json()["valid"] is True
    assert csv_res.json()["source_method"] == "COORDINATE_IMPORT"

    # 5. Invalid geometry (Point) is rejected
    bad_res = client.post(
        "/api/v1/admin/boundaries/parse-preview",
        headers=admin_headers,
        data={"geojson_json": json.dumps({"type": "Point", "coordinates": [76.65, 30.51]})},
    )
    assert bad_res.status_code == 422

    # 6. Provision new institution official WITH boundary_config (stored pending verification, not active)
    prov_res = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Boundary Config Officer",
            "email": "boundary.cfg@chitkara.edu.in",
            "designation": "Campus Grievance Officer",
            "state_code": "PB",
            "district_code": "PAT",
            "jurisdiction_ids": [],
            "boundary_config": {
                "authority_mode": "new",
                "authority_type": "institution",
                "new_authority_name": f"Chitkara North Block {uuid.uuid4().hex[:5]}",
                "new_authority_code": f"INST-CHITKARA-{uuid.uuid4().hex[:6].upper()}",
                "new_authority_city": "Rajpura",
                "geojson": csv_res.json()["geojson"],
                "source_method": "COORDINATE_IMPORT",
                "source_filename": "coords.csv",
                "source_crs": "EPSG:4326",
            },
        },
    )
    assert prov_res.status_code == 201, prov_res.text
    off = prov_res.json()["official"]
    assert off["institution_id"] is not None
    assert off["primary_jurisdiction_id"] is not None
    b = db_session.query(JurisdictionBoundary).filter(
        JurisdictionBoundary.jurisdiction_id == uuid.UUID(off["primary_jurisdiction_id"])
    ).first()
    assert b is not None
    assert b.version == 1
    assert b.is_active is True
    assert b.verification_status == "VERIFIED"
    assert b.validation_report.get("source_method") == "COORDINATE_IMPORT"
    assert b.validation_report.get("source_filename") == "coords.csv"

    # 7. Permanent delete of official account works for Super Admin and is forbidden for non-admins
    del_forbidden = client.delete(
        f"/api/v1/admin/official-accounts/{off['user_id']}",
        headers=_auth_headers(_make_user(db_session, email="cit.del@civicfix.example.com", role="citizen")),
    )
    assert del_forbidden.status_code == 403

    del_res = client.delete(
        f"/api/v1/admin/official-accounts/{off['user_id']}",
        headers=admin_headers,
    )
    assert del_res.status_code == 200, del_res.text
    assert del_res.json()["deleted"] is True
    assert db_session.get(User, uuid.UUID(off["user_id"])) is None
