"""Automated tests for smart boundary collision prevention and geographic overlap validation."""

from __future__ import annotations

import json
import uuid

from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.user import User
from app.security import create_access_token, hash_password
from app.services.demo_seed import seed_demo_boundaries_and_authorities


def _auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _make_admin(db, email: str) -> User:
    u = User(
        name="Super Admin",
        email=email,
        password_hash=hash_password("StrongPass!123"),
        role="admin",
        approval_status="approved",
        email_verified=True,
        is_active=True,
    )
    db.add(u)
    db.flush()
    return u


def _box(min_lng: float, min_lat: float, max_lng: float, max_lat: float) -> dict:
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


def _create_jur(client, headers, name: str, code: str, auth_type: str = "municipal_corporation") -> dict:
    res = client.post(
        "/api/v1/admin/jurisdictions",
        headers=headers,
        json={
            "name": name,
            "code": f"{code}-{uuid.uuid4().hex[:5]}",
            "authority_type": auth_type,
            "state": "Punjab",
            "district": "Patiala",
            "city": "Rajpura",
            "hierarchy_level": 10 if auth_type == "institution" else 2,
            "priority": 100 if auth_type == "institution" else 50,
            "is_active": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_1_to_8_overlap_containment_crossing_and_shared_border(client, db_session, monkeypatch):
    """Cases 1-8: Reject overlaps, crossings, and containment; allow legitimate shared border."""
    monkeypatch.setenv("DEMO_BOUNDARIES_ENABLED", "true")
    admin = _make_admin(db_session, "admin.collision1@civicfix.example.com")
    headers = _auth_headers(admin)

    # Seed the 5 demo authorities (Chandigarh, Mohali, Banur, Rajpura, Chitkara)
    seed_demo_boundaries_and_authorities(db_session, actor=admin)

    # Look up seeded jurisdiction IDs
    jurs = client.get("/api/v1/admin/jurisdictions", headers=headers).json()
    by_code = {j["code"]: j["id"] for j in jurs}
    chd_id = by_code["DEMO-CH-CHD-276386"]
    mhl_id = by_code["DEMO-PB-MOHALI-248325"]
    bnr_id = by_code["DEMO-PB-BANUR-248404"]
    rjp_id = by_code["DEMO-PB-RAJPURA-248403"]
    chit_id = by_code["DEMO-INST-CHITKARA"]

    # 1. Mohali polygon fully inside Chandigarh (76.74-76.83, 30.70-30.77) -> rejected
    r1 = client.post(
        f"/api/v1/admin/jurisdictions/{mhl_id}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.75, 30.71, 76.78, 30.74)},
    )
    assert r1.status_code == 422
    assert r1.json()["error"]["code"] == "BOUNDARY_OVERLAP_CONFLICT"
    assert "Chandigarh" in r1.json()["error"]["message"]

    # 2. Banur polygon overlapping Chitkara (76.654-76.664, 30.512-30.519) -> rejected
    r2 = client.post(
        f"/api/v1/admin/jurisdictions/{bnr_id}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.656, 30.514, 76.670, 30.525)},
    )
    assert r2.status_code == 422
    assert "Chitkara" in r2.json()["error"]["message"]

    # 3. Rajpura polygon overlapping Chitkara -> rejected
    r3 = client.post(
        f"/api/v1/admin/jurisdictions/{rjp_id}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.650, 30.510, 76.660, 30.516)},
    )
    assert r3.status_code == 422
    assert "Chitkara" in r3.json()["error"]["message"]

    # 4. Banur overlapping Rajpura (76.57-76.63, 30.46-30.50) -> rejected
    r4 = client.post(
        f"/api/v1/admin/jurisdictions/{bnr_id}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.58, 30.47, 76.62, 30.49)},
    )
    assert r4.status_code == 422
    assert "Rajpura" in r4.json()["error"]["message"]

    # 5. Mohali overlapping Chandigarh -> rejected
    r5 = client.post(
        f"/api/v1/admin/jurisdictions/{mhl_id}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.72, 30.71, 76.76, 30.74)},
    )
    assert r5.status_code == 422
    assert "Chandigarh" in r5.json()["error"]["message"]

    # 6. Adjacent polygon sharing only a valid border edge with Chitkara (max_lng=76.664) -> ALLOWED
    adj_jur = _create_jur(client, headers, "Adjacent Campus Annex", "INST-ADJ", "institution")
    r6 = client.post(
        f"/api/v1/admin/jurisdictions/{adj_jur['id']}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.664, 30.512, 76.670, 30.519)},
    )
    assert r6.status_code == 201, r6.text

    # 7. Polygon edge crossing Chitkara (+ cross: all 4 vertices outside Chitkara!) -> rejected
    cross_jur = _create_jur(client, headers, "Crossing Zone", "CROSS-ZONE")
    r7 = client.post(
        f"/api/v1/admin/jurisdictions/{cross_jur['id']}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.650, 30.514, 76.670, 30.517)},
    )
    assert r7.status_code == 422
    assert "Chitkara" in r7.json()["error"]["message"]

    # 8. Polygon fully enclosing Chitkara -> rejected
    enclose_jur = _create_jur(client, headers, "Enclosing Zone", "ENC-ZONE")
    r8 = client.post(
        f"/api/v1/admin/jurisdictions/{enclose_jur['id']}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.650, 30.508, 76.670, 30.524)},
    )
    assert r8.status_code == 422
    assert "Chitkara" in r8.json()["error"]["message"]

    # Verify locked boundaries endpoint returns active boundaries for admin
    locked_res = client.get(
        f"/api/v1/admin/boundaries/locked?exclude_jurisdiction_id={chit_id}",
        headers=headers,
    )
    assert locked_res.status_code == 200
    locked_ids = {b["jurisdiction_id"] for b in locked_res.json()}
    assert chd_id in locked_ids
    assert chit_id not in locked_ids


def test_9_to_13_edit_self_exclusion_geojson_preview_and_version_preservation(client, db_session, monkeypatch):
    """Cases 9, 10, 12, 13: Self-exclusion on edit, GeoJSON preview overlap check, and version preservation."""
    monkeypatch.setenv("DEMO_BOUNDARIES_ENABLED", "true")
    admin = _make_admin(db_session, "admin.collision2@civicfix.example.com")
    headers = _auth_headers(admin)
    seed_demo_boundaries_and_authorities(db_session, actor=admin)

    jurs = client.get("/api/v1/admin/jurisdictions", headers=headers).json()
    chit_id = next(j["id"] for j in jurs if j["code"] == "DEMO-INST-CHITKARA")

    # Case 9 & 13: Editing Chitkara's own boundary excludes Chitkara's existing active polygon
    edit_self = client.post(
        f"/api/v1/admin/jurisdictions/{chit_id}/manual-boundary",
        headers=headers,
        json={"geojson": _box(76.6545, 30.5125, 76.6635, 30.5185)},
    )
    assert edit_self.status_code == 201, edit_self.text
    assert edit_self.json()["version"] == 2
    assert edit_self.json()["is_active"] is False

    # Previous v1 boundary remains active and preserved
    versions = db_session.query(JurisdictionBoundary).filter(
        JurisdictionBoundary.jurisdiction_id == uuid.UUID(chit_id)
    ).all()
    assert len(versions) == 2
    assert any(v.version == 1 and v.is_active is True for v in versions)

    # Case 10: Uploaded GeoJSON overlapping Chandigarh via parse-preview is flagged
    overlap_gj = json.dumps(_box(76.75, 30.71, 76.78, 30.74)).encode("utf-8")
    prev_res = client.post(
        "/api/v1/admin/boundaries/parse-preview",
        headers=headers,
        files={"file": ("overlap.geojson", overlap_gj, "application/geo+json")},
    )
    assert prev_res.status_code == 200
    assert prev_res.json()["valid"] is False
    assert prev_res.json()["has_overlap"] is True
    assert "Chandigarh" in prev_res.json()["overlap_message"]

    # Case 12: Manually crafted overlapping payload sent to official boundary endpoint is rejected with 422
    chit_off = next(
        o for o in client.get("/api/v1/admin/official-accounts", headers=headers).json()
        if o["primary_jurisdiction_id"] == chit_id
    )
    bad_save = client.post(
        f"/api/v1/admin/official-accounts/{chit_off['user_id']}/boundary",
        headers=headers,
        json={"geojson": _box(76.75, 30.71, 76.78, 30.74)},
    )
    assert bad_save.status_code == 422
    assert bad_save.json()["error"]["code"] == "BOUNDARY_OVERLAP_CONFLICT"
