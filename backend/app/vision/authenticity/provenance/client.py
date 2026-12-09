"""HTTP client for OpenAI Content Provenance Verification API."""

import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.config import (
    openai_api_key,
    openai_provenance_endpoint,
    openai_provenance_timeout_seconds,
)
from app.vision.authenticity.preprocessing import sniff_image_format
from app.vision.authenticity.provenance.normalizer import normalize_openai_provenance_response
from app.vision.authenticity.provenance.schemas import (
    ProvenanceCheckResponse,
    ProvenanceStatus,
)

logger = logging.getLogger(__name__)

MIME_BY_SNIFFED_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "HEIF": "image/heic",
}


class OpenAIProvenanceClient:
    """Client for verifying C2PA Content Credentials and SynthID via OpenAI API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        endpoint: Optional[str] = None,
        timeout: Optional[float] = None,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else openai_api_key()
        self._endpoint = endpoint or openai_provenance_endpoint()
        self._timeout = timeout if timeout is not None else openai_provenance_timeout_seconds()
        self._client = client

    @property
    def is_configured(self) -> bool:
        """Whether a non-empty OpenAI API key is present."""
        return bool(self._api_key and self._api_key.strip())

    def _resolve_mime_type(self, data: bytes, explicit_content_type: Optional[str] = None) -> str:
        if explicit_content_type and "/" in explicit_content_type:
            return explicit_content_type
        detected = sniff_image_format(data)
        return MIME_BY_SNIFFED_FORMAT.get(detected, "application/octet-stream")

    def check_bytes(
        self,
        image_bytes: bytes,
        *,
        filename: str = "photo.jpg",
        content_type: Optional[str] = None,
    ) -> ProvenanceCheckResponse:
        """Submit untouched original image bytes to OpenAI Content Provenance API.

        Never alters, downsamples, or compresses image_bytes. If the API key is
        missing or the service is unreachable, returns a clean structured
        ProvenanceCheckResponse with status=ERROR rather than raising exceptions.
        """
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Graceful fallback when API key is missing
        if not self.is_configured:
            logger.info("OpenAI Content Provenance skipped: OPENAI_API_KEY is not configured.")
            return ProvenanceCheckResponse(
                provider="openai",
                status=ProvenanceStatus.ERROR,
                details="OpenAI Content Provenance check unavailable: OPENAI_API_KEY is not configured.",
                error_code="API_KEY_MISSING",
                checked_at=now_iso,
            )

        if not image_bytes:
            return ProvenanceCheckResponse(
                provider="openai",
                status=ProvenanceStatus.ERROR,
                details="Cannot verify provenance: image payload is empty.",
                error_code="EMPTY_PAYLOAD",
                checked_at=now_iso,
            )

        mime = self._resolve_mime_type(image_bytes, content_type)
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "User-Agent": "CivicFix-AI/1.0",
        }
        files = {
            "file": (filename, image_bytes, mime),
        }

        # 2. Execute network request with timeout and error handling
        http_client = self._client or httpx.Client(timeout=self._timeout)
        should_close = self._client is None

        try:
            response = http_client.post(self._endpoint, headers=headers, files=files)
            http_status = response.status_code

            # Handle 200 OK
            if http_status == 200:
                try:
                    payload = response.json()
                    return normalize_openai_provenance_response(payload, http_status=200)
                except Exception as exc:
                    logger.error("Failed to parse JSON response from OpenAI Provenance API: %s", exc)
                    return ProvenanceCheckResponse(
                        provider="openai",
                        status=ProvenanceStatus.ERROR,
                        details="Invalid JSON returned by OpenAI Provenance API.",
                        http_status=200,
                        error_code="INVALID_JSON",
                        checked_at=now_iso,
                    )

            # Handle Non-200 responses
            error_details: str
            error_code = f"HTTP_{http_status}"

            try:
                err_payload = response.json()
                msg = err_payload.get("error", {}).get("message") or err_payload.get("message")
                error_details = f"OpenAI Provenance API error ({http_status}): {msg}" if msg else f"HTTP {http_status}"
            except Exception:
                error_details = f"OpenAI Provenance API returned HTTP status {http_status}."

            if http_status in (401, 403):
                error_code = "AUTH_FAILED"
                error_details = "OpenAI API authentication failed (check OPENAI_API_KEY)."
                logger.warning("OpenAI Content Provenance authentication failed (HTTP %s).", http_status)
            elif http_status == 429:
                error_code = "RATE_LIMITED"
                error_details = "OpenAI API rate limit exceeded."
                logger.warning("OpenAI Content Provenance rate limit reached.")
            elif http_status >= 500:
                error_code = "UPSTREAM_SERVER_ERROR"
                logger.error("OpenAI Content Provenance upstream server error: %s", http_status)

            return ProvenanceCheckResponse(
                provider="openai",
                status=ProvenanceStatus.ERROR,
                details=error_details,
                http_status=http_status,
                error_code=error_code,
                checked_at=now_iso,
            )

        except httpx.TimeoutException:
            logger.warning("OpenAI Content Provenance request timed out after %.1f seconds.", self._timeout)
            return ProvenanceCheckResponse(
                provider="openai",
                status=ProvenanceStatus.ERROR,
                details=f"OpenAI Content Provenance verification timed out after {self._timeout}s.",
                error_code="TIMEOUT",
                checked_at=now_iso,
            )
        except (httpx.ConnectError, httpx.NetworkError) as exc:
            logger.warning("OpenAI Content Provenance network connection error: %s", exc)
            return ProvenanceCheckResponse(
                provider="openai",
                status=ProvenanceStatus.ERROR,
                details="Could not establish connection to OpenAI Content Provenance API.",
                error_code="NETWORK_ERROR",
                checked_at=now_iso,
            )
        except Exception as exc:
            logger.exception("Unexpected error in OpenAI Content Provenance client: %s", exc)
            return ProvenanceCheckResponse(
                provider="openai",
                status=ProvenanceStatus.ERROR,
                details=f"Provenance check encountered unexpected error: {type(exc).__name__}.",
                error_code="UNEXPECTED_ERROR",
                checked_at=now_iso,
            )
        finally:
            if should_close:
                http_client.close()


# Module-level client instance provider
_default_provenance_client: Optional[OpenAIProvenanceClient] = None


def get_provenance_client() -> OpenAIProvenanceClient:
    """Return the process-wide default OpenAI provenance client."""
    global _default_provenance_client
    if _default_provenance_client is None:
        _default_provenance_client = OpenAIProvenanceClient()
    return _default_provenance_client

