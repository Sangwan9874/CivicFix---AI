"""Schemas and data models for the CivicFix Evidence Fusion Engine."""

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class FusionDecision(str, Enum):
    """Authoritative fusion decisions combining provenance and visual authenticity."""

    OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT = "OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT"
    OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT = "OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT"
    AI_SUSPICIOUS_UNCONFIRMED = "AI_SUSPICIOUS_UNCONFIRMED"
    NO_AI_SIGNAL_DETECTED = "NO_AI_SIGNAL_DETECTED"
    PROVENANCE_INCONCLUSIVE = "PROVENANCE_INCONCLUSIVE"
    PROVENANCE_UNAVAILABLE = "PROVENANCE_UNAVAILABLE"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class FusionResult(BaseModel):
    """Result of combining OpenAI Content Provenance with DDA visual authenticity."""

    decision: FusionDecision = Field(
        ...,
        description="Categorical fusion decision from the 7 standard decision policies.",
    )
    badge_label: str = Field(
        ...,
        description="Human-readable title/badge suitable for display in UI summaries.",
    )
    badge_tone: str = Field(
        default="neutral",
        description="Visual presentation tone: 'positive', 'caution', 'destructive', or 'neutral'.",
    )
    explanation: str = Field(
        ...,
        description="Detailed plain-language reasoning explaining the decision and evidence.",
    )
    evidence_agreement: Optional[bool] = Field(
        None,
        description="True if provenance and visual evidence agree; False if conflicting; None if inconclusive.",
    )
    manual_review_required: bool = Field(
        default=False,
        description="Whether a municipal human reviewer should inspect the photo before action.",
    )
    provenance_status: Optional[str] = Field(
        None,
        description="Summary of provenance input status (e.g. 'DETECTED', 'NOT_DETECTED', etc.).",
    )
    dda_status: Optional[str] = Field(
        None,
        description="Summary of DDA visual input status (e.g. 'AI_GENERATION_SUSPECTED', etc.).",
    )
    calibrated: bool = Field(
        default=False,
        description="Whether visual DDA thresholds were calibrated on verified civic photos.",
    )
    provenance_summary: Optional[dict[str, Any]] = Field(
        None,
        description="Preserved key provenance metadata (issuer, model, timestamp, signal types).",
    )
    dda_summary: Optional[dict[str, Any]] = Field(
        None,
        description="Preserved key visual DDA scores and status.",
    )
    fused_at: Optional[str] = Field(
        None,
        description="ISO-8601 timestamp when fusion evaluation was generated.",
    )

