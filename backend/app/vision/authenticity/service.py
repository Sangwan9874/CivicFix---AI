"""Service layer for image authenticity verification.

Validates image format, size, and integrity on original uncleaned bytes
before running AI-generated image classification. Orchestrates multi-layer
verification (Layer 1 OpenAI Provenance + Layer 2 CivicFix DDA) and persistence.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    get_classifier,
)
from app.vision.authenticity.fusion.engine import fuse_evidence
from app.vision.authenticity.fusion.schemas import FusionDecision, FusionResult
from app.vision.authenticity.gemini.client import (
    GeminiAuthenticityClient,
    get_gemini_client,
)
from app.vision.authenticity.gemini.schemas import (
    GeminiCheckResponse,
    GeminiStatus,
)
from app.vision.authenticity.persistence import record_verification
from app.vision.authenticity.preprocessing import (
    convert_heic_to_jpeg,
    validate_and_decode_image,
)
from app.vision.authenticity.provenance.client import (
    OpenAIProvenanceClient,
    get_provenance_client,
)
from app.vision.authenticity.provenance.schemas import (
    ProvenanceCheckResponse,
    ProvenanceStatus,
)
from app.vision.authenticity.blocking import evaluate_blocking_policy
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityStatus,
    BlockingVerifyOut,
    DDAVerifyOut,
    FusionVerifyOut,
    GeminiVerifyOut,
    PersistenceVerifyOut,
    ProvenanceVerifyOut,
    SightengineVerifyOut,
    UnifiedAuthenticityVerifyResponse,
)
from app.vision.authenticity.sightengine.client import (
    SightengineAuthenticityClient,
    get_sightengine_client,
)
from app.vision.authenticity.sightengine.schemas import (
    SightengineCheckResponse,
    SightengineStatus,
)

logger = logging.getLogger(__name__)


def validate_original_image_bytes(data: bytes) -> str:
    """Validate that data contains an allowed JPEG, PNG, WebP, or HEIC/HEIF image.

    Inspects actual file bytes and decode integrity WITHOUT stripping EXIF
    metadata, resizing, recompressing, rotating, or modifying the original bytes.

    Returns the detected format string (e.g. 'JPEG', 'PNG', 'WEBP', 'HEIF').
    """
    _, detected_format = validate_and_decode_image(data)
    return detected_format


def check_image_authenticity(
    data: bytes,
    classifier: AIGeneratedImageClassifier,
) -> AuthenticityCheckResponse:
    """Check whether original image bytes exhibit AI generation signals.

    Preserves raw bytes exactly as received before EXIF stripping, resizing,
    or recompression.
    """
    # 1. Validate file format and size on raw bytes
    validate_original_image_bytes(data)

    # 2. Run classification on original bytes
    return classifier.predict(data)


def convert_heic_upload_for_preview(data: bytes) -> bytes:
    """Convert a citizen's HEIC/HEIF photo into a <= 5 MB upright JPEG derivative."""
    return convert_heic_to_jpeg(data)


def verify_image_authenticity(
    data: bytes,
    *,
    filename: str = "photo.jpg",
    content_type: Optional[str] = None,
    report_id: Optional[uuid.UUID] = None,
    evidence_id: Optional[uuid.UUID] = None,
    db: Optional[Session] = None,
    classifier: Optional[AIGeneratedImageClassifier] = None,
    provenance_client: Optional[OpenAIProvenanceClient] = None,
    sightengine_client: Optional[SightengineAuthenticityClient] = None,
    gemini_client: Optional[GeminiAuthenticityClient] = None,
    verification_version: str = "v1.0",
) -> UnifiedAuthenticityVerifyResponse:
    """Orchestrate multi-layer authenticity verification, fusion, and persistence.

    Execution Flow:
    1. Validates original untouched bytes (format, size, corruption) via validate_original_image_bytes.
    2. Computes SHA-256 digest on original bytes.
    3. Invokes Layer 1: OpenAI Content Provenance API client.
    4. Invokes Layer 2: CivicFix DDA Visual Authenticity classifier.
    5. Invokes Layer 3: Sightengine AI Image Detection client.
    6. Fuses independent evidence signals using the hardened Evidence Fusion Engine.
    7. Persists audit record in PostgreSQL table image_authenticity_verifications via record_verification.
    8. Returns a normalized UnifiedAuthenticityVerifyResponse with complete audit metadata.
    """
    # 1. Validate file format and size on raw bytes (raises ApiError if invalid)
    validate_original_image_bytes(data)

    # 2. Compute SHA-256 on original untouched bytes
    image_sha256 = hashlib.sha256(data).hexdigest()

    # Resolve dependencies
    prov_client = provenance_client or get_provenance_client()
    dda_classifier = classifier or get_classifier()
    se_client = sightengine_client or get_sightengine_client()

    # 3. Layer 1: OpenAI Content Provenance Check
    try:
        prov_resp = prov_client.check_bytes(
            data, filename=filename, content_type=content_type
        )
    except Exception as exc:
        logger.error("OpenAI provenance client call threw exception: %s", exc, exc_info=True)
        prov_resp = ProvenanceCheckResponse(
            provider="openai",
            status=ProvenanceStatus.ERROR,
            details=f"Provenance check failed: {exc}",
            error_code="PROVIDER_EXCEPTION",
        )

    # 4. Layer 2: CivicFix DDA Visual Authenticity Check
    try:
        dda_resp = dda_classifier.predict(data)
    except Exception as exc:
        logger.error("DDA visual classifier call threw exception: %s", exc, exc_info=True)
        dda_resp = AuthenticityCheckResponse(
            status=AuthenticityStatus.MODEL_UNAVAILABLE,
            classification=AuthenticityClassification.MODEL_UNAVAILABLE,
            model_available=False,
            predicted_label=None,
            scores=None,
            confidence=None,
            model_name=getattr(dda_classifier, "model_name", "dda"),
            model_version=getattr(dda_classifier, "model_version", None),
            device=getattr(dda_classifier, "_device", None),
            calibrated=False,
            details=f"DDA visual analysis failed: {exc}",
        )

    # 5. Layer 3: Sightengine AI Image Detection
    try:
        sightengine_resp = se_client.assess_image_bytes(
            data, content_type=content_type
        )
    except Exception as exc:
        logger.error("Sightengine AI detection threw exception: %s", exc, exc_info=True)
        sightengine_resp = SightengineCheckResponse(
            provider="sightengine",
            status=SightengineStatus.ERROR,
            assessment_type="AI_IMAGE_DETECTION",
            ai_score=None,
            generators=None,
            model=getattr(se_client, "model_name", "genai"),
            explanation=f"Sightengine assessment failed: {exc}",
            error_code="PROVIDER_EXCEPTION",
        )

    # Optional fallback for legacy Gemini client if explicitly supplied
    gemini_resp = None
    if gemini_client is not None:
        try:
            gemini_resp = gemini_client.assess_image_bytes(
                data, content_type=content_type
            )
        except Exception as exc:
            logger.error("Gemini visual assessment threw exception: %s", exc, exc_info=True)
            gemini_resp = GeminiCheckResponse(
                provider="gemini",
                status=GeminiStatus.ERROR,
                assessment_type="VISUAL_AI_ASSESSMENT",
                model=getattr(gemini_client, "model_name", "gemini"),
                explanation=f"Gemini visual assessment failed: {exc}",
                error_code="PROVIDER_EXCEPTION",
            )

    # 6. Evidence Fusion Engine (Independent from Layer 3)
    try:
        fusion_res = fuse_evidence(prov_resp, dda_resp)
    except Exception as exc:
        logger.error("Evidence fusion engine threw exception: %s", exc, exc_info=True)
        fusion_res = FusionResult(
            decision=FusionDecision.MANUAL_REVIEW,
            badge_label="Manual Review Required",
            badge_tone="neutral",
            explanation=f"Evidence fusion encountered an internal error ({exc}); manual review required.",
            evidence_agreement=None,
            manual_review_required=True,
            provenance_status=prov_resp.status.value if hasattr(prov_resp.status, "value") else str(prov_resp.status),
            dda_status=dda_resp.status.value if hasattr(dda_resp.status, "value") else str(dda_resp.status),
            calibrated=dda_resp.calibrated,
        )

    # 7. Database Persistence
    verification_record = None
    persistence_saved = False
    persistence_warning = None
    if db is not None:
        try:
            verification_record = record_verification(
                db=db,
                image_sha256=image_sha256,
                fusion_result=fusion_res,
                provenance_result=prov_resp,
                dda_result=dda_resp,
                sightengine_result=sightengine_resp,
                gemini_result=gemini_resp,
                report_id=report_id,
                evidence_id=evidence_id,
                verification_version=verification_version,
                commit=True,
                raise_on_error=False,
            )
            if verification_record is not None:
                persistence_saved = True
            else:
                persistence_warning = "Database persistence failed; audit record could not be saved."
        except Exception as exc:
            logger.error("Database persistence call failed: %s", exc, exc_info=True)
            persistence_warning = f"Database persistence exception: {exc}"
    else:
        persistence_warning = "No database session provided; audit record was not persisted."

    # 8. Construct Unified Response
    record_id_str = str(verification_record.id) if verification_record else None

    prov_status_val = (
        prov_resp.status.value
        if hasattr(prov_resp.status, "value")
        else str(prov_resp.status)
    )
    dda_status_val = (
        dda_resp.status.value
        if hasattr(dda_resp.status, "value")
        else str(dda_resp.status)
    )
    sightengine_status_val = (
        sightengine_resp.status.value
        if hasattr(sightengine_resp.status, "value")
        else str(sightengine_resp.status)
    )
    fusion_decision_val = (
        fusion_res.decision.value
        if hasattr(fusion_res.decision, "value")
        else str(fusion_res.decision)
    )

    gemini_out = None
    if gemini_resp is not None:
        gemini_status_val = (
            gemini_resp.status.value
            if hasattr(gemini_resp.status, "value")
            else str(gemini_resp.status)
        )
        gemini_out = GeminiVerifyOut(
            provider="gemini",
            status=gemini_status_val,
            assessment_type=gemini_resp.assessment_type,
            model=gemini_resp.model,
            explanation=gemini_resp.explanation,
            error_code=gemini_resp.error_code,
        )

    # 8. Evaluate Multi-Detector AI Image Blocking Policy
    blocking_decision = evaluate_blocking_policy(
        dda_result=dda_resp,
        provenance_result=prov_resp,
        sightengine_result=sightengine_resp,
    )

    return UnifiedAuthenticityVerifyResponse(
        verification_id=record_id_str,
        image_sha256=image_sha256,
        provenance=ProvenanceVerifyOut(
            provider="openai",
            status=prov_status_val,
            issuer=prov_resp.issuer,
            model=prov_resp.model,
            generated_at=prov_resp.generated_at,
            error_code=prov_resp.error_code,
            details=prov_resp.details,
        ),
        dda=DDAVerifyOut(
            status=dda_status_val,
            ai_score=dda_resp.scores.ai_generated if dda_resp.scores else None,
            real_score=dda_resp.scores.real if dda_resp.scores else None,
            confidence=dda_resp.confidence,
            calibrated=dda_resp.calibrated,
            details=dda_resp.details,
        ),
        sightengine=SightengineVerifyOut(
            provider="sightengine",
            status=sightengine_status_val,
            assessment_type=sightengine_resp.assessment_type,
            ai_score=sightengine_resp.ai_score,
            generators=sightengine_resp.generators,
            model=sightengine_resp.model,
            explanation=sightengine_resp.explanation,
            error_code=sightengine_resp.error_code,
        ),
        gemini=gemini_out,
        fusion=FusionVerifyOut(
            decision=fusion_decision_val,
            badge_label=fusion_res.badge_label,
            badge_tone=fusion_res.badge_tone,
            explanation=fusion_res.explanation,
            evidence_agreement=fusion_res.evidence_agreement,
            manual_review_required=fusion_res.manual_review_required,
        ),
        persistence=PersistenceVerifyOut(
            saved=persistence_saved,
            record_id=record_id_str,
            warning=persistence_warning,
        ),
        blocking=BlockingVerifyOut(
            upload_blocked=blocking_decision.upload_blocked,
            reason_code=blocking_decision.reason_code,
            message=blocking_decision.message,
            triggered_by=blocking_decision.triggered_by,
            detectors=blocking_decision.detectors,
        ),
    )
