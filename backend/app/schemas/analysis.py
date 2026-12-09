"""Pydantic schemas for AI report analysis responses (api-contract.md section 5).

Wraps the validated ``AnalysisOutput`` together with run metadata and the
newly created ``ComplaintDraft`` reference.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime

from pydantic import BaseModel

from app.ai.contract import AnalysisOutput


# --- Section: Analysis Response Schemas ---
class DraftRef(BaseModel):
    """Lightweight reference to the complaint draft created by an analysis run."""

    id: uuid.UUID
    version: int


class AnalysisOut(BaseModel):
    """The analyze response from api-contract.md section 5."""

    run_id: uuid.UUID
    report_id: uuid.UUID
    status: str
    started_at: datetime
    completed_at: datetime
    draft: DraftRef
    # The validated AI output, unchanged.
    result: AnalysisOutput
