"""Atomic Official Login ID / Employee ID generation and designation configuration."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.official_profile import DesignationConfig, SequenceCounter

DEFAULT_DESIGNATIONS: tuple[tuple[str, str, int], ...] = (
    ("Municipal Commissioner", "Executive head of a Municipal Corporation", 10),
    ("Municipal Officer", "Designated municipal executive / engineering officer", 20),
)

KNOWN_DISTRICT_CODES: dict[str, str] = {
    "s.a.s nagar": "SAS",
    "sas nagar": "SAS",
    "sahibzada ajit singh nagar": "SAS",
    "mohali": "SAS",
    "patiala": "PAT",
    "chandigarh": "CHD",
    "gurugram": "GGM",
    "gurgaon": "GGM",
    "jaipur": "JAI",
}


def ensure_default_designations(db: Session) -> list[DesignationConfig]:
    """Seed controlled designations if none exist yet."""
    existing = list(
        db.scalars(select(DesignationConfig).order_by(DesignationConfig.sort_order.asc())).all()
    )
    if existing:
        return existing
    for name, desc, order in DEFAULT_DESIGNATIONS:
        db.add(DesignationConfig(name=name, description=desc, is_active=True, sort_order=order))
    db.flush()
    return list(
        db.scalars(select(DesignationConfig).order_by(DesignationConfig.sort_order.asc())).all()
    )


def _slug_part(val: str, fallback: str = "mun") -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "", (val or "").strip().lower())
    return cleaned or fallback


def derive_district_code(district_name: str | None, short_code: str | None = None) -> str:
    """Resolve 3-letter district code from explicit short_code, known table, or name."""
    if short_code and short_code.strip():
        return re.sub(r"[^A-Z0-9]", "", short_code.strip().upper())[:6]
    key = (district_name or "").strip().lower()
    if key in KNOWN_DISTRICT_CODES:
        return KNOWN_DISTRICT_CODES[key]
    letters = re.sub(r"[^A-Za-z0-9]", "", district_name or "").upper()
    return (letters[:3] or "GEN")


def derive_authority_slug(name_or_code: str) -> str:
    """Derive short authority slug (e.g. 'mohali', 'banur', 'rajpura', 'chandigarh')."""
    lowered = (name_or_code or "").lower()
    for token in ("mohali", "banur", "rajpura", "chandigarh", "chitkara"):
        if token in lowered:
            return token
    cleaned = re.sub(r"\b(municipal|corporation|council|committee|nagar|panchayat|demo|sas)\b", "", lowered)
    slug = _slug_part(cleaned, "")
    return slug[:16] if slug else _slug_part(lowered, "auth")[:16]


def _format_ids(state_code: str, district_code: str, authority_code: str, login_seq: int, emp_seq: int) -> tuple[str, str]:
    sc = _slug_part(state_code, "in")
    dc = _slug_part(district_code, "gen")
    ac = _slug_part(authority_code, "auth")
    if sc == "ch" and ac == "chandigarh":
        login_id = f"official.{sc}.{ac}.{login_seq:03d}"
    else:
        login_id = f"official.{sc}.{dc}.{ac}.{login_seq:03d}"
    emp_id = f"{sc.upper()}-{dc.upper()}-EMP-{emp_seq:04d}"
    return login_id, emp_id


def preview_official_ids(
    db: Session,
    *,
    state_code: str,
    district_code: str,
    authority_code: str,
) -> dict[str, Any]:
    """Read-only preview of the next Official Login ID and Employee ID."""
    sc = _slug_part(state_code, "in")
    dc = _slug_part(district_code, "gen")
    ac = _slug_part(authority_code, "auth")
    login_scope = f"login:{sc}.{ac}" if (sc == "ch" and ac == "chandigarh") else f"login:{sc}.{dc}.{ac}"
    emp_scope = f"emp:{sc.upper()}-{dc.upper()}"

    login_counter = db.get(SequenceCounter, login_scope)
    emp_counter = db.get(SequenceCounter, emp_scope)
    login_seq = login_counter.next_value if login_counter else 1
    emp_seq = emp_counter.next_value if emp_counter else 1
    login_id, emp_id = _format_ids(sc, dc, ac, login_seq, emp_seq)
    return {
        "official_login_id": login_id,
        "employee_id": emp_id,
        "login_sequence": login_seq,
        "employee_sequence": emp_seq,
    }


def allocate_official_ids(
    db: Session,
    *,
    state_code: str,
    district_code: str,
    authority_code: str,
) -> tuple[str, str]:
    """Atomically allocate unique, non-reusable Official Login ID and Employee ID."""
    sc = _slug_part(state_code, "in")
    dc = _slug_part(district_code, "gen")
    ac = _slug_part(authority_code, "auth")
    login_scope = f"login:{sc}.{ac}" if (sc == "ch" and ac == "chandigarh") else f"login:{sc}.{dc}.{ac}"
    emp_scope = f"emp:{sc.upper()}-{dc.upper()}"

    def _next_val(scope: str) -> int:
        row = db.scalar(
            select(SequenceCounter).where(SequenceCounter.scope_key == scope).with_for_update()
        )
        if row is None:
            row = SequenceCounter(scope_key=scope, next_value=2)
            db.add(row)
            db.flush()
            return 1
        val = row.next_value
        row.next_value = val + 1
        db.flush()
        return val

    login_seq = _next_val(login_scope)
    emp_seq = _next_val(emp_scope)
    return _format_ids(sc, dc, ac, login_seq, emp_seq)
