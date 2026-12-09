"""End-to-end tests for atomic Claim Repair, After-Repair Photo upload, and Citizen synchronization."""

import io
import uuid
from PIL import Image
from sqlalchemy import select

from app.models import Evidence, Jurisdiction, Report, ReportEvent, User
from app.security import create_access_token, hash_password


def _make_jpeg_bytes(color=(16, 185, 129)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=color)
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_claim_repair_end_to_end_and_citizen_sync(
    client, db_session, user, auth_headers, official_headers, default_test_jurisdiction, monkeypatch
):
    """Citizen -> Official multi-stage updates -> Claim Repair + Photo -> Resolved -> Citizen sees all."""
    # Avoid external AI detector calls during deterministic API test
    from types import SimpleNamespace
    from app.services import evidence as ev_service

    monkeypatch.setattr(
        ev_service,
        "check_evidence_blocking",
        lambda **kwargs: SimpleNamespace(
            upload_blocked=False,
            rate_limited=False,
            verification_unavailable=False,
            detectors={},
        ),
    )

    # 1. Citizen creates complaint + original report photo
    report = Report(
        user_id=user.id,
        jurisdiction_id=default_test_jurisdiction.id,
        title="Broken streetlight near Gate 2",
        description="Dark street at night.",
        status="reported",
    )
    db_session.add(report)
    db_session.commit()
    db_session.refresh(report)

    cit_upload = client.post(
        f"/api/v1/reports/{report.id}/evidence",
        headers=auth_headers,
        files={"file": ("citizen_before.jpg", _make_jpeg_bytes((200, 50, 50)), "image/jpeg")},
        data={"description": "Original broken light"},
    )
    assert cit_upload.status_code == 201
    citizen_ev_id = cit_upload.json()["id"]

    # 2. Official moves complaint through multiple stages
    for target_status, note in [
        ("under_review", "Assigned to electrical crew."),
        ("in_progress", "Crew dispatched to site."),
    ]:
        st_res = client.post(
            f"/api/v1/reports/{report.id}/status",
            headers=official_headers,
            json={"status": target_status, "note": note},
        )
        assert st_res.status_code == 200
        assert st_res.json()["status"] == target_status

    # 3. Citizen cannot call claim-repair (403)
    cit_claim = client.post(
        f"/api/v1/reports/{report.id}/claim-repair",
        headers=auth_headers,
        files={"files": ("hack.jpg", _make_jpeg_bytes(), "image/jpeg")},
        data={"note": "Trying as citizen"},
    )
    assert cit_claim.status_code == 403

    # 4. Failed upload (invalid file) must NOT resolve complaint
    bad_claim = client.post(
        f"/api/v1/reports/{report.id}/claim-repair",
        headers=official_headers,
        files={"files": ("bad.txt", b"not-an-image", "text/plain")},
        data={"note": "Should fail"},
    )
    assert bad_claim.status_code == 415
    db_session.refresh(report)
    assert report.status == "in_progress"

    # 5. Official submits valid Claim Repair with after-repair photo + note
    ok_claim = client.post(
        f"/api/v1/reports/{report.id}/claim-repair",
        headers=official_headers,
        files={"files": ("after_repair.jpg", _make_jpeg_bytes((20, 160, 90)), "image/jpeg")},
        data={"note": "Replaced LED fixture and tested."},
    )
    assert ok_claim.status_code == 200
    assert ok_claim.json()["status"] == "resolved"

    # 6. Repeated submission must NOT create duplicate status events or evidence
    dup_claim = client.post(
        f"/api/v1/reports/{report.id}/claim-repair",
        headers=official_headers,
        files={"files": ("after_repair_2.jpg", _make_jpeg_bytes(), "image/jpeg")},
        data={"note": "Duplicate"},
    )
    assert dup_claim.status_code == 409
    assert dup_claim.json()["error"]["code"] == "ALREADY_RESOLVED"

    # 7. Citizen dashboard APIs return full status history, original photo, and after-repair photo
    cit_report = client.get(f"/api/v1/reports/{report.id}", headers=auth_headers)
    assert cit_report.status_code == 200
    assert cit_report.json()["status"] == "resolved"

    cit_events = client.get(f"/api/v1/reports/{report.id}/events", headers=auth_headers)
    assert cit_events.status_code == 200
    status_events = [
        e for e in cit_events.json()["items"] if e["event_type"] == "report_status_changed"
    ]
    assert len(status_events) == 3
    assert "to under_review." in status_events[0]["description"]
    assert "to in_progress." in status_events[1]["description"]
    assert "to resolved." in status_events[2]["description"]
    assert "Replaced LED fixture and tested." in status_events[2]["description"]

    cit_evidence = client.get(f"/api/v1/reports/{report.id}/evidence", headers=auth_headers)
    assert cit_evidence.status_code == 200
    items = cit_evidence.json()["items"]
    report_photos = [e for e in items if e["kind"] == "report_photo"]
    repair_photos = [e for e in items if e["kind"] == "repair_photo"]
    assert len(report_photos) == 1
    assert report_photos[0]["id"] == citizen_ev_id
    assert len(repair_photos) == 1
    assert repair_photos[0]["description"] == "Replaced LED fixture and tested."

    # 8. Unauthorized official outside jurisdiction cannot claim repair
    other_official = User(
        email=f"other_{uuid.uuid4().hex[:6]}@civicfix.local",
        name="Other Official",
        role="official",
        password_hash=hash_password("Pass1234!"),
        is_active=True,
    )
    db_session.add(other_official)
    db_session.commit()

    other_headers = {"Authorization": f"Bearer {create_access_token(other_official.id)}"}
    unauth = client.post(
        f"/api/v1/reports/{report.id}/claim-repair",
        headers=other_headers,
        files={"files": ("x.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert unauth.status_code == 403
