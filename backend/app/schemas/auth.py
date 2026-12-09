"""Pydantic schemas for authentication, registration, and profile management.

Defines request/response contracts for ``/auth/*`` endpoints, including citizen
and official sign-up, JWT token issuance, home location updates, and password
changes.
"""

# --- Section: Imports & Constrained Types ---
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.schemas.report import Latitude, Longitude

# Leading/trailing spaces are removed first, so "   " counts as empty.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Passwords are never stripped: spaces can be part of a password.
Password = Annotated[str, Field(min_length=8, max_length=128)]
# What an official applicant says about their job (database-schema.md section 3).
Department = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]
JobTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
# The choice on the sign-up and sign-in pages. There is no "admin": admins
# are made only with scripts/set_role.py.
AccountType = Literal["citizen", "official"]


# --- Section: Registration & Login Schemas ---
class RegisterRequest(BaseModel):
    """Request payload for ``POST /auth/register``."""

    name: Name
    email: Annotated[EmailStr, Field(max_length=255)]
    password: Password
    account_type: AccountType = "citizen"
    # Required for an official, not allowed for a citizen: the endpoint checks
    # that, so the error can name the field.
    official_department: Department | None = None
    official_job_title: JobTitle | None = None


class LoginRequest(BaseModel):
    """Request payload for ``POST /auth/login``."""

    # Plain strings: a badly formatted email gets the same 401 as a wrong one.
    email: Annotated[str, Field(max_length=255)]
    password: Annotated[str, Field(max_length=128)]
    # Optional, so scripts and old clients can still sign in without choosing.
    account_type: AccountType | None = None


class OfficialApplicationIn(BaseModel):
    """PUT /auth/me/official-application body: the details, sent again."""

    model_config = ConfigDict(extra="forbid")

    official_department: Department
    official_job_title: JobTitle


class RegisterOtpRequest(BaseModel):
    """Request payload for ``POST /auth/register/request-otp``."""

    name: Name
    email: Annotated[EmailStr, Field(max_length=255)]
    password: Password


class OtpRequestIn(BaseModel):
    """Request payload for ``POST /auth/otp/request``."""

    email: Annotated[EmailStr, Field(max_length=255)]
    purpose: Literal["login", "reset"] = "login"


class OtpVerifyIn(BaseModel):
    """Request payload for OTP verification endpoints."""

    email: Annotated[EmailStr, Field(max_length=255)]
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]


class PasswordResetConfirmIn(BaseModel):
    """Request payload for ``POST /auth/password-reset/confirm``."""

    email: Annotated[EmailStr, Field(max_length=255)]
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]
    new_password: Password


class OtpRequestOut(BaseModel):
    """Response returned after requesting an email OTP."""

    message: str
    cooldown_seconds: int


class GoogleAuthIn(BaseModel):
    """Request payload for ``POST /auth/google``."""

    id_token: Annotated[str, Field(min_length=10, max_length=4096)]


class GoogleConfigOut(BaseModel):
    """Public Google Sign-In configuration for the frontend."""

    enabled: bool
    oauth_enabled: bool = False
    client_id: str | None = None


# --- Section: User & Token Response Schemas ---
class UserOut(BaseModel):
    """A user as returned by the API. There is deliberately no password field."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    role: str
    is_active: bool = True
    must_change_password: bool = False  # citizen, official, or admin; the frontend uses it to choose the pages
    # Only officials are ever pending or rejected. The fields below are the
    # user's own application and the admin's latest decision about it.
    approval_status: str
    official_department: str | None
    official_job_title: str | None
    applied_at: datetime | None
    reviewed_at: datetime | None
    review_note: str | None
    # Only ever returned to the user themself (register, /me, home-location).
    home_latitude: float | None
    home_longitude: float | None
    created_at: datetime


class TokenOut(BaseModel):
    """JWT bearer token response returned on successful login."""

    access_token: str
    token_type: str = "bearer"


# --- Section: Profile Update Schemas ---
class HomeLocationIn(BaseModel):
    """PUT /auth/me/home-location body. Both values are required together."""

    model_config = ConfigDict(extra="forbid")

    latitude: Latitude
    longitude: Longitude


class ProfileUpdate(BaseModel):
    """PATCH /auth/me body. Only the name for now; anything else is a 422."""

    model_config = ConfigDict(extra="forbid")

    name: Name


class PasswordChange(BaseModel):
    """PUT /auth/me/password body. The current password proves it is really them."""

    model_config = ConfigDict(extra="forbid")

    # Not checked for length: a wrong one just gets CURRENT_PASSWORD_INCORRECT.
    current_password: Annotated[str, Field(max_length=128)]
    new_password: Password
