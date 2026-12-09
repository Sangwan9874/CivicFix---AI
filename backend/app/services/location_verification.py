"""Server-side GPS verification, anti-abuse checks, and 2 KM geofence enforcement."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import (
    geofence_max_radius_km,
    gps_max_accuracy_meters,
    gps_max_age_seconds,
    location_token_ttl_seconds,
)
from app.errors import ApiError
from app.models import Report, User
from app.security import ALGORITHM, SECRET_KEY
from app.services.verification import distance_km

logger = logging.getLogger(__name__)

LOCATION_TOKEN_TYPE = "location_verification"
_MAX_CLOCK_SKEW_SECONDS = 30
_IMPOSSIBLE_TRAVEL_WINDOW_SECONDS = 120
_IMPOSSIBLE_TRAVEL_MAX_KM = 50.0


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _validate_coordinates(latitude: float, longitude: float) -> None:
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        raise ApiError(422, "INVALID_COORDINATES", "Latitude and longitude must be finite numbers.")
    if abs(latitude) > 90 or abs(longitude) > 180:
        raise ApiError(
            422,
            "INVALID_COORDINATES",
            "Latitude must be between -90 and 90, and longitude between -180 and 180.",
        )
    if latitude == 0.0 and longitude == 0.0:
        raise ApiError(
            422,
            "INVALID_COORDINATES",
            "Invalid GPS coordinates (0, 0). Please enable GPS and try again.",
        )


def verify_gps_fix(
    db: Session,
    user: User,
    *,
    latitude: float,
    longitude: float,
    accuracy_m: float,
    captured_at: datetime,
    source: str,
) -> dict[str, Any]:
    """Validate a device GPS fix and issue a short-lived signed verification token."""
    _validate_coordinates(latitude, longitude)

    if not math.isfinite(accuracy_m) or accuracy_m <= 0:
        raise ApiError(
            422,
            "SUSPICIOUS_GPS_ACCURACY",
            "Invalid GPS accuracy reading. Please enable device GPS and try again.",
        )

    max_accuracy = gps_max_accuracy_meters()
    if accuracy_m > max_accuracy:
        raise ApiError(
            422,
            "GPS_ACCURACY_TOO_LOW",
            f"Your location accuracy is too low ({round(accuracy_m)} m; max {round(max_accuracy)} m). "
            "Please enable GPS and try again.",
        )

    now = datetime.now(timezone.utc)
    fix_time = _ensure_utc(captured_at)
    age_seconds = (now - fix_time).total_seconds()
    if age_seconds < -_MAX_CLOCK_SKEW_SECONDS:
        raise ApiError(
            422,
            "INVALID_LOCATION_TIMESTAMP",
            "Location timestamp is in the future. Check your device clock and try again.",
        )
    if age_seconds > gps_max_age_seconds():
        raise ApiError(
            422,
            "GPS_LOCATION_STALE",
            "Your GPS reading is too old. Please refresh your location and try again.",
        )

    # Anti-abuse: detect impossible travel jumps across recent submissions by the same user.
    cutoff = now - timedelta(seconds=_IMPOSSIBLE_TRAVEL_WINDOW_SECONDS)
    recent_report = db.scalars(
        select(Report)
        .where(
            Report.user_id == user.id,
            Report.created_at >= cutoff,
            Report.latitude.is_not(None),
            Report.longitude.is_not(None),
        )
        .order_by(Report.created_at.desc())
        .limit(1)
    ).first()

    if recent_report is not None and recent_report.latitude is not None and recent_report.longitude is not None:
        jump_km = distance_km(recent_report.latitude, recent_report.longitude, latitude, longitude)
        if jump_km > _IMPOSSIBLE_TRAVEL_MAX_KM:
            logger.warning(
                "Suspicious location jump for user %s: %.2f km within %ds",
                user.id,
                jump_km,
                _IMPOSSIBLE_TRAVEL_WINDOW_SECONDS,
            )
            raise ApiError(
                422,
                "SUSPICIOUS_LOCATION_JUMP",
                "Location changed too rapidly since your last submission. Please retry GPS verification.",
            )

    ttl = location_token_ttl_seconds()
    expires_at = now + timedelta(seconds=ttl)
    payload = {
        "typ": LOCATION_TOKEN_TYPE,
        "sub": str(user.id),
        "ref_lat": round(latitude, 6),
        "ref_lng": round(longitude, 6),
        "accuracy_m": round(accuracy_m, 2),
        "source": source,
        "captured_at": fix_time.isoformat(),
        "iat": now,
        "exp": expires_at,
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    max_radius = geofence_max_radius_km()

    return {
        "location_verification_token": token,
        "verified_latitude": payload["ref_lat"],
        "verified_longitude": payload["ref_lng"],
        "accuracy_m": payload["accuracy_m"],
        "max_radius_km": max_radius,
        "expires_at": expires_at,
    }


def validate_location_token_and_geofence(
    token: str,
    *,
    user: User,
    target_lat: float | None,
    target_lng: float | None,
) -> dict[str, Any]:
    """Verify a signed location token and enforce the 2 KM geofence server-side."""
    if target_lat is None or target_lng is None:
        raise ApiError(
            422,
            "LOCATION_COORDINATES_REQUIRED",
            "Complaint latitude and longitude are required.",
        )
    _validate_coordinates(target_lat, target_lng)

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", "typ", "ref_lat", "ref_lng"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(
            422,
            "LOCATION_VERIFICATION_EXPIRED",
            "Your GPS location verification has expired. Please re-verify your location.",
        ) from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise ApiError(
            422,
            "INVALID_LOCATION_TOKEN",
            "Invalid location verification token. Please re-verify your GPS location.",
        ) from exc

    if payload.get("typ") != LOCATION_TOKEN_TYPE or payload.get("sub") != str(user.id):
        raise ApiError(
            422,
            "INVALID_LOCATION_TOKEN",
            "Location verification token does not match the authenticated user.",
        )

    ref_lat = float(payload["ref_lat"])
    ref_lng = float(payload["ref_lng"])
    _validate_coordinates(ref_lat, ref_lng)

    dist_km = distance_km(ref_lat, ref_lng, target_lat, target_lng)
    max_radius = geofence_max_radius_km()
    if dist_km > max_radius:
        raise ApiError(
            422,
            "LOCATION_OUTSIDE_GEOFENCE",
            f"Complaint location is {dist_km:.2f} km away, which exceeds the {max_radius:g} km "
            "geofence around your verified GPS location.",
        )

    return {
        "gps_verified": True,
        "ref_latitude": ref_lat,
        "ref_longitude": ref_lng,
        "accuracy_m": payload.get("accuracy_m"),
        "source": payload.get("source"),
        "distance_from_gps_km": round(dist_km, 4),
    }
