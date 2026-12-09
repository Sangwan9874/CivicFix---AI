"""Idempotent initial admin account provisioning from environment variables."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import admin_seed_email, admin_seed_name, admin_seed_password
from app.models.user import User
from app.security import hash_password

logger = logging.getLogger(__name__)


def ensure_initial_admin(db: Session) -> User | None:
    """Create the initial admin account from ADMIN_EMAIL / ADMIN_PASSWORD if absent.

    Idempotent: if an account with ``ADMIN_EMAIL`` already exists, no duplicate is
    created and existing roles/passwords are not overwritten.
    """
    email = admin_seed_email()
    password = admin_seed_password()
    if not email or not password:
        return None

    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        if existing.role != "admin":
            logger.warning(
                "ADMIN_EMAIL (%s) already belongs to a non-admin user; skipping admin provisioning.",
                email,
            )
            return None
        return existing

    admin = User(
        name=admin_seed_name(),
        email=email,
        password_hash=hash_password(password),
        role="admin",
        approval_status="approved",
        email_verified=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    logger.info("Provisioned initial admin account for %s.", email)
    return admin
