"""API router for unified image authenticity verification endpoints."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.config import vision_max_upload_bytes
from app.dependencies import CurrentUser, DbSession
from app.errors import ApiError
from app.models import Evidence
from app.services.reports import get_visible_report
from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    get_classifier,
)
from app.vision.authenticity.persistence import get_verifications_for_report
from app.vision.authenticity.provenance.client import (
    OpenAIProvenanceClient,
    get_provenance_client,
)
from app.vision.authenticity.schemas import (
    AuthenticityHistoryItem,
    UnifiedAuthenticityVerifyResponse,
)
from app.vision.authenticity.service import verify_image_authenticity
from app.vision.authenticity.sightengine.client import (
    SightengineAuthenticityClient,
    get_sightengine_client,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/authenticity", tags=["authenticity"])

ClassifierDep = Annotated[AIGeneratedImageClassifier, Depends(get_classifier)]
ProvenanceClientDep = Annotated[OpenAIProvenanceClient, Depends(get_provenance_client)]
SightengineClientDep = Annotated[SightengineAuthenticityClient, Depends(get_sightengine_client)]


def read_upload(file: UploadFile) -> bytes:
    """Reset stream to byte 0 and read upload content up to limit + 1 byte."""
    file.file.seek(0)
    data = file.file.read(vision_max_upload_bytes() + 1)
    logger.debug(
        "Read authenticity upload (filename=%r, content_type=%r, bytes=%d)",
        file.filename,
        file.content_type,
        len(data),
    )
    return data


@router.post("/verify", response_model=UnifiedAuthenticityVerifyResponse)
def verify_authenticity(
    user: CurrentUser,
    db: DbSession,
    classifier: ClassifierDep,
    provenance_client: ProvenanceClientDep,
    sightengine_client: SightengineClientDep,
    file: Annotated[UploadFile, File()],
    report_id: Annotated[str | None, Form()] = None,
    evidence_id: Annotated[str | None, Form()] = None,
) -> UnifiedAuthenticityVerifyResponse:
    """Verify an uploaded image across Layer 1 (OpenAI Provenance), Layer 2 (DDA Visual Authenticity), and Layer 3 (Sightengine AI Image Detection).

    Validates and fuses independent provenance and visual evidence signals, records the
    audit entry in PostgreSQL, and returns an authoritative multi-layer assessment.
    """
    # 1. Parse optional UUIDs
    parsed_report_id: uuid.UUID | None = None
    if report_id and report_id.strip():
        try:
            parsed_report_id = uuid.UUID(report_id.strip())
        except ValueError:
            raise ApiError(422, "INVALID_REPORT_ID", f"'{report_id}' is not a valid UUID.")

    parsed_evidence_id: uuid.UUID | None = None
    if evidence_id and evidence_id.strip():
        try:
            parsed_evidence_id = uuid.UUID(evidence_id.strip())
        except ValueError:
            raise ApiError(422, "INVALID_EVIDENCE_ID", f"'{evidence_id}' is not a valid UUID.")

    # 2. Authorize report_id and evidence_id if supplied
    if parsed_report_id is not None:
        # User must have visibility of this report (owner or official)
        get_visible_report(db, parsed_report_id, user)

    if parsed_evidence_id is not None:
        evidence = db.get(Evidence, parsed_evidence_id)
        if evidence is None:
            raise ApiError(404, "EVIDENCE_NOT_FOUND", "The evidence does not exist.")
        if parsed_report_id is not None and evidence.report_id != parsed_report_id:
            raise ApiError(
                400,
                "EVIDENCE_REPORT_MISMATCH",
                "The evidence photo does not belong to the specified report.",
            )
        # Check visibility for the evidence's report
        get_visible_report(db, evidence.report_id, user)
        if parsed_report_id is None:
            parsed_report_id = evidence.report_id

    # 3. Read uploaded bytes without alteration
    raw_data = read_upload(file)

    # 4. Orchestrate multi-layer verification
    return verify_image_authenticity(
        raw_data,
        filename=file.filename or "photo.jpg",
        content_type=file.content_type,
        report_id=parsed_report_id,
        evidence_id=parsed_evidence_id,
        db=db,
        classifier=classifier,
        provenance_client=provenance_client,
        sightengine_client=sightengine_client,
    )


@router.get("/reports/{report_id}", response_model=list[AuthenticityHistoryItem])
def get_report_authenticity_verifications(
    report_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> list[AuthenticityHistoryItem]:
    """Retrieve the full historical image authenticity audit trail for a report.

    Visible to the report owner or any approved municipal official.
    """
    get_visible_report(db, report_id, user)
    records = get_verifications_for_report(db, report_id)
    is_official = user.role == "official"

    return [
        AuthenticityHistoryItem(
            id=str(r.id),
            report_id=str(r.report_id) if r.report_id else None,
            evidence_id=str(r.evidence_id) if r.evidence_id else None,
            image_sha256=r.image_sha256,
            provenance_provider=r.provenance_provider,
            provenance_status=r.provenance_status,
            provenance_issuer=r.provenance_issuer if is_official else None,
            provenance_model=r.provenance_model if is_official else None,
            provenance_generated_at=r.provenance_generated_at if is_official else None,
            provenance_signals=r.provenance_signals if is_official else None,
            dda_status=r.dda_status,
            dda_ai_score=r.dda_ai_score if is_official else None,
            dda_real_score=r.dda_real_score if is_official else None,
            dda_confidence=r.dda_confidence if is_official else None,
            dda_calibrated=r.dda_calibrated,
            sightengine_status=r.sightengine_status,
            sightengine_ai_score=r.sightengine_ai_score if is_official else None,
            sightengine_model=r.sightengine_model if is_official else None,
            sightengine_explanation=r.sightengine_explanation,
            sightengine_error_code=r.sightengine_error_code if is_official else None,
            gemini_status=r.gemini_status,
            gemini_model=r.gemini_model if is_official else None,
            gemini_explanation=r.gemini_explanation,
            gemini_error_code=r.gemini_error_code if is_official else None,
            fusion_decision=r.fusion_decision,
            fusion_reason=r.fusion_reason,
            evidence_agreement=r.evidence_agreement,
            manual_review_required=r.manual_review_required,
            verification_timestamp=r.verification_timestamp,
            verification_version=r.verification_version,
        )
        for r in records
    ]

