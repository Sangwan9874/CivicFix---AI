"""Pure-Python ZIP Shapefile (.shp + .dbf + .prj) reader for municipal boundaries."""

import io
import re
import struct
import zipfile
from typing import Any

from app.errors import ApiError


def _detect_crs_from_prj(prj_text: str | None) -> str:
    if not prj_text:
        return "EPSG:4326"
    upper = prj_text.upper()
    if "3857" in upper or "PSEUDO_MERCATOR" in upper or "POPULAR_VISUALISATION" in upper:
        return "EPSG:3857"
    match = re.search(r"UTM[_\s]*ZONE[_\s]*(\d{2})N?", upper)
    if match:
        zone = int(match.group(1))
        if 1 <= zone <= 60:
            return f"EPSG:{32600 + zone}"
    if "WGS_1984" in upper or "WGS 84" in upper or "GCS_WGS_1984" in upper:
        return "EPSG:4326"
    return "EPSG:4326"


def _parse_dbf(dbf_bytes: bytes) -> list[dict[str, Any]]:
    if len(dbf_bytes) < 32:
        return []
    num_records, header_len, record_len = struct.unpack("<IHH", dbf_bytes[4:12])
    fields: list[tuple[str, str, int]] = []
    pos = 32
    while pos + 32 <= header_len and dbf_bytes[pos] != 0x0D:
        raw_name = dbf_bytes[pos : pos + 11].split(b"\x00", 1)[0]
        name = raw_name.decode("utf-8", errors="ignore").strip()
        ftype = chr(dbf_bytes[pos + 11])
        flen = dbf_bytes[pos + 16]
        fields.append((name, ftype, flen))
        pos += 32

    rows: list[dict[str, Any]] = []
    offset = header_len
    for _ in range(num_records):
        if offset + record_len > len(dbf_bytes):
            break
        rec = dbf_bytes[offset : offset + record_len]
        offset += record_len
        if rec[0:1] == b"*":
            continue
        cursor = 1
        row_dict: dict[str, Any] = {}
        for fname, _, flen in fields:
            raw_val = rec[cursor : cursor + flen].decode("utf-8", errors="ignore").strip()
            row_dict[fname] = raw_val
            cursor += flen
        rows.append(row_dict)
    return rows


def _signed_ring_area(ring: list[list[float]]) -> float:
    area = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        area += (x1 * y2) - (x2 * y1)
    return area / 2.0


def _parse_shp_records(shp_bytes: bytes) -> list[dict[str, Any]]:
    if len(shp_bytes) < 100:
        raise ApiError(422, "INVALID_SHAPEFILE", "Shapefile (.shp) header is truncated.")
    file_code = struct.unpack(">i", shp_bytes[0:4])[0]
    if file_code != 9994:
        raise ApiError(422, "INVALID_SHAPEFILE", "Invalid Shapefile magic header.")

    geometries: list[dict[str, Any]] = []
    pos = 100
    while pos + 8 <= len(shp_bytes):
        _, content_len_words = struct.unpack(">ii", shp_bytes[pos : pos + 8])
        pos += 8
        content_len = content_len_words * 2
        if pos + content_len > len(shp_bytes):
            break
        rec = shp_bytes[pos : pos + content_len]
        pos += content_len
        if len(rec) < 4:
            continue

        shape_type = struct.unpack("<i", rec[0:4])[0]
        if shape_type == 0:
            continue
        if shape_type not in (5, 15, 25):
            raise ApiError(
                422,
                "INVALID_SHAPEFILE",
                f"Unsupported Shapefile shape type {shape_type}; only Polygon types (5/15/25) are supported.",
            )

        num_parts, num_points = struct.unpack("<ii", rec[36:44])
        parts_start = 44
        parts = list(struct.unpack(f"<{num_parts}i", rec[parts_start : parts_start + 4 * num_parts]))
        pts_start = parts_start + 4 * num_parts
        points: list[list[float]] = []
        for idx in range(num_points):
            px, py = struct.unpack("<dd", rec[pts_start + idx * 16 : pts_start + (idx + 1) * 16])
            points.append([px, py])

        rings: list[list[list[float]]] = []
        for p_idx, start in enumerate(parts):
            end = parts[p_idx + 1] if p_idx + 1 < len(parts) else num_points
            ring = points[start:end]
            if ring and ring[0] != ring[-1]:
                ring.append(list(ring[0]))
            if len(ring) >= 4:
                rings.append(ring)

        if not rings:
            continue

        # In ESRI Shapefile, clockwise rings (negative area) are outer shells, CCW are holes.
        polygons: list[list[list[list[float]]]] = []
        current_poly: list[list[list[float]]] | None = None
        for ring in rings:
            if _signed_ring_area(ring) <= 0:
                current_poly = [ring]
                polygons.append(current_poly)
            else:
                if current_poly is None:
                    current_poly = [ring]
                    polygons.append(current_poly)
                else:
                    current_poly.append(ring)

        if len(polygons) == 1:
            geometries.append({"type": "Polygon", "coordinates": polygons[0]})
        else:
            geometries.append({"type": "MultiPolygon", "coordinates": polygons})

    return geometries


def parse_shapefile_zip(zip_bytes: bytes) -> tuple[list[dict[str, Any]], str]:
    """Extract GeoJSON Feature dicts and detected CRS from a ZIP containing .shp (+ optional .dbf/.prj)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ApiError(422, "INVALID_SHAPEFILE_ZIP", "Uploaded file is not a valid ZIP archive.") from exc

    with zf:
        names = zf.namelist()
        shp_name = next((n for n in names if n.lower().endswith(".shp") and not n.startswith("__MACOSX")), None)
        if not shp_name:
            raise ApiError(422, "MISSING_SHP", "ZIP archive must contain a .shp Shapefile.")
        base = shp_name[:-4]
        dbf_name = next((n for n in names if n.lower() == f"{base.lower()}.dbf"), None)
        prj_name = next((n for n in names if n.lower() == f"{base.lower()}.prj"), None)

        geometries = _parse_shp_records(zf.read(shp_name))
        attrs = _parse_dbf(zf.read(dbf_name)) if dbf_name else []
        crs = _detect_crs_from_prj(zf.read(prj_name).decode("utf-8", errors="ignore") if prj_name else None)

    features = []
    for idx, geom in enumerate(geometries):
        props = attrs[idx] if idx < len(attrs) else {}
        features.append({"type": "Feature", "properties": props, "geometry": geom})
    return features, crs
