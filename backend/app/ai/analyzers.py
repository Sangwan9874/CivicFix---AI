"""Analyzer registry and FastAPI dependency provider for CivicFix AI.

Selects between the deterministic ``fake`` analyzer (for tests and local dev)
and the live ``gemini`` analyzer based on ``AI_PROVIDER`` in ``backend/.env``.
"""

# --- Section: Imports & Type Aliases ---
import os
from collections.abc import Callable

from app.ai import gemini
from app.ai.contract import AnalysisInput
from app.errors import ApiError

Analyzer = Callable[[AnalysisInput], dict]

# --- Section: Constants ---
PROMPT_VERSION = "v1"
FAKE_MODEL_NAME = "fake-analyzer"


# --- Section: Fake Analyzer ---
def fake_analyze(data: AnalysisInput) -> dict:
    """Deterministic stand-in analyzer for development and automated tests.

    Echoes the citizen's category, selects the first supplied authority matching
    that category, flags missing location data, and drafts a template letter.

    Args:
        data: Normalized ``AnalysisInput`` for the report.

    Returns:
        Unvalidated output dictionary conforming to ``AnalysisOutput`` shape.
    """
    category = data.category or "unknown"
    matches = [a for a in data.available_authorities if category in a.supported_categories]
    authority = matches[0] if matches else None

    missing_fields = []
    if data.location_text is None and data.latitude is None:
        missing_fields.append(
            {
                "field": "exact_location",
                "reason": "The report has no location.",
                "question": "Where exactly is the issue?",
            }
        )

    return {
        "report_id": str(data.report_id),
        "suggested_category": {
            "value": category,
            "confidence": None,
            "reason": "The fake analyzer repeats the citizen's category."
            if data.category
            else "No category was given, and the fake analyzer does not guess.",
        },
        "missing_fields": missing_fields,
        "authority_suggestion": {
            "authority_id": str(authority.id) if authority else None,
            "reason": "First supplied authority that supports this category."
            if authority
            else "No supplied authority supports this category.",
        },
        "complaint_draft": {
            "text": f"Subject: {data.title}\n\n{data.description}\n\n"
            "I request that this issue be inspected and resolved.",
            "requires_approval": True,
        },
        "warnings": ["Produced by a fake analyzer for development, not by a real AI model."],
        "model_metadata": {"model_name": FAKE_MODEL_NAME, "prompt_version": PROMPT_VERSION},
    }


# --- Section: Dependency Provider ---
def get_analyzer() -> Analyzer:
    """FastAPI dependency returning the configured analyzer callable.

    Tests override this dependency to inject custom responses or simulate failures.

    Returns:
        Callable accepting ``AnalysisInput`` and returning a raw analysis dict.

    Raises:
        ApiError: 503 ``AI_UNAVAILABLE`` if ``AI_PROVIDER`` is unrecognized or
            Gemini credentials are missing.
    """
    provider = os.getenv("AI_PROVIDER", "fake")
    if provider == "fake":
        return fake_analyze
    if provider == "gemini":
        try:
            gemini.settings()  # fail now, before a run is stored, if the key is missing
        except gemini.GeminiNotConfigured:
            raise ApiError(503, "AI_UNAVAILABLE", "The AI service is not configured.")
        return gemini.gemini_analyze
    raise ApiError(503, "AI_UNAVAILABLE", "The AI service is not configured.")
