"""Tests for jurisdiction routing, GeoJSON boundaries, official isolation, and Super Admin console."""

import uuid

import pytest

from app.models import AdminAuditLog, Report, User
from app.security import create_access_token


@pytest.fixture
def admin_headers(db_session):
    admin = User(
        name="Super Admin",
        email=f"admin-{uuid.uuid4()}@example.com",
        password_hash="x-hash",
        role="admin",
        approval_status="approved",
        email_verified=True,
    )
    db_session.add(admin)
    db_session.flush()
    return {"Authorization": f"Bearer {create_access_token(admin.id)}"}


def _box_polygon(min_lng: float, min_lat: float, max_lng: float, max_lat: float) -> dict:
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


def _create_jurisdiction_with_boundary(
    client,
    admin_headers,
    *,
    name: str,
    code: str,
    authority_type: str,
    state: str,
    district: str,
    city: str,
    bbox: tuple[float, float, float, float],
    parent_id: str | None = None,
    hierarchy_level: int = 1,
    priority: int = 100,
):
    j_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": name,
            "code": code,
            "authority_type": authority_type,
            "state": state,
            "district": district,
            "city": city,
            "parent_id": parent_id,
            "hierarchy_level": hierarchy_level,
            "priority": priority,
        },
    )
    assert j_res.status_code == 201, j_res.text
    j_id = j_res.json()["id"]

    b_res = client.post(
        f"/api/v1/admin/jurisdictions/{j_id}/boundaries",
        headers=admin_headers,
        json={
            "geojson": _box_polygon(*bbox),
            "source": "Test Municipal Boundary Dataset",
        },
    )
    assert b_res.status_code == 201, b_res.text
    b_id = b_res.json()["id"]
    v_res = client.post(
        f"/api/v1/admin/boundaries/{b_id}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED", "verification_notes": "Verified in test"},
    )
    assert v_res.status_code == 200, v_res.text
    return j_res.json(), v_res.json()


def test_banur_chandigarh_delhi_unmapped_routing_and_official_isolation(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    # 1. Configure Banur, Chandigarh, and Delhi boundaries (distinct non-overlapping test boxes)
    banur, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Municipal Council Banur",
        code=f"PB-BANUR-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        state="Punjab",
        district="SAS Nagar",
        city="Banur",
        bbox=(76.68, 30.52, 76.74, 30.58),
    )
    chd, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Municipal Corporation Chandigarh",
        code=f"CH-CHD-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_corporation",
        state="Chandigarh",
        district="Chandigarh",
        city="Chandigarh",
        bbox=(76.75, 30.70, 76.84, 30.78),
    )
    delhi, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Municipal Corporation of Delhi",
        code=f"DL-MCD-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_corporation",
        state="Delhi",
        district="New Delhi",
        city="New Delhi",
        bbox=(77.15, 28.58, 77.26, 28.68),
    )

    # 2. Provision officials for Banur, Chandigarh, and Delhi
    banur_off_res = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Banur Officer",
            "email": f"banur-{uuid.uuid4()}@gov.example.com",
            "employee_id": f"EMP-BNR-{uuid.uuid4().hex[:6]}",
            "designation": "Junior Engineer",
            "jurisdiction_ids": [banur["id"]],
        },
    )
    assert banur_off_res.status_code == 201, banur_off_res.text
    banur_temp_pw = banur_off_res.json()["temporary_password"]
    banur_email = banur_off_res.json()["official"]["email"]

    # Force password change on first login
    banur_token = client.post(
        "/api/v1/auth/login",
        json={"email": banur_email, "password": banur_temp_pw},
    ).json()["access_token"]
    banur_headers = {"Authorization": f"Bearer {banur_token}"}

    blocked = client.get("/api/v1/reports", headers=banur_headers)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    # Change temporary password -> unblocks dashboard access
    pw_res = client.put(
        "/api/v1/auth/me/password",
        headers=banur_headers,
        json={"current_password": banur_temp_pw, "new_password": "NewStrongPassword123!"},
    )
    assert pw_res.status_code == 204

    chd_off_res = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Chandigarh Officer",
            "email": f"chd-{uuid.uuid4()}@gov.example.com",
            "employee_id": f"EMP-CHD-{uuid.uuid4().hex[:6]}",
            "designation": "Assistant Engineer",
            "jurisdiction_ids": [chd["id"]],
            "temporary_password": "ChdTempPassword123!",
        },
    )
    assert chd_off_res.status_code == 201
    chd_id = chd_off_res.json()["official"]["user_id"]
    chd_headers = {"Authorization": f"Bearer {create_access_token(uuid.UUID(chd_id))}"}
    client.put(
        "/api/v1/auth/me/password",
        headers=chd_headers,
        json={"current_password": "ChdTempPassword123!", "new_password": "ChdNewPassword123!"},
    )

    # 3. Submit complaints in Banur, Chandigarh, Delhi, and outside boundaries
    r_banur = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Banur road pothole", "description": "Deep cavity", "latitude": 30.55, "longitude": 76.71},
    ).json()
    assert r_banur["jurisdiction_id"] == banur["id"]
    assert r_banur["routing_status"] == "MATCHED"

    r_chd = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Sector 17 streetlight", "description": "Lamp out", "latitude": 30.74, "longitude": 76.79},
    ).json()
    assert r_chd["jurisdiction_id"] == chd["id"]
    assert r_chd["routing_status"] == "MATCHED"

    r_delhi = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Connaught Place drain", "description": "Blocked drain", "latitude": 28.63, "longitude": 77.21},
    ).json()
    assert r_delhi["jurisdiction_id"] == delhi["id"]
    assert r_delhi["routing_status"] == "MATCHED"

    r_unmapped = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Highway issue", "description": "Outside municipal limits", "latitude": 29.50, "longitude": 75.50},
    ).json()
    assert r_unmapped["jurisdiction_id"] is None
    assert r_unmapped["routing_status"] == "UNMAPPED"

    # 4. Data Isolation: Banur official sees ONLY Banur complaint
    banur_list = client.get("/api/v1/reports", headers=banur_headers).json()["items"]
    banur_ids = {item["id"] for item in banur_list}
    assert r_banur["id"] in banur_ids
    assert r_chd["id"] not in banur_ids
    assert r_delhi["id"] not in banur_ids
    assert r_unmapped["id"] not in banur_ids

    # Direct IDOR access to Chandigarh or Delhi complaint is blocked (403)
    idor_detail = client.get(f"/api/v1/reports/{r_chd['id']}", headers=banur_headers)
    assert idor_detail.status_code == 403
    assert idor_detail.json()["error"]["code"] == "JURISDICTION_ACCESS_DENIED"

    idor_status = client.post(
        f"/api/v1/reports/{r_delhi['id']}/status",
        headers=banur_headers,
        json={"status": "under_review"},
    )
    assert idor_status.status_code == 403

    # Manipulating ?jurisdiction_id query param to Chandigarh is blocked (403)
    manipulated = client.get(
        "/api/v1/reports",
        headers=banur_headers,
        params={"jurisdiction_id": chd["id"]},
    )
    assert manipulated.status_code == 403

    # 5. Citizen & Official cannot access Super Admin APIs or reassign jurisdictions
    assert client.post(
        "/api/v1/admin/jurisdictions",
        headers=auth_headers,
        json={
            "name": "Fake",
            "code": "FAKE-1",
            "authority_type": "other",
            "state": "S",
            "district": "D",
            "city": "C",
        },
    ).status_code == 403

    assert client.post(
        f"/api/v1/admin/reports/{r_unmapped['id']}/route",
        headers=banur_headers,
        json={"jurisdiction_id": banur["id"]},
    ).status_code == 403

    # Citizen cannot inject routing_status on PATCH
    assert client.patch(
        f"/api/v1/reports/{r_unmapped['id']}",
        headers=auth_headers,
        json={"routing_status": "MAPPED"},
    ).status_code == 422

    # 6. Super Admin resolves unmapped complaint & checks analytics + audit logs
    routed = client.post(
        f"/api/v1/admin/reports/{r_unmapped['id']}/route",
        headers=admin_headers,
        json={"jurisdiction_id": chd["id"], "note": "Routed to Chandigarh"},
    )
    assert routed.status_code == 200
    assert routed.json()["jurisdiction_id"] == chd["id"]
    assert routed.json()["routing_status"] == "MANUALLY_ASSIGNED"

    analytics = client.get("/api/v1/admin/analytics", headers=admin_headers)
    assert analytics.status_code == 200
    assert analytics.json()["total_reports"] >= 4

    logs = client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert any(item["action"] == "complaint_routed_by_admin" for item in logs.json())


def test_nested_and_overlapping_boundaries_and_versioning(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    city, b1 = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="City Municipal Corp",
        code=f"CITY-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_corporation",
        state="Punjab",
        district="SAS Nagar",
        city="Mohali",
        bbox=(76.60, 30.60, 76.75, 30.75),
        hierarchy_level=1,
        priority=100,
    )
    ward, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Ward 12",
        code=f"WARD12-{uuid.uuid4().hex[:6]}",
        authority_type="ward",
        state="Punjab",
        district="SAS Nagar",
        city="Mohali",
        parent_id=city["id"],
        bbox=(76.65, 30.65, 76.70, 30.70),
        hierarchy_level=3,
        priority=100,
    )
    overlap_high, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Priority Zone",
        code=f"PRIO-{uuid.uuid4().hex[:6]}",
        authority_type="zone",
        state="Punjab",
        district="SAS Nagar",
        city="Mohali",
        bbox=(76.61, 30.61, 76.64, 30.64),
        hierarchy_level=1,
        priority=250,
    )

    # Point inside nested Ward 12 selects Ward 12 (level 3 > level 1)
    r_ward = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Ward issue", "description": "Inside ward", "latitude": 30.67, "longitude": 76.67},
    ).json()
    assert r_ward["jurisdiction_id"] == ward["id"]

    # Point in overlapping level-1 zone selects higher priority (250 > 100)
    r_prio = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Zone issue", "description": "Priority tiebreak", "latitude": 30.62, "longitude": 76.62},
    ).json()
    assert r_prio["jurisdiction_id"] == overlap_high["id"]

    # Uploading boundary v2 for City preserves existing complaints' boundary_version_id
    r_city = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "City issue", "description": "Outer city", "latitude": 30.72, "longitude": 76.72},
    ).json()
    assert r_city["jurisdiction_id"] == city["id"]
    report_row = db_session.get(Report, uuid.UUID(r_city["id"]))
    assert str(report_row.boundary_version_id) == b1["id"]

    v2 = client.post(
        f"/api/v1/admin/jurisdictions/{city['id']}/boundaries",
        headers=admin_headers,
        json={"geojson": _box_polygon(76.59, 30.59, 76.76, 30.76), "source": "Updated v2"},
    )
    assert v2.status_code == 201
    assert v2.json()["version"] == 2
    assert v2.json()["verification_status"] == "PENDING"
    db_session.refresh(report_row)
    assert str(report_row.boundary_version_id) == b1["id"]


def test_pan_india_hierarchy_csv_crs_verification_ambiguous_and_coverage(
    client, admin_headers, auth_headers, monkeypatch
):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    # 1. All 28 States + 8 UTs + Data Sources
    states_res = client.get("/api/v1/admin/india/states", headers=admin_headers)
    assert states_res.status_code == 200
    assert len(states_res.json()) == 36

    ds_res = client.get("/api/v1/admin/india/data-sources", headers=admin_headers)
    assert ds_res.status_code == 200
    assert len(ds_res.json()) >= 5

    # 2. Bulk CSV import (dry_run then commit + duplicate LGD check)
    csv_payload = (
        "state,district,authority_name,authority_type,code,lgd_code,city\n"
        f"Maharashtra,Pune,Pune Municipal Corporation,municipal_corporation,MH-PMC-{uuid.uuid4().hex[:5]},LGD-PMC-{uuid.uuid4().hex[:5]},Pune\n"
        f"Maharashtra,Pune,Pimpri Chinchwad Municipal Corporation,municipal_corporation,MH-PCMC-{uuid.uuid4().hex[:5]},LGD-PCMC-{uuid.uuid4().hex[:5]},Pimpri\n"
        "UnknownState,District,Bad Auth,municipal_council,BAD-1,,Bad\n"
    )
    dry = client.post(
        "/api/v1/admin/india/import-csv",
        headers=admin_headers,
        json={"csv_text": csv_payload, "dry_run": True},
    )
    assert dry.status_code == 200
    assert dry.json()["imported"] == 2
    assert dry.json()["failed"] == 1

    committed = client.post(
        "/api/v1/admin/india/import-csv",
        headers=admin_headers,
        json={"csv_text": csv_payload, "dry_run": False},
    )
    assert committed.status_code == 200
    assert committed.json()["imported"] == 2

    # 3. Invalid / empty / self-intersecting GeoJSON rejected
    pune_jur = next(
        j for j in client.get("/api/v1/admin/jurisdictions", headers=admin_headers).json()
        if j["name"] == "Pune Municipal Corporation"
    )
    empty_geo = client.post(
        f"/api/v1/admin/jurisdictions/{pune_jur['id']}/boundaries",
        headers=admin_headers,
        json={"geojson": {"type": "Polygon", "coordinates": []}},
    )
    assert empty_geo.status_code == 422
    assert empty_geo.json()["error"]["code"] == "EMPTY_GEOMETRY"

    bowtie = client.post(
        f"/api/v1/admin/jurisdictions/{pune_jur['id']}/boundaries",
        headers=admin_headers,
        json={
            "geojson": {
                "type": "Polygon",
                "coordinates": [[[73.8, 18.5], [73.9, 18.6], [73.9, 18.5], [73.8, 18.6], [73.8, 18.5]]],
            }
        },
    )
    assert bowtie.status_code == 422
    assert bowtie.json()["error"]["code"] == "SELF_INTERSECTING_GEOMETRY"

    # 4. CRS conversion (EPSG:3857 -> EPSG:4326) & PENDING boundary does NOT route
    import math
    def _to_3857(lng, lat):
        r = 6378137.0
        return [r * math.radians(lng), r * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))]

    poly_3857 = {
        "type": "Polygon",
        "coordinates": [[
            _to_3857(73.80, 18.48),
            _to_3857(73.92, 18.48),
            _to_3857(73.92, 18.58),
            _to_3857(73.80, 18.58),
            _to_3857(73.80, 18.48),
        ]],
    }
    pending_b = client.post(
        f"/api/v1/admin/jurisdictions/{pune_jur['id']}/boundaries",
        headers=admin_headers,
        json={"geojson": poly_3857, "source_crs": "EPSG:3857", "source": "Test 3857"},
    )
    assert pending_b.status_code == 201
    assert pending_b.json()["verification_status"] == "PENDING"
    assert 18.47 < pending_b.json()["min_lat"] < 18.49

    # Before verification -> UNMAPPED
    unverified_r = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Pune issue before verify", "description": "Pending boundary", "latitude": 18.52, "longitude": 73.85},
    ).json()
    assert unverified_r["routing_status"] == "UNMAPPED"

    # After verification -> MATCHED
    client.post(
        f"/api/v1/admin/boundaries/{pending_b.json()['id']}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED"},
    )
    verified_r = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Pune issue after verify", "description": "Verified boundary", "latitude": 18.52, "longitude": 73.85},
    ).json()
    assert verified_r["routing_status"] == "MATCHED"
    assert verified_r["jurisdiction_id"] == pune_jur["id"]

    # 5. Ambiguous equal-priority overlap -> AMBIGUOUS (not silently assigned)
    _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Ambiguous Authority A",
        code=f"AMB-A-{uuid.uuid4().hex[:5]}",
        authority_type="nagar_panchayat",
        state="Karnataka",
        district="Bengaluru Urban",
        city="Bengaluru",
        bbox=(77.50, 12.90, 77.60, 13.00),
        hierarchy_level=1,
        priority=100,
    )
    _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Ambiguous Authority B",
        code=f"AMB-B-{uuid.uuid4().hex[:5]}",
        authority_type="nagar_panchayat",
        state="Karnataka",
        district="Bengaluru Urban",
        city="Bengaluru",
        bbox=(77.52, 12.92, 77.62, 13.02),
        hierarchy_level=1,
        priority=100,
    )
    amb_r = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Overlap complaint", "description": "Ambiguous point", "latitude": 12.95, "longitude": 77.55},
    ).json()
    assert amb_r["routing_status"] == "AMBIGUOUS"
    assert amb_r["jurisdiction_id"] is None

    # 6. Coverage report reflects real verified counts
    cov = client.get("/api/v1/admin/india/coverage", headers=admin_headers)
    assert cov.status_code == 200
    assert cov.json()["total_states"] == 36
    assert cov.json()["authorities_with_verified_boundaries"] >= 3
    assert 0.0 < cov.json()["coverage_percentage"] <= 100.0


def test_lgd_multi_file_csv_batch_detection_upsert_and_parent_validation(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    districts_csv = (
        "State Code,State Name(In English),District Code,District Name(In English)\n"
        "03,Punjab,9901,TestLgdDistrict\n"
    )
    subdistricts_csv = (
        "State Code,District Code,Sub-District Code,Sub-District Name\n"
        "03,9901,990101,TestTehsilAlpha\n"
    )
    ulb_csv = (
        "State Code,District Code,Local Body Code,Local Body Name (In English),Local Body Type Name\n"
        "03,9901,880001,Test Municipal Council Alpha,Municipal Council\n"
        "03,9901,880001,Duplicate LGD Row,Municipal Council\n"
        "03,9999,880002,Orphan ULB Missing District,Nagar Panchayat\n"
    )
    rural_csv = (
        "State Code,District Code,Local Body Code,Local Body Name(In English),Local Body Type\n"
        "03,9901,770001,Test Gram Panchayat Beta,Gram Panchayat\n"
    )

    # Upload out of dependency order: ULB and Rural before Districts!
    files = [
        ("files", ("ulb.csv", ulb_csv.encode("utf-8"), "text/csv")),
        ("files", ("rural.csv", rural_csv.encode("utf-8"), "text/csv")),
        ("files", ("subdistricts.csv", subdistricts_csv.encode("utf-8"), "text/csv")),
        ("files", ("districts.csv", districts_csv.encode("utf-8"), "text/csv")),
    ]

    preview = client.post(
        "/api/v1/admin/india/import-lgd-batch",
        headers=admin_headers,
        files=files,
        data={"dry_run": "true"},
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert pdata["dry_run"] is True
    assert pdata["new_records"] == 3  # 1 district + 1 ULB + 1 GP
    assert pdata["duplicate_lgd_codes"] == 1
    assert pdata["missing_parent_relationships"] == 1
    detected = {f["filename"]: f["detected_dataset_type"] for f in pdata["files"]}
    assert detected == {
        "districts.csv": "districts",
        "subdistricts.csv": "sub_districts",
        "ulb.csv": "urban_local_bodies",
        "rural.csv": "rural_local_bodies",
    }

    # Commit batch
    commit = client.post(
        "/api/v1/admin/india/import-lgd-batch",
        headers=admin_headers,
        files=files,
        data={"dry_run": "false"},
    )
    assert commit.status_code == 200
    assert commit.json()["new_records"] == 3

    # Verify ULB & GP created with LGD codes, then attach & verify boundary
    jurs = client.get("/api/v1/admin/jurisdictions", headers=admin_headers).json()
    ulb = next(j for j in jurs if j["lgd_code"] == "880001")
    assert ulb["authority_type"] == "municipal_council"
    assert ulb["ward_or_zone"] == "Municipal Council"

    bnd = client.post(
        f"/api/v1/admin/jurisdictions/{ulb['id']}/boundaries",
        headers=admin_headers,
        json={"geojson": _box_polygon(76.10, 30.10, 76.20, 30.20), "source": "LGD Test"},
    ).json()
    client.post(
        f"/api/v1/admin/boundaries/{bnd['id']}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED"},
    )

    # Re-importing updated ULB name via LGD code preserves UUID and verified boundary!
    ulb_update_csv = (
        "State Code,District Code,Local Body Code,Local Body Name (In English),Local Body Type Name\n"
        "03,9901,880001,Test Municipal Council Alpha Renamed,Municipal Council\n"
    )
    upsert = client.post(
        "/api/v1/admin/india/import-lgd-batch",
        headers=admin_headers,
        files=[("files", ("ulb_update.csv", ulb_update_csv.encode("utf-8"), "text/csv"))],
        data={"dry_run": "false"},
    )
    assert upsert.status_code == 200
    assert upsert.json()["existing_records"] == 1
    assert upsert.json()["new_records"] == 0

    jurs_after = client.get("/api/v1/admin/jurisdictions", headers=admin_headers).json()
    ulb_after = next(j for j in jurs_after if j["lgd_code"] == "880001")
    assert ulb_after["id"] == ulb["id"]
    assert ulb_after["name"] == "Test Municipal Council Alpha Renamed"
    assert ulb_after["has_active_boundary"] is True

    # Import history contains committed session
    hist = client.get("/api/v1/admin/india/import-history", headers=admin_headers)
    assert hist.status_code == 200
    assert any(h["action"] == "lgd_csv_batch_imported" for h in hist.json())


def test_lgd_parquet_dry_run_and_commit(client, admin_headers, tmp_path):
    """Test Parquet dry-run rollback, unpadded state_code matching, ambiguity flags, and UUID preservation."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    ulb_tbl = pa.table(
        {
            "local_body_code": ["990001", "990002", "990003"],
            "local_body_version": pa.array([1, 1, 1], type=pa.int32()),
            "local_body_name": ["Parquet MC Safe", "Parquet MultiDist ULB", "Parquet MissingDist ULB"],
            "local_body_name_local": ["", "", ""],
            "local_body_type_code": ["4", "5", "7"],
            "local_body_census_2011_code": ["", "", ""],
            "state_code": ["3", "3", "3"],  # unpadded '3' -> '03' Punjab
            "state_name": ["Punjab", "Punjab", "Punjab"],
        }
    )
    pq.write_table(ulb_tbl, tmp_path / "urban_local_bodies.test.parquet")

    cov_tbl = pa.table(
        {
            "local_body_code": ["990001", "990002", "990002"],
            "local_body_name": ["Parquet MC Safe", "Parquet MultiDist ULB", "Parquet MultiDist ULB"],
            "district_code": ["9910", "9910", "9911"],
            "district_name": ["Parquet Dist One", "Parquet Dist One", "Parquet Dist Two"],
            "subdistrict_code": ["1", "2", "3"],
            "subdistrict_name": ["Sub1", "Sub2", "Sub3"],
            "village_code": ["1", "2", "3"],
            "village_name": ["V1", "V2", "V3"],
            "state_name": ["Punjab", "Punjab", "Punjab"],
            "local_body_census_2011_code": ["", "", ""],
        }
    )
    pq.write_table(cov_tbl, tmp_path / "statewise_ulbs_coverage.test.parquet")

    # 1. Dry-run must NOT mutate the database
    dry = client.post(
        "/api/v1/admin/india/import-lgd-parquet",
        headers=admin_headers,
        json={"parquet_dir": str(tmp_path), "dry_run": True},
    )
    assert dry.status_code == 200, dry.text
    d = dry.json()
    assert d["dry_run"] is True
    assert d["new_ulbs"] == 1
    assert d["ulbs_manual_review"] == 2  # 1 multi-district + 1 missing coverage

    jurs_before = client.get("/api/v1/admin/jurisdictions", headers=admin_headers).json()
    assert not any(j["lgd_code"] == "990001" for j in jurs_before)

    # 2. Commit import
    commit = client.post(
        "/api/v1/admin/india/import-lgd-parquet",
        headers=admin_headers,
        json={"parquet_dir": str(tmp_path), "dry_run": False},
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["new_ulbs"] == 1
    assert commit.json()["ulbs_manual_review"] == 2

    jurs_after = client.get("/api/v1/admin/jurisdictions", headers=admin_headers).json()
    safe = next(j for j in jurs_after if j["lgd_code"] == "990001")
    assert safe["authority_type"] == "municipal_corporation"
    assert safe["state"] == "Punjab"
    assert safe["district"] == "Parquet Dist One"
    assert safe["has_active_boundary"] is False

    # 3. Re-import preserves existing UUID
    reimport = client.post(
        "/api/v1/admin/india/import-lgd-parquet",
        headers=admin_headers,
        json={"parquet_dir": str(tmp_path), "dry_run": False},
    )
    assert reimport.status_code == 200
    assert reimport.json()["existing_ulbs"] == 1
    assert reimport.json()["new_ulbs"] == 0
    jurs_re = client.get("/api/v1/admin/jurisdictions", headers=admin_headers).json()
    assert next(j for j in jurs_re if j["lgd_code"] == "990001")["id"] == safe["id"]


def test_phase6_rajpura_boundary_edge_reverse_isolation_and_unassigned_official(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    """Phase 6 synthetic boundary tests: Rajpura, exact boundary edge, reverse isolation, and unassigned official."""
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    # Synthetic bounding-box fixtures (clearly synthetic, NOT official GIS polygons)
    banur, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Municipal Council Banur (Synthetic Fixture)",
        code=f"SYN-BANUR-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        state="Punjab",
        district="S.A.S Nagar",
        city="Banur",
        bbox=(76.68, 30.52, 76.74, 30.58),
    )
    rajpura, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Municipal Council Rajpura (Synthetic Fixture)",
        code=f"SYN-RAJPURA-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_council",
        state="Punjab",
        district="Patiala",
        city="Rajpura",
        bbox=(76.56, 30.46, 76.63, 30.51),
    )
    chd, _ = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="Municipal Corporation Chandigarh (Synthetic Fixture)",
        code=f"SYN-CHD-{uuid.uuid4().hex[:6]}",
        authority_type="municipal_corporation",
        state="Chandigarh",
        district="Chandigarh",
        city="Chandigarh",
        bbox=(76.75, 30.70, 76.84, 30.78),
    )

    # 1. Point inside Rajpura synthetic boundary
    r_rajpura = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Rajpura market road", "description": "Broken curb", "latitude": 30.48, "longitude": 76.59},
    )
    assert r_rajpura.status_code == 201, r_rajpura.text
    assert r_rajpura.json()["jurisdiction_id"] == rajpura["id"]
    assert r_rajpura.json()["routing_status"] == "MATCHED"

    # 2. Point exactly on Banur's southern boundary edge (lat=30.52, lng=76.71)
    r_edge = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Banur edge drain", "description": "Edge test", "latitude": 30.52, "longitude": 76.71},
    )
    assert r_edge.status_code == 201, r_edge.text
    assert r_edge.json()["jurisdiction_id"] == banur["id"]
    assert r_edge.json()["routing_status"] == "MATCHED"

    # 3. Chandigarh official cannot access Banur or Rajpura complaints
    chd_off = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Chandigarh Reverse Check Officer",
            "email": f"chd-rev-{uuid.uuid4()}@gov.example.com",
            "employee_id": f"EMP-CHDR-{uuid.uuid4().hex[:6]}",
            "designation": "Inspector",
            "jurisdiction_ids": [chd["id"]],
            "temporary_password": "TempPassReverse123!",
        },
    )
    assert chd_off.status_code == 201
    chd_headers = {"Authorization": f"Bearer {create_access_token(uuid.UUID(chd_off.json()['official']['user_id']))}"}
    client.put(
        "/api/v1/auth/me/password",
        headers=chd_headers,
        json={"current_password": "TempPassReverse123!", "new_password": "NewPassReverse123!"},
    )
    assert client.get(f"/api/v1/reports/{r_edge.json()['id']}", headers=chd_headers).status_code == 403
    assert client.get(f"/api/v1/reports/{r_rajpura.json()['id']}", headers=chd_headers).status_code == 403

    # 4. Unassigned approved official sees zero reports and gets 403 on direct report/jurisdiction access
    unassigned = User(
        name="Unassigned Officer",
        email=f"unassigned-{uuid.uuid4()}@gov.example.com",
        password_hash="x-hash",
        role="official",
        approval_status="approved",
        email_verified=True,
        is_active=True,
        must_change_password=False,
    )
    db_session.add(unassigned)
    db_session.flush()
    unassigned_headers = {"Authorization": f"Bearer {create_access_token(unassigned.id)}"}

    list_res = client.get("/api/v1/reports", headers=unassigned_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 0
    assert list_res.json()["items"] == []
    assert client.get(f"/api/v1/reports/{r_rajpura.json()['id']}", headers=unassigned_headers).status_code == 403
    assert client.get("/api/v1/reports", headers=unassigned_headers, params={"jurisdiction_id": banur["id"]}).status_code == 403


def test_milestone_real_chandigarh_boundary_and_chitkara_unmapped(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    """Real-data test using DataMeet Chandigarh_Boundary.geojson (CC BY-SA 2.5 India) and real Chitkara University coordinates."""
    import json
    from pathlib import Path

    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    fixture_path = Path(__file__).parent / "fixtures" / "chandigarh_datameet.geojson"
    real_geojson = json.loads(fixture_path.read_text(encoding="utf-8"))

    # Create the 3 pilot jurisdictions using their verified LGD codes
    chd_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Chandigarh Municipal Corporation",
            "code": f"REAL-CHD-{uuid.uuid4().hex[:6]}",
            "lgd_code": "276386",
            "authority_type": "municipal_corporation",
            "state": "Chandigarh",
            "district": "Chandigarh",
            "city": "Chandigarh",
        },
    )
    assert chd_res.status_code == 201, chd_res.text
    chd = chd_res.json()

    banur_res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Banur Municipal Council",
            "code": f"REAL-BANUR-{uuid.uuid4().hex[:6]}",
            "lgd_code": "248404",
            "authority_type": "municipal_council",
            "state": "Punjab",
            "district": "S.A.S Nagar",
            "city": "Banur",
        },
    )
    assert banur_res.status_code == 201, banur_res.text
    banur = banur_res.json()

    # 1. Upload real Chandigarh boundary -> MUST remain PENDING and NOT route until Super Admin verifies
    up_res = client.post(
        f"/api/v1/admin/jurisdictions/{chd['id']}/boundaries",
        headers=admin_headers,
        json={
            "geojson": real_geojson,
            "source": "DataMeet Municipal Spatial Data (Chandigarh_Boundary.geojson)",
            "source_crs": "EPSG:4326",
            "source_url": "https://github.com/datameet/Municipal_Spatial_Data/blob/master/Chandigarh/Chandigarh_Boundary.geojson",
            "license_terms": "CC BY-SA 2.5 India",
        },
    )
    assert up_res.status_code == 201, up_res.text
    boundary = up_res.json()
    assert boundary["verification_status"] == "PENDING"
    assert boundary["is_active"] is False

    # While PENDING, Sector 17 Chandigarh (30.7415, 76.7785) must stay UNMAPPED
    pending_r = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Sector 17 while pending", "description": "Pending test", "latitude": 30.7415, "longitude": 76.7785},
    ).json()
    assert pending_r["routing_status"] == "UNMAPPED"
    assert pending_r["jurisdiction_id"] is None

    # 2. Super Admin verifies & activates real Chandigarh boundary
    ver_res = client.post(
        f"/api/v1/admin/boundaries/{boundary['id']}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED", "verification_notes": "Verified DataMeet Chandigarh boundary"},
    )
    assert ver_res.status_code == 200, ver_res.text
    assert ver_res.json()["verification_status"] == "VERIFIED"
    assert ver_res.json()["is_active"] is True

    # 3. Real Chandigarh Sector 17 coordinates -> MATCHED to Chandigarh MC
    chd_r = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Sector 17 Plaza drain", "description": "Real boundary test", "latitude": 30.7415, "longitude": 76.7785},
    ).json()
    assert chd_r["routing_status"] == "MATCHED"
    assert chd_r["jurisdiction_id"] == chd["id"]
    db_chd_r = db_session.get(Report, uuid.UUID(chd_r["id"]))
    assert db_chd_r is not None
    assert str(db_chd_r.boundary_version_id) == boundary["id"]

    # 4. Real Chitkara University, Rajpura coordinates (30.5157119, 76.6591946) -> MUST be UNMAPPED
    chitkara_r = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={"title": "Chitkara campus road", "description": "Jansla/Rajpura area", "latitude": 30.5157119, "longitude": 76.6591946},
    ).json()
    assert chitkara_r["routing_status"] == "UNMAPPED"
    assert chitkara_r["jurisdiction_id"] is None

    # 5. Banur official isolation against real Chandigarh complaint
    banur_off = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Banur Pilot Officer",
            "email": f"banur-pilot-{uuid.uuid4()}@gov.example.com",
            "employee_id": f"EMP-BNRP-{uuid.uuid4().hex[:6]}",
            "designation": "EO",
            "jurisdiction_ids": [banur["id"]],
            "temporary_password": "TempBanurPilot123!",
        },
    ).json()
    banur_headers = {"Authorization": f"Bearer {create_access_token(uuid.UUID(banur_off['official']['user_id']))}"}
    client.put(
        "/api/v1/auth/me/password",
        headers=banur_headers,
        json={"current_password": "TempBanurPilot123!", "new_password": "NewBanurPilot123!"},
    )
    assert client.get(f"/api/v1/reports/{chd_r['id']}", headers=banur_headers).status_code == 403
    assert client.get("/api/v1/reports", headers=banur_headers).json()["total"] == 0


def test_national_architecture_departments_boundaries_and_admin_scopes(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    """Test DepartmentResponsibilityRule, boundary validation_report/simplified_geojson, and State/District Admin scopes."""
    from app.models import (
        DepartmentResponsibilityRule,
        IndiaDistrict,
        IndiaState,
        IndiaSubDistrict,
        IndiaVillage,
        Jurisdiction,
        JurisdictionBoundary,
        JurisdictionDistrict,
    )
    from app.services.jurisdiction_access import ensure_admin_jurisdiction_scope

    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    # 1. Create jurisdiction + verified synthetic boundary, check validation_report & simplified_geojson
    jur, boundary = _create_jurisdiction_with_boundary(
        client,
        admin_headers,
        name="National Architecture Test Corp",
        code=f"NAT-TEST-{uuid.uuid4().hex[:6]}",
        authority_type="development_authority",
        state="Punjab",
        district="S.A.S Nagar",
        city="Mohali",
        bbox=(76.68, 30.68, 76.74, 30.72),
    )
    b_row = db_session.get(JurisdictionBoundary, uuid.UUID(boundary["id"]))
    assert b_row is not None
    assert b_row.geometry_type == "Polygon"
    assert b_row.validation_report is not None
    assert b_row.validation_report["geometry_valid"] is True
    assert b_row.simplified_geojson is not None

    # 2. Custom DepartmentResponsibilityRule overrides default department
    db_session.add(
        DepartmentResponsibilityRule(
            jurisdiction_id=uuid.UUID(jur["id"]),
            issue_category="road_damage",
            department_name="GMADA Special Roads Division",
            priority=200,
        )
    )
    db_session.flush()

    r_road = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Sector 70 pothole",
            "description": "Road cave-in",
            "category": "road_damage",
            "latitude": 30.70,
            "longitude": 76.71,
        },
    ).json()
    assert r_road["jurisdiction_id"] == jur["id"]
    assert r_road["assigned_department"] == "GMADA Special Roads Division"

    r_garbage = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Sector 70 waste",
            "description": "Overflowing bin",
            "category": "garbage",
            "latitude": 30.70,
            "longitude": 76.71,
        },
    ).json()
    assert r_garbage["assigned_department"] == "Sanitation & Solid Waste Management"

    # 3. Sub-district, village, and multi-district join persistence + State/District Admin scoping
    st = IndiaState(name=f"TestState-{uuid.uuid4().hex[:4]}", state_type="state", lgd_code=f"9{uuid.uuid4().hex[:4]}")
    db_session.add(st)
    db_session.flush()
    dist1 = IndiaDistrict(state_id=st.id, name="TestDist1", lgd_code=f"D1{uuid.uuid4().hex[:4]}")
    dist2 = IndiaDistrict(state_id=st.id, name="TestDist2", lgd_code=f"D2{uuid.uuid4().hex[:4]}")
    db_session.add_all([dist1, dist2])
    db_session.flush()
    sub = IndiaSubDistrict(state_id=st.id, district_id=dist1.id, name="TestTehsil", lgd_code=f"SD{uuid.uuid4().hex[:4]}")
    db_session.add(sub)
    db_session.flush()
    vil = IndiaVillage(state_id=st.id, district_id=dist1.id, sub_district_id=sub.id, name="TestVillage", lgd_code=f"VL{uuid.uuid4().hex[:4]}")
    db_session.add(vil)

    j_obj = Jurisdiction(
        name="MultiDist Authority",
        code=f"MD-{uuid.uuid4().hex[:6]}",
        authority_type="district_panchayat",
        state_id=st.id,
        district_id=dist1.id,
        state=st.name,
        district=dist1.name,
        city=dist1.name,
    )
    db_session.add(j_obj)
    db_session.flush()
    db_session.add(JurisdictionDistrict(jurisdiction_id=j_obj.id, district_id=dist1.id))
    db_session.add(JurisdictionDistrict(jurisdiction_id=j_obj.id, district_id=dist2.id))

    state_admin = User(
        name="State Admin",
        email=f"sadmin-{uuid.uuid4()}@gov.example.com",
        password_hash="x",
        role="admin",
        admin_scope="state",
        managed_state_id=st.id,
        approval_status="approved",
        email_verified=True,
    )
    dist_admin = User(
        name="District Admin",
        email=f"dadmin-{uuid.uuid4()}@gov.example.com",
        password_hash="x",
        role="admin",
        admin_scope="district",
        managed_district_id=dist2.id,
        approval_status="approved",
        email_verified=True,
    )
    db_session.add_all([state_admin, dist_admin])
    db_session.flush()

    assert ensure_admin_jurisdiction_scope(state_admin, j_obj) is True
    assert ensure_admin_jurisdiction_scope(dist_admin, j_obj) is False  # j_obj primary district is dist1


def test_four_location_pilot_routing_and_isolation(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    """Four-location pilot test: real Chandigarh GeoJSON + synthetic Banur/Rajpura/Mohali/out-of-pilot boxes."""
    import json
    from pathlib import Path

    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")
    monkeypatch.setenv("PILOT_MODE_ENABLED", "true")

    real_chd = json.loads(
        (Path(__file__).parent / "fixtures" / "chandigarh_datameet.geojson").read_text(encoding="utf-8")
    )

    # 1. Real Chandigarh MC (LGD 276386) with real DataMeet boundary
    chd = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Chandigarh Municipal Corporation",
            "code": f"PILOT-CHD-{uuid.uuid4().hex[:6]}",
            "lgd_code": "276386",
            "authority_type": "municipal_corporation",
            "state": "Chandigarh",
            "district": "Chandigarh",
            "city": "Chandigarh",
        },
    ).json()
    chd_b = client.post(
        f"/api/v1/admin/jurisdictions/{chd['id']}/boundaries",
        headers=admin_headers,
        json={"geojson": real_chd, "source": "DataMeet Chandigarh_Boundary.geojson", "source_crs": "EPSG:4326"},
    ).json()
    client.post(
        f"/api/v1/admin/boundaries/{chd_b['id']}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED"},
    )

    # 2. Synthetic fixtures for Banur (248404), Rajpura (248403), Mohali (248325), and out-of-pilot Delhi
    def _make_pilot(name, lgd, atype, dist, city, bbox):
        j = client.post(
            "/api/v1/admin/jurisdictions",
            headers=admin_headers,
            json={
                "name": name,
                "code": f"PILOT-{lgd}-{uuid.uuid4().hex[:5]}",
                "lgd_code": lgd,
                "authority_type": atype,
                "state": "Punjab",
                "district": dist,
                "city": city,
            },
        ).json()
        b = client.post(
            f"/api/v1/admin/jurisdictions/{j['id']}/boundaries",
            headers=admin_headers,
            json={"geojson": _box_polygon(*bbox), "source": "Synthetic Pilot Test Fixture"},
        ).json()
        client.post(
            f"/api/v1/admin/boundaries/{b['id']}/verify",
            headers=admin_headers,
            json={"verification_status": "VERIFIED"},
        )
        return j

    banur = _make_pilot("Banur MC (Synthetic)", "248404", "municipal_council", "S.A.S Nagar", "Banur", (76.68, 30.52, 76.74, 30.58))
    rajpura = _make_pilot("Rajpura MC (Synthetic)", "248403", "municipal_council", "Patiala", "Rajpura", (76.56, 30.46, 76.63, 30.51))
    mohali = _make_pilot("S.A.S.Nagar - Mohali MC (Synthetic)", "248325", "municipal_corporation", "S.A.S Nagar", "Mohali", (76.67, 30.66, 76.74, 30.73))
    _outside = _make_pilot("Delhi Outside Pilot (Synthetic)", "999999", "municipal_corporation", "New Delhi", "New Delhi", (77.15, 28.58, 77.26, 28.68))

    # Submit complaints in each of the 4 pilot areas + Chitkara + outside pilot
    r_chd = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Chd Sector 17", "description": "Real", "category": "road_damage", "latitude": 30.7415, "longitude": 76.7785}).json()
    r_bnr = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Banur", "description": "Syn", "category": "garbage", "latitude": 30.55, "longitude": 76.71}).json()
    r_rjp = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Rajpura", "description": "Syn", "category": "streetlight", "latitude": 30.48, "longitude": 76.59}).json()
    r_mhl = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Mohali", "description": "Syn", "category": "road_damage", "latitude": 30.69, "longitude": 76.71}).json()
    r_chitkara = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Chitkara", "description": "Jansla", "latitude": 30.5157119, "longitude": 76.6591946}).json()
    r_delhi = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Delhi", "description": "Outside pilot", "latitude": 28.63, "longitude": 77.21}).json()

    assert r_chd["jurisdiction_id"] == chd["id"] and r_chd["routing_status"] == "MATCHED"
    assert r_bnr["jurisdiction_id"] == banur["id"] and r_bnr["routing_status"] == "MATCHED"
    assert r_rjp["jurisdiction_id"] == rajpura["id"] and r_rjp["routing_status"] == "MATCHED"
    assert r_mhl["jurisdiction_id"] == mohali["id"] and r_mhl["routing_status"] == "MATCHED"
    assert r_chitkara["jurisdiction_id"] is None and r_chitkara["routing_status"] == "PILOT_OUT_OF_COVERAGE"
    assert r_delhi["jurisdiction_id"] is None and r_delhi["routing_status"] == "PILOT_OUT_OF_COVERAGE"

    # Super Admin UNMAPPED_QUEUE includes PILOT_OUT_OF_COVERAGE
    q_ids = {x["id"] for x in client.get("/api/v1/admin/reports", headers=admin_headers, params={"routing_status": "UNMAPPED_QUEUE"}).json()["items"]}
    assert r_chitkara["id"] in q_ids and r_delhi["id"] in q_ids

    # 4-way official isolation
    def _make_off(jur_id, tag):
        res = client.post(
            "/api/v1/admin/official-accounts",
            headers=admin_headers,
            json={
                "name": f"Officer {tag}",
                "email": f"off-{tag}-{uuid.uuid4()}@gov.example.com",
                "employee_id": f"EMP-{tag}-{uuid.uuid4().hex[:5]}",
                "designation": "EO",
                "jurisdiction_ids": [jur_id],
                "temporary_password": "PilotTempPassword123!",
            },
        ).json()
        hdr = {"Authorization": f"Bearer {create_access_token(uuid.UUID(res['official']['user_id']))}"}
        client.put("/api/v1/auth/me/password", headers=hdr, json={"current_password": "PilotTempPassword123!", "new_password": "PilotNewPassword123!"})
        return hdr

    h_chd = _make_off(chd["id"], "CHD")
    h_bnr = _make_off(banur["id"], "BNR")
    h_rjp = _make_off(rajpura["id"], "RJP")
    h_mhl = _make_off(mohali["id"], "MHL")

    pairs = [(h_chd, r_chd), (h_bnr, r_bnr), (h_rjp, r_rjp), (h_mhl, r_mhl)]
    for hdr, own_r in pairs:
        ids = {x["id"] for x in client.get("/api/v1/reports", headers=hdr).json()["items"]}
        assert ids == {own_r["id"]}
        for _, other_r in pairs:
            if other_r["id"] != own_r["id"]:
                assert client.get(f"/api/v1/reports/{other_r['id']}", headers=hdr).status_code == 403


def test_chandigarh_real_polygon_comprehensive_routing(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    """Real-data Chandigarh readiness test: real DataMeet polygon only (Banur/Rajpura/Mohali stay BLOCKED_PENDING_DATA)."""
    import json
    from pathlib import Path

    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")
    monkeypatch.setenv("PILOT_MODE_ENABLED", "true")

    real_chd = json.loads(
        (Path(__file__).parent / "fixtures" / "chandigarh_datameet.geojson").read_text(encoding="utf-8")
    )

    # Only Chandigarh has a verified real boundary; Banur, Rajpura, Mohali have NO synthetic polygons
    chd = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Chandigarh Municipal Corporation",
            "code": f"PROD-CHD-{uuid.uuid4().hex[:6]}",
            "lgd_code": "276386",
            "authority_type": "municipal_corporation",
            "state": "Chandigarh",
            "district": "Chandigarh",
            "city": "Chandigarh",
        },
    ).json()

    up = client.post(
        f"/api/v1/admin/jurisdictions/{chd['id']}/boundaries",
        headers=admin_headers,
        json={
            "geojson": real_chd,
            "source": "DataMeet Municipal Spatial Data",
            "source_crs": "EPSG:4326",
            "source_url": "https://github.com/datameet/Municipal_Spatial_Data/blob/master/Chandigarh/Chandigarh_Boundary.geojson",
            "license_terms": "CC BY-SA 2.5 India",
        },
    )
    assert up.status_code == 201
    b_id = up.json()["id"]
    assert up.json()["verification_status"] == "PENDING"
    assert up.json()["is_active"] is False
    assert up.json()["area_sq_km"] == pytest.approx(115.5, abs=1.0)

    # Super Admin verifies & activates Chandigarh boundary
    ver = client.post(
        f"/api/v1/admin/boundaries/{b_id}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED", "verification_notes": "Approved for Chandigarh pilot"},
    )
    assert ver.status_code == 200
    assert ver.json()["is_active"] is True
    edge_lng, edge_lat = ver.json()["geojson"]["coordinates"][0][0]

    # Inspect version history & audit logs
    hist = client.get(f"/api/v1/admin/jurisdictions/{chd['id']}/boundaries", headers=admin_headers)
    assert hist.status_code == 200 and len(hist.json()) == 1
    logs = client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert any(l["action"] == "boundary_verified" for l in logs.json())

    # Multiple real points inside Chandigarh + exact boundary-edge vertex
    for label, lat, lng in [
        ("Sector 17", 30.7415, 76.7785),
        ("Sukhna Lake / Sector 6", 30.7421, 76.8188),
        ("Sector 43 ISBT", 30.7166, 76.7435),
        ("Real Boundary Edge Vertex", edge_lat, edge_lng),
    ]:
        r = client.post(
            "/api/v1/reports",
            headers=auth_headers,
            json={"title": f"Real {label}", "description": "Real boundary check", "latitude": lat, "longitude": lng},
        ).json()
        assert r["routing_status"] == "MATCHED", f"{label} failed: {r}"
        assert r["jurisdiction_id"] == chd["id"]

    # Points outside Chandigarh (Panchkula, Mohali, Banur, Rajpura, Chitkara University) -> PILOT_OUT_OF_COVERAGE
    for label, lat, lng in [
        ("Panchkula", 30.6942, 76.8606),
        ("Mohali", 30.6909, 76.7115),
        ("Banur", 30.5559, 76.7173),
        ("Rajpura", 30.4777, 76.5938),
        ("Chitkara University", 30.5157119, 76.6591946),
    ]:
        r = client.post(
            "/api/v1/reports",
            headers=auth_headers,
            json={"title": f"Outside {label}", "description": "Out of coverage check", "latitude": lat, "longitude": lng},
        ).json()
        assert r["routing_status"] == "PILOT_OUT_OF_COVERAGE", f"{label} should be PILOT_OUT_OF_COVERAGE: {r}"
        assert r["jurisdiction_id"] is None


def test_demo_boundaries_five_authorities_and_chitkara_portal(
    client, db_session, admin_headers, auth_headers, monkeypatch
):
    """Covers all 12 Part-9 requirements for demo boundaries, 5 authorities, and Chitkara campus portal."""
    from app.models import JurisdictionBoundary

    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "false")

    # 11. Demo mode disabled by default
    monkeypatch.delenv("DEMO_BOUNDARIES_ENABLED", raising=False)
    disabled_res = client.post("/api/v1/admin/demo/seed", headers=admin_headers)
    assert disabled_res.status_code == 403
    assert disabled_res.json()["error"]["code"] == "DEMO_BOUNDARIES_DISABLED"

    # Enable demo mode for non-production test
    monkeypatch.setenv("DEMO_BOUNDARIES_ENABLED", "true")
    seed_res = client.post("/api/v1/admin/demo/seed", headers=admin_headers)
    assert seed_res.status_code == 200, seed_res.text
    seed = seed_res.json()
    assert len(seed["authorities"]) == 5
    assert len(seed["accounts"]) == 5

    # Log in all 5 accounts and force password change on first login
    hdrs = {}
    for acc in seed["accounts"]:
        temp_pw = acc["temporary_password"]
        assert temp_pw is not None and acc["must_change_password"] is True
        tok = client.post("/api/v1/auth/login", json={"email": acc["email"], "password": temp_pw}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        assert client.get("/api/v1/reports", headers=h).status_code == 403  # PASSWORD_CHANGE_REQUIRED
        pw_ch = client.put(
            "/api/v1/auth/me/password",
            headers=h,
            json={"current_password": temp_pw, "new_password": "DemoStrongPassword123!"},
        )
        assert pw_ch.status_code == 204
        hdrs[acc["employee_id"]] = h

    # 10. Synthetic boundaries CANNOT be activated as official VERIFIED production boundaries
    demo_b = db_session.query(JurisdictionBoundary).filter_by(verification_status="DEMO_ONLY").first()
    assert demo_b is not None and demo_b.is_official is False
    forbid_verify = client.post(
        f"/api/v1/admin/boundaries/{demo_b.id}/verify",
        headers=admin_headers,
        json={"verification_status": "VERIFIED"},
    )
    assert forbid_verify.status_code == 400
    assert forbid_verify.json()["error"]["code"] == "DEMO_BOUNDARY_CANNOT_BE_OFFICIAL"

    # 1 & 2. GPS inside each of the 4 municipal demo polygons + Chitkara campus polygon
    r_bnr = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Banur road", "description": "Demo", "category": "road_damage", "latitude": 30.555, "longitude": 76.720}).json()
    r_rjp = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Rajpura drain", "description": "Demo", "category": "garbage", "latitude": 30.480, "longitude": 76.595}).json()
    r_mhl = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Mohali light", "description": "Demo", "category": "streetlight", "latitude": 30.690, "longitude": 76.710}).json()
    r_chd = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Chandigarh Sec 17", "description": "Demo", "category": "road_damage", "latitude": 30.7415, "longitude": 76.7785}).json()
    r_chit = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Turing Block AC broken",
            "description": "Classroom cooling issue",
            "category": "classroom_infrastructure",
            "latitude": 30.5157,
            "longitude": 76.6592,
            "reported_institution_code": "CHITKARA_UNIVERSITY",
            "student_affiliation": "B.E. CSE 3rd Year",
        },
    ).json()

    assert r_bnr["routing_status"] == "MATCHED_DEMO" and r_bnr["authority_type"] == "MUNICIPAL"
    assert r_rjp["routing_status"] == "MATCHED_DEMO" and r_rjp["authority_type"] == "MUNICIPAL"
    assert r_mhl["routing_status"] == "MATCHED_DEMO" and r_mhl["authority_type"] == "MUNICIPAL"
    assert r_chd["routing_status"] == "MATCHED_DEMO" and r_chd["authority_type"] == "MUNICIPAL"
    assert r_chit["routing_status"] == "MATCHED_DEMO" and r_chit["authority_type"] == "INSTITUTION"
    assert r_chit["institution_id"] is not None

    # 3. Outside all demo boundaries -> UNMAPPED
    r_out = client.post("/api/v1/reports", headers=auth_headers, json={"title": "Ambala highway", "description": "Out", "latitude": 30.35, "longitude": 76.85}).json()
    assert r_out["routing_status"] == "UNMAPPED" and r_out["jurisdiction_id"] is None

    # 5. Student affiliation does NOT override GPS (submitted from Mohali -> routes to Mohali, not Chitkara)
    r_aff_mhl = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json={
            "title": "Mohali Phase 7 pothole",
            "description": "Student off-campus",
            "latitude": 30.690,
            "longitude": 76.710,
            "reported_institution_code": "CHITKARA_UNIVERSITY",
            "student_affiliation": "Hostel Student",
        },
    ).json()
    assert r_aff_mhl["jurisdiction_id"] == r_mhl["jurisdiction_id"]
    assert r_aff_mhl["authority_type"] == "MUNICIPAL"
    assert r_aff_mhl["institution_id"] is None

    # 4. Chitkara University Admin dashboard shows campus complaint & KPIs
    uni_dash = client.get("/api/v1/university/dashboard", headers=hdrs["DEMO-EMP-CHIT"])
    assert uni_dash.status_code == 200
    assert uni_dash.json()["institution"]["code"] == "CHITKARA_UNIVERSITY"
    assert uni_dash.json()["kpis"]["total"] == 1
    assert uni_dash.json()["reports"][0]["id"] == r_chit["id"]

    # 6, 7, 8. Strict isolation across University Admin and 4 Municipal officials
    assert client.get(f"/api/v1/reports/{r_bnr['id']}", headers=hdrs["DEMO-EMP-CHIT"]).status_code == 403
    assert client.get(f"/api/v1/reports/{r_rjp['id']}", headers=hdrs["DEMO-EMP-CHIT"]).status_code == 403
    assert client.get(f"/api/v1/reports/{r_chit['id']}", headers=hdrs["DEMO-EMP-BNR"]).status_code == 403
    assert client.get(f"/api/v1/reports/{r_rjp['id']}", headers=hdrs["DEMO-EMP-BNR"]).status_code == 403
    assert client.get("/api/v1/university/dashboard", headers=hdrs["DEMO-EMP-BNR"]).status_code == 403

    # 9. Super Admin can list all 5 accounts
    off_list = client.get("/api/v1/admin/official-accounts", headers=admin_headers)
    assert off_list.status_code == 200
    emails = {o["email"] for o in off_list.json()}
    assert {acc["email"] for acc in seed["accounts"]}.issubset(emails)


def test_advanced_official_provisioning_ids_csv_manual_map_and_login(
    client, db_session, admin_headers
):
    """Test HR/RJ/PB/CH auto IDs, non-reuse, designations, manual map polygon, multi-jurisdiction, and login by Official Login ID."""
    meta = client.get("/api/v1/admin/provisioning/metadata", headers=admin_headers)
    assert meta.status_code == 200
    desig_names = {d["name"] for d in meta.json()["designations"]}
    assert {"Municipal Commissioner", "Municipal Officer"}.issubset(desig_names)
    state_isos = {s["iso_code"] for s in meta.json()["states"] if s["iso_code"]}
    assert {"PB", "HR", "RJ", "CH"}.issubset(state_isos)

    j1 = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={"name": "Mohali MC", "code": f"ADV-MHL-{uuid.uuid4().hex[:5]}", "authority_type": "municipal_corporation", "state": "Punjab", "district": "S.A.S Nagar", "city": "Mohali"},
    ).json()
    j2 = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={"name": "Banur MC", "code": f"ADV-BNR-{uuid.uuid4().hex[:5]}", "authority_type": "municipal_council", "state": "Punjab", "district": "S.A.S Nagar", "city": "Banur"},
    ).json()

    # Manual map polygon -> MANUALLY_DEFINED_PENDING_VERIFICATION with area & perimeter
    man_b = client.post(
        f"/api/v1/admin/jurisdictions/{j1['id']}/manual-boundary",
        headers=admin_headers,
        json={"geojson": _box_polygon(76.67, 30.66, 76.74, 30.72), "source": "Manual Map Draw"},
    )
    assert man_b.status_code == 201, man_b.text
    assert man_b.json()["verification_status"] == "MANUALLY_DEFINED_PENDING_VERIFICATION"
    assert man_b.json()["area_sq_km"] > 0
    assert man_b.json()["perimeter_km"] > 0
    assert man_b.json()["is_active"] is False

    # Preview IDs for PB / SAS / mohali
    prev = client.get(
        "/api/v1/admin/provisioning/preview-ids",
        headers=admin_headers,
        params={"state_code": "PB", "district_code": "SAS", "authority_code": "mohali"},
    ).json()
    assert prev["official_login_id"] == "official.pb.sas.mohali.001"
    assert prev["employee_id"] == "PB-SAS-EMP-0001"

    # Provision PB official with multiple jurisdictions & auto IDs
    c1 = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Mohali Commissioner",
            "email": f"comm-{uuid.uuid4()}@gov.example.com",
            "mobile_number": "+91-9876543210",
            "state_code": "PB",
            "district_code": "SAS",
            "authority_code": "mohali",
            "external_employee_id": "GOV-PB-991",
            "designation": "Municipal Commissioner",
            "jurisdiction_ids": [j1["id"], j2["id"]],
            "primary_jurisdiction_id": j1["id"],
        },
    )
    assert c1.status_code == 201, c1.text
    d1 = c1.json()
    assert d1["official"]["official_login_id"] == "official.pb.sas.mohali.001"
    assert d1["official"]["employee_id"] == "PB-SAS-EMP-0001"
    assert len(d1["official"]["assigned_jurisdictions"]) == 2
    assert "temporary_password" in d1

    # Second official in same scope increments cleanly & never reuses
    c2 = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Mohali Officer 2",
            "email": f"off2-{uuid.uuid4()}@gov.example.com",
            "state_code": "PB",
            "district_code": "SAS",
            "authority_code": "mohali",
            "designation": "Municipal Officer",
            "jurisdiction_ids": [j1["id"]],
        },
    ).json()
    assert c2["official"]["official_login_id"] == "official.pb.sas.mohali.002"
    assert c2["official"]["employee_id"] == "PB-SAS-EMP-0002"

    # HR, RJ, CH ID generation
    c_hr = client.post("/api/v1/admin/official-accounts", headers=admin_headers, json={"name": "HR Off", "email": f"hr-{uuid.uuid4()}@gov.example.com", "state_code": "HR", "district_code": "GGM", "authority_code": "gurugram", "designation": "Municipal Officer", "jurisdiction_ids": [j1["id"]]}).json()
    c_rj = client.post("/api/v1/admin/official-accounts", headers=admin_headers, json={"name": "RJ Off", "email": f"rj-{uuid.uuid4()}@gov.example.com", "state_code": "RJ", "district_code": "JAI", "authority_code": "jaipur", "designation": "Municipal Officer", "jurisdiction_ids": [j1["id"]]}).json()
    c_ch = client.post("/api/v1/admin/official-accounts", headers=admin_headers, json={"name": "CH Off", "email": f"ch-{uuid.uuid4()}@gov.example.com", "state_code": "CH", "district_code": "CHD", "authority_code": "chandigarh", "designation": "Municipal Commissioner", "jurisdiction_ids": [j1["id"]]}).json()
    assert c_hr["official"]["employee_id"] == "HR-GGM-EMP-0001"
    assert c_rj["official"]["employee_id"] == "RJ-JAI-EMP-0001"
    assert c_ch["official"]["official_login_id"] == "official.ch.chandigarh.001"

    # Official can log in using official_login_id and is forced to change password
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "official.pb.sas.mohali.001", "password": d1["temporary_password"], "account_type": "official"},
    )
    assert login_res.status_code == 200, login_res.text
    tok = login_res.json()["access_token"]
    assert client.get("/api/v1/reports", headers={"Authorization": f"Bearer {tok}"}).status_code == 403  # PASSWORD_CHANGE_REQUIRED

    # Credential secrecy: GET /admin/official-accounts never exposes passwords
    listed = client.get("/api/v1/admin/official-accounts", headers=admin_headers).json()
    assert all("temporary_password" not in o and "password_hash" not in o for o in listed)


def test_india_states_and_dynamic_lgd_districts_directory(client, admin_headers):
    """Verify all 28 States + 8 UTs and dynamic LGD districts endpoints."""
    unauth_resp = client.get("/api/v1/locations/states")
    assert unauth_resp.status_code == 401

    states_resp = client.get("/api/v1/locations/states", headers=admin_headers)
    assert states_resp.status_code == 200
    states = states_resp.json()
    assert len(states) == 36

    only_states = [s for s in states if s["state_type"] == "state"]
    only_uts = [s for s in states if s["state_type"] == "union_territory"]
    assert len(only_states) == 28
    assert len(only_uts) == 8
    assert all(s.get("lgd_code") for s in states)

    # Punjab (LGD 03) -> 23 districts including S.A.S Nagar and Patiala
    pb_resp = client.get(
        "/api/v1/locations/districts",
        params={"state_code": "03"},
        headers=admin_headers,
    )
    assert pb_resp.status_code == 200
    pb_districts = pb_resp.json()
    assert len(pb_districts) == 23
    pb_names = {d["name"] for d in pb_districts}
    assert "Patiala" in pb_names
    assert any("S.A.S" in name or "SAS" in name for name in pb_names)
    assert all(d.get("lgd_code") for d in pb_districts)

    # Haryana (LGD 06) -> 23 districts
    hr_resp = client.get(
        "/api/v1/locations/districts",
        params={"state_code": "06"},
        headers=admin_headers,
    )
    assert hr_resp.status_code == 200
    assert len(hr_resp.json()) == 23

    # Chandigarh (LGD 04) -> 1 district (Chandigarh, LGD 44)
    ch_resp = client.get(
        "/api/v1/locations/districts",
        params={"state_code": "04"},
        headers=admin_headers,
    )
    assert ch_resp.status_code == 200
    ch_districts = ch_resp.json()
    assert len(ch_districts) == 1
    assert ch_districts[0]["name"] == "Chandigarh"
    assert ch_districts[0]["lgd_code"] == "44"

    # Invalid state code -> 404 STATE_NOT_FOUND
    bad_resp = client.get(
        "/api/v1/locations/districts",
        params={"state_code": "99"},
        headers=admin_headers,
    )
    assert bad_resp.status_code == 404
    body = bad_resp.json()
    code = (body.get("error") or body.get("detail") or {}).get("code")
    assert code == "STATE_NOT_FOUND"

    # Every single one of the 36 States/UTs has >= 1 district and total == 790
    total_districts = 0
    for st in states:
        d_resp = client.get(
            "/api/v1/locations/districts",
            params={"state_code": st["lgd_code"]},
            headers=admin_headers,
        )
        assert d_resp.status_code == 200
        d_list = d_resp.json()
        assert len(d_list) >= 1, f"{st['name']} has no districts"
        assert all(d["state_lgd_code"] == st["lgd_code"] for d in d_list)
        total_districts += len(d_list)
    assert total_districts == 790

    # Validation: cannot associate a district from Chandigarh (44) with Punjab (03)
    jur = client.post(
        "/api/v1/admin/jurisdictions",
        headers=admin_headers,
        json={
            "name": "Mohali Validation MC",
            "code": f"PB-SAS-VAL-{uuid.uuid4().hex[:5]}",
            "authority_type": "municipal_corporation",
            "city": "Mohali",
            "district": "SAS Nagar",
            "state": "Punjab",
        },
    ).json()
    mismatch_resp = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Mismatch Officer",
            "email": f"mismatch-{uuid.uuid4()}@gov.example.com",
            "state_code": "PB",
            "district_code": "CHD",
            "state_lgd_code": "03",
            "district_lgd_code": "44",
            "authority_code": "mohali",
            "designation": "Municipal Officer",
            "jurisdiction_ids": [jur["id"]],
        },
    )
    assert mismatch_resp.status_code == 422
    m_body = mismatch_resp.json()
    assert (m_body.get("error") or m_body.get("detail") or {}).get("code") == "DISTRICT_STATE_MISMATCH"

    # Matching Punjab (03) + Patiala LGD district succeeds & generates IDs
    patiala = next(d for d in pb_districts if d["name"] == "Patiala")
    ok_resp = client.post(
        "/api/v1/admin/official-accounts",
        headers=admin_headers,
        json={
            "name": "Patiala Validated Officer",
            "email": f"patiala-{uuid.uuid4()}@gov.example.com",
            "state_code": "PB",
            "district_code": patiala["short_code"],
            "state_lgd_code": "03",
            "district_lgd_code": patiala["lgd_code"],
            "authority_code": "rajpura",
            "designation": "Municipal Officer",
            "jurisdiction_ids": [jur["id"]],
        },
    )
    assert ok_resp.status_code == 201, ok_resp.text
    ok_data = ok_resp.json()["official"]
    assert ok_data["official_login_id"].startswith("official.pb.")
    assert ok_data["employee_id"].startswith("PB-")

