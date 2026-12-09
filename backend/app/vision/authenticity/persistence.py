"""Database persistence service for image authenticity verification history.

Provides audit logging and query capabilities for municipal authorities to
inspect authenticity records across Layer 1 (OpenAI Provenance) and Layer 2
(CivicFix DDA Visual Authenticity).
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.authenticity_verification import ImageAuthenticityVerification
from app.vision.authenticity.fusion.schemas import FusionResult
from app.vision.authenticity.gemini.schemas import GeminiCheckResponse
from app.vision.authenticity.provenance.schemas import ProvenanceCheckResponse
from app.vision.authenticity.schemas import AuthenticityCheckResponse
from app.vision.authenticity.sightengine.schemas import SightengineCheckResponse

logger = logging.getLogger(__name__)

HEX_SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def parse_iso_datetime(dt_val: str | datetime | None) -> datetime | None:
    """Parse an ISO-8601 string or datetime into a timezone-aware UTC datetime."""
    if dt_val is None:
        return None
    if isinstance(dt_val, datetime):
        if dt_val.tzinfo is None:
            return dt_val.replace(tzinfo=timezone.utc)
        return dt_val.astimezone(timezone.utc)
    if isinstance(dt_val, str):
        val = dt_val.strip()
        if not val:
            return None
        try:
            val = val.replace("Z", "+00:00")
            dt = datetime.fromisoformat(val)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception as exc:
            logger.debug("Failed to parse datetime '%s': %s", dt_val, exc)
            return None
    return None


def serialize_signals(signals: Any) -> list[dict[str, Any]] | None:
    """Safely serialize provenance signals into JSON-compatible dictionaries."""
    if not signals:
        return None
    serialized: list[dict[str, Any]] = []
    for item in signals:
        if hasattr(item, "model_dump"):
            try:
                serialized.append(item.model_dump(mode="json"))
                continue
            except Exception:
                pass
        if hasattr(item, "dict"):
            try:
                serialized.append(item.dict())
                continue
            except Exception:
                pass
        if isinstance(item, dict):
            clean_dict: dict[str, Any] = {}
            for k, v in item.items():
                if isinstance(v, (str, int, float, bool)) or v is None:
                    clean_dict[k] = v
                elif isinstance(v, (list, tuple)):
                    clean_dict[k] = list(v)
                elif isinstance(v, dict):
                    clean_dict[k] = dict(v)
                else:
                    clean_dict[k] = str(v)
            serialized.append(clean_dict)
        else:
            serialized.append({"value": str(item)})
    return serialized if serialized else None


def record_verification(
    db: Session,
    image_sha256: str,
    fusion_result: FusionResult,
    provenance_result: Optional[ProvenanceCheckResponse] = None,
    dda_result: Optional[AuthenticityCheckResponse] = None,
    sightengine_result: Optional[SightengineCheckResponse] = None,
    gemini_result: Optional[GeminiCheckResponse] = None,
    report_id: Optional[uuid.UUID] = None,
    evidence_id: Optional[uuid.UUID] = None,
    verification_version: str = "v1.0",
    commit: bool = True,
    raise_on_error: bool = False,
) -> Optional[ImageAuthenticityVerification]:
    """Persist an authenticity verification attempt into the audit table.

    Audit Principle:
    Every verification is an append-only insert. Previous records are never
    overwritten, preserving complete temporal audit trails.

    Parameters:
        db: Active SQLAlchemy database session.
        image_sha256: 64-char hex SHA-256 digest of the verified image.
        fusion_result: The authoritative result from the evidence fusion engine.
        provenance_result: Optional Layer 1 OpenAI provenance check response.
        dda_result: Optional Layer 2 CivicFix DDA visual check response.
        gemini_result: Optional Layer 3 Gemini visual AI assessment response.
        report_id: Optional UUID of the associated civic report.
        evidence_id: Optional UUID of the associated evidence photo.
        verification_version: Version identifier of the verification suite.
        commit: If True, commits the transaction; if False, flushes only.
        raise_on_error: If True, re-raises any database exception; if False,
            logs the failure and returns None.

    Returns:
        The newly persisted ImageAuthenticityVerification record, or None on failure.
    """
    clean_sha256 = image_sha256.strip().lower() if image_sha256 else ""
    if not HEX_SHA256_PATTERN.match(clean_sha256):
        err_msg = f"Invalid image_sha256: '{image_sha256}'. Expected 64-char hexadecimal string."
        logger.error(err_msg)
        if raise_on_error:
            raise ValueError(err_msg)
        return None

    # 1. Layer 1 Provenance Attributes
    if provenance_result is not None:
        prov_provider = provenance_result.provider
        prov_status = (
            provenance_result.status.value
            if hasattr(provenance_result.status, "value")
            else str(provenance_result.status)
        )
        prov_issuer = provenance_result.issuer
        prov_model = provenance_result.model
        prov_generated_at = parse_iso_datetime(provenance_result.generated_at)
        prov_signals = serialize_signals(provenance_result.signals)
        prov_error_code = provenance_result.error_code
    else:
        prov_provider = "openai"
        prov_status = fusion_result.provenance_status or "UNKNOWN"
        summary = fusion_result.provenance_summary or {}
        prov_issuer = summary.get("issuer")
        prov_model = summary.get("model")
        prov_generated_at = parse_iso_datetime(summary.get("generated_at"))
        prov_signals = serialize_signals(summary.get("signals"))
        prov_error_code = summary.get("error_code")

    # 2. Layer 2 DDA Attributes
    if dda_result is not None:
        dda_status = (
            dda_result.status.value
            if hasattr(dda_result.status, "value")
            else str(dda_result.status)
        )
        dda_ai_score = dda_result.scores.ai_generated if dda_result.scores else None
        dda_real_score = dda_result.scores.real if dda_result.scores else None
        dda_confidence = dda_result.confidence
        dda_calibrated = dda_result.calibrated
    else:
        dda_status = fusion_result.dda_status or "UNKNOWN"
        dda_sum = fusion_result.dda_summary or {}
        dda_ai_score = dda_sum.get("ai_score")
        dda_real_score = dda_sum.get("real_score")
        dda_confidence = dda_sum.get("confidence")
        dda_calibrated = fusion_result.calibrated

    # 3. Layer 3 Sightengine AI Image Detection Attributes
    if sightengine_result is not None:
        sightengine_status = (
            sightengine_result.status.value
            if hasattr(sightengine_result.status, "value")
            else str(sightengine_result.status)
        )
        sightengine_ai_score = sightengine_result.ai_score
        sightengine_model = sightengine_result.model
        sightengine_explanation = sightengine_result.explanation
        sightengine_error_code = sightengine_result.error_code
    else:
        sightengine_status = None
        sightengine_ai_score = None
        sightengine_model = None
        sightengine_explanation = None
        sightengine_error_code = None

    # Historical Layer 3 Gemini Visual Assessment Attributes
    if gemini_result is not None:
        gemini_status = (
            gemini_result.status.value
            if hasattr(gemini_result.status, "value")
            else str(gemini_result.status)
        )
        gemini_model = gemini_result.model
        gemini_explanation = gemini_result.explanation
        gemini_error_code = gemini_result.error_code
    else:
        gemini_status = None
        gemini_model = None
        gemini_explanation = None
        gemini_error_code = None

    # 4. Fusion Decision Attributes
    fusion_decision = (
        fusion_result.decision.value
        if hasattr(fusion_result.decision, "value")
        else str(fusion_result.decision)
    )
    fusion_reason = fusion_result.explanation
    evidence_agreement = fusion_result.evidence_agreement
    manual_review_required = fusion_result.manual_review_required

    record = ImageAuthenticityVerification(
        report_id=report_id,
        evidence_id=evidence_id,
        image_sha256=clean_sha256,
        provenance_provider=prov_provider,
        provenance_status=prov_status,
        provenance_issuer=prov_issuer,
        provenance_model=prov_model,
        provenance_generated_at=prov_generated_at,
        provenance_signals=prov_signals,
        provenance_error_code=prov_error_code,
        dda_status=dda_status,
        dda_ai_score=dda_ai_score,
        dda_real_score=dda_real_score,
        dda_confidence=dda_confidence,
        dda_calibrated=dda_calibrated,
        sightengine_status=sightengine_status,
        sightengine_ai_score=sightengine_ai_score,
        sightengine_model=sightengine_model,
        sightengine_explanation=sightengine_explanation,
        sightengine_error_code=sightengine_error_code,
        gemini_status=gemini_status,
        gemini_model=gemini_model,
        gemini_explanation=gemini_explanation,
        gemini_error_code=gemini_error_code,
        fusion_decision=fusion_decision,
        fusion_reason=fusion_reason,
        evidence_agreement=evidence_agreement,
        manual_review_required=manual_review_required,
        verification_version=verification_version,
    )

    try:
        db.add(record)
        if commit:
            db.commit()
            db.refresh(record)
        else:
            db.flush()
        return record
    except Exception as exc:
        logger.error(
            "Database persistence failed for image_sha256=%s: %s",
            clean_sha256,
            exc,
            exc_info=True,
        )
        db.rollback()
        if raise_on_error:
            raise
        return None


def get_verifications_for_report(
    db: Session,
    report_id: uuid.UUID,
    limit: int = 100,
) -> list[ImageAuthenticityVerification]:
    """Retrieve full authenticity verification history for a civic report, newest first."""
    stmt = (
        select(ImageAuthenticityVerification)
        .where(ImageAuthenticityVerification.report_id == report_id)
        .order_by(ImageAuthenticityVerification.verification_timestamp.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def get_verifications_by_hash(
    db: Session,
    image_sha256: str,
    limit: int = 100,
) -> list[ImageAuthenticityVerification]:
    """Retrieve all verification records matching an image SHA-256 hash, newest first."""
    clean_sha256 = image_sha256.strip().lower()
    stmt = (
        select(ImageAuthenticityVerification)
        .where(ImageAuthenticityVerification.image_sha256 == clean_sha256)
        .order_by(ImageAuthenticityVerification.verification_timestamp.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def get_verification_by_id(
    db: Session,
    verification_id: uuid.UUID,
) -> Optional[ImageAuthenticityVerification]:
    """Retrieve a single authenticity verification record by its primary key UUID."""
    stmt = select(ImageAuthenticityVerification).where(
        ImageAuthenticityVerification.id == verification_id
    )
    return db.scalar(stmt)


def get_latest_verification_for_evidence(
    db: Session,
    evidence_id: uuid.UUID,
) -> Optional[ImageAuthenticityVerification]:
    """Retrieve the most recent authenticity verification record for a specific evidence item."""
    stmt = (
        select(ImageAuthenticityVerification)
        .where(ImageAuthenticityVerification.evidence_id == evidence_id)
        .order_by(ImageAuthenticityVerification.verification_timestamp.desc())
        .limit(1)
    )
    return db.scalar(stmt)

