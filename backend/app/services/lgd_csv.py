"""Automatic LGD CSV compatibility, header mapping, detection, and safe transactional import."""

import csv
import io
import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.india_admin import IndiaDistrict, IndiaState
from app.models.jurisdiction import AUTHORITY_TYPES, Jurisdiction
from app.models.user import User
from app.services.admin_jurisdictions import log_admin_action

DATASET_PRIORITY = {
    "states": 1,
    "districts": 2,
    "sub_districts": 3,
    "urban_local_bodies": 4,
    "rural_local_bodies": 5,
    "civicfix_combined": 6,
}

# Canonical field -> known LGD / CSV header variants (after normalization)
HEADER_ALIASES: dict[str, set[str]] = {
    "state_code": {
        "state code", "state_code", "state lgd code", "lgd state code", "st_code",
    },
    "state_name": {
        "state name", "state name in english", "state_name", "state", "state/ut name",
    },
    "state_type": {
        "state or ut", "state/ut", "state_type", "state type",
    },
    "district_code": {
        "district code", "district_code", "district lgd code", "lgd district code", "dt_code",
    },
    "district_name": {
        "district name", "district name in english", "district_name", "district",
    },
    "sub_district_code": {
        "sub-district code", "subdistrict code", "sub district code", "sub_district_code",
        "tehsil code", "sub-district lgd code",
    },
    "sub_district_name": {
        "sub-district name", "subdistrict name", "sub district name", "sub_district",
        "sub district", "tehsil name", "sub-district name in english",
    },
    "local_body_code": {
        "local body code", "localbody code", "local_body_code", "lgd code", "lgd_code",
        "local body lgd code", "ulb code", "gp code", "panchayat code",
    },
    "local_body_name": {
        "local body name", "local body name in english", "localbody name",
        "localbody name in english", "local_body_name", "authority_name",
        "authority name", "ulb name", "panchayat name",
    },
    "local_body_type": {
        "local body type name", "local body type", "localbody type",
        "local_body_type", "authority_type", "authority type",
    },
    "code": {"code", "authority code", "jurisdiction_code"},
    "city": {"city", "city name", "town"},
    "ward_or_zone": {"ward_or_zone", "ward", "zone"},
}

LGD_AUTHORITY_TYPE_MAP: dict[str, str] = {
    "municipal corporation": "municipal_corporation",
    "municipal_corporation": "municipal_corporation",
    "mahanagar palika": "municipal_corporation",
    "municipal council": "municipal_council",
    "municipal_council": "municipal_council",
    "nagar palika": "municipal_council",
    "municipality": "municipality",
    "municipal committee": "municipal_committee",
    "municipal_committee": "municipal_committee",
    "nagar panchayat": "nagar_panchayat",
    "nagar_panchayat": "nagar_panchayat",
    "nagar parishad": "municipal_council",
    "town panchayat": "town_panchayat",
    "town_panchayat": "town_panchayat",
    "cantonment board": "cantonment_board",
    "cantonment_board": "cantonment_board",
    "gram panchayat": "gram_panchayat",
    "gram_panchayat": "gram_panchayat",
    "village panchayat": "gram_panchayat",
    "block panchayat": "other",
    "district panchayat": "other",
    "zilla parishad": "other",
    "panchayat samiti": "other",
    "notified area committee": "other",
    "industrial township": "other",
    "other": "other",
}


def normalize_header(raw: str) -> str:
    cleaned = raw.lstrip("\ufeff").strip().lower()
    cleaned = re.sub(r"[()]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def map_headers(fieldnames: list[str]) -> dict[str, str]:
    """Return mapping of original CSV header -> canonical field name."""
    mapping: dict[str, str] = {}
    for orig in fieldnames:
        if not orig:
            continue
        norm = normalize_header(orig)
        norm_underscore = norm.replace(" ", "_")
        for canonical, aliases in HEADER_ALIASES.items():
            if norm in aliases or norm_underscore in aliases:
                mapping[orig] = canonical
                break
    return mapping


def normalize_authority_type(raw_type: str | None, fallback_dataset: str) -> tuple[str, str | None]:
    original = (raw_type or "").strip()
    if not original:
        if fallback_dataset == "rural_local_bodies":
            return "gram_panchayat", "Gram Panchayat"
        return "other", None
    lowered = re.sub(r"\s+", " ", original.lower())
    if lowered in LGD_AUTHORITY_TYPE_MAP:
        return LGD_AUTHORITY_TYPE_MAP[lowered], original
    if lowered in AUTHORITY_TYPES:
        return lowered, original
    if "corporation" in lowered:
        return "municipal_corporation", original
    if "council" in lowered:
        return "municipal_council", original
    if "municipality" in lowered:
        return "municipality", original
    if "nagar panchayat" in lowered:
        return "nagar_panchayat", original
    if "gram panchayat" in lowered or "village panchayat" in lowered:
        return "gram_panchayat", original
    return "other", original


def detect_dataset_type(canonical_fields: set[str], sample_rows: list[dict[str, str]]) -> str:
    """Detect LGD CSV dataset type from mapped canonical headers and sample values."""
    if {"state_name", "district_name", "local_body_name", "local_body_type", "code"} <= canonical_fields:
        return "civicfix_combined"

    if "local_body_code" in canonical_fields or "local_body_name" in canonical_fields:
        types = " ".join((r.get("local_body_type") or "").lower() for r in sample_rows)
        if any(k in types for k in ("gram", "village", "block", "zilla", "panchayat samiti")):
            return "rural_local_bodies"
        if any(k in types for k in ("municipal", "nagar", "town", "cantonment", "ulb")):
            return "urban_local_bodies"
        return "urban_local_bodies"

    if "sub_district_code" in canonical_fields or "sub_district_name" in canonical_fields:
        return "sub_districts"

    if "district_code" in canonical_fields or "district_name" in canonical_fields:
        return "districts"

    if "state_code" in canonical_fields or "state_name" in canonical_fields:
        return "states"

    return "unknown"


def parse_lgd_csv(csv_text: str) -> tuple[str, dict[str, str], list[dict[str, str]]]:
    """Parse raw CSV text, detect dataset type, and return canonicalized row dicts."""
    stripped = (csv_text or "").lstrip("\ufeff").strip()
    if not stripped:
        return "unknown", {}, []

    reader = csv.DictReader(io.StringIO(stripped))
    if not reader.fieldnames:
        return "unknown", {}, []

    col_map = map_headers(list(reader.fieldnames))
    canonical_rows: list[dict[str, str]] = []
    for raw in reader:
        row: dict[str, str] = {}
        for orig_key, val in raw.items():
            canon = col_map.get(orig_key)
            if canon:
                row[canon] = (val or "").strip()
        canonical_rows.append(row)

    dataset_type = detect_dataset_type(set(col_map.values()), canonical_rows[:25])
    return dataset_type, col_map, canonical_rows


def _resolve_state(
    db: Session, *, state_code: str | None, state_name: str | None
) -> IndiaState | None:
    if state_code:
        st = db.scalar(select(IndiaState).where(IndiaState.lgd_code == state_code.strip()))
        if st is not None:
            return st
    if state_name:
        return db.scalar(
            select(IndiaState).where(func.lower(IndiaState.name) == state_name.strip().lower())
        )
    return None


def _resolve_district(
    db: Session,
    *,
    state: IndiaState | None,
    district_code: str | None,
    district_name: str | None,
) -> IndiaDistrict | None:
    if district_code:
        dist = db.scalar(select(IndiaDistrict).where(IndiaDistrict.lgd_code == district_code.strip()))
        if dist is not None:
            return dist
    if state is not None and district_name:
        return db.scalar(
            select(IndiaDistrict).where(
                IndiaDistrict.state_id == state.id,
                func.lower(IndiaDistrict.name) == district_name.strip().lower(),
            )
        )
    return None


def import_lgd_csv_files(
    db: Session,
    *,
    actor: User,
    files: list[tuple[str, str]],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Import one or more LGD CSV files transactionally in dependency order.

    Matches existing records by LGD code first, preserves existing UUIDs and
    verified boundaries, and never guesses missing parent relationships.
    """
    parsed_files: list[tuple[int, str, str, dict[str, str], list[dict[str, str]]]] = []
    for filename, text in files:
        dtype, col_map, rows = parse_lgd_csv(text)
        parsed_files.append((DATASET_PRIORITY.get(dtype, 99), filename, dtype, col_map, rows))

    parsed_files.sort(key=lambda item: item[0])

    file_summaries: list[dict[str, Any]] = []
    all_errors: list[dict[str, Any]] = []
    totals = {
        "total_rows": 0,
        "valid_rows": 0,
        "new_records": 0,
        "existing_records": 0,
        "duplicate_lgd_codes": 0,
        "missing_parent_relationships": 0,
        "invalid_rows": 0,
    }

    savepoint = db.begin_nested()
    try:
        for _, filename, dtype, col_map, rows in parsed_files:
            seen_lgds: set[str] = set()
            f_stats = {
                "filename": filename,
                "detected_dataset_type": dtype,
                "column_mapping": col_map,
                "total_rows": len(rows),
                "valid_rows": 0,
                "new_records": 0,
                "existing_records": 0,
                "duplicate_lgd_codes": 0,
                "missing_parent_relationships": 0,
                "invalid_rows": 0,
                "preview": [],
            }

            if dtype == "unknown":
                f_stats["invalid_rows"] = len(rows) or 1
                all_errors.append(
                    {
                        "file": filename,
                        "row": 1,
                        "error": "Could not detect LGD dataset type from CSV headers.",
                    }
                )
                totals["total_rows"] += f_stats["total_rows"]
                totals["invalid_rows"] += f_stats["invalid_rows"]
                file_summaries.append(f_stats)
                continue

            for idx, row in enumerate(rows, start=2):
                totals["total_rows"] += 1

                if dtype == "states":
                    s_name = row.get("state_name", "")
                    s_code = row.get("state_code") or None
                    if not s_name or not s_code:
                        f_stats["invalid_rows"] += 1
                        totals["invalid_rows"] += 1
                        all_errors.append({"file": filename, "row": idx, "error": "Missing state_name or state_code."})
                        continue
                    if s_code in seen_lgds:
                        f_stats["duplicate_lgd_codes"] += 1
                        totals["duplicate_lgd_codes"] += 1
                        all_errors.append({"file": filename, "row": idx, "lgd_code": s_code, "error": "Duplicate LGD code in file."})
                        continue
                    seen_lgds.add(s_code)

                    existing = _resolve_state(db, state_code=s_code, state_name=s_name)
                    if existing is not None:
                        existing.name = s_name
                        existing.lgd_code = existing.lgd_code or s_code
                        f_stats["existing_records"] += 1
                        totals["existing_records"] += 1
                    else:
                        raw_type = (row.get("state_type") or "").lower()
                        st_type = "union_territory" if "ut" in raw_type or "union" in raw_type else "state"
                        db.add(
                            IndiaState(
                                name=s_name,
                                state_type=st_type,
                                lgd_code=s_code,
                                source_name="LGD CSV Import",
                                is_active=True,
                            )
                        )
                        db.flush()
                        f_stats["new_records"] += 1
                        totals["new_records"] += 1
                    f_stats["valid_rows"] += 1
                    totals["valid_rows"] += 1

                elif dtype == "districts":
                    d_name = row.get("district_name", "")
                    d_code = row.get("district_code") or None
                    st = _resolve_state(db, state_code=row.get("state_code"), state_name=row.get("state_name"))
                    if not d_name:
                        f_stats["invalid_rows"] += 1
                        totals["invalid_rows"] += 1
                        all_errors.append({"file": filename, "row": idx, "error": "Missing district_name."})
                        continue
                    if st is None:
                        f_stats["missing_parent_relationships"] += 1
                        totals["missing_parent_relationships"] += 1
                        all_errors.append({"file": filename, "row": idx, "lgd_code": d_code, "error": "Parent State/UT not found."})
                        continue
                    if d_code and d_code in seen_lgds:
                        f_stats["duplicate_lgd_codes"] += 1
                        totals["duplicate_lgd_codes"] += 1
                        all_errors.append({"file": filename, "row": idx, "lgd_code": d_code, "error": "Duplicate district LGD code in file."})
                        continue
                    if d_code:
                        seen_lgds.add(d_code)

                    existing = _resolve_district(db, state=st, district_code=d_code, district_name=d_name)
                    if existing is not None:
                        existing.name = d_name
                        if d_code and not existing.lgd_code:
                            existing.lgd_code = d_code
                        f_stats["existing_records"] += 1
                        totals["existing_records"] += 1
                    else:
                        db.add(
                            IndiaDistrict(
                                state_id=st.id,
                                name=d_name,
                                lgd_code=d_code,
                                source_name="LGD CSV Import",
                                is_active=True,
                            )
                        )
                        db.flush()
                        f_stats["new_records"] += 1
                        totals["new_records"] += 1
                    f_stats["valid_rows"] += 1
                    totals["valid_rows"] += 1

                elif dtype == "sub_districts":
                    sd_name = row.get("sub_district_name", "")
                    sd_code = row.get("sub_district_code") or None
                    st = _resolve_state(db, state_code=row.get("state_code"), state_name=row.get("state_name"))
                    dist = _resolve_district(
                        db, state=st, district_code=row.get("district_code"), district_name=row.get("district_name")
                    )
                    if not sd_name:
                        f_stats["invalid_rows"] += 1
                        totals["invalid_rows"] += 1
                        all_errors.append({"file": filename, "row": idx, "error": "Missing sub_district_name."})
                        continue
                    if dist is None:
                        f_stats["missing_parent_relationships"] += 1
                        totals["missing_parent_relationships"] += 1
                        all_errors.append({"file": filename, "row": idx, "lgd_code": sd_code, "error": "Parent District not found."})
                        continue
                    if sd_code and sd_code in seen_lgds:
                        f_stats["duplicate_lgd_codes"] += 1
                        totals["duplicate_lgd_codes"] += 1
                        all_errors.append({"file": filename, "row": idx, "lgd_code": sd_code, "error": "Duplicate sub-district LGD code."})
                        continue
                    if sd_code:
                        seen_lgds.add(sd_code)

                    if not dist.sub_district_or_tehsil:
                        dist.sub_district_or_tehsil = sd_name
                    else:
                        existing_vals = {v.strip().lower() for v in dist.sub_district_or_tehsil.split(",")}
                        if sd_name.lower() not in existing_vals and len(dist.sub_district_or_tehsil) + len(sd_name) + 2 <= 150:
                            dist.sub_district_or_tehsil = f"{dist.sub_district_or_tehsil}, {sd_name}"
                    f_stats["existing_records"] += 1
                    totals["existing_records"] += 1
                    f_stats["valid_rows"] += 1
                    totals["valid_rows"] += 1

                else:
                    # urban_local_bodies | rural_local_bodies | civicfix_combined
                    lb_name = row.get("local_body_name", "")
                    lb_code = row.get("local_body_code") or None
                    auth_code = row.get("code") or (f"LGD-{lb_code}" if lb_code else "")
                    if not lb_name or not auth_code:
                        f_stats["invalid_rows"] += 1
                        totals["invalid_rows"] += 1
                        all_errors.append({"file": filename, "row": idx, "error": "Missing local_body_name or local_body_code/code."})
                        continue
                    if lb_code and lb_code in seen_lgds:
                        f_stats["duplicate_lgd_codes"] += 1
                        totals["duplicate_lgd_codes"] += 1
                        all_errors.append({"file": filename, "row": idx, "lgd_code": lb_code, "error": "Duplicate local body LGD code in file."})
                        continue
                    if lb_code:
                        seen_lgds.add(lb_code)

                    st = _resolve_state(db, state_code=row.get("state_code"), state_name=row.get("state_name"))
                    dist = _resolve_district(
                        db, state=st, district_code=row.get("district_code"), district_name=row.get("district_name")
                    )
                    if st is None or dist is None:
                        f_stats["missing_parent_relationships"] += 1
                        totals["missing_parent_relationships"] += 1
                        all_errors.append(
                            {
                                "file": filename,
                                "row": idx,
                                "lgd_code": lb_code,
                                "error": "Parent State or District not found (never guessed).",
                            }
                        )
                        continue

                    norm_type, orig_type = normalize_authority_type(row.get("local_body_type"), dtype)
                    existing = None
                    if lb_code:
                        existing = db.scalar(select(Jurisdiction).where(Jurisdiction.lgd_code == lb_code))
                    if existing is None:
                        existing = db.scalar(
                            select(Jurisdiction).where(func.lower(Jurisdiction.code) == auth_code.lower())
                        )

                    if existing is not None:
                        # Safe upsert: preserve existing UUID, complaints, and verified boundaries
                        existing.name = lb_name
                        existing.authority_type = norm_type
                        existing.state_id = st.id
                        existing.district_id = dist.id
                        existing.state = st.name
                        existing.district = dist.name
                        if lb_code and not existing.lgd_code:
                            existing.lgd_code = lb_code
                        f_stats["existing_records"] += 1
                        totals["existing_records"] += 1
                    else:
                        db.add(
                            Jurisdiction(
                                name=lb_name,
                                code=auth_code,
                                lgd_code=lb_code,
                                authority_type=norm_type,
                                state_id=st.id,
                                district_id=dist.id,
                                state=st.name,
                                district=dist.name,
                                sub_district=row.get("sub_district_name") or None,
                                city=row.get("city") or dist.name,
                                ward_or_zone=row.get("ward_or_zone") or orig_type,
                                is_active=True,
                            )
                        )
                        db.flush()
                        f_stats["new_records"] += 1
                        totals["new_records"] += 1

                    f_stats["valid_rows"] += 1
                    totals["valid_rows"] += 1

                if len(f_stats["preview"]) < 15:
                    f_stats["preview"].append(row)

            file_summaries.append(f_stats)

        if dry_run:
            savepoint.rollback()
        else:
            log_admin_action(
                db,
                actor=actor,
                action="lgd_csv_batch_imported",
                target_type="jurisdiction",
                target_id="lgd_batch",
                details={
                    "files": [f["filename"] for f in file_summaries],
                    **totals,
                },
            )
            db.commit()
    except Exception:
        savepoint.rollback()
        raise

    return {
        "dry_run": dry_run,
        **totals,
        "files": file_summaries,
        "errors": all_errors,
    }
