"""Comprehensive test suite for CivicFix Evidence Fusion Engine (Phase 2.1 Hardened Policy)."""

import pytest

from app.vision.authenticity.fusion.engine import fuse_evidence
from app.vision.authenticity.fusion.schemas import FusionDecision, FusionResult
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


def _make_provenance_response(
    status: ProvenanceStatus,
    issuer: str | None = None,
    model: str | None = None,
    details: str | None = None,
    error_code: str | None = None,
) -> ProvenanceCheckResponse:
    signals = []
    if status == ProvenanceStatus.DETECTED:
        signals.append(
            C2PASignal(
                type="c2pa",
                issuer=issuer or "OpenAI",
                model=model or "gpt-image",
                outcome="detected",
                validation_state="trusted",
            )
        )
    elif status == ProvenanceStatus.INCONCLUSIVE:
        signals.append(
            C2PASignal(
                type="c2pa",
                issuer=issuer or "OpenAI",
                outcome="inconclusive",
                validation_state="corrupted",
            )
        )

    return ProvenanceCheckResponse(
        provider="openai",
        status=status,
        issuer=issuer,
        model=model,
        signals=signals,
        details=details or f"Provenance status: {status.value}",
        error_code=error_code,
    )


def _make_dda_response(
    status: AuthenticityStatus,
    ai_score: float = 0.5,
    real_score: float = 0.5,
    calibrated: bool = True,
    model_available: bool = True,
) -> AuthenticityCheckResponse:
    classification = None
    predicted_label = None

    if not model_available or status == AuthenticityStatus.MODEL_UNAVAILABLE:
        status = AuthenticityStatus.MODEL_UNAVAILABLE
        classification = AuthenticityClassification.MODEL_UNAVAILABLE
        predicted_label = None
    elif status == AuthenticityStatus.AI_GENERATION_SUSPECTED:
        classification = AuthenticityClassification.LIKELY_AI_GENERATED
        predicted_label = "AI_GENERATED"
    elif status == AuthenticityStatus.NO_AI_GENERATION_SIGNAL:
        classification = AuthenticityClassification.LIKELY_REAL
        predicted_label = "REAL"
    else:
        status = AuthenticityStatus.INCONCLUSIVE
        classification = AuthenticityClassification.INCONCLUSIVE
        predicted_label = "INCONCLUSIVE"

    return AuthenticityCheckResponse(
        status=status,
        classification=classification,
        model_available=model_available,
        predicted_label=predicted_label,
        scores=AuthenticityScores(ai_generated=ai_score, real=real_score) if model_available else None,
        confidence=max(ai_score, real_score) if model_available else None,
        calibrated=calibrated,
        details=f"DDA status: {status.value}",
    )


# ---------------------------------------------------------------------------
# 1. Decision 1: DETECTED + AI (Concordant Positive Evidence)
# ---------------------------------------------------------------------------

def test_decision_1_provenance_detected_and_dda_ai():
    prov = _make_provenance_response(ProvenanceStatus.DETECTED, issuer="OpenAI OpCo, LLC", model="dall-e-3")
    dda = _make_dda_response(AuthenticityStatus.AI_GENERATION_SUSPECTED, ai_score=0.92, real_score=0.08, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT
    assert result.evidence_agreement is True
    assert result.manual_review_required is False
    assert "OpenAI OpCo, LLC" in result.explanation
    assert "dall-e-3" in result.explanation


# ---------------------------------------------------------------------------
# 2. Decision 2: DETECTED + REAL (Conflicting Evidence)
# ---------------------------------------------------------------------------

def test_decision_2_provenance_detected_and_dda_real():
    prov = _make_provenance_response(ProvenanceStatus.DETECTED, issuer="OpenAI", model="gpt-image")
    dda = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.15, real_score=0.85, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT
    assert result.evidence_agreement is False
    assert result.manual_review_required is True
    assert "Conflicting" in result.badge_label
    assert "Manual review is required" in result.explanation


# ---------------------------------------------------------------------------
# 3. Decision 3: NOT_DETECTED + AI (Calibrated vs Uncalibrated Policy)
# ---------------------------------------------------------------------------

def test_decision_3_not_detected_and_ai_calibrated():
    prov = _make_provenance_response(ProvenanceStatus.NOT_DETECTED)
    dda = _make_dda_response(AuthenticityStatus.AI_GENERATION_SUSPECTED, ai_score=0.88, real_score=0.12, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.AI_SUSPICIOUS_UNCONFIRMED
    assert result.evidence_agreement is None
    assert result.manual_review_required is False
    assert "AI-Suspicious (Origin Unconfirmed)" in result.badge_label


def test_decision_3_not_detected_and_ai_uncalibrated_requires_manual_review():
    """Policy Hardening: Uncalibrated visual AI without provenance MUST require manual review."""
    prov = _make_provenance_response(ProvenanceStatus.NOT_DETECTED)
    dda = _make_dda_response(AuthenticityStatus.AI_GENERATION_SUSPECTED, ai_score=0.88, real_score=0.12, calibrated=False)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.AI_SUSPICIOUS_UNCONFIRMED
    assert result.evidence_agreement is None
    assert result.manual_review_required is True
    assert "Uncalibrated — Review Required" in result.badge_label
    assert "uncalibrated" in result.explanation


# ---------------------------------------------------------------------------
# 4. Decision 4: NOT_DETECTED + REAL (Calibrated vs Uncalibrated Policy)
# ---------------------------------------------------------------------------

def test_decision_4_not_detected_and_real_calibrated():
    prov = _make_provenance_response(ProvenanceStatus.NOT_DETECTED)
    dda = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.10, real_score=0.90, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.NO_AI_SIGNAL_DETECTED
    assert result.evidence_agreement is None
    assert result.manual_review_required is False
    assert result.badge_tone == "positive"
    assert "Neither system has verified the image as an authentic camera photograph" in result.explanation


def test_decision_4_not_detected_and_real_uncalibrated_requires_manual_review():
    """Policy Hardening: Uncalibrated REAL without provenance MUST require manual review and disclaim genuine status."""
    prov = _make_provenance_response(ProvenanceStatus.NOT_DETECTED)
    dda = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.10, real_score=0.90, calibrated=False)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.NO_AI_SIGNAL_DETECTED
    assert result.evidence_agreement is None
    assert result.manual_review_required is True
    assert "Uncalibrated — Review Required" in result.badge_label
    assert result.badge_tone == "neutral"
    assert "Neither system has verified the image as an authentic camera photograph" in result.explanation
    assert "manual review is required" in result.explanation


# ---------------------------------------------------------------------------
# 5. Decision 5: Provenance INCONCLUSIVE (Tampered/Corrupted Manifest)
# ---------------------------------------------------------------------------

def test_decision_5_provenance_inconclusive():
    prov = _make_provenance_response(ProvenanceStatus.INCONCLUSIVE, details="Corrupted JUMBF manifest")
    dda = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.20, real_score=0.80, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.PROVENANCE_INCONCLUSIVE
    assert result.evidence_agreement is None
    assert result.manual_review_required is True
    assert "Provenance Inconclusive" in result.badge_label


# ---------------------------------------------------------------------------
# 6. Decision 6: Provenance ERROR (Service Unavailable)
# ---------------------------------------------------------------------------

def test_decision_6_provenance_error_with_calibrated_dda():
    prov = _make_provenance_response(ProvenanceStatus.ERROR, error_code="API_KEY_MISSING", details="Key missing")
    dda = _make_dda_response(AuthenticityStatus.AI_GENERATION_SUSPECTED, ai_score=0.85, real_score=0.15, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.PROVENANCE_UNAVAILABLE
    assert result.evidence_agreement is None
    assert result.manual_review_required is False
    assert "Provenance Service Unavailable" in result.badge_label


def test_decision_6_provenance_error_with_uncalibrated_dda_requires_manual_review():
    """Policy Hardening: Uncalibrated visual output under provenance error must require manual review."""
    prov = _make_provenance_response(ProvenanceStatus.ERROR, error_code="TIMEOUT", details="Request timed out")
    dda = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.15, real_score=0.85, calibrated=False)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.PROVENANCE_UNAVAILABLE
    assert result.evidence_agreement is None
    assert result.manual_review_required is True
    assert "Uncalibrated — Review Required" in result.badge_label


# ---------------------------------------------------------------------------
# 7. Decision 7: DDA INCONCLUSIVE (Borderline, Uncalibrated, or Missing)
# ---------------------------------------------------------------------------

def test_decision_7_dda_inconclusive_with_not_detected():
    prov = _make_provenance_response(ProvenanceStatus.NOT_DETECTED)
    dda = _make_dda_response(AuthenticityStatus.INCONCLUSIVE, ai_score=0.45, real_score=0.55, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.MANUAL_REVIEW
    assert result.manual_review_required is True
    assert "Manual Review Required" in result.badge_label


def test_decision_7_dda_inconclusive_with_detected_provenance():
    prov = _make_provenance_response(ProvenanceStatus.DETECTED, issuer="OpenAI", model="gpt-image")
    dda = _make_dda_response(AuthenticityStatus.INCONCLUSIVE, ai_score=0.50, real_score=0.50, calibrated=False)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.MANUAL_REVIEW
    assert result.manual_review_required is True
    assert "OpenAI provenance was detected" in result.explanation


# ---------------------------------------------------------------------------
# 8. Edge Cases, Missing Services, and Invariants
# ---------------------------------------------------------------------------

def test_missing_provenance_response_calibrated_vs_uncalibrated():
    dda_calib = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.10, real_score=0.90, calibrated=True)
    res_calib = fuse_evidence(None, dda_calib)
    assert res_calib.decision == FusionDecision.PROVENANCE_UNAVAILABLE
    assert res_calib.manual_review_required is False

    dda_uncalib = _make_dda_response(AuthenticityStatus.NO_AI_GENERATION_SIGNAL, ai_score=0.10, real_score=0.90, calibrated=False)
    res_uncalib = fuse_evidence(None, dda_uncalib)
    assert res_uncalib.decision == FusionDecision.PROVENANCE_UNAVAILABLE
    assert res_uncalib.manual_review_required is True


def test_missing_dda_response():
    prov = _make_provenance_response(ProvenanceStatus.DETECTED, issuer="OpenAI", model="gpt-image")
    result = fuse_evidence(prov, None)
    assert result.decision == FusionDecision.MANUAL_REVIEW
    assert result.manual_review_required is True


def test_both_services_unavailable():
    result = fuse_evidence(None, None)
    assert result.decision == FusionDecision.MANUAL_REVIEW
    assert result.manual_review_required is True
    assert result.provenance_status == "ERROR"
    assert result.dda_status == "INCONCLUSIVE"


def test_dda_model_unavailable():
    prov = _make_provenance_response(ProvenanceStatus.NOT_DETECTED)
    dda = _make_dda_response(AuthenticityStatus.MODEL_UNAVAILABLE, model_available=False)

    result = fuse_evidence(prov, dda)
    assert result.decision == FusionDecision.MANUAL_REVIEW
    assert result.manual_review_required is True


def test_never_averages_confidence_scores():
    prov = _make_provenance_response(ProvenanceStatus.DETECTED, issuer="OpenAI", model="gpt-image")
    dda = _make_dda_response(AuthenticityStatus.AI_GENERATION_SUSPECTED, ai_score=0.95, real_score=0.05, calibrated=True)

    result = fuse_evidence(prov, dda)
    assert not hasattr(result, "confidence_score")
    assert not hasattr(result, "blended_score")
    assert result.dda_summary["scores"]["ai_generated"] == 0.95


def test_dict_input_compatibility():
    prov_dict = {
        "provider": "openai",
        "status": "DETECTED",
        "issuer": "OpenAI",
        "model": "gpt-image",
        "signals": [{"type": "c2pa", "outcome": "detected"}],
    }
    dda_dict = {
        "status": "AI_GENERATION_SUSPECTED",
        "classification": "LIKELY_AI_GENERATED",
        "predicted_label": "AI_GENERATED",
        "model_available": True,
        "calibrated": True,
        "scores": {"ai_generated": 0.89, "real": 0.11},
    }

    result = fuse_evidence(prov_dict, dda_dict)
    assert result.decision == FusionDecision.OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT
    assert result.evidence_agreement is True
