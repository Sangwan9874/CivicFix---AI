import io
import unittest.mock as mock
import pytest
from PIL import Image

from app.errors import ApiError
from app.main import app
from app.services import images
from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    DEFAULT_MODEL_NAME,
    DEFAULT_MODEL_VERSION,
    get_classifier,
)
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityScores,
    AuthenticityStatus,
)
from app.vision.authenticity.service import (
    check_image_authenticity,
    validate_original_image_bytes,
)

ENDPOINT_URL = "/api/v1/vision/authenticity-check"


def make_test_image(fmt="JPEG", size=(50, 50), color="blue") -> bytes:
    """Generate in-memory image bytes without writing to disk."""
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


class MockClassifier:
    """Mock classifier that simulates model predictions without downloading weights."""

    def __init__(
        self,
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        ai_prob=0.05,
        real_prob=0.95,
        predicted_label="REAL",
        model_name=DEFAULT_MODEL_NAME,
        model_version=DEFAULT_MODEL_VERSION,
        device="cpu",
        calibrated=True,
        details="Photographic patterns consistent with authentic imagery.",
    ):
        self.status = status
        self.classification = classification
        self.model_available = model_available
        self.ai_prob = ai_prob
        self.real_prob = real_prob
        self.predicted_label = predicted_label
        self.model_name = model_name
        self.model_version = model_version
        self.device = device
        self.calibrated = calibrated
        self.details = details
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
                device=self.device,
                calibrated=False,
                details=self.details or "Verified DDA checkpoint unavailable.",
            )

        scores = AuthenticityScores(ai_generated=self.ai_prob, real=self.real_prob)
        if self.status == AuthenticityStatus.AI_GENERATION_SUSPECTED:
            confidence = self.ai_prob
        elif self.status == AuthenticityStatus.NO_AI_GENERATION_SIGNAL:
            confidence = self.real_prob
        else:
            confidence = max(self.ai_prob, self.real_prob)

        return AuthenticityCheckResponse(
            status=self.status,
            classification=self.classification,
            model_available=True,
            predicted_label=self.predicted_label,
            scores=scores,
            confidence=confidence,
            model_name=self.model_name,
            model_version=self.model_version,
            device=self.device,
            calibrated=self.calibrated,
            details=self.details,
        )


@pytest.fixture
def mock_classifier():
    return MockClassifier()


@pytest.fixture(autouse=True)
def override_classifier_dependency(mock_classifier):
    app.dependency_overrides[get_classifier] = lambda: mock_classifier
    yield mock_classifier
    app.dependency_overrides.pop(get_classifier, None)


# ------------------------------------------------------------------------------
# 0. Authentication & Authorization
# ------------------------------------------------------------------------------
def test_unauthenticated_request_rejected(client):
    jpeg_bytes = make_test_image("JPEG")
    res = client.post(
        ENDPOINT_URL,
        files={"file": ("photo.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "NOT_AUTHENTICATED"


# ------------------------------------------------------------------------------
# 1. Valid JPEG Image
# ------------------------------------------------------------------------------
def test_valid_jpeg_accepted(client, auth_headers, mock_classifier):
    jpeg_bytes = make_test_image("JPEG")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("photo.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["model_available"] is True
    assert data["status"] == "NO_AI_GENERATION_SIGNAL"
    assert "probabilistic" in data["warning"].lower()
    # Ensure original bytes were received untouched
    assert mock_classifier.called_with_bytes == jpeg_bytes


# ------------------------------------------------------------------------------
# 2. Valid PNG Image
# ------------------------------------------------------------------------------
def test_valid_png_accepted(client, auth_headers, mock_classifier):
    png_bytes = make_test_image("PNG")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("photo.png", png_bytes, "image/png")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["model_available"] is True
    assert mock_classifier.called_with_bytes == png_bytes


# ------------------------------------------------------------------------------
# 3. Valid WebP Image
# ------------------------------------------------------------------------------
def test_valid_webp_accepted(client, auth_headers, mock_classifier):
    webp_bytes = make_test_image("WEBP")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("photo.webp", webp_bytes, "image/webp")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["model_available"] is True
    assert mock_classifier.called_with_bytes == webp_bytes


# ------------------------------------------------------------------------------
# 4. Invalid Image File (non-image text or PDF)
# ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "content, filename, content_type",
    [
        (b"plain text document masquerading as image", "notes.jpg", "text/plain"),
        (b"%PDF-1.4 Fake PDF pretending to be photo", "doc.png", "application/pdf"),
    ],
)
def test_invalid_image_file_rejected(client, auth_headers, content, filename, content_type):
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": (filename, content, content_type)},
    )
    assert res.status_code in (400, 415)
    data = res.json()
    assert "error" in data
    assert data["error"]["code"] in ("INVALID_IMAGE", "UNSUPPORTED_FILE_TYPE")


# ------------------------------------------------------------------------------
# 5. Oversized Image (> configured VISION_MAX_UPLOAD_BYTES)
# ------------------------------------------------------------------------------
def test_oversized_image_rejected(client, auth_headers, monkeypatch):
    monkeypatch.setenv("VISION_MAX_UPLOAD_BYTES", "1024")
    oversized_bytes = b"X" * 1034
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("huge.jpg", oversized_bytes, "image/jpeg")},
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "FILE_TOO_LARGE"


# ------------------------------------------------------------------------------
# 6. AI-Generated Prediction
# ------------------------------------------------------------------------------
def test_ai_generated_prediction(client, auth_headers, mock_classifier):
    mock_classifier.status = AuthenticityStatus.AI_GENERATION_SUSPECTED
    mock_classifier.classification = AuthenticityClassification.LIKELY_AI_GENERATED
    mock_classifier.predicted_label = "AI_GENERATED"
    mock_classifier.ai_prob = 0.94
    mock_classifier.real_prob = 0.06

    jpeg_bytes = make_test_image("JPEG")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("synthetic.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "AI_GENERATION_SUSPECTED"
    assert data["classification"] == "LIKELY_AI_GENERATED"
    assert data["predicted_label"] == "AI_GENERATED"
    assert data["scores"]["ai_generated"] == 0.94
    assert data["scores"]["real"] == 0.06
    assert data["model_available"] is True
    assert data["model_version"] == DEFAULT_MODEL_VERSION
    assert data["device"] == "cpu"
    assert data["calibrated"] is True


# ------------------------------------------------------------------------------
# 7. Real-Image Prediction
# ------------------------------------------------------------------------------
def test_real_image_prediction(client, auth_headers, mock_classifier):
    mock_classifier.status = AuthenticityStatus.NO_AI_GENERATION_SIGNAL
    mock_classifier.classification = AuthenticityClassification.LIKELY_REAL
    mock_classifier.predicted_label = "REAL"
    mock_classifier.ai_prob = 0.08
    mock_classifier.real_prob = 0.92

    jpeg_bytes = make_test_image("JPEG")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("authentic.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "NO_AI_GENERATION_SIGNAL"
    assert data["classification"] == "LIKELY_REAL"
    assert data["predicted_label"] == "REAL"
    assert data["scores"]["real"] == 0.92
    assert data["calibrated"] is True


# ------------------------------------------------------------------------------
# 8. Model Unavailable
# ------------------------------------------------------------------------------
def test_model_unavailable(client, auth_headers, mock_classifier):
    mock_classifier.model_available = False
    mock_classifier.status = AuthenticityStatus.MODEL_UNAVAILABLE
    mock_classifier.classification = AuthenticityClassification.MODEL_UNAVAILABLE
    mock_classifier.details = "Verified DDA checkpoint is missing or unavailable."

    jpeg_bytes = make_test_image("JPEG")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("test.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "MODEL_UNAVAILABLE"
    assert data["classification"] == "MODEL_UNAVAILABLE"
    assert data["model_available"] is False
    assert data["predicted_label"] is None
    assert data["scores"] is None
    assert data["calibrated"] is False
    assert "missing" in data["details"].lower()


# ------------------------------------------------------------------------------
# 9. Malformed Image (truncated header/data)
# ------------------------------------------------------------------------------
def test_malformed_image_rejected(client, auth_headers):
    full_image = make_test_image("JPEG", size=(100, 100))
    truncated = full_image[: len(full_image) // 4]
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("corrupt.jpg", truncated, "image/jpeg")},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_IMAGE"


# ------------------------------------------------------------------------------
# 10. Missing Model Checkpoint (simulated initialization failure in classifier)
# ------------------------------------------------------------------------------
def test_missing_model_weights_simulated(tmp_path):
    missing_ckpt = tmp_path / "does_not_exist" / "DDA_ckpt.pth"
    classifier = AIGeneratedImageClassifier(
        checkpoint_path=missing_ckpt,
        lazy_load=True,
    )
    res = classifier.predict(make_test_image("JPEG"))
    assert res.status == AuthenticityStatus.MODEL_UNAVAILABLE
    assert res.classification == AuthenticityClassification.MODEL_UNAVAILABLE
    assert res.model_available is False
    assert res.model_name == DEFAULT_MODEL_NAME
    assert "missing or unavailable" in str(res.details).lower()
    assert "does_not_exist" not in str(res.details)


# ------------------------------------------------------------------------------
# 11. DDA Output Logit Polarity Verification (sigmoid(logit) = P(AI))
# ------------------------------------------------------------------------------
def test_class_order_dynamic_resolution():
    ai_prob_pos, real_prob_pos = AIGeneratedImageClassifier.logit_to_probabilities(3.0)
    assert ai_prob_pos > 0.9
    assert real_prob_pos < 0.1
    assert round(ai_prob_pos + real_prob_pos, 4) == 1.0

    ai_prob_neg, real_prob_neg = AIGeneratedImageClassifier.logit_to_probabilities(-3.0)
    assert ai_prob_neg < 0.1
    assert real_prob_neg > 0.9
    assert round(ai_prob_neg + real_prob_neg, 4) == 1.0

    ai_prob_zero, real_prob_zero = AIGeneratedImageClassifier.logit_to_probabilities(0.0)
    assert ai_prob_zero == 0.5
    assert real_prob_zero == 0.5


# ------------------------------------------------------------------------------
# 12. Inconclusive / Uncalibrated Score Signal
# ------------------------------------------------------------------------------
def test_inconclusive_score_range(client, auth_headers, mock_classifier):
    mock_classifier.status = AuthenticityStatus.INCONCLUSIVE
    mock_classifier.classification = AuthenticityClassification.INCONCLUSIVE
    mock_classifier.predicted_label = "INCONCLUSIVE"
    mock_classifier.calibrated = False
    mock_classifier.ai_prob = 0.52
    mock_classifier.real_prob = 0.48

    jpeg_bytes = make_test_image("JPEG")
    res = client.post(
        ENDPOINT_URL,
        headers=auth_headers,
        files={"file": ("uncertain.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "INCONCLUSIVE"
    assert data["classification"] == "INCONCLUSIVE"
    assert data["calibrated"] is False
    assert data["predicted_label"] == "INCONCLUSIVE"
    assert data["scores"]["ai_generated"] == 0.52
    assert data["scores"]["real"] == 0.48
