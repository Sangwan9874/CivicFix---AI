"""Tests for Sightengine AI-Generated Image Detection layer."""

import io
import json
import unittest.mock as mock
import uuid

import httpx
import pytest
from PIL import Image

from app.config import sightengine_api_secret, sightengine_api_user
from app.main import app
from app.models import Evidence, ImageAuthenticityVerification, Report, User
from app.security import create_access_token
from app.vision.authenticity.ai_classifier import get_classifier
from app.vision.authenticity.provenance.client import get_provenance_client
from app.vision.authenticity.provenance.schemas import (
    ProvenanceCheckResponse,
    ProvenanceStatus,
)
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityScores,
    AuthenticityStatus,
)
from app.vision.authenticity.sightengine.client import (
    SightengineAuthenticityClient,
    get_sightengine_client,
)
from app.vision.authenticity.sightengine.schemas import (
    SightengineCheckResponse,
    SightengineStatus,
)

ENDPOINT_URL = "/api/v1/authenticity/verify"


def make_test_image(fmt="JPEG", size=(50, 50), color="green") -> bytes:
    """Generate in-memory image bytes."""
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


class MockHttpxResponse:
    """Mock httpx.Response for Sightengine API."""

    def __init__(self, status_code: int = 200, json_data: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data if json_data is not None else {}
        self.text = text or json.dumps(self._json_data)

    def json(self):
        return self._json_data


# =============================================================================
# 1. Unit Tests for SightengineAuthenticityClient
# =============================================================================


def test_sightengine_detected_unit():
    """Sightengine identifies AI indicators with high confidence (>= 0.85)."""
    resp_payload = {
        "status": "success",
        "type": {
            "ai_generated": 0.985,
            "ai_generators": {
                "dalle": 0.88,
                "midjourney": 0.05,
                "stable_diffusion": 0.02,
            },
        },
    }
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(200, resp_payload)
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.DETECTED
    assert result.ai_score == 0.985
    assert result.generators == {
        "dalle": 0.88,
        "midjourney": 0.05,
        "stable_diffusion": 0.02,
    }
    assert result.model == "genai"
    assert result.explanation is not None
    assert "indicators consistent with AI generation" in result.explanation
    assert result.error_code is None


def test_sightengine_not_detected_unit():
    """Sightengine does not identify significant AI indicators (<= 0.15)."""
    resp_payload = {
        "status": "success",
        "type": {
            "ai_generated": 0.04,
        },
    }
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(200, resp_payload)
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.NOT_DETECTED
    assert result.ai_score == 0.04
    assert result.model == "genai"
    assert result.explanation is not None
    assert "did not identify significant AI generation indicators" in result.explanation
    assert "does not establish that the image is genuine" in result.explanation
    assert result.error_code is None


def test_sightengine_inconclusive_unit():
    """Sightengine returns an intermediate score (between 0.15 and 0.85)."""
    resp_payload = {
        "status": "success",
        "type": {
            "ai_generated": 0.52,
        },
    }
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(200, resp_payload)
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.INCONCLUSIVE
    assert result.ai_score == 0.52
    assert result.explanation is not None
    assert "intermediate confidence" in result.explanation


def test_sightengine_missing_score_unit():
    """Sightengine payload lacks type.ai_generated."""
    resp_payload = {
        "status": "success",
        "type": {},
    }
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(200, resp_payload)
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.INCONCLUSIVE
    assert result.error_code == "MISSING_SCORE"
    assert result.ai_score is None


def test_sightengine_missing_credentials_unit():
    """Client handles unconfigured credentials without network calls."""
    client = SightengineAuthenticityClient(api_user="", api_secret="")

    result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.NOT_CONFIGURED
    assert result.error_code == "API_KEY_MISSING"
    assert result.explanation is not None
    assert "SIGHTENGINE_API_USER or SIGHTENGINE_API_SECRET is not configured" in result.explanation


def test_sightengine_credentials_error_json_unit():
    """Sightengine returns 200/failure with credentials_error."""
    resp_payload = {
        "status": "failure",
        "error": {
            "type": "credentials_error",
            "code": 1,
            "message": "Wrong API user or secret provided.",
        },
    }
    client = SightengineAuthenticityClient(
        api_user="wrong-user",
        api_secret="wrong-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(200, resp_payload)
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.ERROR
    assert result.error_code == "AUTH_ERROR"
    assert result.explanation is not None
    assert "invalid user or secret" in result.explanation


def test_sightengine_http_401_unit():
    """Sightengine returns HTTP 401 Unauthorized."""
    client = SightengineAuthenticityClient(
        api_user="wrong-user",
        api_secret="wrong-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(401, {"error": "unauthorized"})
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.ERROR
    assert result.error_code == "AUTH_ERROR"


def test_sightengine_http_402_quota_exhausted_unit():
    """Sightengine returns HTTP 402 Payment Required (plan quota exceeded)."""
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(402, {"error": "quota reached"})
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.UNAVAILABLE
    assert result.error_code == "QUOTA_EXHAUSTED"
    assert result.explanation is not None
    assert "quota exhausted or subscription inactive" in result.explanation


def test_sightengine_http_429_rate_limited_unit():
    """Sightengine returns HTTP 429 Too Many Requests."""
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(429, {"error": "rate limit"})
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.UNAVAILABLE
    assert result.error_code == "RATE_LIMITED"
    assert result.explanation is not None
    assert "rate limit exceeded" in result.explanation


def test_sightengine_http_5xx_retries_and_fails_unit():
    """Sightengine returns HTTP 503; client retries boundedly and returns UNAVAILABLE."""
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post") as mock_post:
        mock_post.return_value = MockHttpxResponse(503, text="Service Unavailable")
        result = client.assess_image_bytes(make_test_image())
        # Initial attempt + 1 retry = 2 calls
        assert mock_post.call_count == 2

    assert result.status == SightengineStatus.UNAVAILABLE
    assert result.error_code == "PROVIDER_UNAVAILABLE"


def test_sightengine_timeout_unit():
    """Sightengine request times out."""
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post", side_effect=httpx.TimeoutException("Timed out")):
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.UNAVAILABLE
    assert result.error_code == "TIMEOUT"
    assert result.explanation is not None
    assert "timed out" in result.explanation


def test_sightengine_network_error_unit():
    """Sightengine connection refused / DNS failure."""
    client = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    with mock.patch("httpx.Client.post", side_effect=httpx.ConnectError("Connection refused")):
        result = client.assess_image_bytes(make_test_image())

    assert result.status == SightengineStatus.UNAVAILABLE
    assert result.error_code == "NETWORK_ERROR"


def test_sightengine_empty_payload_unit():
    """Client rejects empty payload cleanly without network call."""
    client = SightengineAuthenticityClient(api_user="test-user", api_secret="test-secret")

    result = client.assess_image_bytes(b"")

    assert result.status == SightengineStatus.ERROR
    assert result.error_code == "EMPTY_PAYLOAD"


# =============================================================================
# 2. Integration Tests for Unified Authenticity API (/verify)
# =============================================================================


class DummyProvenanceClient:
    def check_bytes(self, data, filename="photo.jpg", content_type=None):
        return ProvenanceCheckResponse(
            provider="openai",
            status=ProvenanceStatus.NOT_DETECTED,
            details="No OpenAI credentials found.",
        )


class DummyClassifier:
    def predict(self, data):
        return AuthenticityCheckResponse(
            status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
            classification=AuthenticityClassification.LIKELY_REAL,
            model_available=True,
            predicted_label="REAL",
            scores=AuthenticityScores(ai_generated=0.05, real=0.95),
            confidence=0.95,
            model_name="dinov2-vit-l14-dda",
            model_version="v1",
            device="cpu",
            calibrated=True,
            details="Natural photographic patterns.",
        )


def test_unified_verify_with_sightengine_detected(client, user, db_session):
    """POST /verify returns complete response including Layer 3 Sightengine DETECTED."""
    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}

    resp_payload = {
        "status": "success",
        "type": {
            "ai_generated": 0.942,
            "ai_generators": {"dalle": 0.85, "midjourney": 0.08},
        },
    }
    mock_sightengine = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    app.dependency_overrides[get_provenance_client] = lambda: DummyProvenanceClient()
    app.dependency_overrides[get_classifier] = lambda: DummyClassifier()
    app.dependency_overrides[get_sightengine_client] = lambda: mock_sightengine

    try:
        img_bytes = make_test_image()
        with mock.patch("httpx.Client.post", return_value=MockHttpxResponse(200, resp_payload)):
            response = client.post(
                ENDPOINT_URL,
                headers=headers,
                files={"file": ("civic_photo.jpg", img_bytes, "image/jpeg")},
            )

        assert response.status_code == 200
        data = response.json()

        # Check Sightengine section in response
        assert "sightengine" in data
        assert data["sightengine"]["provider"] == "sightengine"
        assert data["sightengine"]["status"] == "DETECTED"
        assert data["sightengine"]["ai_score"] == 0.942
        assert data["sightengine"]["generators"] == {"dalle": 0.85, "midjourney": 0.08}
        assert data["sightengine"]["model"] == "genai"

        # Check DDA, OpenAI, and Fusion remain preserved and independent
        assert data["provenance"]["status"] == "NOT_DETECTED"
        assert data["dda"]["status"] == "NO_AI_GENERATION_SIGNAL"
        assert data["fusion"]["decision"] == "NO_AI_SIGNAL_DETECTED"
        assert data["persistence"]["saved"] is True

        # Verify DB persistence
        record_id = uuid.UUID(data["verification_id"])
        db_record = db_session.get(ImageAuthenticityVerification, record_id)
        assert db_record is not None
        assert db_record.sightengine_status == "DETECTED"
        assert db_record.sightengine_ai_score == 0.942
        assert db_record.sightengine_model == "genai"
        assert "consistent with AI generation" in db_record.sightengine_explanation
        assert db_record.sightengine_error_code is None

    finally:
        app.dependency_overrides.pop(get_provenance_client, None)
        app.dependency_overrides.pop(get_classifier, None)
        app.dependency_overrides.pop(get_sightengine_client, None)


def test_unified_verify_sightengine_failure_non_blocking(client, user):
    """Sightengine API failure does not block the verification endpoint or crash the workflow."""
    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}

    mock_sightengine = SightengineAuthenticityClient(
        api_user="test-user",
        api_secret="test-secret",
    )

    app.dependency_overrides[get_provenance_client] = lambda: DummyProvenanceClient()
    app.dependency_overrides[get_classifier] = lambda: DummyClassifier()
    app.dependency_overrides[get_sightengine_client] = lambda: mock_sightengine

    try:
        img_bytes = make_test_image()
        with mock.patch("httpx.Client.post", side_effect=httpx.TimeoutException("Sightengine timed out")):
            response = client.post(
                ENDPOINT_URL,
                headers=headers,
                files={"file": ("civic_photo.jpg", img_bytes, "image/jpeg")},
            )

        assert response.status_code == 200
        data = response.json()

        # Sightengine captures timeout cleanly
        assert data["sightengine"]["status"] == "UNAVAILABLE"
        assert data["sightengine"]["error_code"] == "TIMEOUT"

        # Overall verification succeeds
        assert data["fusion"]["decision"] == "NO_AI_SIGNAL_DETECTED"
        assert data["persistence"]["saved"] is True

    finally:
        app.dependency_overrides.pop(get_provenance_client, None)
        app.dependency_overrides.pop(get_classifier, None)
        app.dependency_overrides.pop(get_sightengine_client, None)


def test_report_authenticity_history_role_isolation(client, db_session):
    """Citizen vs Official telemetry isolation for Sightengine verification history."""
    # 1. Create citizen and report
    citizen = User(
        name="Citizen User",
        email=f"citizen-{uuid.uuid4()}@example.com",
        password_hash="fake-hash",
        role="citizen",
    )
    official = User(
        name="Official Inspector",
        email=f"official-{uuid.uuid4()}@example.com",
        password_hash="fake-hash",
        role="official",
        approval_status="approved",
    )
    db_session.add_all([citizen, official])
    db_session.flush()

    report = Report(
        user_id=citizen.id,
        title="Pothole on Oak Ave",
        description="Hazardous pothole in road",
        location_text="Oak Ave",
        latitude=30.7410,
        longitude=76.7820,
    )
    db_session.add(report)
    db_session.flush()

    # 2. Record a verification attempt with Sightengine data
    verif = ImageAuthenticityVerification(
        report_id=report.id,
        image_sha256="b" * 64,
        provenance_provider="openai",
        provenance_status="NOT_DETECTED",
        dda_status="NO_AI_GENERATION_SIGNAL",
        sightengine_status="DETECTED",
        sightengine_ai_score=0.965,
        sightengine_model="genai",
        sightengine_explanation="Sightengine visual analysis detected strong synthetic indicators.",
        sightengine_error_code="TEST_CODE",
        fusion_decision="NO_AI_SIGNAL_DETECTED",
        fusion_reason="No AI signal detected.",
        manual_review_required=True,
    )
    db_session.add(verif)
    db_session.flush()

    # 3. Citizen views history
    cit_token = create_access_token(citizen.id)
    cit_resp = client.get(
        f"/api/v1/authenticity/reports/{report.id}",
        headers={"Authorization": f"Bearer {cit_token}"},
    )
    assert cit_resp.status_code == 200
    cit_history = cit_resp.json()
    assert len(cit_history) == 1
    # Citizen receives status and explanation
    assert cit_history[0]["sightengine_status"] == "DETECTED"
    assert cit_history[0]["sightengine_explanation"] == "Sightengine visual analysis detected strong synthetic indicators."
    # Citizen does NOT receive raw score, model, or error_code telemetry
    assert cit_history[0]["sightengine_ai_score"] is None
    assert cit_history[0]["sightengine_model"] is None
    assert cit_history[0]["sightengine_error_code"] is None

    # 4. Official views history
    off_token = create_access_token(official.id)
    off_resp = client.get(
        f"/api/v1/authenticity/reports/{report.id}",
        headers={"Authorization": f"Bearer {off_token}"},
    )
    assert off_resp.status_code == 200
    off_history = off_resp.json()
    assert len(off_history) == 1
    # Official receives complete diagnostics
    assert off_history[0]["sightengine_status"] == "DETECTED"
    assert off_history[0]["sightengine_ai_score"] == 0.965
    assert off_history[0]["sightengine_model"] == "genai"
    assert off_history[0]["sightengine_explanation"] == "Sightengine visual analysis detected strong synthetic indicators."
    assert off_history[0]["sightengine_error_code"] == "TEST_CODE"


def test_no_secret_leakage_in_api(client, user):
    """Verify that SIGHTENGINE_API_USER and SIGHTENGINE_API_SECRET are never leaked."""
    secret_user = "super-secret-sightengine-user-12345"
    secret_key = "super-secret-sightengine-secret-67890"
    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}

    resp_payload = {
        "status": "success",
        "type": {"ai_generated": 0.02},
    }
    mock_sightengine = SightengineAuthenticityClient(
        api_user=secret_user,
        api_secret=secret_key,
    )

    app.dependency_overrides[get_provenance_client] = lambda: DummyProvenanceClient()
    app.dependency_overrides[get_sightengine_client] = lambda: mock_sightengine

    try:
        img_bytes = make_test_image()
        with mock.patch("httpx.Client.post", return_value=MockHttpxResponse(200, resp_payload)):
            response = client.post(
                ENDPOINT_URL,
                headers=headers,
                files={"file": ("civic_photo.jpg", img_bytes, "image/jpeg")},
            )

        assert response.status_code == 200
        raw_response_text = response.text
        # Assert secrets never appear in the HTTP response
        assert secret_user not in raw_response_text
        assert secret_key not in raw_response_text

    finally:
        app.dependency_overrides.pop(get_provenance_client, None)
        app.dependency_overrides.pop(get_sightengine_client, None)


@pytest.mark.skipif(
    not (sightengine_api_user() and sightengine_api_secret()),
    reason="Sightengine live credentials not configured",
)
def test_sightengine_live_integration():
    """Opt-in live integration test executed only when real credentials are configured."""
    client = SightengineAuthenticityClient()
    img_bytes = make_test_image()
    result = client.assess_image_bytes(img_bytes)
    assert result.status in [SightengineStatus.DETECTED, SightengineStatus.NOT_DETECTED, SightengineStatus.INCONCLUSIVE]
    assert result.ai_score is not None
