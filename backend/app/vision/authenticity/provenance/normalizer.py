"""Normalizer for OpenAI Content Provenance API responses."""

from datetime import datetime, timezone
from typing import Any, Optional

from app.vision.authenticity.provenance.schemas import (
    C2PASignal,
    ProvenanceCheckResponse,
    ProvenanceStatus,
    SynthIDSignal,
)


def _format_iso_timestamp(timestamp_val: Any) -> Optional[str]:
    """Convert integer Unix timestamp or ISO string into a standardized ISO-8601 string."""
    if not timestamp_val:
        return None
    if isinstance(timestamp_val, (int, float)):
        try:
            return datetime.fromtimestamp(timestamp_val, tz=timezone.utc).isoformat()
        except (ValueError, OSError):
            return None
    if isinstance(timestamp_val, str):
        return timestamp_val.strip()
    return None


def normalize_openai_provenance_response(
    data: dict[str, Any],
    *,
    http_status: int = 200,
) -> ProvenanceCheckResponse:
    """Normalize raw JSON from POST /v1/content_provenance_checks into ProvenanceCheckResponse.

    Preserves C2PA and SynthID signals, extracts issuer/model/timestamp metadata,
    and maps the findings into an authoritative ProvenanceStatus.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    raw_results = data.get("results")
    created_at_iso = _format_iso_timestamp(data.get("created_at"))

    if raw_results is None or not isinstance(raw_results, list):
        # Empty or non-list results without error object is treated as not detected
        return ProvenanceCheckResponse(
            provider="openai",
            status=ProvenanceStatus.NOT_DETECTED,
            signals=[],
            raw_response_available=True,
            raw_response=data,
            details="No provenance signals detected by OpenAI verification service.",
            http_status=http_status,
            checked_at=now_iso,
        )

    parsed_signals: list[C2PASignal | SynthIDSignal | dict[str, Any]] = []
    has_detected = False
    has_inconclusive = False
    extracted_issuer: Optional[str] = None
    extracted_model: Optional[str] = None
    extracted_generated_at: Optional[str] = None

    for item in raw_results:
        if not isinstance(item, dict):
            continue

        signal_type = str(item.get("type", "")).strip().lower()

        if signal_type == "c2pa":
            issuer = item.get("issuer")
            model = item.get("model")
            gen_at = _format_iso_timestamp(item.get("generated_at"))
            outcome = str(item.get("outcome", "")).strip().lower() if item.get("outcome") else None
            val_state = str(item.get("validation_state", "")).strip().lower() if item.get("validation_state") else None

            # Cryptographic trust criteria for C2PA:
            # 1. An issuer string alone CANNOT establish trusted provenance.
            # 2. Missing or unknown validation state CANNOT be interpreted as trusted.
            # 3. Invalid, corrupted, tampered, or untrusted manifests CANNOT produce DETECTED.
            # 4. An inconclusive outcome CANNOT become DETECTED merely because an issuer exists.
            is_valid_or_trusted = val_state in {"valid", "trusted"}
            is_untrusted_or_corrupted = val_state in {"invalid", "corrupted", "tampered", "untrusted"}

            is_c2pa_detected = (
                is_valid_or_trusted
                and outcome != "inconclusive"
                and outcome != "not_detected"
            )
            is_c2pa_inconclusive = (
                outcome == "inconclusive"
                or is_untrusted_or_corrupted
                or bool((issuer or val_state) and not is_valid_or_trusted and outcome != "not_detected")
            )

            if is_c2pa_detected:
                has_detected = True
                if not extracted_issuer and issuer:
                    extracted_issuer = str(issuer)
                if not extracted_model and model:
                    extracted_model = str(model)
                if not extracted_generated_at and gen_at:
                    extracted_generated_at = gen_at
            elif is_c2pa_inconclusive:
                has_inconclusive = True

            parsed_signals.append(
                C2PASignal(
                    type="c2pa",
                    issuer=str(issuer) if issuer else None,
                    model=str(model) if model else None,
                    generated_at=gen_at,
                    outcome=outcome,
                    validation_state=val_state,
                    raw=item,
                )
            )

        elif signal_type == "synthid":
            is_synthid_detected = bool(item.get("detected") is True or str(item.get("outcome", "")).lower() == "detected")
            synthid_model = item.get("model")

            if is_synthid_detected:
                has_detected = True
                if not extracted_model and synthid_model:
                    extracted_model = str(synthid_model)

            parsed_signals.append(
                SynthIDSignal(
                    type="synthid",
                    detected=is_synthid_detected,
                    model=str(synthid_model) if synthid_model else None,
                    raw=item,
                )
            )
        else:
            # Generic/forward-compatible signal representation
            parsed_signals.append(item)
            if item.get("detected") is True or str(item.get("outcome", "")).lower() == "detected":
                has_detected = True

    # Fallback to top-level created_at if generation timestamp was not inside individual signals
    if not extracted_generated_at and created_at_iso:
        extracted_generated_at = created_at_iso

    # Final status aggregation
    if has_detected:
        status = ProvenanceStatus.DETECTED
        signal_names = [s.type for s in parsed_signals if getattr(s, "outcome", None) == "detected" or getattr(s, "detected", False) is True or getattr(s, "validation_state", None) in {"valid", "trusted"}]
        summary_parts = []
        if extracted_issuer:
            summary_parts.append(f"issuer: {extracted_issuer}")
        if extracted_model:
            summary_parts.append(f"model: {extracted_model}")
        meta_str = f" ({', '.join(summary_parts)})" if summary_parts else ""
        details = f"Verified OpenAI provenance detected via {', '.join(signal_names) or 'signals'}{meta_str}."
    elif has_inconclusive:
        status = ProvenanceStatus.INCONCLUSIVE
        details = "Provenance credentials present but corrupted, untrusted, or inconclusive."
    else:
        status = ProvenanceStatus.NOT_DETECTED
        details = "No OpenAI C2PA or SynthID provenance signals detected."

    return ProvenanceCheckResponse(
        provider="openai",
        status=status,
        issuer=extracted_issuer,
        model=extracted_model,
        generated_at=extracted_generated_at,
        signals=parsed_signals,
        raw_response_available=True,
        raw_response=data,
        details=details,
        http_status=http_status,
        checked_at=now_iso,
    )

