"""Google OAuth 2.0 / OIDC authorization code flow and ID token verification."""

import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt

from app.config import google_client_id, google_client_secret, google_redirect_uri
from app.errors import ApiError
from app.security import ALGORITHM, SECRET_KEY

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
VALID_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
OAUTH_STATE_PURPOSE = "google_oauth_state"
OAUTH_STATE_TTL_MINUTES = 10


@dataclass(frozen=True)
class GoogleIdentity:
    """Verified identity claims extracted from a Google ID token."""

    sub: str
    email: str
    name: str


def is_google_oauth_configured() -> bool:
    """Return True when Client ID, Client Secret, and Redirect URI are all set."""
    return bool(google_client_id() and google_client_secret() and google_redirect_uri())


def create_google_oauth_state() -> str:
    """Mint a short-lived signed state token to protect the OAuth callback against CSRF."""
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": OAUTH_STATE_PURPOSE,
        "nonce": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + timedelta(minutes=OAUTH_STATE_TTL_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_google_oauth_state(state: str | None) -> None:
    """Validate the signed OAuth state parameter returned by Google."""
    if not state or not state.strip():
        raise ApiError(400, "GOOGLE_STATE_INVALID", "Missing Google OAuth state parameter.")
    try:
        payload = jwt.decode(state.strip(), SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ApiError(
            400,
            "GOOGLE_STATE_INVALID",
            "Google sign-in session expired or is invalid. Please try again.",
        ) from exc
    if payload.get("purpose") != OAUTH_STATE_PURPOSE:
        raise ApiError(400, "GOOGLE_STATE_INVALID", "Invalid Google OAuth state parameter.")


def build_google_authorize_url(state: str) -> str:
    """Build the Google OAuth 2.0 / OIDC authorization endpoint URL."""
    client_id = google_client_id()
    redirect_uri = google_redirect_uri()
    if not client_id or not google_client_secret() or not redirect_uri:
        raise ApiError(
            503,
            "GOOGLE_AUTH_NOT_CONFIGURED",
            "Google Sign-In is not configured on this server.",
        )
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return f"{GOOGLE_AUTH_URL}?{params}"


def exchange_google_code_for_id_token(code: str) -> str:
    """Exchange a Google authorization code for an ID token."""
    client_id = google_client_id()
    client_secret = google_client_secret()
    redirect_uri = google_redirect_uri()
    if not client_id or not client_secret or not redirect_uri:
        raise ApiError(
            503,
            "GOOGLE_AUTH_NOT_CONFIGURED",
            "Google Sign-In is not configured on this server.",
        )

    cleaned_code = (code or "").strip()
    if not cleaned_code:
        raise ApiError(400, "GOOGLE_CODE_MISSING", "Missing authorization code from Google.")

    try:
        response = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": cleaned_code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(
            503,
            "GOOGLE_VERIFY_UNAVAILABLE",
            "Could not reach Google to complete sign-in. Please try again.",
        ) from exc

    if response.status_code != 200:
        raise ApiError(
            401,
            "GOOGLE_CODE_EXCHANGE_FAILED",
            "Google sign-in could not be completed. Please try again.",
        )

    id_token = (response.json().get("id_token") or "").strip()
    if not id_token:
        raise ApiError(
            401,
            "GOOGLE_TOKEN_MISSING",
            "Google did not return an ID token.",
        )
    return id_token


def verify_google_id_token(id_token: str) -> GoogleIdentity:
    """Verify a Google ID token's signature, issuer, audience, and expiration."""
    expected_client_id = google_client_id()
    if not expected_client_id:
        raise ApiError(
            503,
            "GOOGLE_AUTH_NOT_CONFIGURED",
            "Google Sign-In is not configured on this server.",
        )

    token = (id_token or "").strip()
    if not token:
        raise ApiError(400, "GOOGLE_TOKEN_MISSING", "Google credential token is required.")

    try:
        response = httpx.get(
            GOOGLE_TOKENINFO_URL,
            params={"id_token": token},
            timeout=8.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(
            503,
            "GOOGLE_VERIFY_UNAVAILABLE",
            "Could not reach Google to verify your sign-in. Please try again.",
        ) from exc

    if response.status_code != 200:
        raise ApiError(
            401,
            "GOOGLE_TOKEN_INVALID",
            "Google sign-in could not be verified. Please try again.",
        )

    data = response.json()
    aud = data.get("aud")
    iss = data.get("iss")
    sub = (data.get("sub") or "").strip()
    email = (data.get("email") or "").strip().lower()
    email_verified = data.get("email_verified") in (True, "true", "True")

    try:
        exp = int(data.get("exp") or 0)
    except (TypeError, ValueError):
        exp = 0

    if aud != expected_client_id or iss not in VALID_GOOGLE_ISSUERS or not sub or not email:
        raise ApiError(
            401,
            "GOOGLE_TOKEN_INVALID",
            "Google sign-in could not be verified for this application.",
        )

    if exp <= int(time.time()):
        raise ApiError(
            401,
            "GOOGLE_TOKEN_EXPIRED",
            "Google sign-in token has expired. Please try again.",
        )

    if not email_verified:
        raise ApiError(
            403,
            "GOOGLE_EMAIL_UNVERIFIED",
            "Your Google account email must be verified before signing in.",
        )

    raw_name = (data.get("name") or email.split("@")[0] or "Citizen").strip()
    return GoogleIdentity(sub=sub, email=email, name=raw_name[:100])
