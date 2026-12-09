# Import every model here so Base.metadata knows about all tables.
# Alembic reads Base.metadata when generating migrations.
from app.models.admin_audit_log import AdminAuditLog
from app.models.agent_run import AgentRun
from app.models.authenticity_verification import ImageAuthenticityVerification
from app.models.authority import Authority
from app.models.base import Base
from app.models.complaint_draft import ComplaintDraft
from app.models.department_rule import DepartmentResponsibilityRule
from app.models.email_otp import EmailOTP
from app.models.evidence import Evidence
from app.models.human_review_audit import HumanReviewAudit
from app.models.india_admin import DataSource, IndiaDistrict, IndiaState, IndiaSubDistrict, IndiaVillage
from app.models.institution import Institution
from app.models.jurisdiction import Jurisdiction, JurisdictionDistrict
from app.models.jurisdiction_boundary import JurisdictionBoundary
from app.models.official_profile import (
    DesignationConfig,
    OfficialJurisdictionAssignment,
    OfficialProfile,
    SequenceCounter,
)
from app.models.repair_verification import RepairVerification
from app.models.report import Report
from app.models.report_event import ReportEvent
from app.models.report_support import ReportSupport
from app.models.user import User

__all__ = [
    "AdminAuditLog",
    "AgentRun",
    "Authority",
    "Base",
    "ComplaintDraft",
    "DataSource",
    "DepartmentResponsibilityRule",
    "DesignationConfig",
    "EmailOTP",
    "Evidence",
    "HumanReviewAudit",
    "ImageAuthenticityVerification",
    "IndiaDistrict",
    "IndiaState",
    "IndiaSubDistrict",
    "IndiaVillage",
    "Institution",
    "Jurisdiction",
    "JurisdictionBoundary",
    "JurisdictionDistrict",
    "OfficialJurisdictionAssignment",
    "OfficialProfile",
    "RepairVerification",
    "Report",
    "ReportEvent",
    "ReportSupport",
    "SequenceCounter",
    "User",
]
