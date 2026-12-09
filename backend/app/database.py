"""PostgreSQL database engine and session factory for CivicFix AI.

Configures the SQLAlchemy engine using credentials from ``app.config`` and
provides ``SessionLocal`` for per-request database sessions plus a startup
connectivity check helper.
"""

# --- Section: Imports ---
import os

from sqlalchemy import URL, create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import require_env

# --- Section: Engine & Session Configuration ---
_raw_database_url = (os.getenv("DATABASE_URL") or "").strip()
if _raw_database_url:
    if _raw_database_url.startswith("postgres://"):
        _raw_database_url = "postgresql+psycopg://" + _raw_database_url[len("postgres://") :]
    elif _raw_database_url.startswith("postgresql://"):
        _raw_database_url = "postgresql+psycopg://" + _raw_database_url[len("postgresql://") :]
    DATABASE_URL = _raw_database_url
else:
    DATABASE_URL = URL.create(
        drivername="postgresql+psycopg",
        username=require_env("DB_USER"),
        password=require_env("DB_PASSWORD"),
        host=require_env("DB_HOST"),
        port=int(require_env("DB_PORT")),
        database=require_env("DB_NAME"),
    )

engine = create_engine(DATABASE_URL)

# Creates one Session per request (see app/dependencies.py).
SessionLocal = sessionmaker(bind=engine)


# --- Section: Health Helpers ---
def check_database_connection() -> str:
    """Run a simple query to prove the database is reachable.

    Returns:
        Human-readable summary containing the active database name and version.
    """
    with engine.connect() as connection:
        row = connection.execute(text("SELECT current_database(), version()")).one()
    return f"Connected to '{row[0]}' | {row[1]}"
