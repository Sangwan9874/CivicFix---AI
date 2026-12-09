"""Data contracts and schemas for Gemini Visual AI Image Assessment."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class GeminiStatus(str, Enum):
    """Categorical status for Gemini visual AI assessment.

    Explicit semantic guarantees:
    - DETECTED: Visual indicators consistent with AI-generated imagery observed.
    - NOT_DETECTED: Sufficient AI-associated visual indicators not observed.
      (Never interpreted as proof that image is genuine).
    - INCONCLUSIVE: Evidence is ambiguous, insufficient, or conflicting.
    - ERROR: Provider call returned an invalid response, authentication error, or failed.
    - UNAVAILABLE: Provider request timed out, was rate-limited, or provider is overloaded.
    - NOT_CONFIGURED: GEMINI_API_KEY is missing.
    """

    DETECTED = "DETECTED"
    NOT_DETECTED = "NOT_DETECTED"
    INCONCLUSIVE = "INCONCLUSIVE"
    ERROR = "ERROR"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"


class GeminiCheckResponse(BaseModel):
    """Standardized response from Gemini Visual AI Assessment."""

    provider: str = Field(
        default="gemini",
        description="Assessment provider name.",
    )
    status: GeminiStatus = Field(
        ...,
        description="Categorical visual assessment status (DETECTED, NOT_DETECTED, INCONCLUSIVE, ERROR, UNAVAILABLE, or NOT_CONFIGURED).",
    )
    assessment_type: str = Field(
        default="VISUAL_AI_ASSESSMENT",
        description="Explicit indicator that this is a visual AI assessment, not provenance or watermark verification.",
    )
    model: Optional[str] = Field(
        None,
        description="Identifier of the configured Gemini model used for assessment.",
    )
    explanation: Optional[str] = Field(
        None,
        description="Short explanation based on observed visual indicators.",
    )
    error_code: Optional[str] = Field(
        None,
        description="Machine-readable error code if check failed or was not configured.",
    )
    checked_at: Optional[str] = Field(
        None,
        description="ISO-8601 timestamp of analysis completion.",
    )

