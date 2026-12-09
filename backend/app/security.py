"""Password hashing and JWT access token utilities for CivicFix AI.

Provides Argon2 password hashing/verification (with timing-attack mitigation)
and HS256 JWT creation/decoding used by authentication routes and dependencies.
"""

# --- Section: Imports ---
import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.config import require_env
from app.errors import ApiError

# --- Section: Constants & Key Validation ---
# Signs login tokens. Anyone who knows it can create valid tokens, so it lives
# only in backend/.env and must be long and random.
SECRET_KEY = require_env("SECRET_KEY")
if len(SECRET_KEY) < 32 or SECRET_KEY.startswith("change_me"):
    raise RuntimeError("SECRET_KEY must be a random value of at least 32 characters.")

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
ALGORITHM = "HS256"

# Argon2, the algorithm FastAPI's documentation recommends.
password_hasher = PasswordHash.recommended()

# Checked when a login email doesn't exist, so a wrong email takes as long as
# a wrong password. Otherwise response times would reveal which emails exist.
_DUMMY_HASH = password_hasher.hash("dummy-password-for-timing")


# --- Section: Password Hashing ---
def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2.

    Args:
        password: Raw plaintext password provided by the user.

    Returns:
        Encoded Argon2 password hash string.
    """
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against a stored Argon2 hash.

    Runs a dummy hash verification when ``password_hash`` is ``None`` so
    missing-account logins take constant time.

    Args:
        password: Raw plaintext password attempt.
        password_hash: Stored Argon2 hash, or ``None`` if account has no hash.

    Returns:
        ``True`` if the password matches ``password_hash``, otherwise ``False``.
    """
    if password_hash is None:
        password_hasher.verify(password, _DUMMY_HASH)
        return False
    return password_hasher.verify(password, password_hash)


# --- Section: JWT Access Tokens ---
def create_access_token(user_id: uuid.UUID, expires_in: timedelta | None = None) -> str:
    """Create a signed HS256 JWT access token for a user.

    Args:
        user_id: UUID of the authenticated user placed in the ``sub`` claim.
        expires_in: Optional custom lifetime; defaults to
            ``ACCESS_TOKEN_EXPIRE_MINUTES``.

    Returns:
        Encoded JWT string.
    """
    now = datetime.now(timezone.utc)
    expires_in = expires_in or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "iat": now, "exp": now + expires_in}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> uuid.UUID:
    """Decode and validate a JWT access token and extract the user UUID.

    ``jwt.decode`` verifies the HS256 signature and required ``exp``/``sub`` claims.

    Args:
        token: Raw bearer token string.

    Returns:
        Parsed ``uuid.UUID`` from the token's ``sub`` claim.

    Raises:
        ApiError: With status 401 and code ``INVALID_TOKEN`` if decoding fails
            or the subject is not a valid UUID.
    """
    try:
        payload = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
        return uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise ApiError(401, "INVALID_TOKEN", "The token is invalid or has expired.")
