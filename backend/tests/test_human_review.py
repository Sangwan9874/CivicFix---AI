import io
from unittest.mock import patch

from PIL import Image

from app.vision.authenticity.blocking import BlockingDecision


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(40, 120, 80)).save(buf, format="JPEG")
    return buf.getvalue()


def _create_report(client, headers, title="Broken streetlight on Main St"):
    res = client.post(
        "/api/v1/reports",
        headers=headers,
        json={
            "title": title,
            "description": "Streetlight has been out for three nights.",
            "category": "streetlight",
            "location_text": "Main St & 4th Ave",
            "latitude": 30.7333,
            "longitude": 76.7794,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _rate_limited_decision():
    return BlockingDecision(
        upload_blocked=False,
        rate_limited=True,
        verification_unavailable=False,
        reason_code="RATE_LIMITED",
        message="API limit reached.",
        triggered_by=[],
        detectors={},
    )


def _ai_detected_decision():
    return BlockingDecision(
        upload_blocked=True,
        rate_limited=False,
        verification_unavailable=False,
        reason_code="AI_DETECTED",
        message="AI-generated image detected.",
        triggered_by=["sightengine"],
        detectors={"sightengine": {"status": "DETECTED", "flagged": True}},
    )


def test_human_review_approve_end_to_end(client, auth_headers, official_headers):
    report = _create_report(client, auth_headers)
    report_id = report["id"]
    jpeg_bytes = _make_jpeg_bytes()

    # Normal upload without fallback still returns 429 when rate limited
    with patch("app.services.evidence.check_evidence_blocking", return_value=_rate_limited_decision()):
        r_block = client.post(
            f"/api/v1/reports/{report_id}/evidence",
            headers=auth_headers,
            files={"file": ("street.jpg", jpeg_bytes, "image/jpeg")},
        )
        assert r_block.status_code == 429

        # Upload with Continue with Human Review fallback succeeds and enters PENDING_HUMAN_REVIEW
        r_hr = client.post(
            f"/api/v1/reports/{report_id}/evidence",
            headers=auth_headers,
            files={"file": ("street.jpg", jpeg_bytes, "image/jpeg")},
            data={
                "description": "Dark streetlamp",
                "human_review_fallback": "true",
                "human_review_reason": "Verification API rate limit or quota exceeded",
            },
        )
    assert r_hr.status_code == 201, r_hr.text
    ev_id = r_hr.json()["id"]

    # Citizen sees pending human review status, never internal notes
    r_cit = client.get(f"/api/v1/reports/{report_id}", headers=auth_headers)
    assert r_cit.status_code == 200
    assert r_cit.json()["authenticity_status"] == "PENDING_HUMAN_REVIEW"
    assert r_cit.json()["human_review_status"] == "PENDING"
    assert "human_review_notes" not in r_cit.json()

    # Citizen cannot access human review queue or approve
    assert client.get("/api/v1/human-review/reports", headers=auth_headers).status_code == 403
    assert (
        client.post(f"/api/v1/human-review/reports/{report_id}/approve", headers=auth_headers).status_code
        == 403
    )

    # Pending complaint cannot enter municipal in_progress workflow before approval
    r_premature = client.post(
        f"/api/v1/reports/{report_id}/status",
        headers=official_headers,
        json={"status": "under_review"},
    )
    assert r_premature.status_code == 200
    r_inprog = client.post(
        f"/api/v1/reports/{report_id}/status",
        headers=official_headers,
        json={"status": "in_progress"},
    )
    assert r_inprog.status_code == 409
    assert r_inprog.json()["error"]["code"] == "HUMAN_REVIEW_PENDING"

    # Official inspects queue, detail, evidence file, and adds internal note
    r_queue = client.get("/api/v1/human-review/reports?status=PENDING", headers=official_headers)
    assert r_queue.status_code == 200
    assert r_queue.json()["counts"]["pending"] >= 1
    assert any(item["id"] == report_id for item in r_queue.json()["items"])

    r_detail = client.get(f"/api/v1/human-review/reports/{report_id}", headers=official_headers)
    assert r_detail.status_code == 200
    assert len(r_detail.json()["evidence"]) == 1

    r_file = client.get(
        f"/api/v1/human-review/reports/{report_id}/evidence/{ev_id}/file",
        headers=official_headers,
    )
    assert r_file.status_code == 200

    r_note = client.post(
        f"/api/v1/human-review/reports/{report_id}/notes",
        headers=official_headers,
        json={"note": "Internal: shadows and EXIF match streetlamp."},
    )
    assert r_note.status_code == 200
    assert "Internal: shadows" in r_note.json()["human_review_notes"]

    # Internal notes remain hidden from citizen
    r_cit_after_note = client.get(f"/api/v1/reports/{report_id}", headers=auth_headers)
    assert "human_review_notes" not in r_cit_after_note.json()

    # Official approves
    r_app = client.post(
        f"/api/v1/human-review/reports/{report_id}/approve",
        headers=official_headers,
        json={"note": "Approved after manual inspection."},
    )
    assert r_app.status_code == 200
    assert r_app.json()["authenticity_status"] == "HUMAN_VERIFIED"
    assert r_app.json()["human_review_status"] == "APPROVED"

    # Duplicate / concurrent approval is rejected with 409
    r_dup = client.post(
        f"/api/v1/human-review/reports/{report_id}/approve",
        headers=official_headers,
    )
    assert r_dup.status_code == 409

    # Approved complaint can now enter normal municipal workflow
    r_ok = client.post(
        f"/api/v1/reports/{report_id}/status",
        headers=official_headers,
        json={"status": "in_progress"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "in_progress"


def test_human_review_reject_and_security_guards(client, auth_headers, official_headers):
    report = _create_report(client, auth_headers, title="Pothole near park")
    report_id = report["id"]
    jpeg_bytes = _make_jpeg_bytes()

    # Citizen cannot manipulate review status via PATCH
    r_tamper = client.patch(
        f"/api/v1/reports/{report_id}",
        headers=auth_headers,
        json={"human_review_status": "APPROVED"},
    )
    assert r_tamper.status_code == 422

    # Invalid file format is NOT eligible for human review fallback
    r_bad_file = client.post(
        f"/api/v1/reports/{report_id}/evidence",
        headers=auth_headers,
        files={"file": ("bad.txt", b"not-an-image", "text/plain")},
        data={"human_review_fallback": "true"},
    )
    assert r_bad_file.status_code == 415

    # AI-detected image is NOT bypassed by human_review_fallback=true
    with patch("app.services.evidence.check_evidence_blocking", return_value=_ai_detected_decision()):
        r_ai = client.post(
            f"/api/v1/reports/{report_id}/evidence",
            headers=auth_headers,
            files={"file": ("ai.jpg", jpeg_bytes, "image/jpeg")},
            data={"human_review_fallback": "true"},
        )
    assert r_ai.status_code == 422
    assert r_ai.json()["error"]["code"] == "AI_DETECTED"

    # Submit via human review fallback when service unavailable
    with patch("app.services.evidence.check_evidence_blocking", return_value=_rate_limited_decision()):
        r_hr = client.post(
            f"/api/v1/reports/{report_id}/evidence",
            headers=auth_headers,
            files={"file": ("pothole.jpg", jpeg_bytes, "image/jpeg")},
            data={"human_review_fallback": "true", "human_review_reason": "API timeout"},
        )
    assert r_hr.status_code == 201

    # Official rejects with reason
    r_rej = client.post(
        f"/api/v1/human-review/reports/{report_id}/reject",
        headers=official_headers,
        json={"rejection_reason": "Image does not show the reported pothole.", "note": "Internal note"},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["authenticity_status"] == "HUMAN_REJECTED"
    assert r_rej.json()["human_review_status"] == "REJECTED"

    # Rejected complaint cannot proceed into municipal work
    r_move = client.post(
        f"/api/v1/reports/{report_id}/status",
        headers=official_headers,
        json={"status": "under_review"},
    )
    assert r_move.status_code == 409
    assert r_move.json()["error"]["code"] == "HUMAN_REVIEW_REJECTED"

    # Evidence is preserved and citizen sees rejection reason (not internal note)
    r_cit = client.get(f"/api/v1/reports/{report_id}", headers=auth_headers)
    assert r_cit.status_code == 200
    assert r_cit.json()["human_review_status"] == "REJECTED"
    assert r_cit.json()["human_rejection_reason"] == "Image does not show the reported pothole."
    assert "human_review_notes" not in r_cit.json()

    r_ev = client.get(f"/api/v1/reports/{report_id}/evidence", headers=auth_headers)
    assert r_ev.status_code == 200
    assert len(r_ev.json()["items"]) == 1

    # Audit history records REQUESTED + REJECTED
    r_hist = client.get(f"/api/v1/human-review/reports/{report_id}/history", headers=official_headers)
    assert r_hist.status_code == 200
    actions = [h["action"] for h in r_hist.json()]
    assert actions == ["REQUESTED", "REJECTED"]
