"""Pydantic schemas for jurisdictions, GeoJSON boundaries, official provisioning, and admin analytics."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

AuthorityType = Literal[
    "municipal_corporation",
    "municipal_council",
    "municipality",
    "nagar_panchayat",
    "gram_panchayat",
    "block_panchayat",
    "district_panchayat",
    "traditional_local_body",
    "municipal_committee",
    "cantonment_board",
    "town_panchayat",
    "development_authority",
    "district_authority",
    "state_authority",
    "institution",
    "ward",
    "zone",
    "other",
]

BoundaryVerificationStatus = Literal[
    "PENDING",
    "VERIFIED",
    "REJECTED",
    "OUTDATED",
    "NEEDS_REVIEW",
]


class JurisdictionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
    lgd_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)] | None = None
    authority_type: AuthorityType
    state_id: uuid.UUID | None = None
    district_id: uuid.UUID | None = None
    state: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    district: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    sub_district: Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)] | None = None
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    ward_or_zone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    source_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    hierarchy_level: Annotated[int, Field(ge=1, le=10)] = 1
    priority: Annotated[int, Field(ge=1, le=1000)] = 100
    color_hex: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^#[0-9A-Fa-f]{6}$")] = "#059669"
    is_active: bool = True


class JurisdictionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)] | None = None
    authority_type: AuthorityType | None = None
    state: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)] | None = None
    district: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)] | None = None
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)] | None = None
    ward_or_zone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    parent_id: uuid.UUID | None = None
    hierarchy_level: Annotated[int, Field(ge=1, le=10)] | None = None
    priority: Annotated[int, Field(ge=1, le=1000)] | None = None
    color_hex: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^#[0-9A-Fa-f]{6}$")] | None = None
    is_active: bool | None = None


class JurisdictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    code: str
    lgd_code: str | None = None
    authority_type: str
    state_id: uuid.UUID | None = None
    district_id: uuid.UUID | None = None
    state: str
    district: str
    sub_district: str | None = None
    city: str
    ward_or_zone: str | None
    parent_id: uuid.UUID | None
    hierarchy_level: int
    priority: int
    color_hex: str
    is_active: bool
    has_active_boundary: bool = False
    boundary_version: int | None = None
    boundary_verification_status: str | None = None
    created_at: datetime
    updated_at: datetime


class BoundaryUploadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    geojson: dict[str, Any]
    source: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    source_crs: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] = "EPSG:4326"
    source_id: uuid.UUID | None = None
    source_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    license_terms: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class BoundaryVerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verification_status: Literal["VERIFIED", "REJECTED", "OUTDATED", "NEEDS_REVIEW"]
    verification_notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class BoundaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    jurisdiction_id: uuid.UUID
    version: int
    geojson: dict[str, Any]
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float
    source: str | None
    source_id: uuid.UUID | None = None
    source_crs: str = "EPSG:4326"
    source_url: str | None = None
    license_terms: str | None = None
    verification_status: str = "PENDING"
    verification_notes: str | None = None
    verified_at: datetime | None = None
    geometry_valid: bool = True
    has_overlap: bool = False
    overlap_details: dict[str, Any] | None = None
    area_sq_km: float | None = None
    perimeter_km: float | None = None
    validation_report: dict[str, Any] | None = None
    is_active: bool
    created_at: datetime


class JurisdictionMapFeatureOut(BaseModel):
    jurisdiction_id: uuid.UUID
    name: str
    code: str
    lgd_code: str | None = None
    authority_type: str
    city: str
    district: str | None = None
    state: str
    color_hex: str
    hierarchy_level: int
    boundary_version: int
    area_sq_km: float | None = None
    source: str | None = None
    verification_status: str = "VERIFIED"
    mapped_complaints_count: int = 0
    geojson: dict[str, Any]
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float


class ProvisionBoundaryConfigIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authority_mode: Literal["existing", "new"]
    authority_type: Literal["municipal", "institution"]
    jurisdiction_id: uuid.UUID | None = None
    new_authority_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)] | None = None
    new_authority_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)] | None = None
    new_authority_lgd_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] | None = None
    new_authority_city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    geojson: dict[str, Any]
    source_method: Literal["MANUAL_MAP", "LGD_GIS_UPLOAD", "COORDINATE_IMPORT"] = "MANUAL_MAP"
    source_filename: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    source_crs: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = "EPSG:4326"


class AdminOfficialCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: Annotated[EmailStr, Field(max_length=255)]
    employee_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)] | None = None
    mobile_number: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    state_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)] | None = None
    district_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)] | None = None
    state_lgd_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    district_lgd_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    authority_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    external_employee_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    auto_generate_ids: bool = True
    designation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    department: Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)] | None = None
    jurisdiction_ids: list[uuid.UUID] = Field(default_factory=list)
    primary_jurisdiction_id: uuid.UUID | None = None
    expected_authority_type: Literal["municipal", "institution"] | None = None
    boundary_config: ProvisionBoundaryConfigIn | None = None
    include_children: bool = False
    temporary_password: Annotated[str, Field(min_length=8, max_length=128)] | None = None


class AssignedJurisdictionSummary(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    lgd_code: str | None = None
    authority_type: str
    city: str
    district: str | None = None
    state: str | None = None
    include_children: bool = False
    area_sq_km: float | None = None
    perimeter_km: float | None = None
    boundary_version: int | None = None
    boundary_source: str | None = None
    boundary_verification_status: str | None = None


class AdminOfficialAccountOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    role: str = "official"
    official_login_id: str | None = None
    employee_id: str | None
    external_employee_id: str | None = None
    mobile_number: str | None = None
    state_code: str | None = None
    district_code: str | None = None
    designation: str | None
    department: str | None
    approval_status: str
    is_active: bool
    must_change_password: bool
    primary_jurisdiction_id: uuid.UUID | None
    institution_id: uuid.UUID | None = None
    assigned_jurisdictions: list[AssignedJurisdictionSummary]
    created_at: datetime


class AdminOfficialCreateOut(BaseModel):
    official: AdminOfficialAccountOut
    temporary_password: str


class AdminOfficialAssignmentsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jurisdiction_ids: list[uuid.UUID] = Field(default_factory=list)
    primary_jurisdiction_id: uuid.UUID | None = None
    expected_authority_type: Literal["municipal", "institution"] | None = None
    boundary_config: ProvisionBoundaryConfigIn | None = None
    include_children: bool = False


class AdminOfficialTransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_jurisdiction_id: uuid.UUID
    to_jurisdiction_id: uuid.UUID
    include_children: bool = False


class AdminOfficialStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class AdminOfficialPasswordResetOut(BaseModel):
    user_id: uuid.UUID
    temporary_password: str
    must_change_password: bool = True


class AdminReportRouteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jurisdiction_id: uuid.UUID
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class AuthorityAnalyticsItem(BaseModel):
    jurisdiction_id: uuid.UUID | None
    jurisdiction_name: str
    code: str | None
    total_reports: int
    open_reports: int
    resolved_reports: int


class AdminAnalyticsOut(BaseModel):
    total_reports: int
    mapped_reports: int
    unmapped_reports: int
    active_jurisdictions: int
    active_officials: int
    by_authority: list[AuthorityAnalyticsItem]


class AdminAuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    action: str
    target_type: str
    target_id: str
    details: dict[str, Any]
    created_at: datetime


class IndiaStateOut(BaseModel):
    id: uuid.UUID
    name: str
    state_type: str
    lgd_code: str | None
    iso_code: str | None
    is_active: bool
    district_count: int = 0
    authority_count: int = 0
    verified_authority_count: int = 0


class IndiaStateUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool


class IndiaDistrictCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state_id: uuid.UUID
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]
    lgd_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    sub_district_or_tehsil: Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)] | None = None
    source_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class IndiaDistrictOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    state_id: uuid.UUID
    name: str
    lgd_code: str | None
    sub_district_or_tehsil: str | None
    source_name: str | None
    is_active: bool


class DataSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_type: str
    url: str
    license_terms: str
    coverage_notes: str | None
    requires_manual_verification: bool
    is_active: bool


class CsvImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv_text: Annotated[str, Field(min_length=5)]
    dry_run: bool = False


class BulkImportResultOut(BaseModel):
    dry_run: bool
    imported: int
    skipped: int
    duplicates: int
    failed: int
    errors: list[dict[str, Any]]
    preview: list[dict[str, Any]]


class PendingBoundaryItemOut(BaseModel):
    id: uuid.UUID
    jurisdiction_id: uuid.UUID
    jurisdiction_name: str
    jurisdiction_code: str
    state: str
    district: str
    version: int
    source: str | None
    source_crs: str
    license_terms: str | None
    verification_status: str
    has_overlap: bool
    overlap_details: dict[str, Any] | None = None
    area_sq_km: float | None = None
    created_at: datetime


class PanIndiaCoverageOut(BaseModel):
    total_states: int
    states_with_verified_boundaries: int
    total_districts: int
    total_authorities: int
    authorities_with_verified_boundaries: int
    authorities_missing_boundaries: int
    pending_boundary_verifications: int
    coverage_percentage: float
    coverage_denominator_note: str
    by_state: list[IndiaStateOut]


class LgdFileSummaryOut(BaseModel):
    filename: str
    detected_dataset_type: str
    column_mapping: dict[str, str]
    total_rows: int
    valid_rows: int
    new_records: int
    existing_records: int
    duplicate_lgd_codes: int
    missing_parent_relationships: int
    invalid_rows: int
    preview: list[dict[str, Any]]


class LgdBatchImportOut(BaseModel):
    dry_run: bool
    total_rows: int
    valid_rows: int
    new_records: int
    existing_records: int
    duplicate_lgd_codes: int
    missing_parent_relationships: int
    invalid_rows: int
    files: list[LgdFileSummaryOut]
    errors: list[dict[str, Any]]


class LgdParquetImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parquet_dir: Annotated[str, Field(min_length=1)]
    dry_run: bool = True
    include_pri: bool = False
    include_tlb: bool = False
    include_ulb_wards: bool = False


class LgdParquetImportOut(BaseModel):
    dry_run: bool
    parquet_dir: str
    new_districts: int
    existing_districts: int
    new_ulbs: int
    existing_ulbs: int
    ulbs_manual_review: int
    new_pri: int
    existing_pri: int
    pri_missing_parent: int
    pri_manual_review: int
    new_tlb: int
    existing_tlb: int
    new_ulb_wards: int
    existing_ulb_wards: int
    ulb_wards_missing_parent: int
    manual_review_samples: list[dict[str, Any]]
