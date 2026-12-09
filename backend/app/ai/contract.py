"""Pydantic I/O contracts and validation for the CivicFix AI analysis pipeline.

Defines the strict input schema (``AnalysisInput``) sent to AI analyzers and
the strict output schema (``AnalysisOutput``) enforced by ``validate_output()``
before any AI suggestion or complaint draft is persisted.
"""

# --- Section: Imports & Type Aliases ---
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.models.choices import ISSUE_CATEGORIES
from app.schemas.common import IssueCategory

# Non-empty whitespace-trimmed string used across strict AI output fields.
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


# --- Section: Input Contracts ---
class AuthorityInput(BaseModel):
    """Verified civic authority record supplied to the AI analyzer."""

    id: uuid.UUID
    name: str
    region: str
    supported_categories: list[str]
    # Only verified authorities are ever sent to the AI.
    verification_status: Literal["verified"]


class AnalysisInput(BaseModel):
    """Normalized report payload passed to an AI analyzer implementation."""

    report_id: uuid.UUID
    title: str
    description: str
    category: IssueCategory | None
    location_text: str | None
    latitude: float | None
    longitude: float | None
    # Always empty until evidence uploads exist (database-schema.md section 11).
    evidence_descriptions: list[str] = []
    available_authorities: list[AuthorityInput]


# --- Section: Output Contracts ---
# extra="forbid" everywhere: unexpected fields (for example a verification_status
# the AI should not state) make the whole output invalid.
class _Strict(BaseModel):
    """Base model forbidding undeclared fields in AI analyzer responses."""

    model_config = ConfigDict(extra="forbid")


class SuggestedCategory(_Strict):
    """AI-proposed issue category with confidence score and rationale."""

    # The AI may also answer "unknown" (section 4); it is never stored on a report.
    value: Literal[(*ISSUE_CATEGORIES, "unknown")]
    confidence: Annotated[float, Field(ge=0, le=1)] | None
    reason: Text


class MissingField(_Strict):
    """A single missing detail identified by the AI with a follow-up question."""

    field: Text
    reason: Text
    question: Text


class AuthoritySuggestion(_Strict):
    """AI-recommended civic authority (or ``None``) with justification."""

    authority_id: uuid.UUID | None
    reason: Text


class ComplaintDraftSuggestion(_Strict):
    """AI-generated complaint letter draft requiring explicit citizen approval."""

    text: Text
    # Every draft needs citizen approval, so anything but true is invalid.
    requires_approval: Literal[True]


class ModelMetadata(_Strict):
    """Metadata identifying the AI model and prompt version that produced a run."""

    model_name: str | None
    prompt_version: Text


class AnalysisOutput(_Strict):
    """Complete validated output contract returned by any CivicFix AI analyzer."""

    report_id: uuid.UUID
    suggested_category: SuggestedCategory
    missing_fields: list[MissingField]
    authority_suggestion: AuthoritySuggestion
    complaint_draft: ComplaintDraftSuggestion
    warnings: list[str]
    model_metadata: ModelMetadata


# --- Section: Exceptions & Validation ---
class InvalidAnalysis(Exception):
    """The analyzer's output broke the contract. The message never contains report text."""


# Analyzers raise these instead of library errors, with messages that are safe
# to store (status codes only: no request details, report text, or keys).
class AnalyzerFailed(Exception):
    """The AI service returned an error. Stored as a failed run; the API returns 502."""


class AnalyzerUnavailable(Exception):
    """The AI service is busy or out of quota. Stored as a failed run; the API returns 503."""


def validate_output(raw: dict, analysis_input: AnalysisInput) -> AnalysisOutput:
    """Validate raw analyzer output against ``AnalysisOutput`` and input invariants.

    Ensures schema conformance, matching ``report_id``, and that any suggested
    ``authority_id`` belongs to ``analysis_input.available_authorities``.

    Args:
        raw: Unvalidated dictionary returned by an analyzer.
        analysis_input: Original ``AnalysisInput`` sent to the analyzer.

    Returns:
        Validated ``AnalysisOutput`` instance.

    Raises:
        InvalidAnalysis: If schema validation fails, ``report_id`` mismatches,
            or an un-supplied authority ID is suggested.
    """
    try:
        output = AnalysisOutput.model_validate(raw)
    except ValidationError as exc:
        # Report only where the problems are, not the values (which may be report text).
        locations = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        raise InvalidAnalysis(f"Output failed schema validation at: {', '.join(locations)}")

    if output.report_id != analysis_input.report_id:
        raise InvalidAnalysis("Output report_id does not match the report that was sent.")

    supplied = {authority.id for authority in analysis_input.available_authorities}
    suggested = output.authority_suggestion.authority_id
    if suggested is not None and suggested not in supplied:
        raise InvalidAnalysis("Output suggests an authority that was not supplied.")

    return output
