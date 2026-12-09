"""Data contracts and schemas for Sightengine AI Image Detection."""

from __future__ import annotations

from enum import Enum
from typing import Dict, Optional

from pydantic import BaseModel, Field


class SightengineStatus(str, Enum):
    """Categorical status for Sightengine AI-generated image detection.

    Explicit semantic guarantees:
    - DETECTED: Sightengine ai_generated confidence indicates synthetic/AI content.
    - NOT_DETECTED: Sightengine ai_generated confidence does not indicate synthetic content.
      (Never interpreted as proof that image is genuine).
    - INCONCLUSIVE: Score is intermediate/ambiguous, or score is missing from response.
    - ERROR: Provider returned invalid credentials, bad request, or malformed payload.
    - UNAVAILABLE: Provider request timed out, was rate-limited, plan quota exhausted, or server error.
    - NOT_CONFIGURED: SIGHTENGINE_API_USER or SIGHTENGINE_API_SECRET is missing.
    """

    DETECTED = "DETECTED"
    NOT_DETECTED = "NOT_DETECTED"
    INCONCLUSIVE = "INCONCLUSIVE"
    ERROR = "ERROR"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"


class SightengineCheckResponse(BaseModel):
    """Standardized response from Sightengine AI Image Detection service."""

    provider: str = Field(
        default="sightengine",
        description="Assessment provider name.",
    )
    status: SightengineStatus = Field(
        ...,
        description="Categorical status (DETECTED, NOT_DETECTED, INCONCLUSIVE, ERROR, UNAVAILABLE, or NOT_CONFIGURED).",
    )
    assessment_type: str = Field(
        default="AI_IMAGE_DETECTION",
        description="Explicit indicator that this is an AI-generated image detection assessment, not cryptographic provenance.",
    )
    ai_score: Optional[float] = Field(
        None,
        description="Raw confidence score (0.0 to 1.0) from type.ai_generated. Note: uncalibrated provider confidence, not verified probability.",
    )
    generators: Optional[Dict[str, float]] = Field(
        None,
        description="Granular per-generator confidence breakdown from type.ai_generators if provided by API.",
    )
    model: Optional[str] = Field(
        default="genai",
        description="Sightengine model identifier used for check (e.g. genai).",
    )
    explanation: Optional[str] = Field(
        None,
        description="Human-readable advisory explanation.",
    )
    error_code: Optional[str] = Field(
        None,
        description="Machine-readable error code if check failed or was unconfigured.",
    )
    checked_at: Optional[str] = Field(
        None,
        description="ISO-8601 timestamp of analysis completion.",
    )

