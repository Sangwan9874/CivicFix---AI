"""Shared Pydantic Literal type aliases used across schemas and routers.

Derives strict validation types from ``app.models.choices`` so invalid
categories or statuses are rejected with 422 validation errors.
"""

# --- Section: Imports ---
from typing import Literal

from app.models.choices import ISSUE_CATEGORIES, REPORT_STATUSES

# --- Section: Shared Literal Types ---
# Only real values are accepted; anything else returns a 422 error.
IssueCategory = Literal[ISSUE_CATEGORIES]
ReportStatus = Literal[REPORT_STATUSES]
