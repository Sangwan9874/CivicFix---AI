"""Tests for Multi-Detector AI Image Blocking Policy & Explainability (12 Scenarios)."""

import io
from unittest.mock import patch
from PIL import Image
import pytest
from sqlalchemy import func, select

from app.models import Evidence, ReportEvent
from app.vision.authenticity.blocking import (
    BLOCKING_MESSAGE,
    REASON_CODE_AI_DETECTED,
    evaluate_blocking_policy,
)
from app.vision.authenticity.sightengine.client import SightengineAuthenticityClient
from app.vision.authenticity.sightengine.schemas import (
    SightengineCheckResponse,
    SightengineStatus,
)


def make_test_image_bytes(fmt: str = "JPEG", color: str = "blue") -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(output, format=fmt)
    return output.getvalue()


# ==============================================================================
# UNIT TESTS: Blocking Policy Decision Logic (Scenarios 1-8)
# ==============================================================================


def test_scenario_1_sightengine_detected_blocks():
    """Scenario 1: Sightengine DETECTED + DDA INCONCLUSIVE + provenance NOT DETECTED = BLOCK."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "INCONCLUSIVE",
            "classification": "INCONCLUSIVE",
            "calibrated": False,
            "scores": {"ai_generated": 0.35, "real": 0.65},
        },
        provenance_result={
            "status": "NOT_DETECTED",
        },
        sightengine_result={
            "status": "DETECTED",
            "ai_score": 0.985,
            "explanation": "Sightengine detected synthetic indicators.",
            "model": "genai",
        },
    )

    assert decision.upload_blocked is True
    assert decision.reason_code == REASON_CODE_AI_DETECTED
    assert decision.message == BLOCKING_MESSAGE
    assert decision.triggered_by == ["sightengine"]
    assert decision.detectors["sightengine"]["triggered"] is True
    assert decision.detectors["dda"]["triggered"] is False
    assert decision.detectors["openai_provenance"]["triggered"] is False


def test_scenario_2_dda_calibrated_detected_blocks():
    """Scenario 2: DDA explicit calibrated DETECTED + other detectors NOT DETECTED = BLOCK."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "AI_GENERATION_SUSPECTED",
            "classification": "LIKELY_AI_GENERATED",
            "calibrated": True,
            "scores": {"ai_generated": 0.92, "real": 0.08},
            "confidence": 0.92,
        },
        provenance_result={
            "status": "NOT_DETECTED",
        },
        sightengine_result={
            "status": "NOT_DETECTED",
            "ai_score": 0.05,
        },
    )

    assert decision.upload_blocked is True
    assert decision.reason_code == REASON_CODE_AI_DETECTED
    assert decision.triggered_by == ["dda"]
    assert decision.detectors["dda"]["triggered"] is True
    assert decision.detectors["dda"]["is_calibrated"] is True
    assert decision.detectors["sightengine"]["triggered"] is False
    assert decision.detectors["openai_provenance"]["triggered"] is False


def test_scenario_3_openai_provenance_detected_blocks():
    """Scenario 3: Verified AI provenance signal + other detectors NOT DETECTED = BLOCK."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "NO_AI_GENERATION_SIGNAL",
            "classification": "INCONCLUSIVE",
            "calibrated": False,
        },
        provenance_result={
            "status": "DETECTED",
            "issuer": "OpenAI OpCo, LLC",
            "model": "dall-e-3",
            "signals": [{"type": "synthid", "detected": True}],
        },
        sightengine_result={
            "status": "NOT_DETECTED",
            "ai_score": 0.04,
        },
    )

    assert decision.upload_blocked is True
    assert decision.reason_code == REASON_CODE_AI_DETECTED
    assert decision.triggered_by == ["openai_provenance"]
    assert decision.detectors["openai_provenance"]["triggered"] is True
    assert decision.detectors["openai_provenance"]["provenance_detected"] is True
    assert decision.detectors["dda"]["triggered"] is False
    assert decision.detectors["sightengine"]["triggered"] is False


def test_scenario_4_all_detectors_not_detected_allows():
    """Scenario 4: All detectors NOT DETECTED = ALLOW."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "NO_AI_GENERATION_SIGNAL",
            "classification": "AUTHENTIC_CAMERA_ORIGINAL",
            "calibrated": True,
            "scores": {"ai_generated": 0.02, "real": 0.98},
        },
        provenance_result={
            "status": "NOT_DETECTED",
        },
        sightengine_result={
            "status": "NOT_DETECTED",
            "ai_score": 0.01,
        },
    )

    assert decision.upload_blocked is False
    assert decision.reason_code is None
    assert decision.triggered_by == []
    assert all(not d["triggered"] for d in decision.detectors.values())


def test_scenario_5_all_detectors_inconclusive_allows():
    """Scenario 5: All detectors INCONCLUSIVE = ALLOW."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "INCONCLUSIVE",
            "classification": "INCONCLUSIVE",
            "calibrated": False,
            "scores": {"ai_generated": 0.48, "real": 0.52},
        },
        provenance_result={
            "status": "INCONCLUSIVE",
        },
        sightengine_result={
            "status": "INCONCLUSIVE",
            "ai_score": 0.50,
        },
    )

    assert decision.upload_blocked is False
    assert decision.reason_code is None
    assert decision.triggered_by == []
    assert decision.detectors["dda"]["decision"] == "INCONCLUSIVE"
    assert decision.detectors["openai_provenance"]["status"] == "INCONCLUSIVE"
    assert decision.detectors["sightengine"]["status"] == "INCONCLUSIVE"


def test_scenario_6_all_detectors_unavailable_allows():
    """Scenario 6: All detectors UNAVAILABLE = ALLOW."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "MODEL_UNAVAILABLE",
            "classification": "INCONCLUSIVE",
            "calibrated": False,
        },
        provenance_result={
            "status": "UNAVAILABLE",
        },
        sightengine_result={
            "status": "UNAVAILABLE",
        },
    )

    assert decision.upload_blocked is False
    assert decision.reason_code is None
    assert decision.triggered_by == []


def test_scenario_7_detector_errors_do_not_cause_accidental_blocking():
    """Scenario 7: Detector errors (TIMEOUT, 500, API_ERROR) do NOT cause accidental blocking."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "MODEL_UNAVAILABLE",
            "details": "Model worker timed out after 10s.",
        },
        provenance_result={
            "status": "ERROR",
            "details": "OpenAI API returned HTTP 500.",
        },
        sightengine_result={
            "status": "ERROR",
            "error_code": "API_TIMEOUT",
            "explanation": "Sightengine API timed out.",
        },
    )

    assert decision.upload_blocked is False
    assert decision.reason_code is None
    assert decision.triggered_by == []


def test_scenario_8_uncalibrated_dda_score_alone_does_not_block():
    """Scenario 8: Uncalibrated DDA score alone must NOT cause blocking even with high AI signal."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "AI_GENERATION_SUSPECTED",
            "classification": "LIKELY_AI_GENERATED",
            "calibrated": False,  # UNCALIBRATED!
            "scores": {"ai_generated": 0.99, "real": 0.01},
        },
        provenance_result={
            "status": "NOT_DETECTED",
        },
        sightengine_result={
            "status": "NOT_DETECTED",
            "ai_score": 0.08,
        },
    )

    assert decision.upload_blocked is False
    assert decision.reason_code is None
    assert decision.triggered_by == []
    assert decision.detectors["dda"]["is_calibrated"] is False
    assert decision.detectors["dda"]["triggered"] is False


def test_multiple_detectors_triggered_all_recorded():
    """When multiple detectors detect AI, all are recorded in triggered_by."""
    decision = evaluate_blocking_policy(
        dda_result={
            "status": "AI_GENERATION_SUSPECTED",
            "calibrated": True,
            "scores": {"ai_generated": 0.96, "real": 0.04},
        },
        provenance_result={
            "status": "DETECTED",
            "issuer": "OpenAI OpCo, LLC",
        },
        sightengine_result={
            "status": "DETECTED",
            "ai_score": 0.99,
        },
    )

    assert decision.upload_blocked is True
    assert set(decision.triggered_by) == {"dda", "openai_provenance", "sightengine"}
    assert decision.detectors["dda"]["triggered"] is True
    assert decision.detectors["openai_provenance"]["triggered"] is True
    assert decision.detectors["sightengine"]["triggered"] is True


# ==============================================================================
# INTEGRATION TESTS: Backend Evidence Upload Enforcement (Scenarios 9-12)
# ==============================================================================


def test_scenario_9_backend_direct_upload_cannot_bypass_blocking(
    client, db_session, storage, auth_headers, report
):
    """Scenario 9: Backend direct upload endpoint (POST /evidence) blocks AI-detected images with HTTP 422."""
    image_data = make_test_image_bytes(color="magenta")

    mock_sightengine_res = SightengineCheckResponse(
        status=SightengineStatus.DETECTED,
        ai_score=0.98,
        explanation="Sightengine automated detection flagged synthetic indicators.",
        model="genai",
    )

    with patch.object(
        SightengineAuthenticityClient, "assess_image_bytes", return_value=mock_sightengine_res
    ):
        res = client.post(
            f"/api/v1/reports/{report.id}/evidence",
            headers=auth_headers,
            files={"file": ("fake_pothole.jpg", image_data, "image/jpeg")},
            data={"description": "AI-generated pothole evidence"},
        )

    assert res.status_code == 422
    body = res.json()
    assert body["error"]["code"] == "AI_DETECTED"
    assert "flagged by at least one AI detection system" in body["error"]["message"]
    assert len(body["error"]["details"]) > 0

    blocking_detail = body["error"]["details"][0]
    assert blocking_detail["upload_blocked"] is True
    assert "sightengine" in blocking_detail["triggered_by"]
    assert "detectors" in blocking_detail
    assert blocking_detail["detectors"]["sightengine"]["triggered"] is True


def test_scenario_10_flagged_image_not_persisted_in_database(
    client, db_session, storage, auth_headers, report
):
    """Scenario 10: Flagged image is not persisted as accepted evidence in database."""
    image_data = make_test_image_bytes(color="cyan")

    mock_sightengine_res = SightengineCheckResponse(
        status=SightengineStatus.DETECTED,
        ai_score=0.95,
        explanation="Synthetic generation detected.",
    )

    with patch.object(
        SightengineAuthenticityClient, "assess_image_bytes", return_value=mock_sightengine_res
    ):
        res = client.post(
            f"/api/v1/reports/{report.id}/evidence",
            headers=auth_headers,
            files={"file": ("ai_generator.jpg", image_data, "image/jpeg")},
        )

    assert res.status_code == 422

    # Query Evidence table to confirm 0 evidence rows exist for report
    ev_count = db_session.scalar(
        select(func.count()).select_from(Evidence).where(Evidence.report_id == report.id)
    )
    assert ev_count == 0

    # Query ReportEvent to confirm no photo_added event was recorded
    events = list(
        db_session.scalars(
            select(ReportEvent).where(ReportEvent.report_id == report.id)
        )
    )
    assert not any(e.event_type == "photo_added" for e in events)


def test_scenario_11_temporary_files_and_storage_keys_cleaned_up(
    client, db_session, storage, auth_headers, report
):
    """Scenario 11: Storage contains no orphaned files when upload is blocked."""
    image_data = make_test_image_bytes(color="yellow")

    mock_sightengine_res = SightengineCheckResponse(
        status=SightengineStatus.DETECTED,
        ai_score=0.99,
        explanation="Flagged by detector.",
    )

    with patch.object(
        SightengineAuthenticityClient, "assess_image_bytes", return_value=mock_sightengine_res
    ):
        res = client.post(
            f"/api/v1/reports/{report.id}/evidence",
            headers=auth_headers,
            files={"file": ("synthetic_road.jpg", image_data, "image/jpeg")},
        )

    assert res.status_code == 422

    # Verify that storage has no saved files for this report
    assert not any(k.startswith(f"reports/{report.id}/") for k in storage.files)


def test_scenario_12_normal_photos_allowed_and_persisted(
    client, db_session, storage, auth_headers, report
):
    """Scenario 12: Genuine / unflagged photos pass without false positives and are persisted."""
    image_data = make_test_image_bytes(color="green")

    mock_sightengine_res = SightengineCheckResponse(
        status=SightengineStatus.NOT_DETECTED,
        ai_score=0.03,
        explanation="No AI indicators detected.",
    )

    with patch.object(
        SightengineAuthenticityClient, "assess_image_bytes", return_value=mock_sightengine_res
    ):
        res = client.post(
            f"/api/v1/reports/{report.id}/evidence",
            headers=auth_headers,
            files={"file": ("genuine_street.jpg", image_data, "image/jpeg")},
            data={"description": "Genuine street crack photo"},
        )

    assert res.status_code == 201
    body = res.json()
    assert body["report_id"] == str(report.id)
    assert body["kind"] == "report_photo"

    # Confirm database row exists
    ev = db_session.scalar(select(Evidence).where(Evidence.report_id == report.id))
    assert ev is not None
    assert ev.description == "Genuine street crack photo"

    # Confirm storage key exists
    assert ev.storage_key in storage.files


def test_repair_photo_endpoint_enforces_same_blocking_policy(
    client, db_session, storage, official_headers, report
):
    """Official repair photo endpoint (POST /repair-photos) also enforces blocking."""
    # Move report to in_progress through the status endpoint
    for status in ["under_review", "in_progress"]:
        res_st = client.post(
            f"/api/v1/reports/{report.id}/status",
            json={"status": status},
            headers=official_headers,
        )
        assert res_st.status_code == 200

    image_data = make_test_image_bytes(color="purple")
    mock_sightengine_res = SightengineCheckResponse(
        status=SightengineStatus.DETECTED,
        ai_score=0.97,
        explanation="Synthetic indicators detected in repair photo.",
    )

    with patch.object(
        SightengineAuthenticityClient, "assess_image_bytes", return_value=mock_sightengine_res
    ):
        res = client.post(
            f"/api/v1/reports/{report.id}/repair-photos",
            headers=official_headers,
            files={"file": ("fake_repaired_road.jpg", image_data, "image/jpeg")},
            data={"description": "Repaired road claim"},
        )

    assert res.status_code == 422
    body = res.json()
    assert body["error"]["code"] == "AI_DETECTED"
    assert not any(k.startswith(f"reports/{report.id}/") for k in storage.files)
