"""Client for Google Gemini Visual AI Image Assessment."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import (
    gemini_api_key,
    gemini_vision_model,
    gemini_vision_timeout_seconds,
)
from app.vision.authenticity.gemini.schemas import GeminiCheckResponse, GeminiStatus
from app.vision.authenticity.preprocessing import convert_heic_to_jpeg, sniff_image_format

logger = logging.getLogger(__name__)

GEMINI_CLASSIFICATION_PROMPT = """Analyze the supplied image for visual characteristics that may indicate AI-generated imagery.

Assess observable visual evidence rather than making assumptions based on the subject, aesthetics, image quality, cleanliness, resolution or unusual content alone.

Look for meaningful visual inconsistencies or characteristics that may be associated with AI image generation, including but not limited to:
- Structural inconsistencies.
- Object geometry or spatial inconsistencies.
- Unnatural textures or repeated patterns.
- Inconsistent lighting or shadows.
- Local visual anomalies.
- Implausible details in objects or scenes.

Do not invent metadata, C2PA information, SynthID detections, image provenance or creator attribution.

You are performing visual analysis only. You are NOT verifying cryptographic provenance or detecting SynthID watermarks.

Return exactly one classification:

DETECTED
NOT_DETECTED
INCONCLUSIVE

Classification guidelines:

DETECTED:
Use only when meaningful visual indicators associated with AI-generated imagery are observed.

NOT_DETECTED:
Use when sufficient visual indicators associated with AI-generated imagery are not observed.

INCONCLUSIVE:
Use when the evidence is ambiguous, insufficient or conflicting.

Do not claim that NOT_DETECTED proves the image is real.

Provide a short explanation citing observable visual characteristics. Do not invent evidence.

Format your response as a valid JSON object with exactly two keys:
{
  "classification": "DETECTED" | "NOT_DETECTED" | "INCONCLUSIVE",
  "explanation": "Short explanation based on observed visual indicators."
}"""

MIME_BY_SNIFFED_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "HEIF": "image/heic",
}


def _parse_model_output(raw_text: str) -> tuple[Optional[GeminiStatus], Optional[str]]:
    """Parse and validate classification output from model text.

    Returns (status, explanation) or (None, None) if completely unparseable.
    """
    clean_text = raw_text.strip()
    # Strip markdown code fences if present (e.g. ```json ... ```)
    if clean_text.startswith("```"):
        lines = clean_text.splitlines()
        if len(lines) >= 2 and lines[0].startswith("```"):
            if lines[-1].startswith("```"):
                clean_text = "\n".join(lines[1:-1]).strip()
            else:
                clean_text = "\n".join(lines[1:]).strip()

    # 1. Attempt JSON parsing
    try:
        data = json.loads(clean_text)
        if isinstance(data, dict):
            raw_class = str(data.get("classification") or data.get("status") or "").strip().upper()
            explanation = str(data.get("explanation") or data.get("reason") or "").strip() or None
            if raw_class in {GeminiStatus.DETECTED.value, GeminiStatus.NOT_DETECTED.value, GeminiStatus.INCONCLUSIVE.value}:
                return GeminiStatus(raw_class), explanation
    except (json.JSONDecodeError, ValueError):
        pass

    # 2. Fallback heuristic parsing if model replied with plain text
    upper_text = clean_text.upper()
    if upper_text.startswith("DETECTED") or "\nDETECTED" in upper_text or "CLASSIFICATION: DETECTED" in upper_text:
        return GeminiStatus.DETECTED, clean_text
    if upper_text.startswith("NOT_DETECTED") or "\nNOT_DETECTED" in upper_text or "CLASSIFICATION: NOT_DETECTED" in upper_text:
        return GeminiStatus.NOT_DETECTED, clean_text
    if upper_text.startswith("INCONCLUSIVE") or "\nINCONCLUSIVE" in upper_text or "CLASSIFICATION: INCONCLUSIVE" in upper_text:
        return GeminiStatus.INCONCLUSIVE, clean_text

    return None, None


class GeminiAuthenticityClient:
    """Client for independent visual AI image assessment using Google Gemini."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        genai_client: Optional[Any] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else gemini_api_key()
        self._model = model or gemini_vision_model()
        self._timeout = timeout if timeout is not None else gemini_vision_timeout_seconds()
        self._genai_client = genai_client

    @property
    def is_configured(self) -> bool:
        """Whether a non-empty GEMINI_API_KEY is configured."""
        return bool(self._api_key and self._api_key.strip())

    @property
    def model_name(self) -> str:
        """Configured Gemini model identifier."""
        return self._model

    def _get_or_create_client(self) -> Any:
        if self._genai_client is not None:
            return self._genai_client

        from google import genai
        from google.genai import types

        timeout_ms = int(self._timeout * 1000)
        return genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=types.HttpRetryOptions(
                    attempts=3,
                    initial_delay=0.5,
                    http_status_codes=[503],
                ),
            ),
        )

    def assess_image_bytes(
        self,
        image_bytes: bytes,
        *,
        content_type: Optional[str] = None,
    ) -> GeminiCheckResponse:
        """Analyze original image bytes for visual AI generation characteristics.

        Produces an independent categorical assessment:
        - DETECTED: Meaningful AI-associated visual indicators observed.
        - NOT_DETECTED: Sufficient AI-associated visual indicators not observed.
        - INCONCLUSIVE: Ambiguous, insufficient, or contradictory evidence.
        - NOT_CONFIGURED: GEMINI_API_KEY is not set in backend configuration.
        - ERROR / UNAVAILABLE: Provider error, timeout, rate limit, or network failure.

        Preserves original image bytes without alteration.
        """
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Check configuration
        if not self.is_configured:
            logger.info("Gemini visual assessment skipped: GEMINI_API_KEY is not configured.")
            return GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.NOT_CONFIGURED,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation="GEMINI_API_KEY is not configured.",
                error_code="API_KEY_MISSING",
                checked_at=now_iso,
            )

        # 2. Check empty bytes
        if not image_bytes:
            return GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.ERROR,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation="Cannot assess image: payload is empty.",
                error_code="EMPTY_PAYLOAD",
                checked_at=now_iso,
            )

        # 3. Resolve format & prepare bytes for Gemini API
        detected_format = sniff_image_format(image_bytes)
        bytes_to_send = image_bytes
        mime_type = "image/jpeg"

        if detected_format == "HEIF":
            try:
                bytes_to_send = convert_heic_to_jpeg(image_bytes)
                mime_type = "image/jpeg"
            except Exception as exc:
                logger.warning("Could not convert HEIC for Gemini assessment: %s", exc)
                return GeminiCheckResponse(
                    provider="gemini",
                    status=GeminiStatus.ERROR,
                    assessment_type="VISUAL_AI_ASSESSMENT",
                    model=self._model,
                    explanation=f"Unsupported or corrupted image container: {exc}",
                    error_code="IMAGE_DECODE_ERROR",
                    checked_at=now_iso,
                )
        elif detected_format in MIME_BY_SNIFFED_FORMAT:
            mime_type = MIME_BY_SNIFFED_FORMAT[detected_format]
        elif content_type and "/" in content_type:
            mime_type = content_type

        # 4. Invoke Gemini API
        try:
            import httpx
            from google.genai import errors, types

            client = self._get_or_create_client()
            image_part = types.Part.from_bytes(data=bytes_to_send, mime_type=mime_type)

            response = client.models.generate_content(
                model=self._model,
                contents=[image_part, GEMINI_CLASSIFICATION_PROMPT],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )

            raw_text = getattr(response, "text", "") or ""
            if not raw_text.strip():
                return GeminiCheckResponse(
                    provider="gemini",
                    status=GeminiStatus.INCONCLUSIVE,
                    assessment_type="VISUAL_AI_ASSESSMENT",
                    model=self._model,
                    explanation="Gemini returned an empty response.",
                    error_code="EMPTY_RESPONSE",
                    checked_at=now_iso,
                )

            status, explanation = _parse_model_output(raw_text)
            if status is None:
                logger.warning("Gemini output could not be parsed: %s", raw_text[:200])
                return GeminiCheckResponse(
                    provider="gemini",
                    status=GeminiStatus.INCONCLUSIVE,
                    assessment_type="VISUAL_AI_ASSESSMENT",
                    model=self._model,
                    explanation="Visual analysis output was ambiguous or incomplete.",
                    error_code="INVALID_RESPONSE",
                    checked_at=now_iso,
                )

            return GeminiCheckResponse(
                provider="gemini",
                status=status,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation=explanation,
                error_code=None,
                checked_at=now_iso,
            )

        except errors.APIError as exc:
            # Map HTTP / API status codes
            code = getattr(exc, "code", None)
            status_str = getattr(exc, "status", "")
            logger.warning("Gemini API error (code=%s, status=%s)", code, status_str)

            if code == 429:
                err_msg = (str(getattr(exc, "message", "") or "") + " " + str(exc)).lower()
                is_quota_exhausted = "quota" in err_msg and ("per day" in err_msg or "daily" in err_msg or "exhausted" in err_msg)
                if is_quota_exhausted:
                    return GeminiCheckResponse(
                        provider="gemini",
                        status=GeminiStatus.UNAVAILABLE,
                        assessment_type="VISUAL_AI_ASSESSMENT",
                        model=self._model,
                        explanation="Gemini API quota has been exhausted. Check provider quota or billing.",
                        error_code="QUOTA_EXHAUSTED",
                        checked_at=now_iso,
                    )
                return GeminiCheckResponse(
                    provider="gemini",
                    status=GeminiStatus.UNAVAILABLE,
                    assessment_type="VISUAL_AI_ASSESSMENT",
                    model=self._model,
                    explanation="Gemini request rate limit exceeded. Please try again shortly.",
                    error_code="RATE_LIMITED",
                    checked_at=now_iso,
                )
            if code == 503:
                return GeminiCheckResponse(
                    provider="gemini",
                    status=GeminiStatus.UNAVAILABLE,
                    assessment_type="VISUAL_AI_ASSESSMENT",
                    model=self._model,
                    explanation="Gemini service is temporarily overloaded or unavailable.",
                    error_code="PROVIDER_OVERLOADED",
                    checked_at=now_iso,
                )
            if code in {400, 401, 403}:
                return GeminiCheckResponse(
                    provider="gemini",
                    status=GeminiStatus.ERROR,
                    assessment_type="VISUAL_AI_ASSESSMENT",
                    model=self._model,
                    explanation="Gemini authentication or authorization failed.",
                    error_code="AUTH_ERROR",
                    checked_at=now_iso,
                )

            return GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.ERROR,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation=f"Gemini API returned error ({code or 'unknown'}).",
                error_code="PROVIDER_ERROR",
                checked_at=now_iso,
            )

        except httpx.TimeoutException:
            logger.warning("Gemini visual assessment timed out after %.1fs", self._timeout)
            return GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.UNAVAILABLE,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation=f"Gemini visual assessment timed out after {self._timeout}s.",
                error_code="TIMEOUT",
                checked_at=now_iso,
            )

        except (httpx.ConnectError, httpx.NetworkError) as exc:
            logger.warning("Gemini connection error: %s", exc)
            return GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.UNAVAILABLE,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation="Could not connect to Gemini visual assessment service.",
                error_code="NETWORK_ERROR",
                checked_at=now_iso,
            )

        except Exception as exc:
            logger.exception("Unexpected error in Gemini visual assessment client: %s", exc)
            return GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.ERROR,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=self._model,
                explanation=f"Assessment encountered unexpected error: {type(exc).__name__}.",
                error_code="UNEXPECTED_ERROR",
                checked_at=now_iso,
            )


# Default process-wide singleton
_default_gemini_client: Optional[GeminiAuthenticityClient] = None


def get_gemini_client() -> GeminiAuthenticityClient:
    """Return process-wide Gemini authenticity client instance."""
    global _default_gemini_client
    if _default_gemini_client is None:
        _default_gemini_client = GeminiAuthenticityClient()
    return _default_gemini_client

