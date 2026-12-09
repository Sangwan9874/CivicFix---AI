"""Unit and integration tests for OpenAI Content Provenance Verification service (Phase 1)."""

import os
from typing import Any
import httpx
import pytest

from app.vision.authenticity.provenance.client import (
    OpenAIProvenanceClient,
    get_provenance_client,
)
from app.vision.authenticity.provenance.normalizer import (
    normalize_openai_provenance_response,
)
from app.vision.authenticity.provenance.schemas import (
    ProvenanceCheckResponse,
    ProvenanceStatus,
)


class MockTransport(httpx.BaseTransport):
    """Mock HTTP transport returning controlled responses or exceptions."""

    def __init__(self, handler):
        self.handler = handler

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self.handler(request)


# ---------------------------------------------------------------------------
# 1. Graceful fallback on missing API key
# ---------------------------------------------------------------------------

def test_missing_api_key_fallback():
    client = OpenAIProvenanceClient(api_key="")
    assert not client.is_configured

    result = client.check_bytes(b"\xff\xd8\xff\xe0testjpegcontent")
    assert result.status == ProvenanceStatus.ERROR
    assert result.error_code == "API_KEY_MISSING"
    assert "OPENAI_API_KEY is not configured" in (result.details or "")
    assert result.provider == "openai"


def test_empty_payload_rejection():
    client = OpenAIProvenanceClient(api_key="sk-test-key-12345")
    result = client.check_bytes(b"")
    assert result.status == ProvenanceStatus.ERROR
    assert result.error_code == "EMPTY_PAYLOAD"


# ---------------------------------------------------------------------------
# 2. C2PA Content Credentials Detection
# ---------------------------------------------------------------------------

def test_c2pa_detected():
    sample_response = {
        "created_at": 1722090000,
        "object": "content_provenance_check",
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI OpCo, LLC",
                "model": "gpt-image",
                "generated_at": "2026-07-27T18:34:12Z",
                "outcome": "detected",
                "validation_state": "trusted",
            }
        ],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers.get("authorization") == "Bearer sk-test-key"
        return httpx.Response(200, json=sample_response)

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"fake-image-bytes", filename="c2pa_photo.jpg")
    assert result.status == ProvenanceStatus.DETECTED
    assert result.issuer == "OpenAI OpCo, LLC"
    assert result.model == "gpt-image"
    assert result.generated_at == "2026-07-27T18:34:12Z"
    assert len(result.signals) == 1
    assert result.signals[0].type == "c2pa"
    assert result.signals[0].validation_state == "trusted"
    assert "OpenAI OpCo, LLC" in (result.details or "")


# ---------------------------------------------------------------------------
# 3. SynthID Watermark Detection
# ---------------------------------------------------------------------------

def test_synthid_detected():
    sample_response = {
        "created_at": 1722095000,
        "object": "content_provenance_check",
        "results": [
            {
                "type": "synthid",
                "detected": True,
                "model": "dall-e-3",
            }
        ],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=sample_response)

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"fake-image-bytes", filename="synthid_photo.png")
    assert result.status == ProvenanceStatus.DETECTED
    assert result.model == "dall-e-3"
    assert len(result.signals) == 1
    assert result.signals[0].type == "synthid"
    assert result.signals[0].detected is True


# ---------------------------------------------------------------------------
# 4. Multi-signal: C2PA + SynthID Dual Detection
# ---------------------------------------------------------------------------

def test_dual_c2pa_and_synthid_detected():
    sample_response = {
        "created_at": 1722096000,
        "object": "content_provenance_check",
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI",
                "model": "gpt-image-v2",
                "generated_at": "2026-08-01T10:00:00Z",
                "outcome": "detected",
                "validation_state": "valid",
            },
            {
                "type": "synthid",
                "detected": True,
            },
        ],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=sample_response)

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"bytes")
    assert result.status == ProvenanceStatus.DETECTED
    assert result.issuer == "OpenAI"
    assert result.model == "gpt-image-v2"
    assert len(result.signals) == 2


# ---------------------------------------------------------------------------
# 5. No Provenance Signals Detected
# ---------------------------------------------------------------------------

def test_not_detected_empty_results():
    sample_response = {
        "created_at": 1722090000,
        "object": "content_provenance_check",
        "results": [],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=sample_response)

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"genuine-camera-photo")
    assert result.status == ProvenanceStatus.NOT_DETECTED
    assert result.issuer is None
    assert result.model is None
    assert "No OpenAI" in (result.details or "")


def test_not_detected_explicit_negative_signals():
    sample_response = {
        "created_at": 1722090000,
        "object": "content_provenance_check",
        "results": [
            {"type": "c2pa", "outcome": "not_detected"},
            {"type": "synthid", "detected": False},
        ],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=sample_response)

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"genuine-camera-photo")
    assert result.status == ProvenanceStatus.NOT_DETECTED


# ---------------------------------------------------------------------------
# 6. Inconclusive (Corrupted or Tampered Credentials)
# ---------------------------------------------------------------------------

def test_inconclusive_tampered_c2pa():
    sample_response = {
        "created_at": 1722090000,
        "object": "content_provenance_check",
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI",
                "outcome": "inconclusive",
                "validation_state": "corrupted",
            }
        ],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=sample_response)

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"tampered-photo")
    assert result.status == ProvenanceStatus.INCONCLUSIVE
    assert "corrupted" in (result.details or "")


# ---------------------------------------------------------------------------
# 7. Error Handling: Auth, Rate Limit, Server Errors, Timeouts
# ---------------------------------------------------------------------------

def test_auth_failure_401():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401, json={"error": {"message": "Invalid API key provided", "type": "invalid_request_error"}}
        )

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-invalid-key", client=mock_client)

    result = client.check_bytes(b"photo-bytes")
    assert result.status == ProvenanceStatus.ERROR
    assert result.http_status == 401
    assert result.error_code == "AUTH_FAILED"
    assert "authentication failed" in (result.details or "")


def test_rate_limited_429():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, json={"error": {"message": "Rate limit exceeded", "type": "requests"}}
        )

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"photo-bytes")
    assert result.status == ProvenanceStatus.ERROR
    assert result.http_status == 429
    assert result.error_code == "RATE_LIMITED"


def test_upstream_500_error():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"photo-bytes")
    assert result.status == ProvenanceStatus.ERROR
    assert result.http_status == 500
    assert result.error_code == "UPSTREAM_SERVER_ERROR"


def test_network_timeout_handled_gracefully():
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("Read timed out")

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client, timeout=5.0)

    result = client.check_bytes(b"photo-bytes")
    assert result.status == ProvenanceStatus.ERROR
    assert result.error_code == "TIMEOUT"
    assert "timed out" in (result.details or "")


def test_network_connect_error_handled_gracefully():
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Failed to resolve api.openai.com")

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"photo-bytes")
    assert result.status == ProvenanceStatus.ERROR
    assert result.error_code == "NETWORK_ERROR"
    assert "connection" in (result.details or "")


def test_malformed_json_response_handled_gracefully():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"this is not valid json")

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    result = client.check_bytes(b"photo-bytes")
    assert result.status == ProvenanceStatus.ERROR
    assert result.error_code == "INVALID_JSON"


# ---------------------------------------------------------------------------
# 8. Preservation of Original Image Bytes in Multipart Request
# ---------------------------------------------------------------------------

def test_original_image_bytes_preserved():
    def handler(req: httpx.Request) -> httpx.Response:
        content = req.read()
        assert b"RAW_EXIF_PRESERVED_BYTES_1234567890" in content
        return httpx.Response(200, json={"created_at": 1722090000, "results": []})

    mock_client = httpx.Client(transport=MockTransport(handler))
    client = OpenAIProvenanceClient(api_key="sk-test-key", client=mock_client)

    raw_test_bytes = b"\xff\xd8\xff\xe1RAW_EXIF_PRESERVED_BYTES_1234567890"
    result = client.check_bytes(raw_test_bytes, filename="camera_orig.jpg")
    assert result.status == ProvenanceStatus.NOT_DETECTED


# ---------------------------------------------------------------------------
# 8.1. Untrusted/Corrupted C2PA Security & Independent Signal Evaluation
# ---------------------------------------------------------------------------

def test_untrusted_or_invalid_c2pa_is_never_detected():
    """Invalid or untrusted C2PA manifests must NEVER be accepted as trusted AI provenance."""
    sample_response = {
        "created_at": 1722090000,
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI OpCo, LLC",
                "model": "gpt-image",
                "outcome": "detected",
                "validation_state": "untrusted",
            }
        ],
    }
    norm = normalize_openai_provenance_response(sample_response)
    assert norm.status == ProvenanceStatus.INCONCLUSIVE
    assert norm.status != ProvenanceStatus.DETECTED
    assert "corrupted, untrusted, or inconclusive" in (norm.details or "")


def test_independent_c2pa_and_synthid_evaluation():
    """C2PA and SynthID signals must be evaluated independently."""
    sample_response = {
        "created_at": 1722090000,
        "results": [
            {
                "type": "c2pa",
                "outcome": "inconclusive",
                "validation_state": "invalid",
            },
            {
                "type": "synthid",
                "detected": True,
                "model": "dall-e-3",
            },
        ],
    }
    norm = normalize_openai_provenance_response(sample_response)
    # SynthID detected independently confirms provenance despite corrupted C2PA manifest
    assert norm.status == ProvenanceStatus.DETECTED
    assert norm.model == "dall-e-3"
    assert len(norm.signals) == 2


def test_missing_or_empty_signals_never_claim_authenticity():
    """Absence of provenance signals must never be interpreted as proof of real photography."""
    sample_response = {
        "created_at": 1722090000,
        "results": [],
    }
    norm = normalize_openai_provenance_response(sample_response)
    assert norm.status == ProvenanceStatus.NOT_DETECTED
    assert "authentic" not in (norm.details or "").lower()
    assert "verified real" not in (norm.details or "").lower()


def test_missing_validation_state_with_issuer_cannot_be_detected():
    """An issuer string alone with missing validation_state CANNOT establish trusted provenance."""
    sample_response = {
        "created_at": 1722090000,
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI OpCo, LLC",
                "model": "gpt-image",
                "outcome": "detected",
                "validation_state": None,
            }
        ],
    }
    norm = normalize_openai_provenance_response(sample_response)
    assert norm.status == ProvenanceStatus.INCONCLUSIVE
    assert norm.status != ProvenanceStatus.DETECTED
    assert norm.issuer is None  # Untrusted issuer not extracted


def test_unknown_validation_state_with_issuer_cannot_be_detected():
    """Unknown or unverified validation states CANNOT be interpreted as trusted."""
    sample_response = {
        "created_at": 1722090000,
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI OpCo, LLC",
                "outcome": "detected",
                "validation_state": "self_signed_unknown_ca",
            }
        ],
    }
    norm = normalize_openai_provenance_response(sample_response)
    assert norm.status == ProvenanceStatus.INCONCLUSIVE
    assert norm.status != ProvenanceStatus.DETECTED


def test_inconclusive_outcome_with_issuer_remains_inconclusive():
    """An inconclusive outcome CANNOT become DETECTED merely because an issuer exists."""
    sample_response = {
        "created_at": 1722090000,
        "results": [
            {
                "type": "c2pa",
                "issuer": "OpenAI OpCo, LLC",
                "outcome": "inconclusive",
                "validation_state": "valid",
            }
        ],
    }
    norm = normalize_openai_provenance_response(sample_response)
    assert norm.status == ProvenanceStatus.INCONCLUSIVE
    assert norm.status != ProvenanceStatus.DETECTED


def test_explicitly_valid_and_trusted_c2pa_produces_detected():
    """Explicitly valid or trusted validation state with detected outcome produces DETECTED."""
    for valid_state in ("valid", "trusted"):
        sample_response = {
            "created_at": 1722090000,
            "results": [
                {
                    "type": "c2pa",
                    "issuer": "OpenAI OpCo, LLC",
                    "model": "dall-e-3",
                    "outcome": "detected",
                    "validation_state": valid_state,
                }
            ],
        }
        norm = normalize_openai_provenance_response(sample_response)
        assert norm.status == ProvenanceStatus.DETECTED
        assert norm.issuer == "OpenAI OpCo, LLC"
        assert norm.model == "dall-e-3"


# ---------------------------------------------------------------------------
# 9. Live API Test (Clearly marked, conditionally executed)
# ---------------------------------------------------------------------------

def test_live_openai_api_integration():
    """Live integration test against api.openai.com.

    Skipped unless a valid OPENAI_API_KEY is present in the environment.
    """
    live_key = os.getenv("OPENAI_API_KEY")
    if not live_key or live_key.startswith("sk-placeholder") or live_key == "":
        pytest.skip("LIVE API TEST SKIPPED: OPENAI_API_KEY is not configured in environment.")

    client = OpenAIProvenanceClient(api_key=live_key)
    # 1x1 transparent PNG
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
        b"\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00"
        b"IEND\xaeB`\x82"
    )
    result = client.check_bytes(png_bytes, filename="live_test.png", content_type="image/png")
    assert result.status in (ProvenanceStatus.DETECTED, ProvenanceStatus.NOT_DETECTED, ProvenanceStatus.ERROR)
    print(f"\nLive API result: {result.status} (details: {result.details})")
