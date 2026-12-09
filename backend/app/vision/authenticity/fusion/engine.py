"""CivicFix Evidence Fusion Engine.

Combines independent signals from:
1. Layer 1: OpenAI Content Provenance Verification (C2PA and SynthID).
2. Layer 2: Verified DDA Visual Authenticity Classifier (DINOv2 ViT-L/14 + LoRA).

Enforces strict safety invariants (Phase 2.1 Policy Hardening):
- Never averages model confidence scores.
- Never interprets NOT_DETECTED as proof of a real photograph.
- Never treats DDA uncalibrated output as definitive evidence.
- All uncalibrated visual-only predictions require manual review.
- DDA never independently establishes photographic authenticity.
- Never automatically rejects a civic complaint because of AI classification.
- Preserves raw outputs from both services for audit and municipal review.
"""

from datetime import datetime, timezone
from typing import Any, Optional

from app.vision.authenticity.fusion.schemas import FusionDecision, FusionResult
from app.vision.authenticity.provenance.schemas import (
    ProvenanceCheckResponse,
    ProvenanceStatus,
)
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityStatus,
)


def _resolve_provenance_status(
    provenance: Optional[ProvenanceCheckResponse | dict[str, Any]],
) -> tuple[ProvenanceStatus, Optional[dict[str, Any]]]:
    """Extract normalized ProvenanceStatus and metadata summary safely."""
    if provenance is None:
        return (
            ProvenanceStatus.ERROR,
            {"provider": "openai", "status": "ERROR", "details": "Provenance result missing."},
        )

    if isinstance(provenance, ProvenanceCheckResponse):
        summary = {
            "provider": provenance.provider,
            "status": provenance.status.value,
            "issuer": provenance.issuer,
            "model": provenance.model,
            "generated_at": provenance.generated_at,
            "signal_count": len(provenance.signals),
            "details": provenance.details,
            "error_code": provenance.error_code,
        }
        return provenance.status, summary

    if isinstance(provenance, dict):
        raw_status = str(provenance.get("status", "ERROR")).strip().upper()
        try:
            status = ProvenanceStatus(raw_status)
        except ValueError:
            status = ProvenanceStatus.ERROR

        summary = {
            "provider": provenance.get("provider", "openai"),
            "status": status.value,
            "issuer": provenance.get("issuer"),
            "model": provenance.get("model"),
            "generated_at": provenance.get("generated_at"),
            "signal_count": len(provenance.get("signals", [])),
            "details": provenance.get("details"),
            "error_code": provenance.get("error_code"),
        }
        return status, summary

    return (
        ProvenanceStatus.ERROR,
        {"provider": "openai", "status": "ERROR", "details": f"Unsupported provenance payload: {type(provenance)}"},
    )


def _resolve_dda_category(
    dda: Optional[AuthenticityCheckResponse | dict[str, Any]],
) -> tuple[str, bool, Optional[dict[str, Any]]]:
    """Resolve DDA output into ('AI', 'REAL', 'INCONCLUSIVE'), calibrated flag, and summary."""
    if dda is None:
        return (
            "INCONCLUSIVE",
            False,
            {"status": "UNAVAILABLE", "model_available": False, "details": "DDA response missing."},
        )

    if isinstance(dda, AuthenticityCheckResponse):
        calibrated = bool(dda.calibrated)
        scores_dict = None
        if dda.scores:
            scores_dict = {"ai_generated": dda.scores.ai_generated, "real": dda.scores.real}

        summary = {
            "status": dda.status.value if isinstance(dda.status, AuthenticityStatus) else str(dda.status),
            "classification": dda.classification.value if dda.classification else None,
            "predicted_label": dda.predicted_label,
            "model_available": dda.model_available,
            "scores": scores_dict,
            "confidence": dda.confidence,
            "calibrated": calibrated,
            "model_name": dda.model_name,
        }

        if not dda.model_available or dda.status == AuthenticityStatus.MODEL_UNAVAILABLE:
            return "INCONCLUSIVE", calibrated, summary

        # Check for explicit AI classification
        if (
            dda.status == AuthenticityStatus.AI_GENERATION_SUSPECTED
            or dda.classification == AuthenticityClassification.LIKELY_AI_GENERATED
            or dda.predicted_label == "AI_GENERATED"
        ):
            return "AI", calibrated, summary

        # Check for explicit REAL classification
        if (
            dda.status == AuthenticityStatus.NO_AI_GENERATION_SIGNAL
            or dda.classification == AuthenticityClassification.LIKELY_REAL
            or dda.predicted_label == "REAL"
        ):
            return "REAL", calibrated, summary

        return "INCONCLUSIVE", calibrated, summary

    if isinstance(dda, dict):
        model_available = dda.get("model_available", True)
        calibrated = bool(dda.get("calibrated", False))
        status_str = str(dda.get("status", "")).upper()
        classification_str = str(dda.get("classification", "")).upper()
        predicted_label = str(dda.get("predicted_label", "")).upper()

        summary = {
            "status": status_str,
            "classification": classification_str or None,
            "predicted_label": predicted_label or None,
            "model_available": model_available,
            "scores": dda.get("scores"),
            "confidence": dda.get("confidence"),
            "calibrated": calibrated,
            "model_name": dda.get("model_name"),
        }

        if not model_available or status_str == "MODEL_UNAVAILABLE":
            return "INCONCLUSIVE", calibrated, summary

        if (
            status_str == "AI_GENERATION_SUSPECTED"
            or classification_str == "LIKELY_AI_GENERATED"
            or predicted_label == "AI_GENERATED"
        ):
            return "AI", calibrated, summary

        if (
            status_str == "NO_AI_GENERATION_SIGNAL"
            or classification_str == "LIKELY_REAL"
            or predicted_label == "REAL"
        ):
            return "REAL", calibrated, summary

        return "INCONCLUSIVE", calibrated, summary

    return (
        "INCONCLUSIVE",
        False,
        {"status": "UNAVAILABLE", "model_available": False, "details": f"Unsupported DDA payload: {type(dda)}"},
    )


def fuse_evidence(
    provenance: Optional[ProvenanceCheckResponse | dict[str, Any]],
    dda: Optional[AuthenticityCheckResponse | dict[str, Any]],
) -> FusionResult:
    """Fuse OpenAI Content Provenance and DDA visual authenticity evidence.

    Implements the 7 standard decision policies with hardened safety constraints:
    - All uncalibrated visual-only decisions require manual review.
    - NOT_DETECTED + REAL explicitly means no recognized signals detected, never 'verified real'.
    - Evidence agreement semantics strictly separate positive mutual verification from negative silence.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    prov_status, prov_summary = _resolve_provenance_status(provenance)
    dda_category, dda_calibrated, dda_summary = _resolve_dda_category(dda)

    prov_issuer = prov_summary.get("issuer")
    prov_model = prov_summary.get("model")
    prov_meta_str = f" (issuer: {prov_issuer}, model: {prov_model})" if prov_issuer or prov_model else ""

    dda_scores = dda_summary.get("scores")
    dda_score_str = ""
    if isinstance(dda_scores, dict) and "ai_generated" in dda_scores:
        ai_pct = round(dda_scores["ai_generated"] * 100, 1)
        real_pct = round(dda_scores.get("real", 1.0 - dda_scores["ai_generated"]) * 100, 1)
        dda_score_str = f" [DDA scores: {ai_pct}% AI signal, {real_pct}% Real signal]"

    # -----------------------------------------------------------------------
    # Decision Policy Implementation (Hardened)
    # -----------------------------------------------------------------------

    # 1. Provenance DETECTED + DDA AI
    if prov_status == ProvenanceStatus.DETECTED and dda_category == "AI":
        return FusionResult(
            decision=FusionDecision.OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT,
            badge_label="OpenAI Provenance & Visual AI Agreement",
            badge_tone="caution",
            explanation=(
                f"Cryptographic provenance confirms OpenAI origin{prov_meta_str}, and DDA visual "
                f"authenticity analysis independently detected synthetic generative artifacts{dda_score_str}. "
                "Both verification layers independently indicate AI generation. Note: Authentic AI-generated images "
                "may still depict an urgent civic issue; complaints are not automatically rejected."
            ),
            evidence_agreement=True,
            manual_review_required=False,
            provenance_status=prov_status.value,
            dda_status=dda_category,
            calibrated=dda_calibrated,
            provenance_summary=prov_summary,
            dda_summary=dda_summary,
            fused_at=now_iso,
        )

    # 2. Provenance DETECTED + DDA REAL
    if prov_status == ProvenanceStatus.DETECTED and dda_category == "REAL":
        return FusionResult(
            decision=FusionDecision.OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT,
            badge_label="Conflicting Evidence: Provenance vs Visual",
            badge_tone="caution",
            explanation=(
                f"Cryptographic provenance confirms OpenAI origin{prov_meta_str}, but the DDA visual classifier "
                f"observed photographic patterns without detectable synthetic artifacts{dda_score_str}. "
                "This conflict can arise when a genuine photograph was altered with AI inpainting "
                "or re-encoded through an AI pipeline. Manual review is required before administrative action."
            ),
            evidence_agreement=False,
            manual_review_required=True,
            provenance_status=prov_status.value,
            dda_status=dda_category,
            calibrated=dda_calibrated,
            provenance_summary=prov_summary,
            dda_summary=dda_summary,
            fused_at=now_iso,
        )

    # 3. Provenance NOT_DETECTED + DDA AI
    if prov_status == ProvenanceStatus.NOT_DETECTED and dda_category == "AI":
        manual_review = not dda_calibrated
        badge_label = (
            "AI-Suspicious (Origin Unconfirmed)"
            if dda_calibrated
            else "AI-Suspicious (Uncalibrated — Review Required)"
        )
        explanation = (
            f"DDA visual analysis detected synthetic generative artifacts{dda_score_str}, but no OpenAI "
            "C2PA or SynthID provenance signals were detected. The image may have been created by another "
            "generative model (e.g. Midjourney, FLUX, Stable Diffusion), or provenance metadata was stripped. "
            + (
                "Because DDA decision thresholds are uncalibrated against real civic complaint photographs, "
                "this visual prediction is strictly advisory and manual review is required."
                if not dda_calibrated
                else "Lack of provenance metadata does not verify an image as authentic."
            )
        )
        return FusionResult(
            decision=FusionDecision.AI_SUSPICIOUS_UNCONFIRMED,
            badge_label=badge_label,
            badge_tone="caution",
            explanation=explanation,
            evidence_agreement=None,
            manual_review_required=manual_review,
            provenance_status=prov_status.value,
            dda_status=dda_category,
            calibrated=dda_calibrated,
            provenance_summary=prov_summary,
            dda_summary=dda_summary,
            fused_at=now_iso,
        )

    # 4. Provenance NOT_DETECTED + DDA REAL
    if prov_status == ProvenanceStatus.NOT_DETECTED and dda_category == "REAL":
        manual_review = not dda_calibrated
        badge_label = (
            "No AI Signals Detected"
            if dda_calibrated
            else "No AI Signals Detected (Uncalibrated — Review Required)"
        )
        badge_tone = "positive" if dda_calibrated else "neutral"
        explanation = (
            f"No recognized OpenAI provenance detected and DDA found no significant synthetic visual signal{dda_score_str}. "
            "Neither system has verified the image as an authentic camera photograph. "
            + (
                "Because DDA decision thresholds are uncalibrated, this visual assessment cannot independently establish authenticity "
                "and manual review is required."
                if not dda_calibrated
                else "Absence of provenance metadata and lack of detectable synthetic visual patterns does not constitute definitive proof of authenticity."
            )
        )
        return FusionResult(
            decision=FusionDecision.NO_AI_SIGNAL_DETECTED,
            badge_label=badge_label,
            badge_tone=badge_tone,
            explanation=explanation,
            evidence_agreement=None,
            manual_review_required=manual_review,
            provenance_status=prov_status.value,
            dda_status=dda_category,
            calibrated=dda_calibrated,
            provenance_summary=prov_summary,
            dda_summary=dda_summary,
            fused_at=now_iso,
        )

    # 5. Provenance INCONCLUSIVE (corrupted / tampered manifest)
    if prov_status == ProvenanceStatus.INCONCLUSIVE:
        dda_clause = (
            f"DDA visual status is {dda_category}{dda_score_str}"
            if dda_category != "INCONCLUSIVE"
            else "DDA visual status is also inconclusive"
        )
        return FusionResult(
            decision=FusionDecision.PROVENANCE_INCONCLUSIVE,
            badge_label="Provenance Inconclusive",
            badge_tone="neutral",
            explanation=(
                "Provenance credentials were present in the image metadata but are corrupted, untrusted, or "
                f"inconclusive. Preserving DDA visual authenticity: {dda_clause}. Manual review is required."
            ),
            evidence_agreement=None,
            manual_review_required=True,
            provenance_status=prov_status.value,
            dda_status=dda_category,
            calibrated=dda_calibrated,
            provenance_summary=prov_summary,
            dda_summary=dda_summary,
            fused_at=now_iso,
        )

    # 6. Provenance ERROR (upstream API error, rate limit, timeout, or missing key)
    # Applied when DDA is conclusive (AI or REAL). If DDA is also inconclusive, rule 7 applies.
    if prov_status == ProvenanceStatus.ERROR and dda_category in {"AI", "REAL"}:
        manual_review = not dda_calibrated
        badge_label = (
            "Provenance Service Unavailable"
            if dda_calibrated
            else "Provenance Unavailable (Uncalibrated — Review Required)"
        )
        error_msg = prov_summary.get("details") or "OpenAI Provenance API unavailable"
        explanation = (
            f"OpenAI Content Provenance verification was unavailable ({error_msg}). Preserving DDA visual "
            f"authenticity evaluation: visual status is {dda_category}{dda_score_str}."
            + (
                " Because DDA visual thresholds are uncalibrated, manual review is required."
                if not dda_calibrated
                else ""
            )
        )
        return FusionResult(
            decision=FusionDecision.PROVENANCE_UNAVAILABLE,
            badge_label=badge_label,
            badge_tone="neutral",
            explanation=explanation,
            evidence_agreement=None,
            manual_review_required=manual_review,
            provenance_status=prov_status.value,
            dda_status=dda_category,
            calibrated=dda_calibrated,
            provenance_summary=prov_summary,
            dda_summary=dda_summary,
            fused_at=now_iso,
        )

    # 7. DDA INCONCLUSIVE (uncalibrated thresholds, borderline score, model unavailable, or both unavailable)
    calib_note = " (thresholds uncalibrated against real civic photos)" if not dda_calibrated else ""
    if prov_status == ProvenanceStatus.DETECTED:
        reason = (
            f"OpenAI provenance was detected{prov_meta_str}, but DDA visual authenticity analysis returned "
            f"inconclusive{calib_note}{dda_score_str}. Manual review is required before administrative action."
        )
    elif prov_status == ProvenanceStatus.ERROR:
        reason = (
            f"DDA visual authenticity analysis returned inconclusive{calib_note}{dda_score_str}, and OpenAI "
            f"provenance verification was unavailable ({prov_summary.get('details')}). Manual review required."
        )
    else:
        reason = (
            f"DDA visual authenticity analysis returned inconclusive{calib_note}{dda_score_str}, and no OpenAI "
            "provenance signals were detected. Because visual thresholds are uncalibrated, manual review is required."
        )

    return FusionResult(
        decision=FusionDecision.MANUAL_REVIEW,
        badge_label="Manual Review Required",
        badge_tone="neutral",
        explanation=reason,
        evidence_agreement=None,
        manual_review_required=True,
        provenance_status=prov_status.value,
        dda_status=dda_category,
        calibrated=dda_calibrated,
        provenance_summary=prov_summary,
        dda_summary=dda_summary,
        fused_at=now_iso,
    )
