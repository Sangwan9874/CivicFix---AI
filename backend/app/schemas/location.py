"""Pydantic schemas for GPS location verification and geofencing."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LocationVerifyRequest(BaseModel):
    """Payload sent by the client to verify a device GPS reading."""

    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: float = Field(description="Reported horizontal accuracy in metres.")
    captured_at: datetime = Field(description="UTC timestamp when the GPS fix was captured.")
    source: Literal["browser_gps", "capacitor_ios", "capacitor_android"] = "browser_gps"


class LocationVerifyResponse(BaseModel):
    """Short-lived signed location verification token and reference coordinates."""

    location_verification_token: str
    verified_latitude: float
    verified_longitude: float
    accuracy_m: float
    max_radius_km: float
    expires_at: datetime
