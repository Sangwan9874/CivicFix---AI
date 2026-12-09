from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class AuthenticityStatus(str, Enum):
    """Categorical signal for image authenticity assessment (legacy frontend-compatible values)."""

    AI_GENERATION_SUSPECTED = "AI_GENERATION_SUSPECTED"
    NO_AI_GENERATION_SIGNAL = "NO_AI_GENERATION_SIGNAL"
    INCONCLUSIVE = "INCONCLUSIVE"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"


class AuthenticityClassification(str, Enum):
    """Normalized authenticity classification labels for calibrated/uncalibrated DDA output."""

    LIKELY_AI_GENERATED = "LIKELY_AI_GENERATED"
    LIKELY_REAL = "LIKELY_REAL"
    INCONCLUSIVE = "INCONCLUSIVE"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"


class AuthenticityScores(BaseModel):
    """Model scores for real vs synthetic/AI generation signal."""

    ai_generated: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Estimated probability that image exhibits AI generation artifacts (0.0 to 1.0).",
    )
    real: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Estimated probability that image exhibits authentic photographic patterns (0.0 to 1.0).",
    )


class AuthenticityCheckResponse(BaseModel):
    """Response payload for POST /api/v1/vision/authenticity-check."""

    status: AuthenticityStatus = Field(
        ...,
        description="Categorical status representing AI generation signal.",
    )
    classification: Optional[AuthenticityClassification] = Field(
        None,
        description="Normalized DDA authenticity classification (LIKELY_AI_GENERATED, LIKELY_REAL, INCONCLUSIVE, or MODEL_UNAVAILABLE).",
    )
    model_available: bool = Field(
        ...,
        description="Whether the verification model was available and executed inference.",
    )
    predicted_label: Optional[str] = Field(
        None,
        description="Predicted label from model output (e.g. 'AI_GENERATED', 'REAL', 'INCONCLUSIVE') or None if model unavailable.",
    )
    scores: Optional[AuthenticityScores] = Field(
        None,
        description="Model output score distribution, or None if unavailable.",
    )
    confidence: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Confidence score associated with the predicted status (0.0 to 1.0).",
    )
    model_name: Optional[str] = Field(
        None,
        description="Identifier of the pretrained model used for analysis.",
    )
    model_version: Optional[str] = Field(
        None,
        description="Verified model checkpoint/revision version identifier.",
    )
    device: Optional[str] = Field(
        None,
        description="Execution device used for inference (e.g. 'cpu', 'mps', 'cuda').",
    )
    calibrated: bool = Field(
        False,
        description="Whether empirical CivicFix decision thresholds are configured and active.",
    )
    warning: str = Field(
        default=(
            "AI authenticity predictions are probabilistic advisory signals and "
            "do not represent definitive proof of authenticity or synthetic generation."
        ),
        description="Advisory disclosure highlighting that classifications are probabilistic.",
    )
    details: Optional[str] = Field(
        None,
        description="Additional context, notes, or diagnostic information.",
    )


class ProvenanceVerifyOut(BaseModel):
    """Normalized OpenAI Content Provenance summary for the unified verification API."""

    provider: str = Field(
        default="openai",
        description="Provenance verification provider name.",
    )
    status: str = Field(
        ...,
        description="OpenAI provenance check status: DETECTED, NOT_DETECTED, INCONCLUSIVE, or ERROR.",
    )
    issuer: Optional[str] = Field(
        None,
        description="Entity that signed the C2PA manifest (e.g. 'OpenAI', 'OpenAI OpCo, LLC').",
    )
    model: Optional[str] = Field(
        None,
        description="Generative model recorded in provenance credentials (e.g. 'dall-e-3', 'gpt-image').",
    )
    generated_at: Optional[str] = Field(
        None,
        description="ISO-8601 generation timestamp if recorded in manifest.",
    )
    error_code: Optional[str] = Field(
        None,
        description="Machine-readable error code if check failed (e.g. 'API_KEY_MISSING').",
    )
    details: Optional[str] = Field(
        None,
        description="Explanation or diagnostic message from provenance verification.",
    )


class DDAVerifyOut(BaseModel):
    """Normalized DDA visual analysis summary for the unified verification API."""

    status: str = Field(
        ...,
        description="DDA visual status (AI_GENERATION_SUSPECTED, NO_AI_GENERATION_SIGNAL, INCONCLUSIVE, or MODEL_UNAVAILABLE).",
    )
    ai_score: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Estimated probability that image exhibits AI generation artifacts (0.0 to 1.0).",
    )
    real_score: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Estimated probability that image exhibits authentic photographic patterns (0.0 to 1.0).",
    )
    confidence: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Confidence score associated with the visual classification (0.0 to 1.0).",
    )
    calibrated: bool = Field(
        False,
        description="Whether empirical CivicFix decision thresholds were active during inference.",
    )
    details: Optional[str] = Field(
        None,
        description="Advisory explanation or diagnostic details from visual classifier.",
    )


class SightengineVerifyOut(BaseModel):
    """Normalized Sightengine AI image detection summary for the unified verification API."""

    provider: str = Field(
        default="sightengine",
        description="Assessment provider name.",
    )
    status: str = Field(
        ...,
        description="Sightengine assessment status (DETECTED, NOT_DETECTED, INCONCLUSIVE, ERROR, UNAVAILABLE, or NOT_CONFIGURED).",
    )
    assessment_type: str = Field(
        default="AI_IMAGE_DETECTION",
        description="Explicit indicator that this is an AI image detection assessment.",
    )
    ai_score: Optional[float] = Field(
        None,
        description="Raw confidence score (0.0 to 1.0) from type.ai_generated. Note: uncalibrated provider confidence, not verified probability.",
    )
    generators: Optional[dict[str, float]] = Field(
        None,
        description="Confidence breakdown across specific generator models from type.ai_generators if available.",
    )
    model: Optional[str] = Field(
        default="genai",
        description="Sightengine model identifier used for analysis.",
    )
    explanation: Optional[str] = Field(
        None,
        description="Short advisory explanation.",
    )
    error_code: Optional[str] = Field(
        None,
        description="Machine-readable error code if check failed or was not configured.",
    )


class GeminiVerifyOut(BaseModel):
    """Normalized Gemini visual AI assessment summary (retained for backward compatibility)."""

    provider: str = Field(
        default="gemini",
        description="Assessment provider name.",
    )
    status: str = Field(
        ...,
        description="Gemini visual assessment status (DETECTED, NOT_DETECTED, INCONCLUSIVE, ERROR, UNAVAILABLE, or NOT_CONFIGURED).",
    )
    assessment_type: str = Field(
        default="VISUAL_AI_ASSESSMENT",
        description="Explicit indicator that this is a visual AI assessment, not provenance or watermark verification.",
    )
    model: Optional[str] = Field(
        None,
        description="Configured Gemini model identifier used for analysis.",
    )
    explanation: Optional[str] = Field(
        None,
        description="Short explanation based on observed visual indicators.",
    )
    error_code: Optional[str] = Field(
        None,
        description="Machine-readable error code if check failed or was not configured.",
    )


class FusionVerifyOut(BaseModel):
    """Normalized Evidence Fusion summary for the unified verification API."""

    decision: str = Field(
        ...,
        description="Categorical fusion decision combining provenance and visual authenticity.",
    )
    badge_label: str = Field(
        ...,
        description="Human-readable title/badge for display in municipal UI.",
    )
    badge_tone: str = Field(
        default="neutral",
        description="Visual presentation tone: 'positive', 'caution', 'destructive', or 'neutral'.",
    )
    explanation: str = Field(
        ...,
        description="Detailed plain-language reasoning explaining the decision.",
    )
    evidence_agreement: Optional[bool] = Field(
        None,
        description="True if provenance and visual evidence agree; False if conflicting; None if non-concordant/inconclusive.",
    )
    manual_review_required: bool = Field(
        default=True,
        description="Whether a municipal human reviewer must inspect the photo before taking enforcement action.",
    )


class PersistenceVerifyOut(BaseModel):
    """Database persistence status summary for the unified verification API."""

    saved: bool = Field(
        default=False,
        description="Whether the verification attempt was successfully persisted to the audit log.",
    )
    record_id: Optional[str] = Field(
        None,
        description="String UUID representation of the saved audit record if persisted.",
    )
    warning: Optional[str] = Field(
        None,
        description="Diagnostic warning if persistence could not be completed.",
    )


class BlockingVerifyOut(BaseModel):
    """Multi-detector AI image blocking decision and explainability details."""

    upload_blocked: bool = Field(
        ...,
        description="Whether upload is blocked because at least one detector explicitly detected AI content.",
    )
    rate_limited: bool = Field(
        False,
        description="Whether any configured verification API hit its rate/quota limit.",
    )
    verification_unavailable: bool = Field(
        False,
        description="Whether any configured verification API failed or was unavailable.",
    )
    reason_code: Optional[str] = Field(
        None,
        description="Reason code when upload is blocked (e.g. 'AI_DETECTED').",
    )
    message: str = Field(
        ...,
        description="Human-readable decision message.",
    )
    triggered_by: list[str] = Field(
        default_factory=list,
        description="List of detector keys that triggered the blocking policy (e.g. ['sightengine', 'dda']).",
    )
    detectors: dict[str, Any] = Field(
        default_factory=dict,
        description="Explainability details for each evaluated detector.",
    )


class UnifiedAuthenticityVerifyResponse(BaseModel):
    """Authoritative response payload for POST /api/v1/authenticity/verify."""

    verification_id: Optional[str] = Field(
        None,
        description="Unique UUID string identifying the persisted verification audit record.",
    )
    image_sha256: str = Field(
        ...,
        description="Deterministic 64-char hex SHA-256 hash of the untouched uploaded image bytes.",
    )
    provenance: ProvenanceVerifyOut = Field(
        ...,
        description="Layer 1: OpenAI Content Provenance verification results.",
    )
    dda: DDAVerifyOut = Field(
        ...,
        description="Layer 2: Dual Data Alignment (DDA) visual authenticity results.",
    )
    gemini: Optional[GeminiVerifyOut] = Field(
        default=None,
        description="Deprecated Layer 3: Historical Gemini visual AI assessment.",
    )
    sightengine: Optional[SightengineVerifyOut] = Field(
        default=None,
        description="Layer 3: Sightengine independent AI image detection assessment.",
    )
    fusion: FusionVerifyOut = Field(
        ...,
        description="Evidence Fusion Engine decision combining Layer 1 and Layer 2.",
    )
    persistence: PersistenceVerifyOut = Field(
        ...,
        description="Audit table persistence outcome in PostgreSQL.",
    )
    blocking: Optional[BlockingVerifyOut] = Field(
        default=None,
        description="Multi-detector AI-image blocking decision and detector explainability.",
    )


class AuthenticityHistoryItem(BaseModel):
    """Historical authenticity verification record for reporting and municipal dashboards."""

    id: str = Field(..., description="Unique UUID string of the persisted verification record.")
    report_id: Optional[str] = Field(None, description="UUID string of associated report.")
    evidence_id: Optional[str] = Field(None, description="UUID string of associated evidence photo.")
    image_sha256: str = Field(..., description="SHA-256 hexadecimal image digest.")
    provenance_provider: str = Field("openai", description="Provenance provider name.")
    provenance_status: str = Field(..., description="Provenance detection status.")
    provenance_issuer: Optional[str] = Field(None, description="C2PA manifest issuer.")
    provenance_model: Optional[str] = Field(None, description="Model identifier.")
    provenance_generated_at: Optional[datetime] = Field(None, description="Generation timestamp.")
    provenance_signals: Optional[list[dict[str, Any]]] = Field(None, description="Serialized signals.")
    dda_status: str = Field(..., description="Visual DDA assessment status.")
    dda_ai_score: Optional[float] = Field(None, description="Probability of synthetic generation.")
    dda_real_score: Optional[float] = Field(None, description="Probability of photographic authenticity.")
    dda_confidence: Optional[float] = Field(None, description="Confidence score.")
    dda_calibrated: bool = Field(False, description="Whether empirical thresholds are configured.")
    sightengine_status: Optional[str] = Field(None, description="Sightengine visual assessment status.")
    sightengine_ai_score: Optional[float] = Field(None, description="Sightengine AI detection confidence score.")
    sightengine_model: Optional[str] = Field(None, description="Sightengine model identifier.")
    sightengine_explanation: Optional[str] = Field(None, description="Sightengine visual assessment explanation.")
    sightengine_error_code: Optional[str] = Field(None, description="Sightengine error code if check failed.")
    gemini_status: Optional[str] = Field(None, description="Historical Gemini visual assessment status.")
    gemini_model: Optional[str] = Field(None, description="Historical Gemini model identifier.")
    gemini_explanation: Optional[str] = Field(None, description="Historical Gemini visual assessment explanation.")
    gemini_error_code: Optional[str] = Field(None, description="Historical Gemini error code if check failed.")
    fusion_decision: str = Field(..., description="Authoritative fusion decision.")
    fusion_reason: str = Field(..., description="Plain-language explanation.")
    evidence_agreement: Optional[bool] = Field(None, description="Concordance of evidence layers.")
    manual_review_required: bool = Field(True, description="Human review requirement.")
    verification_timestamp: datetime = Field(..., description="Audit record creation timestamp.")
    verification_version: str = Field("v1.0", description="Verification version.")

