"""Client for Sightengine AI Image Detection API."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import httpx

from app.config import (
    sightengine_api_secret,
    sightengine_api_user,
    sightengine_endpoint,
    sightengine_timeout_seconds,
)
from app.vision.authenticity.preprocessing import convert_heic_to_jpeg, sniff_image_format
from app.vision.authenticity.sightengine.schemas import (
    SightengineCheckResponse,
    SightengineStatus,
)

logger = logging.getLogger(__name__)

# Conservative categorical decision thresholds for advisory Layer 3
THRESHOLD_AI_DETECTED = 0.85
THRESHOLD_AI_NOT_DETECTED = 0.15

MIME_BY_SNIFFED_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "HEIF": "image/heic",
}


def _interpret_score(
    score: Optional[float],
) -> Tuple[SightengineStatus, Optional[str], Optional[str]]:
    """Map raw ai_generated score (0.0 to 1.0) to categorical status and safe explanation.

    Returns (status, explanation, error_code).
    """
    if score is None:
        return (
            SightengineStatus.INCONCLUSIVE,
            "Sightengine returned a response without an ai_generated score.",
            "MISSING_SCORE",
        )

    try:
        score_val = float(score)
    except (TypeError, ValueError):
        return (
            SightengineStatus.INCONCLUSIVE,
            "Sightengine returned an unparseable ai_generated score.",
            "INVALID_SCORE_FORMAT",
        )

    score_pct = score_val * 100.0

    if score_val >= THRESHOLD_AI_DETECTED:
        return (
            SightengineStatus.DETECTED,
            f"Sightengine detected indicators consistent with AI generation (confidence: {score_pct:.1f}%).",
            None,
        )

    if score_val <= THRESHOLD_AI_NOT_DETECTED:
        return (
            SightengineStatus.NOT_DETECTED,
            f"Sightengine did not identify significant AI generation indicators (confidence: {score_pct:.1f}%). "
            f"This does not establish that the image is genuine.",
            None,
        )

    return (
        SightengineStatus.INCONCLUSIVE,
        f"Sightengine returned an intermediate confidence score ({score_pct:.1f}%); "
        f"insufficient certainty for a categorical assessment.",
        None,
    )


class SightengineAuthenticityClient:
    """Independent client for Sightengine AI-generated image detection."""

    def __init__(
        self,
        api_user: Optional[str] = None,
        api_secret: Optional[str] = None,
        endpoint: Optional[str] = None,
        timeout: Optional[float] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self._api_user = api_user if api_user is not None else sightengine_api_user()
        self._api_secret = api_secret if api_secret is not None else sightengine_api_secret()
        self._endpoint = endpoint or sightengine_endpoint()
        self._timeout = timeout if timeout is not None else sightengine_timeout_seconds()
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        """Whether non-empty SIGHTENGINE_API_USER and SIGHTENGINE_API_SECRET are set."""
        return bool(
            self._api_user
            and self._api_user.strip()
            and self._api_secret
            and self._api_secret.strip()
        )

    @property
    def model_name(self) -> str:
        """Model identifier used for Sightengine check."""
        return "genai"

    def assess_image_bytes(
        self,
        image_bytes: bytes,
        *,
        content_type: Optional[str] = None,
    ) -> SightengineCheckResponse:
        """Analyze original image bytes using Sightengine genai model.

        Categorical statuses:
        - DETECTED: Confident AI generation indicators detected (score >= 0.85).
        - NOT_DETECTED: Sufficient AI indicators not observed (score <= 0.15).
        - INCONCLUSIVE: Ambiguous intermediate score (0.15 < score < 0.85) or missing score.
        - NOT_CONFIGURED: Credentials missing.
        - UNAVAILABLE: Provider timeout, rate-limit, plan exhaustion, or 5xx server error.
        - ERROR: Authentication error, bad request, corrupted file, or malformed response.

        Never alters original image bytes.
        """
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Configuration check
        if not self.is_configured:
            logger.info("Sightengine assessment skipped: API credentials are not configured.")
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.NOT_CONFIGURED,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="SIGHTENGINE_API_USER or SIGHTENGINE_API_SECRET is not configured.",
                error_code="API_KEY_MISSING",
                checked_at=now_iso,
            )

        # 2. Empty bytes check
        if not image_bytes:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.ERROR,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="Cannot assess image: payload is empty.",
                error_code="EMPTY_PAYLOAD",
                checked_at=now_iso,
            )

        # 3. Format sniffing & preparation
        detected_format = sniff_image_format(image_bytes)
        bytes_to_send = image_bytes
        filename = "photo.jpg"
        mime_type = "image/jpeg"

        if detected_format == "HEIF":
            try:
                bytes_to_send = convert_heic_to_jpeg(image_bytes)
                filename = "converted_derivative.jpg"
                mime_type = "image/jpeg"
            except Exception as exc:
                logger.warning("Could not convert HEIC for Sightengine check: %s", exc)
                return SightengineCheckResponse(
                    provider="sightengine",
                    status=SightengineStatus.ERROR,
                    assessment_type="AI_IMAGE_DETECTION",
                    ai_score=None,
                    generators=None,
                    model=self.model_name,
                    explanation=f"Unsupported or corrupted image container: {exc}",
                    error_code="IMAGE_DECODE_ERROR",
                    checked_at=now_iso,
                )
        elif detected_format in MIME_BY_SNIFFED_FORMAT:
            mime_type = MIME_BY_SNIFFED_FORMAT[detected_format]
            ext = detected_format.lower()
            if ext == "jpeg":
                ext = "jpg"
            filename = f"photo.{ext}"
        elif content_type and "/" in content_type:
            mime_type = content_type

        # 4. Execute HTTP request with bounded retry on transient 5xx
        data_fields = {
            "models": "genai",
            "api_user": self._api_user,
            "api_secret": self._api_secret,
        }
        files = {
            "media": (filename, bytes_to_send, mime_type),
        }

        max_attempts = 2
        last_response: Optional[httpx.Response] = None

        for attempt in range(1, max_attempts + 1):
            try:
                if self._http_client is not None:
                    response = self._http_client.post(
                        self._endpoint,
                        data=data_fields,
                        files=files,
                        timeout=self._timeout,
                    )
                else:
                    with httpx.Client(timeout=self._timeout) as client:
                        response = client.post(
                            self._endpoint,
                            data=data_fields,
                            files=files,
                        )

                last_response = response

                # If transient 5xx and attempt < max_attempts, retry once after short backoff
                if response.status_code >= 500 and attempt < max_attempts:
                    logger.warning("Sightengine returned HTTP %s, retrying...", response.status_code)
                    time.sleep(0.5)
                    continue

                break

            except httpx.TimeoutException:
                logger.warning("Sightengine assessment timed out after %.1fs", self._timeout)
                return SightengineCheckResponse(
                    provider="sightengine",
                    status=SightengineStatus.UNAVAILABLE,
                    assessment_type="AI_IMAGE_DETECTION",
                    ai_score=None,
                    generators=None,
                    model=self.model_name,
                    explanation=f"Sightengine assessment timed out after {self._timeout}s.",
                    error_code="TIMEOUT",
                    checked_at=now_iso,
                )
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                logger.warning("Sightengine connection error: %s", exc)
                return SightengineCheckResponse(
                    provider="sightengine",
                    status=SightengineStatus.UNAVAILABLE,
                    assessment_type="AI_IMAGE_DETECTION",
                    ai_score=None,
                    generators=None,
                    model=self.model_name,
                    explanation="Could not connect to Sightengine detection service.",
                    error_code="NETWORK_ERROR",
                    checked_at=now_iso,
                )
            except Exception as exc:
                logger.exception("Unexpected exception connecting to Sightengine: %s", exc)
                return SightengineCheckResponse(
                    provider="sightengine",
                    status=SightengineStatus.ERROR,
                    assessment_type="AI_IMAGE_DETECTION",
                    ai_score=None,
                    generators=None,
                    model=self.model_name,
                    explanation=f"Assessment encountered unexpected error: {type(exc).__name__}.",
                    error_code="UNEXPECTED_ERROR",
                    checked_at=now_iso,
                )

        if last_response is None:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.UNAVAILABLE,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="No response received from Sightengine.",
                error_code="NO_RESPONSE",
                checked_at=now_iso,
            )

        # 5. Parse HTTP status codes
        http_code = last_response.status_code
        if http_code == 401:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.ERROR,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="Sightengine authentication failed: invalid api_user or api_secret.",
                error_code="AUTH_ERROR",
                checked_at=now_iso,
            )
        if http_code == 402:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.UNAVAILABLE,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="Sightengine API plan quota exhausted or subscription inactive.",
                error_code="QUOTA_EXHAUSTED",
                checked_at=now_iso,
            )
        if http_code == 429:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.UNAVAILABLE,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="Sightengine request rate limit exceeded. Please try again shortly.",
                error_code="RATE_LIMITED",
                checked_at=now_iso,
            )
        if http_code >= 500:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.UNAVAILABLE,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation=f"Sightengine service is temporarily unavailable (HTTP {http_code}).",
                error_code="PROVIDER_UNAVAILABLE",
                checked_at=now_iso,
            )

        # 6. Parse JSON payload
        try:
            payload = last_response.json()
        except Exception:
            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.ERROR,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation="Sightengine returned a malformed or non-JSON response.",
                error_code="INVALID_RESPONSE",
                checked_at=now_iso,
            )

        api_status = str(payload.get("status", "")).strip().lower()

        if api_status == "failure":
            err_dict = payload.get("error") or {}
            err_type = str(err_dict.get("type", "")).strip()
            err_msg = str(err_dict.get("message", "Sightengine reported failure.")).strip()

            if err_type == "credentials_error":
                return SightengineCheckResponse(
                    provider="sightengine",
                    status=SightengineStatus.ERROR,
                    assessment_type="AI_IMAGE_DETECTION",
                    ai_score=None,
                    generators=None,
                    model=self.model_name,
                    explanation="Sightengine credentials error: invalid user or secret.",
                    error_code="AUTH_ERROR",
                    checked_at=now_iso,
                )

            return SightengineCheckResponse(
                provider="sightengine",
                status=SightengineStatus.ERROR,
                assessment_type="AI_IMAGE_DETECTION",
                ai_score=None,
                generators=None,
                model=self.model_name,
                explanation=f"Sightengine API error: {err_msg}",
                error_code="PROVIDER_ERROR",
                checked_at=now_iso,
            )

        # 7. Extract documented fields: type.ai_generated and type.ai_generators
        type_obj = payload.get("type") or {}
        raw_score = type_obj.get("ai_generated")
        generators_obj = type_obj.get("ai_generators")

        parsed_generators: Optional[Dict[str, float]] = None
        if isinstance(generators_obj, dict):
            parsed_generators = {}
            for gen_name, gen_val in generators_obj.items():
                try:
                    parsed_generators[str(gen_name)] = round(float(gen_val), 4)
                except (ValueError, TypeError):
                    continue

        status, explanation, error_code = _interpret_score(raw_score)
        float_score = round(float(raw_score), 4) if raw_score is not None else None

        return SightengineCheckResponse(
            provider="sightengine",
            status=status,
            assessment_type="AI_IMAGE_DETECTION",
            ai_score=float_score,
            generators=parsed_generators,
            model=self.model_name,
            explanation=explanation,
            error_code=error_code,
            checked_at=now_iso,
        )


# Default process-wide singleton
_default_sightengine_client: Optional[SightengineAuthenticityClient] = None


def get_sightengine_client() -> SightengineAuthenticityClient:
    """Return process-wide Sightengine authenticity client instance."""
    global _default_sightengine_client
    if _default_sightengine_client is None:
        _default_sightengine_client = SightengineAuthenticityClient()
    return _default_sightengine_client

