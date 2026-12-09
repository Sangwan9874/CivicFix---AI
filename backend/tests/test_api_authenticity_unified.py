"""Tests for Unified Authenticity Verification API (POST /api/v1/authenticity/verify)."""

import hashlib
import io
import unittest.mock as mock
import uuid

import pytest
from PIL import Image

from app.main import app
from app.models import Evidence, ImageAuthenticityVerification, Report, User
from app.vision.authenticity.ai_classifier import (
    DEFAULT_MODEL_NAME,
    DEFAULT_MODEL_VERSION,
    get_classifier,
)
from app.vision.authenticity.fusion.schemas import FusionDecision
from app.vision.authenticity.provenance.client import get_provenance_client
from app.vision.authenticity.provenance.schemas import (
    C2PASignal,
    ProvenanceCheckResponse,
    ProvenanceStatus,
    SynthIDSignal,
)
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityScores,
    AuthenticityStatus,
)

ENDPOINT_URL = "/api/v1/authenticity/verify"


def make_test_image(fmt="JPEG", size=(50, 50), color="blue") -> bytes:
    """Generate in-memory image bytes without writing to disk."""
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


class MockClassifier:
    """Mock DDA classifier that returns deterministic test responses."""

    def __init__(
        self,
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        ai_prob=0.08,
        real_prob=0.92,
        calibrated=True,
        details="Photographic patterns consistent with authentic imagery.",
    ):
        self.status = status
        self.classification = classification
        self.model_available = model_available
        self.ai_prob = ai_prob
        self.real_prob = real_prob
        self.calibrated = calibrated
        self.details = details
        self.model_name = DEFAULT_MODEL_NAME
        self.model_version = DEFAULT_MODEL_VERSION
        self._device = "cpu"
        self.called_with_bytes = None

    def predict(self, image_bytes: bytes) -> AuthenticityCheckResponse:
        self.called_with_bytes = image_bytes
        if not self.model_available:
            return AuthenticityCheckResponse(
                status=AuthenticityStatus.MODEL_UNAVAILABLE,
                classification=AuthenticityClassification.MODEL_UNAVAILABLE,
                model_available=False,
                predicted_label=None,
                scores=None,
                confidence=None,
                model_name=self.model_name,
                model_version=self.model_version,
                device=self._device,
                calibrated=False,
                details=self.details or "DDA model unavailable.",
            )

        scores = AuthenticityScores(ai_generated=self.ai_prob, real=self.real_prob)
        confidence = (
            self.ai_prob
            if self.status == AuthenticityStatus.AI_GENERATION_SUSPECTED
            else self.real_prob
        )
        if self.status == AuthenticityStatus.AI_GENERATION_SUSPECTED:
            predicted_label = "AI_GENERATED"
        elif self.status == AuthenticityStatus.NO_AI_GENERATION_SIGNAL:
            predicted_label = "REAL"
        else:
            predicted_label = "INCONCLUSIVE"

        return AuthenticityCheckResponse(
            status=self.status,
            classification=self.classification,
            model_available=True,
            predicted_label=predicted_label,
            scores=scores,
            confidence=confidence,
            model_name=self.model_name,
            model_version=self.model_version,
            device=self._device,
            calibrated=self.calibrated,
            details=self.details,
        )


class MockProvenanceClient:
    """Mock OpenAI Provenance client that returns configurable responses."""

    def __init__(
        self,
        status=ProvenanceStatus.NOT_DETECTED,
        issuer=None,
        model=None,
        generated_at=None,
        signals=None,
        error_code=None,
        details="No synthetic provenance detected.",
    ):
        self.status = status
        self.issuer = issuer
        self.model = model
        self.generated_at = generated_at
        self.signals = signals or []
        self.error_code = error_code
        self.details = details
        self.called_with_bytes = None

    def check_bytes(self, image_bytes: bytes, **kwargs) -> ProvenanceCheckResponse:
        self.called_with_bytes = image_bytes
        return ProvenanceCheckResponse(
            provider="openai",
            status=self.status,
            issuer=self.issuer,
            model=self.model,
            generated_at=self.generated_at,
            signals=self.signals,
            error_code=self.error_code,
            details=self.details,
        )


@pytest.fixture
def mock_classifier():
    return MockClassifier()


@pytest.fixture
def mock_provenance():
    return MockProvenanceClient()


@pytest.fixture(autouse=True)
def override_dependencies(mock_classifier, mock_provenance):
    app.dependency_overrides[get_classifier] = lambda: mock_classifier
    app.dependency_overrides[get_provenance_client] = lambda: mock_provenance
    yield
    app.dependency_overrides.pop(get_classifier, None)
    app.dependency_overrides.pop(get_provenance_client, None)


# ------------------------------------------------------------------------------
# 1. Complete successful verification
# ------------------------------------------------------------------------------


def test_complete_successful_verification(client, auth_headers, mock_classifier, mock_provenance):
    """Scenario 1: Full verification with valid image, both layers, fusion, and persistence."""
    mock_provenance.status = ProvenanceStatus.DETECTED
    mock_provenance.issuer = "OpenAI OpCo, LLC"
    mock_provenance.model = "dall-e-3"
    mock_provenance.generated_at = "2026-11-18T12:00:00Z"

    mock_classifier.status = AuthenticityStatus.AI_GENERATION_SUSPECTED
    mock_classifier.classification = AuthenticityClassification.LIKELY_AI_GENERATED
    mock_classifier.ai_prob = 0.94
    mock_classifier.real_prob = 0.06
    mock_classifier.calibrated = True

    img_data = make_test_image("JPEG")
    expected_sha = hashlib.sha256(img_data).hexdigest()

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("pothole.jpg", img_data, "image/jpeg")},
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()

    assert data["image_sha256"] == expected_sha
    assert data["verification_id"] is not None

    # Provenance
    assert data["provenance"]["status"] == "DETECTED"
    assert data["provenance"]["issuer"] == "OpenAI OpCo, LLC"
    assert data["provenance"]["model"] == "dall-e-3"
    assert data["provenance"]["generated_at"] == "2026-11-18T12:00:00Z"

    # DDA
    assert data["dda"]["status"] == "AI_GENERATION_SUSPECTED"
    assert data["dda"]["ai_score"] == pytest.approx(0.94, 0.001)
    assert data["dda"]["real_score"] == pytest.approx(0.06, 0.001)
    assert data["dda"]["confidence"] == pytest.approx(0.94, 0.001)
    assert data["dda"]["calibrated"] is True

    # Fusion
    assert (
        data["fusion"]["decision"]
        == FusionDecision.OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT.value
    )
    assert data["fusion"]["evidence_agreement"] is True
    assert data["fusion"]["manual_review_required"] is False

    # Persistence
    assert data["persistence"]["saved"] is True
    assert data["persistence"]["record_id"] == data["verification_id"]


# ------------------------------------------------------------------------------
# 2-3. Provenance Variations
# ------------------------------------------------------------------------------


def test_openai_provenance_detected(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 2: OpenAI provenance detected with C2PA and SynthID signals."""
    mock_provenance.status = ProvenanceStatus.DETECTED
    mock_provenance.issuer = "OpenAI"
    mock_provenance.model = "gpt-image-1"
    mock_provenance.signals = [
        C2PASignal(issuer="OpenAI", model="gpt-image-1", outcome="detected"),
        SynthIDSignal(detected=True, model="synthid-v1"),
    ]

    mock_classifier.status = AuthenticityStatus.AI_GENERATION_SUSPECTED
    mock_classifier.ai_prob = 0.91
    mock_classifier.real_prob = 0.09
    mock_classifier.calibrated = True

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("test.png", make_test_image("PNG"), "image/png")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["provenance"]["status"] == "DETECTED"
    assert res["provenance"]["issuer"] == "OpenAI"
    assert res["provenance"]["model"] == "gpt-image-1"


def test_openai_provenance_not_detected(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 3: OpenAI provenance not detected."""
    mock_provenance.status = ProvenanceStatus.NOT_DETECTED
    mock_classifier.status = AuthenticityStatus.NO_AI_GENERATION_SIGNAL
    mock_classifier.ai_prob = 0.05
    mock_classifier.real_prob = 0.95
    mock_classifier.calibrated = True

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("real.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["provenance"]["status"] == "NOT_DETECTED"
    assert res["provenance"]["issuer"] is None
    assert res["fusion"]["decision"] == "NO_AI_SIGNAL_DETECTED"


# ------------------------------------------------------------------------------
# 4-6. DDA Classification Variations
# ------------------------------------------------------------------------------


def test_dda_ai_classification(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 4: DDA predicts AI generation while provenance NOT_DETECTED."""
    mock_provenance.status = ProvenanceStatus.NOT_DETECTED
    mock_classifier.status = AuthenticityStatus.AI_GENERATION_SUSPECTED
    mock_classifier.ai_prob = 0.88
    mock_classifier.real_prob = 0.12
    mock_classifier.calibrated = False

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("synth.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["dda"]["status"] == "AI_GENERATION_SUSPECTED"
    assert res["dda"]["ai_score"] == pytest.approx(0.88, 0.001)
    assert res["fusion"]["decision"] == "AI_SUSPICIOUS_UNCONFIRMED"
    assert res["fusion"]["manual_review_required"] is True


def test_dda_real_classification(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 5: DDA predicts authentic Real while provenance NOT_DETECTED."""
    mock_provenance.status = ProvenanceStatus.NOT_DETECTED
    mock_classifier.status = AuthenticityStatus.NO_AI_GENERATION_SIGNAL
    mock_classifier.ai_prob = 0.04
    mock_classifier.real_prob = 0.96
    mock_classifier.calibrated = True

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("pothole.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["dda"]["status"] == "NO_AI_GENERATION_SIGNAL"
    assert res["dda"]["real_score"] == pytest.approx(0.96, 0.001)
    assert res["fusion"]["decision"] == "NO_AI_SIGNAL_DETECTED"


def test_dda_inconclusive(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 6: DDA returns INCONCLUSIVE -> MANUAL_REVIEW."""
    mock_provenance.status = ProvenanceStatus.NOT_DETECTED
    mock_classifier.status = AuthenticityStatus.INCONCLUSIVE
    mock_classifier.classification = AuthenticityClassification.INCONCLUSIVE
    mock_classifier.ai_prob = 0.50
    mock_classifier.real_prob = 0.50
    mock_classifier.calibrated = False

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("inconclusive.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["dda"]["status"] == "INCONCLUSIVE"
    assert res["fusion"]["decision"] == "MANUAL_REVIEW"
    assert res["fusion"]["manual_review_required"] is True


# ------------------------------------------------------------------------------
# 7-10. Service Error & Fallback Scenarios
# ------------------------------------------------------------------------------


def test_openai_timeout(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 7: OpenAI API times out -> PROVENANCE_UNAVAILABLE."""
    mock_provenance.status = ProvenanceStatus.ERROR
    mock_provenance.error_code = "TIMEOUT"
    mock_provenance.details = "Upstream request timed out after 10.0s."

    mock_classifier.status = AuthenticityStatus.NO_AI_GENERATION_SIGNAL
    mock_classifier.ai_prob = 0.10
    mock_classifier.real_prob = 0.90
    mock_classifier.calibrated = False

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("timeout.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["provenance"]["status"] == "ERROR"
    assert res["fusion"]["decision"] == "PROVENANCE_UNAVAILABLE"
    assert res["fusion"]["manual_review_required"] is True


def test_missing_openai_api_key(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 8: Missing OPENAI_API_KEY gracefully yields PROVENANCE_UNAVAILABLE."""
    mock_provenance.status = ProvenanceStatus.ERROR
    mock_provenance.error_code = "API_KEY_MISSING"
    mock_provenance.details = "OPENAI_API_KEY is not configured."

    mock_classifier.status = AuthenticityStatus.AI_GENERATION_SUSPECTED
    mock_classifier.ai_prob = 0.85
    mock_classifier.real_prob = 0.15
    mock_classifier.calibrated = True

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("no-key.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["provenance"]["status"] == "ERROR"
    assert res["fusion"]["decision"] == "PROVENANCE_UNAVAILABLE"


def test_dda_model_unavailable(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 9: DDA checkpoint is not loaded / unavailable."""
    mock_provenance.status = ProvenanceStatus.NOT_DETECTED
    mock_classifier.model_available = False
    mock_classifier.status = AuthenticityStatus.MODEL_UNAVAILABLE

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("no-model.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["dda"]["status"] == "MODEL_UNAVAILABLE"
    assert res["dda"]["ai_score"] is None
    assert res["dda"]["real_score"] is None
    assert res["fusion"]["decision"] == "MANUAL_REVIEW"
    assert res["fusion"]["manual_review_required"] is True


def test_both_services_unavailable(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 10: Both OpenAI provenance and DDA visual model unavailable."""
    mock_provenance.status = ProvenanceStatus.ERROR
    mock_provenance.error_code = "API_KEY_MISSING"

    mock_classifier.model_available = False
    mock_classifier.status = AuthenticityStatus.MODEL_UNAVAILABLE

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("both-down.jpg", make_test_image("JPEG"), "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()
    assert res["provenance"]["status"] == "ERROR"
    assert res["dda"]["status"] == "MODEL_UNAVAILABLE"
    assert res["fusion"]["decision"] == "MANUAL_REVIEW"
    assert res["fusion"]["manual_review_required"] is True
    assert res["persistence"]["saved"] is True


def test_fusion_fallback(client, auth_headers, mock_provenance, mock_classifier):
    """Scenario 11: Unexpected exception during fuse_evidence falls back safely."""
    with mock.patch("app.vision.authenticity.service.fuse_evidence", side_effect=RuntimeError("Unexpected fusion failure")):
        response = client.post(
            ENDPOINT_URL,
            files={"file": ("fusion-fail.jpg", make_test_image("JPEG"), "image/jpeg")},
            headers=auth_headers,
        )
        assert response.status_code == 200
        res = response.json()
        assert res["fusion"]["decision"] == "MANUAL_REVIEW"
        assert res["fusion"]["manual_review_required"] is True


# ------------------------------------------------------------------------------
# 12-13. Database Persistence Scenarios
# ------------------------------------------------------------------------------


def test_database_persistence_success(client, auth_headers, db_session):
    """Scenario 12: Successful database persistence saves row to image_authenticity_verifications."""
    img_data = make_test_image("JPEG")
    expected_sha = hashlib.sha256(img_data).hexdigest()

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("persisted.jpg", img_data, "image/jpeg")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    res = response.json()

    assert res["persistence"]["saved"] is True
    assert res["persistence"]["record_id"] is not None
    record_uuid = uuid.UUID(res["persistence"]["record_id"])

    # Verify directly in PostgreSQL session
    record = db_session.get(ImageAuthenticityVerification, record_uuid)
    assert record is not None
    assert record.image_sha256 == expected_sha


def test_database_persistence_failure_non_blocking(client, auth_headers):
    """Scenario 13: Database failure returns warning without crashing complaint flow."""
    with mock.patch("app.vision.authenticity.service.record_verification", return_value=None):
        response = client.post(
            ENDPOINT_URL,
            files={"file": ("db-fail.jpg", make_test_image("JPEG"), "image/jpeg")},
            headers=auth_headers,
        )
        assert response.status_code == 200
        res = response.json()
        assert res["persistence"]["saved"] is False
        assert "Database persistence failed" in res["persistence"]["warning"]
        assert res["verification_id"] is None
        # Provenance and DDA analysis results must not be lost
        assert res["provenance"] is not None
        assert res["dda"] is not None
        assert res["fusion"] is not None


# ------------------------------------------------------------------------------
# 14-16. Input Validation Scenarios
# ------------------------------------------------------------------------------


def test_invalid_image_empty_and_corrupt(client, auth_headers):
    """Scenario 14: Empty file and corrupt bytes are rejected with HTTP 400."""
    # 1. Empty file
    resp_empty = client.post(
        ENDPOINT_URL,
        files={"file": ("empty.jpg", b"", "image/jpeg")},
        headers=auth_headers,
    )
    assert resp_empty.status_code == 400
    assert resp_empty.json()["error"]["code"] == "INVALID_IMAGE"

    # 2. Corrupt bytes
    resp_corrupt = client.post(
        ENDPOINT_URL,
        files={"file": ("corrupt.jpg", b"not-a-valid-jpeg-image-bytes", "image/jpeg")},
        headers=auth_headers,
    )
    assert resp_corrupt.status_code in (400, 415)


def test_unsupported_image_format(client, auth_headers):
    """Scenario 15: Unsupported image formats (e.g. GIF, PDF) return HTTP 415."""
    buf = io.BytesIO()
    img = Image.new("RGB", (20, 20), color="red")
    img.save(buf, format="GIF")

    response = client.post(
        ENDPOINT_URL,
        files={"file": ("animated.gif", buf.getvalue(), "image/gif")},
        headers=auth_headers,
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"


def test_oversized_image(client, auth_headers):
    """Scenario 16: Images larger than limit return HTTP 413 FILE_TOO_LARGE."""
    with mock.patch("app.routers.authenticity.vision_max_upload_bytes", return_value=100), \
         mock.patch("app.vision.authenticity.preprocessing.vision_max_upload_bytes", return_value=100):
        large_data = make_test_image("JPEG")  # > 100 bytes
        response = client.post(
            ENDPOINT_URL,
            files={"file": ("too-large.jpg", large_data, "image/jpeg")},
            headers=auth_headers,
        )
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "FILE_TOO_LARGE"


# ------------------------------------------------------------------------------
# 17-18. Report & Evidence Relational Scenarios
# ------------------------------------------------------------------------------


def test_optional_report_id_valid_and_forbidden(client, auth_headers, other_headers, report, db_session):
    """Scenario 17: Valid report_id is authorized; other user's report returns 404."""
    # 1. Valid report owned by user
    resp_valid = client.post(
        ENDPOINT_URL,
        files={"file": ("report-photo.jpg", make_test_image("JPEG"), "image/jpeg")},
        data={"report_id": str(report.id)},
        headers=auth_headers,
    )
    assert resp_valid.status_code == 200
    rec_id = uuid.UUID(resp_valid.json()["verification_id"])
    rec = db_session.get(ImageAuthenticityVerification, rec_id)
    assert rec.report_id == report.id

    # 2. Forbidden access by another citizen (looks like 404)
    resp_forbidden = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", make_test_image("JPEG"), "image/jpeg")},
        data={"report_id": str(report.id)},
        headers=other_headers,
    )
    assert resp_forbidden.status_code == 404
    assert resp_forbidden.json()["error"]["code"] == "REPORT_NOT_FOUND"

    # 3. Nonexistent report_id
    resp_404 = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", make_test_image("JPEG"), "image/jpeg")},
        data={"report_id": str(uuid.uuid4())},
        headers=auth_headers,
    )
    assert resp_404.status_code == 404


def test_optional_evidence_id_valid_and_mismatch(client, auth_headers, report, user, db_session):
    """Scenario 18: Valid evidence_id links correctly; mismatch with report_id returns 400."""
    evidence = Evidence(
        report_id=report.id,
        uploaded_by_user_id=user.id,
        kind="report_photo",
        file_name="pothole.jpg",
        storage_key=f"reports/{report.id}/photo.jpg",
        content_type="image/jpeg",
        file_size_bytes=1024,
    )
    db_session.add(evidence)
    db_session.flush()

    # 1. Valid evidence_id
    resp = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", make_test_image("JPEG"), "image/jpeg")},
        data={"evidence_id": str(evidence.id)},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    rec_id = uuid.UUID(resp.json()["verification_id"])
    rec = db_session.get(ImageAuthenticityVerification, rec_id)
    assert rec.evidence_id == evidence.id
    assert rec.report_id == report.id  # Automatically inferred from evidence

    # 2. Mismatching report_id and evidence_id
    other_report = Report(
        user_id=user.id,
        title="Another report",
        description="Another civic issue.",
    )
    db_session.add(other_report)
    db_session.flush()

    resp_mismatch = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", make_test_image("JPEG"), "image/jpeg")},
        data={"report_id": str(other_report.id), "evidence_id": str(evidence.id)},
        headers=auth_headers,
    )
    assert resp_mismatch.status_code == 400
    assert resp_mismatch.json()["error"]["code"] == "EVIDENCE_REPORT_MISMATCH"


# ------------------------------------------------------------------------------
# 19. Unauthorized Access
# ------------------------------------------------------------------------------


def test_unauthorized_access(client, db_session):
    """Scenario 19: Anonymous, invalid token, and admin roles are refused."""
    img_data = make_test_image("JPEG")

    # 1. No Authorization header -> 401
    resp_no_auth = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", img_data, "image/jpeg")},
    )
    assert resp_no_auth.status_code == 401
    assert resp_no_auth.json()["error"]["code"] == "NOT_AUTHENTICATED"

    # 2. Invalid token -> 401
    resp_invalid_token = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", img_data, "image/jpeg")},
        headers={"Authorization": "Bearer not-a-valid-jwt-token"},
    )
    assert resp_invalid_token.status_code == 401
    assert resp_invalid_token.json()["error"]["code"] == "INVALID_TOKEN"

    # 3. Admin account -> 403 (api-contract: admins can only use admin pages)
    admin = User(
        name="Admin User",
        email=f"admin-{uuid.uuid4()}@example.com",
        password_hash="pw",
        role="admin",
    )
    db_session.add(admin)
    db_session.flush()
    from app.security import create_access_token

    admin_headers = {"Authorization": f"Bearer {create_access_token(admin.id)}"}
    resp_admin = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", img_data, "image/jpeg")},
        headers=admin_headers,
    )
    assert resp_admin.status_code == 403
    assert resp_admin.json()["error"]["code"] == "ADMIN_ACCOUNT"


# ------------------------------------------------------------------------------
# 20. Multiple verification requests
# ------------------------------------------------------------------------------


def test_multiple_verification_requests(client, auth_headers):
    """Scenario 20: Successive verification requests generate independent audit entries."""
    img1 = make_test_image("JPEG", color="red")
    img2 = make_test_image("JPEG", color="green")

    resp1 = client.post(
        ENDPOINT_URL,
        files={"file": ("img1.jpg", img1, "image/jpeg")},
        headers=auth_headers,
    )
    resp2 = client.post(
        ENDPOINT_URL,
        files={"file": ("img2.jpg", img2, "image/jpeg")},
        headers=auth_headers,
    )

    assert resp1.status_code == 200
    assert resp2.status_code == 200

    d1 = resp1.json()
    d2 = resp2.json()

    assert d1["verification_id"] != d2["verification_id"]
    assert d1["image_sha256"] != d2["image_sha256"]
    assert d1["image_sha256"] == hashlib.sha256(img1).hexdigest()
    assert d2["image_sha256"] == hashlib.sha256(img2).hexdigest()


# ------------------------------------------------------------------------------
# 21. History Endpoint Authorization, Role Isolation & Read-Only Invariants
# ------------------------------------------------------------------------------


def test_history_missing_report_safe_response(client, auth_headers):
    """Querying non-existent report ID returns safe 404 REPORT_NOT_FOUND."""
    fake_id = uuid.uuid4()
    resp = client.get(f"/api/v1/authenticity/reports/{fake_id}", headers=auth_headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "REPORT_NOT_FOUND"


def test_history_unauthorized_citizen_rejected(client, other_headers, report):
    """Citizen B cannot access authenticity history for Citizen A's report."""
    resp = client.get(f"/api/v1/authenticity/reports/{report.id}", headers=other_headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "REPORT_NOT_FOUND"


def test_history_empty_collection(client, auth_headers, report):
    """A report with no prior verification attempts returns an empty collection []."""
    resp = client.get(f"/api/v1/authenticity/reports/{report.id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json() == []


def test_history_role_isolation_and_telemetry_sanitization(
    client, db_session, auth_headers, official_headers, report
):
    """Citizens see sanitized history; approved officials can inspect full provenance telemetry."""
    # Seed an authenticity verification row with internal telemetry
    verification_row = ImageAuthenticityVerification(
        report_id=report.id,
        image_sha256="deadbeef" * 8,
        provenance_provider="openai",
        provenance_status="DETECTED",
        provenance_issuer="OpenAI OpCo, LLC",
        provenance_model="dall-e-3",
        provenance_signals=[{"type": "c2pa", "issuer": "OpenAI OpCo, LLC", "secret": "telemetry-123"}],
        dda_status="AI_GENERATION_SUSPECTED",
        dda_ai_score=0.92,
        dda_real_score=0.08,
        dda_confidence=0.92,
        dda_calibrated=False,
        fusion_decision="OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT",
        fusion_reason="OpenAI C2PA credentials detected and DDA visual assessment agrees.",
        evidence_agreement=True,
        manual_review_required=False,
    )
    db_session.add(verification_row)
    db_session.flush()

    # 1. Citizen request: internal provenance_signals telemetry MUST be sanitized (None)
    resp_citizen = client.get(f"/api/v1/authenticity/reports/{report.id}", headers=auth_headers)
    assert resp_citizen.status_code == 200
    cit_data = resp_citizen.json()
    assert len(cit_data) == 1
    assert cit_data[0]["provenance_signals"] is None
    assert cit_data[0]["provenance_issuer"] is None
    assert cit_data[0]["provenance_model"] is None
    assert cit_data[0]["provenance_generated_at"] is None
    assert cit_data[0]["dda_ai_score"] is None
    assert cit_data[0]["dda_real_score"] is None
    assert cit_data[0]["dda_confidence"] is None
    # Verify legitimate citizen status & guidance fields are fully preserved
    assert cit_data[0]["id"] is not None
    assert cit_data[0]["report_id"] == str(report.id)
    assert cit_data[0]["image_sha256"] == "deadbeef" * 8
    assert cit_data[0]["provenance_provider"] == "openai"
    assert cit_data[0]["provenance_status"] == "DETECTED"
    assert cit_data[0]["dda_status"] == "AI_GENERATION_SUSPECTED"
    assert cit_data[0]["dda_calibrated"] is False
    assert cit_data[0]["fusion_decision"] == "OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT"
    assert "OpenAI C2PA" in cit_data[0]["fusion_reason"]
    assert cit_data[0]["manual_review_required"] is False
    assert cit_data[0]["verification_timestamp"] is not None

    # 2. Official request: approved officials have access to full diagnostic telemetry
    resp_official = client.get(f"/api/v1/authenticity/reports/{report.id}", headers=official_headers)
    assert resp_official.status_code == 200
    off_data = resp_official.json()
    assert len(off_data) == 1
    assert off_data[0]["provenance_signals"] is not None
    assert off_data[0]["provenance_signals"][0]["issuer"] == "OpenAI OpCo, LLC"
    assert off_data[0]["provenance_issuer"] == "OpenAI OpCo, LLC"
    assert off_data[0]["provenance_model"] == "dall-e-3"
    assert off_data[0]["dda_ai_score"] == 0.92
    assert off_data[0]["dda_real_score"] == 0.08
    assert off_data[0]["dda_confidence"] == 0.92


def test_history_unapproved_official_rejected(client, db_session, report):
    """Pending or unapproved official accounts cannot access report history."""
    from app.security import create_access_token

    pending_official = User(
        name="Pending Official",
        email=f"pending-{uuid.uuid4()}@example.com",
        password_hash="pw",
        role="official",
        approval_status="pending",
    )
    db_session.add(pending_official)
    db_session.flush()

    headers = {"Authorization": f"Bearer {create_access_token(pending_official.id)}"}
    resp = client.get(f"/api/v1/authenticity/reports/{report.id}", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "ACCOUNT_NOT_APPROVED"


def test_history_endpoint_is_read_only(client, official_headers, report):
    """Historical verification records cannot be modified or deleted through this endpoint."""
    url = f"/api/v1/authenticity/reports/{report.id}"
    assert client.post(url, headers=official_headers).status_code == 405
    assert client.put(url, headers=official_headers).status_code == 405
    assert client.patch(url, headers=official_headers).status_code == 405
    assert client.delete(url, headers=official_headers).status_code == 405

