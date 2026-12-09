"""Tests for database persistence of image authenticity verification records."""

import hashlib
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Evidence, ImageAuthenticityVerification
from app.vision.authenticity.fusion.engine import fuse_evidence
from app.vision.authenticity.fusion.schemas import FusionDecision, FusionResult
from app.vision.authenticity.persistence import (
    get_latest_verification_for_evidence,
    get_verification_by_id,
    get_verifications_by_hash,
    get_verifications_for_report,
    parse_iso_datetime,
    record_verification,
)
from app.vision.authenticity.provenance.schemas import (
    C2PASignal,
    ProvenanceCheckResponse,
    ProvenanceStatus,
    SynthIDSignal,
)
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityScores,
    AuthenticityStatus,
)


def make_sha256(seed: str) -> str:
    """Helper to generate a deterministic 64-char hex SHA-256 digest."""
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def make_evidence_fixture(db_session, report, user, storage_key: str) -> Evidence:
    """Helper to persist an Evidence row for testing."""
    evidence = Evidence(
        report_id=report.id,
        uploaded_by_user_id=user.id,
        kind="report_photo",
        file_name="pothole.jpg",
        storage_key=storage_key,
        content_type="image/jpeg",
        file_size_bytes=2048,
    )
    db_session.add(evidence)
    db_session.flush()
    return evidence


# -----------------------------------------------------------------------------
# 1. Complete verification record insertion
# -----------------------------------------------------------------------------


def test_record_verification_complete(db_session, report, user):
    """Test full persistence with all metadata from Layer 1, Layer 2, and Fusion."""
    evidence = make_evidence_fixture(db_session, report, user, "reports/photo-1.jpg")
    img_hash = make_sha256("complete-test-image")

    prov_resp = ProvenanceCheckResponse(
        provider="openai",
        status=ProvenanceStatus.DETECTED,
        issuer="OpenAI OpCo, LLC",
        model="gpt-image-1",
        generated_at="2026-11-18T10:30:00Z",
        signals=[
            C2PASignal(issuer="OpenAI", model="dall-e-3", outcome="detected", validation_state="trusted"),
            SynthIDSignal(detected=True, model="synthid-v1"),
        ],
        raw_response_available=True,
    )

    dda_resp = AuthenticityCheckResponse(
        status=AuthenticityStatus.AI_GENERATION_SUSPECTED,
        classification=AuthenticityClassification.LIKELY_AI_GENERATED,
        model_available=True,
        predicted_label="AI_GENERATED",
        scores=AuthenticityScores(ai_generated=0.94, real=0.06),
        confidence=0.94,
        model_name="dinov2-vit-l14-dda",
        model_version="dda-civic-v1",
        device="cpu",
        calibrated=True,
    )

    fusion_res = fuse_evidence(prov_resp, dda_resp)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion_res,
        provenance_result=prov_resp,
        dda_result=dda_resp,
        report_id=report.id,
        evidence_id=evidence.id,
        verification_version="v1.0",
        commit=True,
    )

    assert record is not None
    assert record.id is not None
    assert record.report_id == report.id
    assert record.evidence_id == evidence.id
    assert record.image_sha256 == img_hash
    assert record.provenance_provider == "openai"
    assert record.provenance_status == "DETECTED"
    assert record.provenance_issuer == "OpenAI OpCo, LLC"
    assert record.provenance_model == "gpt-image-1"
    assert record.provenance_generated_at == datetime(2026, 11, 18, 10, 30, tzinfo=timezone.utc)
    assert len(record.provenance_signals) == 2
    assert record.provenance_signals[0]["type"] == "c2pa"
    assert record.provenance_signals[1]["type"] == "synthid"
    assert record.provenance_error_code is None

    assert record.dda_status == "AI_GENERATION_SUSPECTED"
    assert record.dda_ai_score == pytest.approx(0.94, 0.001)
    assert record.dda_real_score == pytest.approx(0.06, 0.001)
    assert record.dda_confidence == pytest.approx(0.94, 0.001)
    assert record.dda_calibrated is True

    assert record.fusion_decision == FusionDecision.OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT.value
    assert "Cryptographic provenance confirms OpenAI origin" in record.fusion_reason
    assert record.evidence_agreement is True
    assert record.manual_review_required is False
    assert record.verification_timestamp is not None
    assert record.verification_timestamp.tzinfo is not None
    assert record.verification_version == "v1.0"


# -----------------------------------------------------------------------------
# 2-8. Decision Matrix Persistence Tests
# -----------------------------------------------------------------------------


def test_decision_openai_provenance_and_visual_ai_agreement(db_session, report):
    """DETECTED + AI -> OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT."""
    img_hash = make_sha256("prov-ai-agree")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.DETECTED, model="dall-e-3")
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.AI_GENERATION_SUSPECTED,
        classification=AuthenticityClassification.LIKELY_AI_GENERATED,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.92, real=0.08),
        confidence=0.92,
        calibrated=True,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT"
    assert record.evidence_agreement is True
    assert record.manual_review_required is False


def test_decision_openai_provenance_with_visual_disagreement(db_session, report):
    """DETECTED + REAL -> OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT."""
    img_hash = make_sha256("prov-visual-conflict")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.DETECTED, issuer="OpenAI")
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.15, real=0.85),
        confidence=0.85,
        calibrated=True,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT"
    assert record.evidence_agreement is False
    assert record.manual_review_required is True


def test_decision_no_ai_signal_detected(db_session, report):
    """NOT_DETECTED + REAL (uncalibrated) -> NO_AI_SIGNAL_DETECTED, manual_review=True."""
    img_hash = make_sha256("no-ai-signal")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.12, real=0.88),
        confidence=0.88,
        calibrated=False,  # Uncalibrated DDA requires review
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "NO_AI_SIGNAL_DETECTED"
    assert record.evidence_agreement is None
    assert record.manual_review_required is True
    assert record.dda_calibrated is False


def test_decision_ai_suspicious_unconfirmed(db_session, report):
    """NOT_DETECTED + AI (uncalibrated) -> AI_SUSPICIOUS_UNCONFIRMED, manual_review=True."""
    img_hash = make_sha256("suspicious-unconfirmed")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.AI_GENERATION_SUSPECTED,
        classification=AuthenticityClassification.LIKELY_AI_GENERATED,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.78, real=0.22),
        confidence=0.78,
        calibrated=False,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "AI_SUSPICIOUS_UNCONFIRMED"
    assert record.evidence_agreement is None
    assert record.manual_review_required is True


def test_decision_provenance_inconclusive(db_session, report):
    """INCONCLUSIVE provenance -> PROVENANCE_INCONCLUSIVE."""
    img_hash = make_sha256("prov-inconclusive")
    prov = ProvenanceCheckResponse(
        provider="openai",
        status=ProvenanceStatus.INCONCLUSIVE,
        details="Corrupted manifest block",
    )
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.20, real=0.80),
        confidence=0.80,
        calibrated=True,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "PROVENANCE_INCONCLUSIVE"
    assert record.evidence_agreement is None
    assert record.manual_review_required is True


def test_decision_provenance_unavailable_stores_error_code(db_session, report):
    """ERROR provenance -> PROVENANCE_UNAVAILABLE with error code."""
    img_hash = make_sha256("prov-unavailable")
    prov = ProvenanceCheckResponse(
        provider="openai",
        status=ProvenanceStatus.ERROR,
        error_code="RATE_LIMIT_EXCEEDED",
        details="OpenAI upstream returned HTTP 429",
    )
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.AI_GENERATION_SUSPECTED,
        classification=AuthenticityClassification.LIKELY_AI_GENERATED,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.88, real=0.12),
        confidence=0.88,
        calibrated=False,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "PROVENANCE_UNAVAILABLE"
    assert record.provenance_status == "ERROR"
    assert record.provenance_error_code == "RATE_LIMIT_EXCEEDED"
    assert record.evidence_agreement is None
    assert record.manual_review_required is True


def test_decision_dda_inconclusive_yields_manual_review(db_session, report):
    """DDA INCONCLUSIVE -> MANUAL_REVIEW."""
    img_hash = make_sha256("dda-inconclusive")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.INCONCLUSIVE,
        classification=AuthenticityClassification.INCONCLUSIVE,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.48, real=0.52),
        confidence=0.52,
        calibrated=False,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
    )
    assert record.fusion_decision == "MANUAL_REVIEW"
    assert record.evidence_agreement is None
    assert record.manual_review_required is True


# -----------------------------------------------------------------------------
# 9. Multiple verifications for same report (multiple images)
# -----------------------------------------------------------------------------


def test_multiple_verifications_for_same_report(db_session, report):
    """A single complaint with 3 distinct photos records 3 verification entries."""
    hash1 = make_sha256("report-photo-1")
    hash2 = make_sha256("report-photo-2")
    hash3 = make_sha256("report-photo-3")

    for i, h in enumerate([hash1, hash2, hash3]):
        prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
        dda = AuthenticityCheckResponse(
            status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
            classification=AuthenticityClassification.LIKELY_REAL,
            model_available=True,
            scores=AuthenticityScores(ai_generated=0.10 + i * 0.05, real=0.90 - i * 0.05),
            confidence=0.85,
            calibrated=False,
        )
        fusion = fuse_evidence(prov, dda)
        record = record_verification(
            db=db_session,
            image_sha256=h,
            fusion_result=fusion,
            provenance_result=prov,
            dda_result=dda,
            report_id=report.id,
        )
        assert record is not None

    verifications = get_verifications_for_report(db_session, report.id)
    assert len(verifications) == 3
    retrieved_hashes = {v.image_sha256 for v in verifications}
    assert retrieved_hashes == {hash1, hash2, hash3}


# -----------------------------------------------------------------------------
# 10. Multiple verifications for same image hash (history tracking, append-only)
# -----------------------------------------------------------------------------


def test_multiple_verifications_for_same_image_hash_history(db_session, report):
    """Re-verification of the same image appends a new row without overwriting."""
    shared_hash = make_sha256("same-photo-reverified")

    # Attempt 1: Initial uncalibrated check
    prov1 = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda1 = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.25, real=0.75),
        confidence=0.75,
        calibrated=False,
    )
    fusion1 = fuse_evidence(prov1, dda1)
    rec1 = record_verification(
        db=db_session,
        image_sha256=shared_hash,
        fusion_result=fusion1,
        provenance_result=prov1,
        dda_result=dda1,
        report_id=report.id,
        verification_version="v1.0",
    )

    # Attempt 2: Re-check after empirical calibration
    prov2 = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda2 = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.25, real=0.75),
        confidence=0.75,
        calibrated=True,  # Now calibrated
    )
    fusion2 = fuse_evidence(prov2, dda2)
    rec2 = record_verification(
        db=db_session,
        image_sha256=shared_hash,
        fusion_result=fusion2,
        provenance_result=prov2,
        dda_result=dda2,
        report_id=report.id,
        verification_version="v1.1",
    )

    assert rec1.id != rec2.id
    history = get_verifications_by_hash(db_session, shared_hash)
    assert len(history) == 2
    # Verify both records exist and preserve their specific calibration states
    calibrated_states = [h.dda_calibrated for h in history]
    assert True in calibrated_states
    assert False in calibrated_states


# -----------------------------------------------------------------------------
# 11-12. Nullable associations (standalone or pre-upload checks)
# -----------------------------------------------------------------------------


def test_standalone_verification_without_report(db_session):
    """Verification can be persisted before report submission (report_id=None, evidence_id=None)."""
    img_hash = make_sha256("standalone-image")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.10, real=0.90),
        confidence=0.90,
        calibrated=True,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=None,
        evidence_id=None,
    )
    assert record is not None
    assert record.report_id is None
    assert record.evidence_id is None

    # Retrieve by hash succeeds
    found = get_verifications_by_hash(db_session, img_hash)
    assert len(found) == 1
    assert found[0].id == record.id


def test_verification_with_report_but_no_evidence(db_session, report):
    """Verification associated with report but without separate Evidence row."""
    img_hash = make_sha256("report-without-evidence-row")
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.AI_GENERATION_SUSPECTED,
        classification=AuthenticityClassification.LIKELY_AI_GENERATED,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.85, real=0.15),
        confidence=0.85,
        calibrated=True,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
        evidence_id=None,
    )
    assert record is not None
    assert record.report_id == report.id
    assert record.evidence_id is None


# -----------------------------------------------------------------------------
# 13-14. Retrieval helpers
# -----------------------------------------------------------------------------


def test_retrieval_by_id_and_latest_for_evidence(db_session, report, user):
    """Test get_verification_by_id and get_latest_verification_for_evidence."""
    evidence = make_evidence_fixture(db_session, report, user, "reports/photo-retrieval.jpg")
    img_hash = make_sha256("retrieval-test")

    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.05, real=0.95),
        confidence=0.95,
        calibrated=True,
    )
    fusion = fuse_evidence(prov, dda)

    record = record_verification(
        db=db_session,
        image_sha256=img_hash,
        fusion_result=fusion,
        provenance_result=prov,
        dda_result=dda,
        report_id=report.id,
        evidence_id=evidence.id,
    )

    # 1. By ID
    by_id = get_verification_by_id(db_session, record.id)
    assert by_id is not None
    assert by_id.id == record.id

    # Nonexistent ID returns None
    assert get_verification_by_id(db_session, uuid.uuid4()) is None

    # 2. Latest for evidence
    latest = get_latest_verification_for_evidence(db_session, evidence.id)
    assert latest is not None
    assert latest.id == record.id

    # Nonexistent evidence returns None
    assert get_latest_verification_for_evidence(db_session, uuid.uuid4()) is None


# -----------------------------------------------------------------------------
# 15. Transaction resilience and rollback
# -----------------------------------------------------------------------------


def test_transaction_resilience_on_invalid_sha256(db_session, report):
    """Invalid SHA256 input is rejected cleanly without crashing or corrupting session."""
    prov = ProvenanceCheckResponse(provider="openai", status=ProvenanceStatus.NOT_DETECTED)
    dda = AuthenticityCheckResponse(
        status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
        classification=AuthenticityClassification.LIKELY_REAL,
        model_available=True,
        scores=AuthenticityScores(ai_generated=0.1, real=0.9),
        confidence=0.9,
    )
    fusion = fuse_evidence(prov, dda)

    # With raise_on_error=False (default): returns None
    result = record_verification(
        db=db_session,
        image_sha256="not-a-valid-sha256",
        fusion_result=fusion,
        report_id=report.id,
        raise_on_error=False,
    )
    assert result is None

    # With raise_on_error=True: raises ValueError
    with pytest.raises(ValueError, match="Invalid image_sha256"):
        record_verification(
            db=db_session,
            image_sha256="invalid",
            fusion_result=fusion,
            report_id=report.id,
            raise_on_error=True,
        )


# -----------------------------------------------------------------------------
# 16. Database Check Constraints Enforcement
# -----------------------------------------------------------------------------


def test_sha256_length_check_constraint(db_session, report):
    """Direct database insertion with improper sha256 length is rejected by check constraint."""
    record = ImageAuthenticityVerification(
        report_id=report.id,
        image_sha256="short_hash",  # Length != 64
        provenance_status="NOT_DETECTED",
        dda_status="NO_AI_GENERATION_SIGNAL",
        fusion_decision="NO_AI_SIGNAL_DETECTED",
        fusion_reason="Test check constraint",
    )
    db_session.add(record)
    with pytest.raises(IntegrityError, match="ck_image_authenticity_verifications_sha256_length_64"):
        db_session.flush()
    db_session.rollback()


def test_score_range_check_constraints(db_session, report):
    """Direct insertion with scores out of [0.0, 1.0] range violates check constraint."""
    record = ImageAuthenticityVerification(
        report_id=report.id,
        image_sha256=make_sha256("score-range-test"),
        provenance_status="NOT_DETECTED",
        dda_status="NO_AI_GENERATION_SIGNAL",
        dda_ai_score=1.5,  # Invalid: > 1.0
        fusion_decision="NO_AI_SIGNAL_DETECTED",
        fusion_reason="Test score check constraint",
    )
    db_session.add(record)
    with pytest.raises(IntegrityError, match="ck_image_authenticity_verifications_dda_ai_score_range"):
        db_session.flush()
    db_session.rollback()


# -----------------------------------------------------------------------------
# 17. Safe DateTime parsing
# -----------------------------------------------------------------------------


def test_parse_iso_datetime():
    """Verify ISO string parsing handles Z, timezone offsets, and malformed strings."""
    assert parse_iso_datetime("2026-11-18T10:00:00Z") == datetime(2026, 11, 18, 10, 0, 0, tzinfo=timezone.utc)
    assert parse_iso_datetime("2026-11-18T15:30:00+05:30") == datetime(2026, 11, 18, 10, 0, 0, tzinfo=timezone.utc)
    assert parse_iso_datetime(None) is None
    assert parse_iso_datetime("") is None
    assert parse_iso_datetime("invalid-date-format") is None
