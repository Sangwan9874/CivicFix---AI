"""FastAPI dependency providers for database sessions and role-based auth.

Supplies per-request SQLAlchemy sessions and layered user-authentication
dependencies (any user, approved citizen/official, admin, and human reviewer)
used across all API routers in CivicFix AI.
"""

# --- Section: Imports ---
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.errors import ApiError
from app.models import User
from app.security import decode_access_token


# --- Section: Database Dependency ---
def get_db() -> Iterator[Session]:
    """Give each request its own database session, closed when the request ends.

    Tests replace this with a session that is rolled back afterwards.

    Yields:
        Active SQLAlchemy ``Session`` bound to the configured database engine.
    """
    with SessionLocal() as session:
        yield session


# --- Section: Authentication & Authorization Dependencies ---
# Reads "Authorization: Bearer <token>". auto_error=False lets us return our
# own error format instead of FastAPI's default response.
bearer_scheme = HTTPBearer(auto_error=False)


def get_any_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve whoever the bearer token belongs to, regardless of role or approval.

    Only for the few endpoints every account may use (api-contract.md section 3,
    "Who can use which endpoints"). Everything else uses ``get_current_user``.

    Args:
        credentials: Extracted HTTP Bearer authorization credentials.
        db: Per-request database session.

    Returns:
        Authenticated ``User`` ORM instance.

    Raises:
        ApiError: 401 ``NOT_AUTHENTICATED`` if no bearer token is present, or
            401 ``INVALID_TOKEN`` if the token is invalid or the user is missing.
    """
    if credentials is None:
        raise ApiError(401, "NOT_AUTHENTICATED", "A bearer token is required.")

    user = db.get(User, decode_access_token(credentials.credentials))
    if user is None:
        # The token was valid, but its user no longer exists.
        raise ApiError(401, "INVALID_TOKEN", "The token is invalid or has expired.")
    if not user.is_active:
        raise ApiError(
            403,
            "ACCOUNT_DEACTIVATED",
            "This account has been deactivated by an administrator.",
        )
    return user


def get_current_user(user: Annotated[User, Depends(get_any_user)]) -> User:
    """Require an approved citizen or approved official account.

    Checked on every request so approving or rejecting an official takes effect
    at once, even for tokens issued earlier.

    Args:
        user: Authenticated user from ``get_any_user``.

    Returns:
        Approved non-admin ``User`` ORM instance.

    Raises:
        ApiError: 403 ``ADMIN_ACCOUNT`` if the user is an admin, or 403
            ``ACCOUNT_NOT_APPROVED`` if the account is not yet approved.
    """
    if user.role == "admin":
        raise ApiError(403, "ADMIN_ACCOUNT", "Admin accounts can only use the admin pages.")
    if user.approval_status != "approved":
        raise ApiError(
            403, "ACCOUNT_NOT_APPROVED", "This official account has not been approved by an admin."
        )
    if user.must_change_password:
        raise ApiError(
            403,
            "PASSWORD_CHANGE_REQUIRED",
            "Please change your temporary password before continuing.",
        )
    return user


def get_admin_user(user: Annotated[User, Depends(get_any_user)]) -> User:
    """Require an administrator account for admin endpoints.

    Args:
        user: Authenticated user from ``get_any_user``.

    Returns:
        Authenticated ``User`` with ``role == 'admin'``.

    Raises:
        ApiError: 403 ``ADMIN_ONLY`` if the user is not an admin.
    """
    if user.role != "admin":
        raise ApiError(403, "ADMIN_ONLY", "Only admins can do this.")
    return user


def get_reviewer_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Require an approved official authorized to perform human authenticity review.

    Args:
        user: Approved user from ``get_current_user``.

    Returns:
        Approved ``User`` with ``role == 'official'``.

    Raises:
        ApiError: 403 ``REVIEWER_ONLY`` if the user is not an official.
    """
    if user.role != "official":
        raise ApiError(403, "REVIEWER_ONLY", "Only authorized officials can access human review.")
    return user


# --- Section: Annotated Dependency Aliases ---
AnyUser = Annotated[User, Depends(get_any_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(get_admin_user)]
ReviewerUser = Annotated[User, Depends(get_reviewer_user)]
DbSession = Annotated[Session, Depends(get_db)]
