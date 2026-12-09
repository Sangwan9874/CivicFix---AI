"""Data contracts and schemas for OpenAI Content Provenance verification."""

from enum import Enum
from typing import Any, Optional, Union

from pydantic import BaseModel, Field


class ProvenanceStatus(str, Enum):
    """Normalized status of the content provenance verification check."""

    DETECTED = "DETECTED"
    NOT_DETECTED = "NOT_DETECTED"
    INCONCLUSIVE = "INCONCLUSIVE"
    ERROR = "ERROR"


class ProvenanceSignalType(str, Enum):
    """Types of provenance signals scanned by the provider."""

    C2PA = "c2pa"
    SYNTHID = "synthid"
    UNKNOWN = "unknown"


class C2PASignal(BaseModel):
    """Parsed details from a C2PA Content Credentials manifest."""

    type: str = "c2pa"
    issuer: Optional[str] = Field(
        None, description="Entity that signed the C2PA manifest (e.g. 'OpenAI', 'OpenAI OpCo, LLC')."
    )
    model: Optional[str] = Field(
        None, description="Specific generative model recorded in the manifest (e.g. 'gpt-image', 'dall-e-3')."
    )
    generated_at: Optional[str] = Field(
        None, description="ISO-8601 timestamp of content generation."
    )
    outcome: Optional[str] = Field(
        None, description="Signal outcome reported by the API (e.g. 'detected', 'not_detected', 'inconclusive')."
    )
    validation_state: Optional[str] = Field(
        None, description="Cryptographic validation state (e.g. 'trusted', 'valid', 'invalid', 'corrupted')."
    )
    raw: Optional[dict[str, Any]] = Field(
        None, description="Raw dictionary snippet for this signal."
    )


class SynthIDSignal(BaseModel):
    """Parsed details from a SynthID digital watermark inspection."""

    type: str = "synthid"
    detected: bool = Field(
        False, description="Whether an imperceptible SynthID digital watermark was detected."
    )
    model: Optional[str] = Field(
        None, description="Associated model identifier if reported by SynthID inspection."
    )
    raw: Optional[dict[str, Any]] = Field(
        None, description="Raw dictionary snippet for this signal."
    )


class ProvenanceCheckResponse(BaseModel):
    """Standardized response from OpenAI Content Provenance Verification."""

    provider: str = Field(
        default="openai", description="Provenance verification provider name."
    )
    status: ProvenanceStatus = Field(
        ..., description="Overall provenance status: DETECTED, NOT_DETECTED, INCONCLUSIVE, or ERROR."
    )
    issuer: Optional[str] = Field(
        None, description="Primary issuer identity extracted from validated provenance credentials."
    )
    model: Optional[str] = Field(
        None, description="Generative model extracted from validated provenance credentials."
    )
    generated_at: Optional[str] = Field(
        None, description="Generation timestamp extracted from validated provenance credentials."
    )
    signals: list[Union[C2PASignal, SynthIDSignal, dict[str, Any]]] = Field(
        default_factory=list, description="List of individual provenance signal evaluation results."
    )
    raw_response_available: bool = Field(
        False, description="Whether raw upstream response payload was preserved."
    )
    raw_response: Optional[dict[str, Any]] = Field(
        None, description="Raw upstream JSON response from the provenance provider."
    )
    details: Optional[str] = Field(
        None, description="Diagnostic message, error details, or explanatory note."
    )
    http_status: Optional[int] = Field(
        None, description="Upstream HTTP status code if a network call was attempted."
    )
    error_code: Optional[str] = Field(
        None, description="Machine-readable error code if status == ERROR."
    )
    checked_at: Optional[str] = Field(
        None, description="ISO-8601 timestamp when the check was performed."
    )

