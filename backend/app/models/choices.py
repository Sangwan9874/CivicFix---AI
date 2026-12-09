"""Canonical enum/choice tuples shared by SQLAlchemy models and CHECK constraints.

Centralizes allowed string values for civic categories, user roles, report
lifecycles, submission states, evidence types, and authenticity/review statuses.
"""

# --- Section: Issue & User Choices ---
# database-schema.md section 2: the single source of truth for categories.
ISSUE_CATEGORIES = (
    "road_damage",
    "garbage",
    "streetlight",
    "other",
    "classroom_infrastructure",
    "hostel_facilities",
    "drinking_water",
    "washroom_sanitation",
    "campus_lighting",
    "campus_roads",
    "waste_management",
    "other_campus_issues",
)

# Registration creates citizens, or officials waiting for approval; only
# scripts/set_role.py makes admins (database-schema.md section 3).
USER_ROLES = ("citizen", "official", "admin")

# Only officials are ever pending or rejected; an admin decides.
APPROVAL_STATUSES = ("approved", "pending", "rejected")

# --- Section: Report & Submission Lifecycle Choices ---
# awaiting_verification: an official claimed the repair; residents' votes decide
# whether it becomes resolved (database-schema.md section 12).
REPORT_STATUSES = (
    "reported",
    "under_review",
    "in_progress",
    "awaiting_verification",
    "resolved",
    "closed",
)

SUBMISSION_STATUSES = ("not_submitted", "pending", "confirmed", "failed", "unknown")

# While a submission has one of these statuses, the report is locked
# (api-contract.md section 4, "Locked reports").
LOCKED_SUBMISSION_STATUSES = ("pending", "confirmed", "unknown")

VERIFICATION_STATUSES = ("verified", "unverified")

# A resident's answer about a claimed repair (database-schema.md section 12).
VERIFICATION_VERDICTS = ("fixed", "still_broken")

RUN_STATUSES = ("pending", "running", "completed", "failed")

DRAFT_SOURCES = ("ai", "citizen")

# --- Section: Evidence & Authenticity Choices ---
# report_photo: the citizen's photo of the problem; repair_photo: an official's after-repair photo.
EVIDENCE_KINDS = ("report_photo", "repair_photo")

# Image types accepted for upload; the stored file always has one of these.
EVIDENCE_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")

AUTHENTICITY_STATUSES = (
    "VERIFIED",
    "AI_DETECTED",
    "INCONCLUSIVE",
    "VERIFICATION_UNAVAILABLE",
    "PENDING_HUMAN_REVIEW",
    "HUMAN_VERIFIED",
    "HUMAN_REJECTED",
)

HUMAN_REVIEW_STATUSES = (
    "NOT_REQUIRED",
    "PENDING",
    "APPROVED",
    "REJECTED",
)

HUMAN_REVIEW_AUDIT_ACTIONS = (
    "REQUESTED",
    "APPROVED",
    "REJECTED",
    "NOTE_ADDED",
)


# --- Section: SQL Constraint Helpers ---
def sql_list(values: tuple[str, ...]) -> str:
    """Render a tuple of strings as a comma-separated SQL IN-clause literal.

    Args:
        values: Tuple of allowed string literals.

    Returns:
        Formatted SQL string, e.g. ``"'verified', 'unverified'"``.
    """
    return ", ".join(f"'{value}'" for value in values)
