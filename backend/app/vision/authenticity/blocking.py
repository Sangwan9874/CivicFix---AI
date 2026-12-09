"""Multi-detector image authenticity blocking policy and explainability service."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional
from pydantic import BaseModel, Field

from app.vision.authenticity.provenance.schemas import ProvenanceCheckResponse, ProvenanceStatus
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityStatus,
    DDAVerifyOut,
    ProvenanceVerifyOut,
    SightengineVerifyOut,
)
from app.vision.authenticity.sightengine.schemas import SightengineCheckResponse, SightengineStatus

logger = logging.getLogger(__name__)

REASON_CODE_AI_DETECTED = "AI_DETECTED"
BLOCKING_TITLE = "AI-Generated Image Detected"
BLOCKING_MESSAGE = (
    "This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence."
)
ALLOWED_MESSAGE = (
    "No eligible detection system identified sufficient indicators of AI generation to block this image."
)


class DetectorExplainability(BaseModel):
    """Detailed explainability fields for one detector."""

    detector_id: str
    name: str
    provider: str
    status: str
    decision: str
    flagged: bool
    explanation: str

    # DDA specific
    ai_score: Optional[float] = None
    real_score: Optional[float] = None
    confidence: Optional[float] = None
    calibrated: Optional[bool] = None
    calibration_status: Optional[str] = None
    model_name: Optional[str] = None

    # Provenance specific
    provenance_verified: Optional[bool] = None
    issuer: Optional[str] = None
    model: Optional[str] = None
    signals_detected: Optional[bool] = None
    details: Optional[str] = None

    # Sightengine specific
    generators: Optional[dict[str, float]] = None


class BlockingDecision(BaseModel):
    """Authoritative outcome of multi-detector AI-image blocking evaluation."""

    upload_blocked: bool = Field(..., description="Whether upload must be blocked.")
    rate_limited: bool = Field(False, description="Whether a verification API hit its rate/quota limit.")
    verification_unavailable: bool = Field(
        False, description="Whether a configured verification API failed or was unavailable."
    )
    reason_code: Optional[str] = Field(None, description="Reason code if blocked, e.g. 'AI_DETECTED'.")
    message: str = Field(..., description="User-facing summary message.")
    triggered_by: list[str] = Field(
        default_factory=list, description="Detector IDs that triggered blocking."
    )
    detectors: dict[str, Any] = Field(
        default_factory=dict, description="Per-detector explainability data."
    )

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def evaluate_blocking_policy(
    dda_result: Optional[AuthenticityCheckResponse | DDAVerifyOut | dict[str, Any]] = None,
    provenance_result: Optional[ProvenanceCheckResponse | ProvenanceVerifyOut | dict[str, Any]] = None,
    sightengine_result: Optional[SightengineCheckResponse | SightengineVerifyOut | dict[str, Any]] = None,
) -> BlockingDecision:
    """Evaluate multi-detector AI-image blocking policy.

    Policy:
    BLOCK if at least ONE eligible detector returns an explicit AI-DETECTED result:
    BLOCK = (
        DDA explicitly DETECTED (calibrated)
        OR
        OpenAI provenance explicitly VERIFIED_AI_PROVENANCE (DETECTED)
        OR
        Sightengine explicitly DETECTED
    )

    Rules:
    - DETECTED: triggers blocking when produced by an eligible detector.
    - NOT_DETECTED: does NOT trigger blocking.
    - INCONCLUSIVE: does NOT trigger blocking.
    - UNAVAILABLE: does NOT trigger blocking.
    - ERROR: does NOT trigger blocking.
    - NOT_CONFIGURED: does NOT trigger blocking.
    - UNCALIBRATED: must NOT trigger blocking based on numerical score alone. Only explicit calibrated detection triggers blocking.
    """
    # -------------------------------------------------------------------------
    # 1. DDA Evaluation
    # -------------------------------------------------------------------------
    dda_status = None
    dda_classification = None
    dda_label = None
    dda_calibrated = False
    dda_ai_score = None
    dda_real_score = None
    dda_conf = None
    dda_model = "dinov2-vit-l14-dda"
    dda_details = None

    if dda_result is not None:
        if isinstance(dda_result, dict):
            dda_status = str(dda_result.get("status") or "").upper()
            dda_classification = str(dda_result.get("classification") or "").upper()
            dda_label = str(dda_result.get("predicted_label") or "").upper()
            dda_calibrated = dda_result.get("calibrated") is True
            scores = dda_result.get("scores") or {}
            if isinstance(scores, dict):
                dda_ai_score = scores.get("ai_generated")
                dda_real_score = scores.get("real")
            else:
                dda_ai_score = dda_result.get("ai_score")
                dda_real_score = dda_result.get("real_score")
            dda_conf = dda_result.get("confidence")
            dda_model = str(dda_result.get("model_name") or dda_model)
            dda_details = dda_result.get("details")
        else:
            status_val = getattr(dda_result, "status", None)
            dda_status = str(getattr(status_val, "value", status_val) or "").upper()
            classif = getattr(dda_result, "classification", None)
            dda_classification = str(getattr(classif, "value", classif) or "").upper()
            dda_label = str(getattr(dda_result, "predicted_label", "") or "").upper()
            dda_calibrated = getattr(dda_result, "calibrated", False) is True
            scores = getattr(dda_result, "scores", None)
            if scores:
                dda_ai_score = getattr(scores, "ai_generated", None)
                dda_real_score = getattr(scores, "real", None)
            else:
                dda_ai_score = getattr(dda_result, "ai_score", None)
                dda_real_score = getattr(dda_result, "real_score", None)
            dda_conf = getattr(dda_result, "confidence", None)
            dda_model = getattr(dda_result, "model_name", None) or dda_model
            dda_details = getattr(dda_result, "details", None)

    is_dda_detected = (
        dda_status == "AI_GENERATION_SUSPECTED"
        or dda_classification == "LIKELY_AI_GENERATED"
        or dda_label == "AI_GENERATED"
    ) and dda_calibrated

    # -------------------------------------------------------------------------
    # 2. OpenAI Content Provenance Evaluation
    # -------------------------------------------------------------------------
    prov_status = None
    prov_issuer = None
    prov_model = None
    prov_details = None
    prov_signals = None
    prov_error_code = None

    if provenance_result is not None:
        if isinstance(provenance_result, dict):
            prov_status = str(provenance_result.get("status") or "").upper()
            prov_issuer = provenance_result.get("issuer")
            prov_model = provenance_result.get("model")
            prov_details = provenance_result.get("details")
            prov_signals = provenance_result.get("signals")
            prov_error_code = str(provenance_result.get("error_code") or "").upper() or None
        else:
            status_val = getattr(provenance_result, "status", None)
            prov_status = str(getattr(status_val, "value", status_val) or "").upper()
            prov_issuer = getattr(provenance_result, "issuer", None)
            prov_model = getattr(provenance_result, "model", None)
            prov_details = getattr(provenance_result, "details", None)
            prov_signals = getattr(provenance_result, "signals", None)
            prov_error_code = str(getattr(provenance_result, "error_code", None) or "").upper() or None

    is_provenance_detected = prov_status == "DETECTED"

    # -------------------------------------------------------------------------
    # 3. Sightengine AI Image Detection Evaluation
    # -------------------------------------------------------------------------
    se_status = None
    se_ai_score = None
    se_generators = None
    se_model = "genai"
    se_explanation = None
    se_error_code = None

    if sightengine_result is not None:
        if isinstance(sightengine_result, dict):
            se_status = str(sightengine_result.get("status") or "").upper()
            se_ai_score = sightengine_result.get("ai_score")
            se_generators = sightengine_result.get("generators")
            se_model = str(sightengine_result.get("model") or se_model)
            se_explanation = sightengine_result.get("explanation")
            se_error_code = str(sightengine_result.get("error_code") or "").upper() or None
        else:
            status_val = getattr(sightengine_result, "status", None)
            se_status = str(getattr(status_val, "value", status_val) or "").upper()
            se_ai_score = getattr(sightengine_result, "ai_score", None)
            se_generators = getattr(sightengine_result, "generators", None)
            se_model = getattr(sightengine_result, "model", None) or se_model
            se_explanation = getattr(sightengine_result, "explanation", None)
            se_error_code = str(getattr(sightengine_result, "error_code", None) or "").upper() or None

    is_sightengine_detected = se_status == "DETECTED"

    # -------------------------------------------------------------------------
    # 4. Trigger Resolution & Decision
    # -------------------------------------------------------------------------
    triggered_by: list[str] = []
    if is_dda_detected:
        triggered_by.append("dda")
    if is_provenance_detected:
        triggered_by.append("openai_provenance")
    if is_sightengine_detected:
        triggered_by.append("sightengine")

    upload_blocked = bool(triggered_by)

    # -------------------------------------------------------------------------
    # 5. Explanations per Detector
    # -------------------------------------------------------------------------
    # DDA explanation
    if is_dda_detected:
        if dda_ai_score is not None:
            dda_expl = (
                f"The visual model detected strong AI-associated patterns ({dda_ai_score * 100:.1f}%) "
                f"meeting empirically calibrated decision thresholds."
            )
        else:
            dda_expl = "Elevated synthetic visual patterns detected by calibrated DDA visual model."
    elif not dda_calibrated:
        if dda_status == "AI_GENERATION_SUSPECTED" or dda_label == "AI_GENERATED":
            dda_expl = (
                "Operational DDA classification flagged AI_GENERATED under the 70% threshold. "
                "However, empirical calibration against verified genuine civic photographs is not yet complete. "
                "This does not block upload; human review is recommended."
            )
        elif dda_status == "NO_AI_GENERATION_SIGNAL" or dda_label == "REAL":
            dda_expl = (
                "Operational DDA classification indicated REAL under the 70% threshold. "
                "However, empirical calibration against verified genuine civic photographs is not yet complete. "
                "This output is advisory."
            )
        elif dda_ai_score is not None:
            dda_expl = (
                "Operational DDA classification was INCONCLUSIVE (neither AI nor Real score reached the 70% threshold). "
                "Empirical calibration is not yet complete; human verification required."
            )
        else:
            dda_expl = (
                "DDA visual assessment is currently uncalibrated and operating under 70% operational thresholds. "
                "Human verification required."
            )
    else:
        dda_expl = dda_details or "No synthetic patterns detected under DDA evaluation."

    # OpenAI Provenance reason
    if is_provenance_detected:
        prov_reason = (
            "Cryptographically verified OpenAI provenance detected (C2PA Content Credentials or SynthID digital watermark confirmed)."
        )
    elif prov_status == "NOT_DETECTED":
        prov_reason = (
            "Verification completed successfully, but no recognized supported OpenAI provenance signal was detected."
        )
    elif prov_status == "INCONCLUSIVE":
        prov_reason = "Provenance check was inconclusive (credentials corrupted, untrusted, or incomplete)."
    elif prov_status == "NOT_CONFIGURED":
        prov_reason = "OPENAI_API_KEY is not configured."
    else:
        prov_reason = prov_details or "OpenAI Content Provenance verification was unavailable."

    # Sightengine explanation
    if is_sightengine_detected:
        if se_explanation:
            se_expl = se_explanation
        elif se_ai_score is not None:
            se_expl = f"Sightengine detected indicators consistent with AI generation (confidence: {se_ai_score * 100:.1f}%)."
        else:
            se_expl = "Sightengine automated visual analysis identified signals consistent with AI generation."
    elif se_status == "NOT_DETECTED":
        if se_explanation:
            se_expl = se_explanation
        elif se_ai_score is not None:
            se_expl = (
                f"Sightengine did not identify significant AI generation indicators (confidence: {se_ai_score * 100:.1f}%). "
                f"This does not establish that the image is genuine."
            )
        else:
            se_expl = "Sightengine automated visual analysis did not identify significant AI indicators."
    elif se_status == "INCONCLUSIVE":
        if se_explanation:
            se_expl = se_explanation
        elif se_ai_score is not None:
            se_expl = (
                f"Sightengine returned an intermediate confidence score ({se_ai_score * 100:.1f}%); "
                f"insufficient certainty for a categorical assessment."
            )
        else:
            se_expl = "Sightengine visual analysis was inconclusive."
    elif se_status == "NOT_CONFIGURED":
        se_expl = "SIGHTENGINE_API_USER or SIGHTENGINE_API_SECRET is not configured."
    else:
        se_expl = se_explanation or "Sightengine AI image detection could not be completed."

    detectors = {
        "dda": {
            "detector_id": "dda",
            "name": "Dual Data Alignment (DDA)",
            "provider": "CivicFix DDA",
            "status": dda_status or "UNAVAILABLE",
            "decision": "DETECTED" if is_dda_detected else (dda_status or "UNAVAILABLE"),
            "flagged": is_dda_detected,
            "triggered": is_dda_detected,
            "ai_score": dda_ai_score,
            "real_score": dda_real_score,
            "confidence": dda_conf,
            "calibrated": dda_calibrated,
            "is_calibrated": dda_calibrated,
            "calibration_status": "EMPIRICALLY CALIBRATED" if dda_calibrated else "UNCALIBRATED",
            "model_name": dda_model,
            "explanation": dda_expl,
        },
        "openai_provenance": {
            "detector_id": "openai_provenance",
            "name": "OpenAI Content Provenance",
            "provider": "OpenAI",
            "status": prov_status or "UNAVAILABLE",
            "decision": "DETECTED" if is_provenance_detected else (prov_status or "UNAVAILABLE"),
            "flagged": is_provenance_detected,
            "triggered": is_provenance_detected,
            "provenance_detected": is_provenance_detected,
            "issuer": prov_issuer,
            "model": prov_model,
            "signals_detected": bool(prov_signals),
            "details": prov_details,
            "reason": prov_reason,
        },
        "sightengine": {
            "detector_id": "sightengine",
            "name": "Sightengine AI Image Detection",
            "provider": "Sightengine",
            "status": se_status or "UNAVAILABLE",
            "decision": "DETECTED" if is_sightengine_detected else (se_status or "UNAVAILABLE"),
            "flagged": is_sightengine_detected,
            "triggered": is_sightengine_detected,
            "ai_score": se_ai_score,
            "model": se_model,
            "generators": se_generators,
            "explanation": se_expl,
        },
    }

    from app.config import openai_api_key, sightengine_api_secret, sightengine_api_user

    rate_limited = not upload_blocked and (
        prov_error_code == "RATE_LIMITED"
        or se_error_code == "RATE_LIMITED"
        or prov_status == "RATE_LIMITED"
        or se_status == "RATE_LIMITED"
    )
    is_prov_configured_failure = bool(openai_api_key()) and prov_status in ("ERROR", "UNAVAILABLE")
    is_se_configured_failure = (
        bool(sightengine_api_user() and sightengine_api_secret())
        and se_status in ("ERROR", "UNAVAILABLE")
    )
    verification_unavailable = (
        not upload_blocked
        and not rate_limited
        and (is_prov_configured_failure or is_se_configured_failure)
    )

    if upload_blocked:
        message = BLOCKING_MESSAGE
        reason_code = REASON_CODE_AI_DETECTED
    elif rate_limited:
        message = "API limit reached. Your image cannot be verified and you cannot continue."
        reason_code = "RATE_LIMITED"
    elif verification_unavailable:
        message = "Image authenticity verification is currently unavailable. Your image cannot be verified and you cannot continue."
        reason_code = "VERIFICATION_UNAVAILABLE"
    else:
        message = ALLOWED_MESSAGE
        reason_code = None

    return BlockingDecision(
        upload_blocked=upload_blocked,
        rate_limited=rate_limited,
        verification_unavailable=verification_unavailable,
        reason_code=reason_code,
        message=message,
        triggered_by=triggered_by,
        detectors=detectors,
    )


def check_evidence_blocking(
    db: Any,
    data: bytes,
    *,
    filename: str = "photo.jpg",
    content_type: Optional[str] = None,
    report_id: Optional[uuid.UUID] = None,
) -> BlockingDecision:
    """Enforce the multi-detector blocking policy on raw evidence upload bytes.

    If an authenticity verification record already exists for this image SHA-256 in PostgreSQL,
    evaluates blocking directly from the existing record.
    Otherwise, executes multi-layer authenticity verification to obtain authoritative decisions.
    """
    import hashlib
    from sqlalchemy import select
    from app.models.authenticity_verification import ImageAuthenticityVerification

    image_sha256 = hashlib.sha256(data).hexdigest()

    # 1. Check existing verification in database
    existing = None
    if db is not None:
        try:
            existing = db.scalars(
                select(ImageAuthenticityVerification)
                .where(ImageAuthenticityVerification.image_sha256 == image_sha256)
                .order_by(ImageAuthenticityVerification.verification_timestamp.desc())
            ).first()
        except Exception as exc:
            logger.debug("Could not query existing verification record: %s", exc)

    if existing is not None:
        dda_dict = {
            "status": existing.dda_status,
            "calibrated": existing.dda_calibrated,
            "scores": {
                "ai_generated": existing.dda_ai_score,
                "real": existing.dda_real_score,
            },
            "confidence": existing.dda_confidence,
            "details": None,
        }
        prov_dict = {
            "status": existing.provenance_status,
            "issuer": existing.provenance_issuer,
            "model": existing.provenance_model,
            "details": None,
            "signals": existing.provenance_signals,
        }
        se_dict = {
            "status": existing.sightengine_status,
            "ai_score": existing.sightengine_ai_score,
            "model": existing.sightengine_model or "genai",
            "explanation": existing.sightengine_explanation,
            "error_code": getattr(existing, "sightengine_error_code", None),
        }
        return evaluate_blocking_policy(
            dda_result=dda_dict,
            provenance_result=prov_dict,
            sightengine_result=se_dict,
        )

    # 2. No prior verification found: run verification directly
    from app.vision.authenticity.service import verify_image_authenticity

    verify_res = verify_image_authenticity(
        data=data,
        filename=filename,
        content_type=content_type,
        report_id=report_id,
        db=db,
    )
    if verify_res.blocking is not None:
        return BlockingDecision(
            upload_blocked=verify_res.blocking.upload_blocked,
            rate_limited=getattr(verify_res.blocking, "rate_limited", False),
            verification_unavailable=getattr(verify_res.blocking, "verification_unavailable", False),
            reason_code=verify_res.blocking.reason_code,
            message=verify_res.blocking.message,
            triggered_by=verify_res.blocking.triggered_by,
            detectors=verify_res.blocking.detectors,
        )

    # Fallback to evaluating the response objects
    return evaluate_blocking_policy(
        dda_result=verify_res.dda,
        provenance_result=verify_res.provenance,
        sightengine_result=verify_res.sightengine,
    )
