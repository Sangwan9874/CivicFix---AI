"""Inspection, validation, and transactional import of LGD Parquet datasets."""

from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.admin_audit_log import AdminAuditLog
from app.models.india_admin import DataSource, IndiaDistrict, IndiaState
from app.models.jurisdiction import Jurisdiction
from app.models.user import User
from app.services.india_seed import ensure_india_reference_data

EXPECTED_DATASETS = (
    "district_panchayats",
    "gp_mapping",
    "pri_local_bodies",
    "pri_local_body_wards",
    "statewise_ulbs_coverage",
    "tlb_villages",
    "traditional_local_bodies",
    "urban_local_bodies",
    "urban_local_body_wards",
)

ULB_TYPE_CODE_MAP: dict[str, str] = {
    "4": "municipal_corporation",
    "5": "municipal_council",
    "6": "municipal_council",
    "7": "nagar_panchayat",
    "21": "municipal_council",
    "24": "municipal_council",
    "25": "nagar_panchayat",
}

PRI_TYPE_CODE_MAP: dict[str, tuple[str, int]] = {
    "1": ("other", 1),
    "2": ("other", 2),
    "3": ("gram_panchayat", 3),
}

TLB_LEVEL_MAP: dict[str, int] = {
    "District": 1,
    "Intermediate": 2,
    "Village": 3,
}

GEOMETRY_KEYWORDS = ("geom", "wkt", "wkb", "poly", "lat", "lon", "coord", "shape", "geojson")


def _clean_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def _norm_state_code(val: Any) -> str:
    s = _clean_str(val)
    if not s:
        return ""
    return s.zfill(2) if s.isdigit() else s.upper()


def discover_parquet_files(parquet_dir: str | Path) -> dict[str, Path]:
    """Locate LGD Parquet files in a directory by canonical dataset prefix."""
    root = Path(parquet_dir)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Parquet directory not found: {parquet_dir}")
    found: dict[str, Path] = {}
    for p in sorted(root.glob("*.parquet")):
        stem = p.name.split(".")[0]
        if stem in EXPECTED_DATASETS and stem not in found:
            found[stem] = p
    return found


def inspect_and_validate_lgd_parquet_dir(parquet_dir: str | Path) -> dict[str, Any]:
    """Inspect schemas, counts, duplicates, parent links, state coverage, and geometry presence."""
    files = discover_parquet_files(parquet_dir)
    if not files:
        raise ValueError(f"No recognized LGD Parquet files found in {parquet_dir}")

    file_reports: list[dict[str, Any]] = []
    dfs: dict[str, pd.DataFrame] = {}
    has_any_geometry = False

    for name in EXPECTED_DATASETS:
        if name not in files:
            continue
        path = files[name]
        pf = pq.ParquetFile(path)
        df = pd.read_parquet(path)
        dfs[name] = df
        geom_cols = [c for c in df.columns if any(k in c.lower() for k in GEOMETRY_KEYWORDS)]
        if geom_cols:
            has_any_geometry = True
        col_info = [
            {
                "name": col,
                "dtype": str(df[col].dtype),
                "nulls": int(df[col].isna().sum()),
                "nunique": int(df[col].nunique(dropna=True)),
            }
            for col in df.columns
        ]
        file_reports.append(
            {
                "dataset": name,
                "filename": path.name,
                "rows": int(pf.metadata.num_rows),
                "columns_count": len(df.columns),
                "columns": col_info,
                "geometry_columns": geom_cols,
            }
        )

    # Compute ULB validation
    ulb_summary: dict[str, Any] = {}
    if "urban_local_bodies" in dfs:
        ulb = dfs["urban_local_bodies"]
        ulb_codes = set(ulb["local_body_code"].astype(str).str.strip())
        missing_cov = 0
        multi_dist_ulbs = 0
        if "statewise_ulbs_coverage" in dfs:
            cov = dfs["statewise_ulbs_coverage"]
            cov_codes = set(cov["local_body_code"].astype(str).str.strip())
            missing_cov = len(ulb_codes - cov_codes)
            dist_counts = cov.groupby("local_body_code")["district_code"].nunique()
            multi_dist_ulbs = int((dist_counts.reindex(list(ulb_codes)).fillna(0) > 1).sum())
        ulb_summary = {
            "total_rows": len(ulb),
            "unique_codes": int(ulb["local_body_code"].nunique()),
            "duplicate_codes": int(ulb["local_body_code"].duplicated().sum()),
            "states_covered": int(ulb["state_code"].nunique()),
            "missing_district_coverage": missing_cov,
            "multi_district_ambiguous": multi_dist_ulbs,
            "safe_to_import": len(ulb) - int(ulb["local_body_code"].duplicated().sum()) - missing_cov - multi_dist_ulbs,
        }

    # Compute PRI validation
    pri_summary: dict[str, Any] = {}
    if "pri_local_bodies" in dfs:
        pri = dfs["pri_local_bodies"]
        pri_codes = set(pri["local_body_code"].astype(str).str.strip())
        parents = pri["parent_local_body_code"].fillna("").astype(str).str.strip()
        non_zero_parents = parents[(parents != "") & (parents != "0")]
        missing_parents = int((~non_zero_parents.isin(pri_codes)).sum())
        pri_summary = {
            "total_rows": len(pri),
            "unique_codes": int(pri["local_body_code"].nunique()),
            "duplicate_codes": int(pri["local_body_code"].duplicated().sum()),
            "states_covered": int(pri["state_code"].nunique()),
            "missing_parent_relationships": missing_parents,
            "safe_to_import": len(pri) - int(pri["local_body_code"].duplicated().sum()) - missing_parents,
        }

    # Compute TLB validation
    tlb_summary: dict[str, Any] = {}
    if "traditional_local_bodies" in dfs:
        tlb = dfs["traditional_local_bodies"]
        tlb_summary = {
            "total_rows": len(tlb),
            "unique_codes": int(tlb["local_body_code"].nunique()),
            "duplicate_codes": int(tlb["local_body_code"].duplicated().sum()),
            "states_covered": int(tlb["state_code"].nunique()),
            "safe_to_import": len(tlb) - int(tlb["local_body_code"].duplicated().sum()),
        }

    # Wards validation
    wards_summary: dict[str, Any] = {}
    ulb_wards_missing_parent = 0
    ulb_wards_total = 0
    pri_wards_missing_parent = 0
    pri_wards_total = 0
    if "urban_local_body_wards" in dfs:
        uw = dfs["urban_local_body_wards"]
        ulb_wards_total = len(uw)
        if "urban_local_bodies" in dfs:
            ulb_codes = set(dfs["urban_local_bodies"]["local_body_code"].astype(str).str.strip())
            ulb_wards_missing_parent = int((~uw["local_body_code"].astype(str).str.strip().isin(ulb_codes)).sum())
    if "pri_local_body_wards" in dfs:
        pw = dfs["pri_local_body_wards"]
        pri_wards_total = len(pw)
        if "pri_local_bodies" in dfs:
            pri_codes = set(dfs["pri_local_bodies"]["local_body_code"].astype(str).str.strip())
            pri_wards_missing_parent = int((~pw["local_body_code"].astype(str).str.strip().isin(pri_codes)).sum())
    wards_summary = {
        "ulb_wards_total": ulb_wards_total,
        "ulb_wards_missing_parent": ulb_wards_missing_parent,
        "pri_wards_total": pri_wards_total,
        "pri_wards_missing_parent": pri_wards_missing_parent,
        "total_wards": ulb_wards_total + pri_wards_total,
    }

    # Combined state coverage
    state_pairs: set[tuple[str, str]] = set()
    for ds_name in ("urban_local_bodies", "pri_local_bodies", "traditional_local_bodies", "district_panchayats"):
        if ds_name in dfs and "state_code" in dfs[ds_name].columns:
            sub = dfs[ds_name][["state_code", "state_name"]].drop_duplicates()
            for sc, sn in sub.itertuples(index=False):
                state_pairs.add((_norm_state_code(sc), _clean_str(sn)))

    return {
        "parquet_dir": str(parquet_dir),
        "files_found": len(file_reports),
        "has_polygon_geometries": has_any_geometry,
        "geometry_note": (
            "No polygon/coordinate geometry columns exist in any of the 9 Parquet files. "
            "Verified municipal boundaries must be imported separately from official GeoJSON/Shapefile sources."
            if not has_any_geometry
            else "Geometry columns detected."
        ),
        "total_states_covered": len(state_pairs),
        "states": [{"state_code": sc, "state_name": sn} for sc, sn in sorted(state_pairs)],
        "urban_local_bodies": ulb_summary,
        "pri_local_bodies": pri_summary,
        "traditional_local_bodies": tlb_summary,
        "wards": wards_summary,
        "files": file_reports,
    }


@dataclass
class _ImportCounters:
    new_districts: int = 0
    existing_districts: int = 0
    new_ulbs: int = 0
    existing_ulbs: int = 0
    ulbs_manual_review: int = 0
    new_pri: int = 0
    existing_pri: int = 0
    pri_missing_parent: int = 0
    pri_manual_review: int = 0
    new_tlb: int = 0
    existing_tlb: int = 0
    new_ulb_wards: int = 0
    existing_ulb_wards: int = 0
    ulb_wards_missing_parent: int = 0
    manual_review_samples: list[dict[str, Any]] = field(default_factory=list)

    def add_review(self, item: dict[str, Any]) -> None:
        if len(self.manual_review_samples) < 50:
            self.manual_review_samples.append(item)


def import_lgd_parquet_dataset(
    db: Session,
    *,
    actor: User | None,
    parquet_dir: str | Path,
    dry_run: bool = True,
    include_pri: bool = False,
    include_tlb: bool = False,
    include_ulb_wards: bool = False,
) -> dict[str, Any]:
    """
    Validate and import LGD Parquet datasets into states, districts, and jurisdictions.
    When dry_run=True (the default), runs inside a savepoint and rolls back all changes
    so production data is untouched. Never creates or activates unverified boundaries.
    """
    ensure_india_reference_data(db)
    files = discover_parquet_files(parquet_dir)
    if not files:
        raise ValueError(f"No recognized LGD Parquet files found in {parquet_dir}")

    counters = _ImportCounters()
    savepoint = db.begin_nested() if dry_run else None

    try:
        src = db.scalar(select(DataSource).where(DataSource.name == "LGD India Parquet"))
        if src is None:
            src = DataSource(
                name="LGD India Parquet",
                source_type="official_government",
                url="https://lgdirectory.gov.in/",
                license_terms="Official Government of India Local Government Directory (LGD)",
                coverage_notes="Pan-India ULB, PRI, TLB, and Ward administrative hierarchy (no polygons)",
                requires_manual_verification=False,
                is_active=True,
            )
            db.add(src)
            db.flush()

        # Preload states by zero-padded LGD code & lowercase name
        all_states = list(db.scalars(select(IndiaState)).all())
        states_by_lgd = {_norm_state_code(s.lgd_code): s for s in all_states if s.lgd_code}
        states_by_name = {s.name.strip().lower(): s for s in all_states}

        # Preload existing districts
        all_districts = list(db.scalars(select(IndiaDistrict)).all())
        districts_by_lgd = {_clean_str(d.lgd_code): d for d in all_districts if d.lgd_code}
        districts_by_state_name = {
            (d.state_id, d.name.strip().lower()): d for d in all_districts
        }

        def resolve_state(sc: Any, sn: Any) -> IndiaState | None:
            code = _norm_state_code(sc)
            if code and code in states_by_lgd:
                return states_by_lgd[code]
            name = _clean_str(sn).lower()
            if name and name in states_by_name:
                return states_by_name[name]
            return None

        def upsert_district(dc: str, dn: str, state: IndiaState) -> IndiaDistrict | None:
            dc_clean = _clean_str(dc)
            dn_clean = _clean_str(dn)
            if not dc_clean and not dn_clean:
                return None
            existing = districts_by_lgd.get(dc_clean) if dc_clean else None
            if existing is None and dn_clean:
                existing = districts_by_state_name.get((state.id, dn_clean.lower()))
            if existing is not None:
                if dc_clean and not existing.lgd_code:
                    existing.lgd_code = dc_clean
                    districts_by_lgd[dc_clean] = existing
                counters.existing_districts += 1
                return existing
            d_obj = IndiaDistrict(
                state_id=state.id,
                name=dn_clean or f"District {dc_clean}",
                lgd_code=dc_clean or None,
                source_name="LGD India Parquet",
                is_active=True,
            )
            db.add(d_obj)
            db.flush()
            if dc_clean:
                districts_by_lgd[dc_clean] = d_obj
            if dn_clean:
                districts_by_state_name[(state.id, dn_clean.lower())] = d_obj
            counters.new_districts += 1
            return d_obj

        # 1. Build district catalog from statewise_ulbs_coverage & district_panchayats
        ulb_district_map: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
        if "statewise_ulbs_coverage" in files:
            cov_df = pd.read_parquet(
                files["statewise_ulbs_coverage"],
                columns=["local_body_code", "district_code", "district_name", "state_name"],
            )
            for lbc, dc, dn, sn in cov_df.drop_duplicates().itertuples(index=False):
                lbc_s = _clean_str(lbc)
                dc_s = _clean_str(dc)
                dn_s = _clean_str(dn)
                sn_s = _clean_str(sn)
                if lbc_s and dc_s:
                    ulb_district_map[lbc_s].add((dc_s, dn_s, sn_s))
                    st = resolve_state("", sn_s)
                    if st:
                        upsert_district(dc_s, dn_s, st)

        if "district_panchayats" in files:
            dp_df = pd.read_parquet(files["district_panchayats"])
            for _, row in dp_df.iterrows():
                st = resolve_state(row["state_code"], row["state_name"])
                if st:
                    upsert_district(row["district_code"], row["district_name"], st)

        # Preload existing jurisdictions by lgd_code & code (preserving existing UUIDs and boundaries!)
        existing_juris_by_lgd: dict[str, Jurisdiction] = {
            _clean_str(j.lgd_code): j
            for j in db.scalars(select(Jurisdiction).where(Jurisdiction.lgd_code.is_not(None))).all()
            if _clean_str(j.lgd_code)
        }
        existing_juris_codes: set[str] = set(db.scalars(select(Jurisdiction.code)).all())

        def upsert_jurisdiction(
            *,
            lgd_code: str,
            code_prefix: str,
            name: str,
            authority_type: str,
            state: IndiaState,
            district_obj: IndiaDistrict | None,
            district_name_fallback: str,
            hierarchy_level: int,
            parent_id: Any = None,
            ward_or_zone: str | None = None,
        ) -> Jurisdiction:
            existing = existing_juris_by_lgd.get(lgd_code)
            if existing is not None:
                # Preserve existing UUID, code, and verified boundaries; update metadata safely
                existing.name = name
                existing.state_id = state.id
                existing.state = state.name
                if district_obj is not None:
                    existing.district_id = district_obj.id
                    existing.district = district_obj.name
                if parent_id is not None:
                    existing.parent_id = parent_id
                existing.source_id = src.id
                return existing

            code = f"{code_prefix}-{lgd_code}"
            if code in existing_juris_codes:
                code = f"{code_prefix}-{lgd_code}-LGD"
            existing_juris_codes.add(code)

            j = Jurisdiction(
                name=name,
                code=code,
                lgd_code=lgd_code,
                authority_type=authority_type,
                state_id=state.id,
                district_id=district_obj.id if district_obj else None,
                state=state.name,
                district=district_obj.name if district_obj else (district_name_fallback or "Unresolved"),
                city=name if hierarchy_level <= 2 else (district_obj.name if district_obj else state.name),
                ward_or_zone=ward_or_zone,
                source_id=src.id,
                parent_id=parent_id,
                hierarchy_level=hierarchy_level,
                is_active=True,
            )
            db.add(j)
            existing_juris_by_lgd[lgd_code] = j
            return j

        # 2. Urban Local Bodies (5,050 rows)
        if "urban_local_bodies" in files:
            ulb_df = pd.read_parquet(files["urban_local_bodies"])
            for lbc, name, type_code, sc, sn in ulb_df[
                ["local_body_code", "local_body_name", "local_body_type_code", "state_code", "state_name"]
            ].itertuples(index=False):
                lgd_code = _clean_str(lbc)
                ulb_name = _clean_str(name)
                st = resolve_state(sc, sn)
                if not lgd_code or not ulb_name or st is None:
                    counters.ulbs_manual_review += 1
                    counters.add_review({"dataset": "urban_local_bodies", "lgd_code": lgd_code, "reason": "Missing state or name"})
                    continue

                dist_candidates = ulb_district_map.get(lgd_code, set())
                if len(dist_candidates) == 0:
                    counters.ulbs_manual_review += 1
                    counters.add_review({
                        "dataset": "urban_local_bodies",
                        "lgd_code": lgd_code,
                        "name": ulb_name,
                        "state": st.name,
                        "reason": "Missing district mapping in statewise_ulbs_coverage",
                    })
                    continue
                if len(dist_candidates) > 1:
                    counters.ulbs_manual_review += 1
                    counters.add_review({
                        "dataset": "urban_local_bodies",
                        "lgd_code": lgd_code,
                        "name": ulb_name,
                        "state": st.name,
                        "reason": f"Ambiguous multi-district coverage ({len(dist_candidates)} districts)",
                    })
                    continue

                dc_s, dn_s, _ = next(iter(dist_candidates))
                dist_obj = upsert_district(dc_s, dn_s, st)
                auth_type = ULB_TYPE_CODE_MAP.get(_clean_str(type_code), "other")
                was_existing = lgd_code in existing_juris_by_lgd
                upsert_jurisdiction(
                    lgd_code=lgd_code,
                    code_prefix="LGD-ULB",
                    name=ulb_name,
                    authority_type=auth_type,
                    state=st,
                    district_obj=dist_obj,
                    district_name_fallback=dn_s,
                    hierarchy_level=1,
                )
                if was_existing:
                    counters.existing_ulbs += 1
                else:
                    counters.new_ulbs += 1
            db.flush()

        # 3. Optional: ULB Wards
        if include_ulb_wards and "urban_local_body_wards" in files:
            uw_df = pd.read_parquet(files["urban_local_body_wards"])
            for wc, wnum, wname, parent_lbc, sc, sn in uw_df[
                ["ward_code", "ward_number", "ward_name", "local_body_code", "state_code", "state_name"]
            ].itertuples(index=False):
                w_code = _clean_str(wc)
                p_code = _clean_str(parent_lbc)
                parent_j = existing_juris_by_lgd.get(p_code)
                st = resolve_state(sc, sn)
                if not w_code or parent_j is None or st is None:
                    counters.ulb_wards_missing_parent += 1
                    continue
                was_existing = w_code in existing_juris_by_lgd
                upsert_jurisdiction(
                    lgd_code=w_code,
                    code_prefix="LGD-ULBW",
                    name=_clean_str(wname) or f"Ward {_clean_str(wnum)}",
                    authority_type="ward",
                    state=st,
                    district_obj=districts_by_lgd.get(parent_j.district) if parent_j.district else None,
                    district_name_fallback=parent_j.district,
                    hierarchy_level=parent_j.hierarchy_level + 1,
                    parent_id=parent_j.id,
                    ward_or_zone=_clean_str(wnum) or _clean_str(wname),
                )
                if was_existing:
                    counters.existing_ulb_wards += 1
                else:
                    counters.new_ulb_wards += 1
            db.flush()

        # 4. Optional: PRI Local Bodies (266,334 rows)
        if include_pri and "pri_local_bodies" in files:
            pri_df = pd.read_parquet(files["pri_local_bodies"])
            dp_map: dict[str, set[tuple[str, str]]] = defaultdict(set)
            if "district_panchayats" in files:
                dp_df = pd.read_parquet(files["district_panchayats"])
                for dpc, dc, dn in dp_df[["district_panchayat_code", "district_code", "district_name"]].itertuples(index=False):
                    dp_map[_clean_str(dpc)].add((_clean_str(dc), _clean_str(dn)))

            gp_dist_map: dict[str, set[tuple[str, str]]] = defaultdict(set)
            if "gp_mapping" in files:
                gp_df = pd.read_parquet(
                    files["gp_mapping"], columns=["local_body_code", "district_code", "district_name"]
                ).drop_duplicates()
                for lbc, dc, dn in gp_df.itertuples(index=False):
                    gp_dist_map[_clean_str(lbc)].add((_clean_str(dc), _clean_str(dn)))

            pri_codes_set = set(pri_df["local_body_code"].astype(str).str.strip())
            # Sort by hierarchy level (type_code 1 -> 2 -> 3) so parents are inserted first
            pri_df_sorted = pri_df.sort_values("local_body_type_code")
            for lbc, name, tcode, parent_lbc, sc, sn in pri_df_sorted[
                ["local_body_code", "local_body_name", "local_body_type_code", "parent_local_body_code", "state_code", "state_name"]
            ].itertuples(index=False):
                lgd_code = _clean_str(lbc)
                p_code = _clean_str(parent_lbc)
                st = resolve_state(sc, sn)
                if not lgd_code or st is None:
                    counters.pri_manual_review += 1
                    continue
                if p_code and p_code != "0" and p_code not in pri_codes_set:
                    counters.pri_missing_parent += 1
                    counters.add_review({
                        "dataset": "pri_local_bodies",
                        "lgd_code": lgd_code,
                        "name": _clean_str(name),
                        "reason": f"Missing parent_local_body_code {p_code}",
                    })
                    continue

                auth_type, level = PRI_TYPE_CODE_MAP.get(_clean_str(tcode), ("other", 3))
                parent_j = existing_juris_by_lgd.get(p_code) if (p_code and p_code != "0") else None
                dist_obj: IndiaDistrict | None = None
                if level == 1 and len(dp_map.get(lgd_code, set())) == 1:
                    dc_s, dn_s = next(iter(dp_map[lgd_code]))
                    dist_obj = upsert_district(dc_s, dn_s, st)
                elif level == 3 and len(gp_dist_map.get(lgd_code, set())) == 1:
                    dc_s, dn_s = next(iter(gp_dist_map[lgd_code]))
                    dist_obj = upsert_district(dc_s, dn_s, st)
                elif parent_j is not None and parent_j.district_id:
                    dist_obj = next((d for d in districts_by_lgd.values() if d.id == parent_j.district_id), None)

                was_existing = lgd_code in existing_juris_by_lgd
                upsert_jurisdiction(
                    lgd_code=lgd_code,
                    code_prefix="LGD-PRI",
                    name=_clean_str(name),
                    authority_type=auth_type,
                    state=st,
                    district_obj=dist_obj,
                    district_name_fallback=dist_obj.name if dist_obj else "Unresolved",
                    hierarchy_level=level,
                    parent_id=parent_j.id if parent_j else None,
                )
                if was_existing:
                    counters.existing_pri += 1
                else:
                    counters.new_pri += 1
            db.flush()

        # 5. Optional: Traditional Local Bodies (14,163 rows)
        if include_tlb and "traditional_local_bodies" in files:
            tlb_df = pd.read_parquet(files["traditional_local_bodies"])
            for lbc, name, sc, sn, lvl in tlb_df[
                ["local_body_code", "local_body_name", "state_code", "state_name", "local_body_level"]
            ].itertuples(index=False):
                lgd_code = _clean_str(lbc)
                st = resolve_state(sc, sn)
                if not lgd_code or st is None:
                    continue
                was_existing = lgd_code in existing_juris_by_lgd
                upsert_jurisdiction(
                    lgd_code=lgd_code,
                    code_prefix="LGD-TLB",
                    name=_clean_str(name),
                    authority_type="other",
                    state=st,
                    district_obj=None,
                    district_name_fallback="Unresolved",
                    hierarchy_level=TLB_LEVEL_MAP.get(_clean_str(lvl), 3),
                )
                if was_existing:
                    counters.existing_tlb += 1
                else:
                    counters.new_tlb += 1
            db.flush()

        if not dry_run and actor is not None:
            db.add(
                AdminAuditLog(
                    actor_user_id=actor.id,
                    action="lgd_parquet_imported",
                    target_type="india_jurisdictions",
                    target_id="lgd-parquet",
                    details={
                        "parquet_dir": str(parquet_dir),
                        "new_districts": counters.new_districts,
                        "new_ulbs": counters.new_ulbs,
                        "existing_ulbs": counters.existing_ulbs,
                        "ulbs_manual_review": counters.ulbs_manual_review,
                        "new_pri": counters.new_pri,
                        "new_tlb": counters.new_tlb,
                        "new_ulb_wards": counters.new_ulb_wards,
                    },
                )
            )
            db.commit()
    finally:
        if savepoint is not None:
            savepoint.rollback()

    return {
        "dry_run": dry_run,
        "parquet_dir": str(parquet_dir),
        "new_districts": counters.new_districts,
        "existing_districts": counters.existing_districts,
        "new_ulbs": counters.new_ulbs,
        "existing_ulbs": counters.existing_ulbs,
        "ulbs_manual_review": counters.ulbs_manual_review,
        "new_pri": counters.new_pri,
        "existing_pri": counters.existing_pri,
        "pri_missing_parent": counters.pri_missing_parent,
        "pri_manual_review": counters.pri_manual_review,
        "new_tlb": counters.new_tlb,
        "existing_tlb": counters.existing_tlb,
        "new_ulb_wards": counters.new_ulb_wards,
        "existing_ulb_wards": counters.existing_ulb_wards,
        "ulb_wards_missing_parent": counters.ulb_wards_missing_parent,
        "manual_review_samples": counters.manual_review_samples,
    }
