"""GeoJSON/CRS validation, geometry checks, overlap detection, and verified-only routing."""

import math
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import demo_boundaries_enabled, pilot_allowed_lgd_codes, pilot_mode_enabled
from app.errors import ApiError
from app.models.jurisdiction import Jurisdiction
from app.models.jurisdiction_boundary import JurisdictionBoundary

_SUPPORTED_CRS = {"EPSG:4326", "EPSG:3857", "EPSG:32642", "EPSG:32643", "EPSG:32644", "EPSG:32645", "EPSG:32646", "EPSG:32647"}


def _convert_point_to_wgs84(x: float, y: float, source_crs: str) -> tuple[float, float]:
    crs = (source_crs or "EPSG:4326").strip().upper()
    if crs in ("EPSG:4326", "WGS84", "CRS:84"):
        return x, y

    if crs == "EPSG:3857":
        r = 6378137.0
        lng = math.degrees(x / r)
        lat = math.degrees(2.0 * math.atan(math.exp(y / r)) - math.pi / 2.0)
        return lng, lat

    if crs.startswith("EPSG:326") and len(crs) == 10:
        zone = int(crs[8:])
        # Standard WGS84 UTM Northern Hemisphere inverse
        a = 6378137.0
        f = 1.0 / 298.257223563
        e2 = 2.0 * f - f * f
        ep2 = e2 / (1.0 - e2)
        k0 = 0.9996
        x0 = x - 500000.0
        m = y / k0
        mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0))
        e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
        phi1 = (
            mu
            + (3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0) * math.sin(2.0 * mu)
            + (21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0) * math.sin(4.0 * mu)
            + (151.0 * e1**3 / 96.0) * math.sin(6.0 * mu)
        )
        sin_p = math.sin(phi1)
        cos_p = math.cos(phi1)
        tan_p = math.tan(phi1)
        n1 = a / math.sqrt(1.0 - e2 * sin_p**2)
        t1 = tan_p**2
        c1 = ep2 * cos_p**2
        r1 = a * (1.0 - e2) / ((1.0 - e2 * sin_p**2) ** 1.5)
        d = x0 / (n1 * k0)

        lat_rad = phi1 - (n1 * tan_p / r1) * (
            d**2 / 2.0
            - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1**2 - 9.0 * ep2) * d**4 / 24.0
            + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1**2 - 252.0 * ep2 - 3.0 * c1**2) * d**6 / 720.0
        )
        lon0 = math.radians((zone - 1) * 6 - 180 + 3)
        lon_rad = lon0 + (
            d
            - (1.0 + 2.0 * t1 + c1) * d**3 / 6.0
            + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1**2 + 8.0 * ep2 + 24.0 * t1**2) * d**5 / 120.0
        ) / cos_p
        return math.degrees(lon_rad), math.degrees(lat_rad)

    raise ApiError(422, "UNSUPPORTED_CRS", f"Unsupported coordinate reference system: {source_crs}.")


def _extract_geometry(raw_geojson: Any) -> dict[str, Any]:
    if not isinstance(raw_geojson, dict):
        raise ApiError(422, "INVALID_GEOJSON", "GeoJSON payload must be a JSON object.")

    gtype = raw_geojson.get("type")
    if gtype == "Feature":
        geom = raw_geojson.get("geometry")
        if not isinstance(geom, dict):
            raise ApiError(422, "INVALID_GEOJSON", "GeoJSON Feature must contain a geometry object.")
        return geom

    if gtype == "FeatureCollection":
        features = raw_geojson.get("features")
        if not isinstance(features, list) or len(features) == 0:
            raise ApiError(
                422,
                "INVALID_GEOJSON",
                "GeoJSON FeatureCollection must contain at least one Feature.",
            )
        first = features[0]
        if not isinstance(first, dict) or not isinstance(first.get("geometry"), dict):
            raise ApiError(422, "INVALID_GEOJSON", "FeatureCollection feature is missing geometry.")
        return first["geometry"]

    if gtype in ("Polygon", "MultiPolygon"):
        return raw_geojson

    raise ApiError(
        422,
        "INVALID_GEOJSON",
        "GeoJSON must be a Polygon, MultiPolygon, Feature, or FeatureCollection.",
    )


def _segments_intersect(a1: list[float], a2: list[float], b1: list[float], b2: list[float]) -> bool:
    def _orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1 = _orient(a1, a2, b1)
    o2 = _orient(a1, a2, b2)
    o3 = _orient(b1, b2, a1)
    o4 = _orient(b1, b2, a2)
    if (o1 > 0 and o2 < 0 or o1 < 0 and o2 > 0) and (o3 > 0 and o4 < 0 or o3 < 0 and o4 > 0):
        return True
    return False


def _ring_self_intersects(ring: list[list[float]]) -> bool:
    n = len(ring) - 1  # number of edges
    if n < 4 or n > 2500:
        return False
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _segments_intersect(ring[i], ring[i + 1], ring[j], ring[j + 1]):
                return True
    return False


def _dp_simplify(points: list[list[float]], eps: float) -> list[list[float]]:
    if len(points) <= 4:
        return points
    start, end = points[0], points[-1]
    dx, dy = end[0] - start[0], end[1] - start[1]
    denom = math.hypot(dx, dy)
    max_dist = -1.0
    max_idx = 0
    for i in range(1, len(points) - 1):
        p = points[i]
        dist = (
            math.hypot(p[0] - start[0], p[1] - start[1])
            if denom == 0
            else abs(dy * p[0] - dx * p[1] + end[0] * start[1] - end[1] * start[0]) / denom
        )
        if dist > max_dist:
            max_dist = dist
            max_idx = i
    if max_dist > eps:
        left = _dp_simplify(points[: max_idx + 1], eps)
        right = _dp_simplify(points[max_idx:], eps)
        return left[:-1] + right
    return [start, end]


def _validate_ring(ring: Any, source_crs: str = "EPSG:4326") -> list[list[float]]:
    if not isinstance(ring, list) or len(ring) < 3:
        raise ApiError(422, "INVALID_GEOJSON", "Polygon ring must have at least 3 coordinates.")

    cleaned: list[list[float]] = []
    for pt in ring:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            raise ApiError(422, "INVALID_GEOJSON", "Each GeoJSON coordinate must be [lng, lat].")
        try:
            raw_x = float(pt[0])
            raw_y = float(pt[1])
        except (TypeError, ValueError) as exc:
            raise ApiError(422, "INVALID_GEOJSON", "GeoJSON coordinates must be numeric.") from exc
        if not (math.isfinite(raw_x) and math.isfinite(raw_y)):
            raise ApiError(422, "INVALID_GEOJSON", "GeoJSON coordinates must be finite numbers.")
        lng, lat = _convert_point_to_wgs84(raw_x, raw_y, source_crs)
        if not (-180.0 <= lng <= 180.0 and -90.0 <= lat <= 90.0):
            raise ApiError(
                422,
                "INVALID_GEOJSON",
                "GeoJSON coordinates are out of valid latitude/longitude bounds.",
            )
        cleaned.append([round(lng, 7), round(lat, 7)])

    if cleaned[0] != cleaned[-1]:
        cleaned.append(list(cleaned[0]))
    if len(cleaned) < 4:
        raise ApiError(422, "INVALID_GEOJSON", "Closed polygon ring must have at least 4 points.")

    # Safe simplification only for very dense rings (> 5000 vertices)
    if len(cleaned) > 5000:
        simplified = _dp_simplify(cleaned[:-1], 1e-5)
        simplified.append(list(simplified[0]))
        if len(simplified) >= 4:
            cleaned = simplified

    if _ring_self_intersects(cleaned):
        raise ApiError(
            422,
            "SELF_INTERSECTING_GEOMETRY",
            "Polygon ring contains self-intersecting edges.",
        )

    return cleaned


def normalize_and_validate_geojson(
    raw_geojson: Any,
    *,
    source_crs: str = "EPSG:4326",
) -> tuple[dict[str, Any], tuple[float, float, float, float]]:
    """Validate GeoJSON Polygon/MultiPolygon, convert CRS to WGS84, and compute bbox."""
    geom = _extract_geometry(raw_geojson)
    gtype = geom.get("type")
    coords = geom.get("coordinates")

    if gtype == "Polygon":
        if not isinstance(coords, list) or len(coords) == 0:
            raise ApiError(422, "EMPTY_GEOMETRY", "Polygon must contain at least one ring.")
        normalized_rings = [_validate_ring(ring, source_crs) for ring in coords]
        normalized = {"type": "Polygon", "coordinates": normalized_rings}
        all_rings = normalized_rings
    elif gtype == "MultiPolygon":
        if not isinstance(coords, list) or len(coords) == 0:
            raise ApiError(422, "EMPTY_GEOMETRY", "MultiPolygon must contain at least one polygon.")
        normalized_polys = []
        all_rings = []
        for poly in coords:
            if not isinstance(poly, list) or len(poly) == 0:
                raise ApiError(422, "EMPTY_GEOMETRY", "Each polygon in MultiPolygon must have a ring.")
            rings = [_validate_ring(ring, source_crs) for ring in poly]
            normalized_polys.append(rings)
            all_rings.extend(rings)
        normalized = {"type": "MultiPolygon", "coordinates": normalized_polys}
    else:
        raise ApiError(422, "INVALID_GEOJSON", "Geometry type must be Polygon or MultiPolygon.")

    lngs = [pt[0] for ring in all_rings for pt in ring]
    lats = [pt[1] for ring in all_rings for pt in ring]
    bbox = (min(lats), max(lats), min(lngs), max(lngs))
    return normalized, bbox


def _point_on_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> bool:
    eps = 1e-11
    cross = (py - ay) * (bx - ax) - (px - ax) * (by - ay)
    if abs(cross) > eps:
        return False
    return min(ax, bx) - eps <= px <= max(ax, bx) + eps and min(ay, by) - eps <= py <= max(ay, by) + eps


def point_in_ring(lat: float, lng: float, ring: list[list[float]]) -> bool:
    """Ray-casting point-in-ring check (inclusive of boundary edges)."""
    inside = False
    n = len(ring)
    if n < 3:
        return False

    for i in range(n - 1):
        ax, ay = ring[i][0], ring[i][1]
        bx, by = ring[i + 1][0], ring[i + 1][1]
        if _point_on_segment(lng, lat, ax, ay, bx, by):
            return True
        if (ay > lat) != (by > lat):
            x_intersect = (bx - ax) * (lat - ay) / (by - ay) + ax
            if lng < x_intersect:
                inside = not inside
    return inside


def _point_in_polygon(lat: float, lng: float, rings: list[list[list[float]]]) -> bool:
    if not rings or not point_in_ring(lat, lng, rings[0]):
        return False
    for hole in rings[1:]:
        if point_in_ring(lat, lng, hole):
            return False
    return True


def point_in_geojson(lat: float, lng: float, geojson: dict[str, Any]) -> bool:
    """Return True if (lat, lng) lies within the GeoJSON Polygon or MultiPolygon."""
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    if gtype == "Polygon":
        return _point_in_polygon(lat, lng, coords)
    if gtype == "MultiPolygon":
        return any(_point_in_polygon(lat, lng, poly) for poly in coords)
    return False


def _sample_vertices(geojson: dict[str, Any], limit: int = 24) -> list[tuple[float, float]]:
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    rings = coords if gtype == "Polygon" else [r for poly in coords for r in poly]
    pts: list[tuple[float, float]] = []
    for ring in rings:
        step = max(1, len(ring) // max(1, limit))
        for pt in ring[::step]:
            pts.append((pt[1], pt[0]))
    return pts


def _point_strictly_inside_ring(lat: float, lng: float, ring: list[list[float]]) -> bool:
    """Return True only when (lat, lng) is strictly inside ring (False on boundary edges/vertices)."""
    n = len(ring)
    if n < 3:
        return False
    for i in range(n - 1):
        ax, ay = ring[i]
        bx, by = ring[i + 1]
        if _point_on_segment(lng, lat, ax, ay, bx, by):
            return False

    inside = False
    for i in range(n - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        if ((y1 > lat) != (y2 > lat)) and (
            lng < (x2 - x1) * (lat - y1) / ((y2 - y1) or 1e-18) + x1
        ):
            inside = not inside
    return inside


def _point_strictly_inside_polygon(lat: float, lng: float, rings: list[list[list[float]]]) -> bool:
    if not rings or not _point_strictly_inside_ring(lat, lng, rings[0]):
        return False
    for hole in rings[1:]:
        if point_in_ring(lat, lng, hole):
            return False
    return True


def _point_strictly_inside_geojson(lat: float, lng: float, geojson: dict[str, Any]) -> bool:
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    if gtype == "Polygon":
        return _point_strictly_inside_polygon(lat, lng, coords)
    if gtype == "MultiPolygon":
        return any(_point_strictly_inside_polygon(lat, lng, poly) for poly in coords)
    return False


def _segments_strictly_cross(a1: list[float], a2: list[float], b1: list[float], b2: list[float]) -> bool:
    """Return True only if segments a1-a2 and b1-b2 cross in their interiors (not touching endpoints/collinear)."""
    def _orient(p: list[float], q: list[float], r: list[float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1 = _orient(a1, a2, b1)
    o2 = _orient(a1, a2, b2)
    o3 = _orient(b1, b2, a1)
    o4 = _orient(b1, b2, a2)
    eps = 1e-11
    return (o1 * o2 < -eps) and (o3 * o4 < -eps)


def _iter_outer_rings(geojson: dict[str, Any]) -> list[list[list[float]]]:
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    if gtype == "Polygon" and coords:
        return [coords[0]]
    if gtype == "MultiPolygon":
        return [poly[0] for poly in coords if poly]
    return []


def _interior_sample_points(geojson: dict[str, Any]) -> list[tuple[float, float]]:
    """Generate interior sample points (centroids / triangle midpoints) for containment checks."""
    samples: list[tuple[float, float]] = []
    for ring in _iter_outer_rings(geojson):
        pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
        if len(pts) < 3:
            continue
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        if _point_strictly_inside_geojson(cy, cx, geojson):
            samples.append((cy, cx))
        # Also test triangle centroids around consecutive vertices to handle concave polygons
        for i in range(len(pts)):
            p0 = pts[i]
            p1 = pts[(i + 1) % len(pts)]
            p2 = pts[(i + 2) % len(pts)]
            tx = (p0[0] + p1[0] + p2[0]) / 3.0
            ty = (p0[1] + p1[1] + p2[1]) / 3.0
            if _point_strictly_inside_geojson(ty, tx, geojson):
                samples.append((ty, tx))
                break
    return samples


def polygons_interior_overlap(geojson_a: dict[str, Any], geojson_b: dict[str, Any]) -> str | None:
    """Return conflict reason if two geometries overlap in their interiors or cross edges, else None.

    Adjacent polygons sharing only a common border edge or vertex return None (allowed).
    """
    rings_a = _iter_outer_rings(geojson_a)
    rings_b = _iter_outer_rings(geojson_b)

    # 1. Any edge of A strictly crossing any edge of B
    for ra in rings_a:
        for i in range(len(ra) - 1):
            a1, a2 = ra[i], ra[i + 1]
            for rb in rings_b:
                for j in range(len(rb) - 1):
                    if _segments_strictly_cross(a1, a2, rb[j], rb[j + 1]):
                        return "edge_crossing"

    # 2. Any vertex or edge midpoint of A strictly inside B
    for ra in rings_a:
        for i in range(len(ra) - 1):
            lng, lat = ra[i]
            if _point_strictly_inside_geojson(lat, lng, geojson_b):
                return "interior_overlap"
            mlng = (ra[i][0] + ra[i + 1][0]) / 2.0
            mlat = (ra[i][1] + ra[i + 1][1]) / 2.0
            if _point_strictly_inside_geojson(mlat, mlng, geojson_b):
                return "interior_overlap"

    # 3. Any vertex or edge midpoint of B strictly inside A (catches enclosure/containment)
    for rb in rings_b:
        for j in range(len(rb) - 1):
            lng, lat = rb[j]
            if _point_strictly_inside_geojson(lat, lng, geojson_a):
                return "containment"
            mlng = (rb[j][0] + rb[j + 1][0]) / 2.0
            mlat = (rb[j][1] + rb[j + 1][1]) / 2.0
            if _point_strictly_inside_geojson(mlat, mlng, geojson_a):
                return "containment"

    # 4. Interior sample points (catches identical polygons or inscribed polygons sharing border vertices)
    for lat, lng in _interior_sample_points(geojson_a):
        if _point_strictly_inside_geojson(lat, lng, geojson_b):
            return "containment"
    for lat, lng in _interior_sample_points(geojson_b):
        if _point_strictly_inside_geojson(lat, lng, geojson_a):
            return "containment"

    return None


def detect_overlapping_boundaries(
    db: Session,
    *,
    geojson: dict[str, Any],
    bbox: tuple[float, float, float, float],
    exclude_jurisdiction_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """Detect active boundaries (VERIFIED, plus DEMO_ONLY when enabled) that overlap in interior."""
    min_lat, max_lat, min_lng, max_lng = bbox
    allowed_statuses = ["VERIFIED"]
    if demo_boundaries_enabled():
        allowed_statuses.append("DEMO_ONLY")

    filters = [
        Jurisdiction.is_active.is_(True),
        JurisdictionBoundary.is_active.is_(True),
        JurisdictionBoundary.verification_status.in_(allowed_statuses),
        JurisdictionBoundary.geometry_valid.is_(True),
        JurisdictionBoundary.min_lat <= max_lat,
        JurisdictionBoundary.max_lat >= min_lat,
        JurisdictionBoundary.min_lng <= max_lng,
        JurisdictionBoundary.max_lng >= min_lng,
    ]
    if exclude_jurisdiction_id is not None:
        filters.append(Jurisdiction.id != exclude_jurisdiction_id)

    candidates = db.execute(
        select(Jurisdiction, JurisdictionBoundary)
        .join(JurisdictionBoundary, JurisdictionBoundary.jurisdiction_id == Jurisdiction.id)
        .where(*filters)
    ).all()

    overlaps: list[dict[str, Any]] = []
    for jur, other_b in candidates:
        conflict_reason = polygons_interior_overlap(geojson, other_b.geojson)
        if conflict_reason is not None:
            overlaps.append(
                {
                    "jurisdiction_id": str(jur.id),
                    "jurisdiction_name": jur.name,
                    "jurisdiction_code": jur.code,
                    "authority_type": jur.authority_type,
                    "hierarchy_level": jur.hierarchy_level,
                    "boundary_version": other_b.version,
                    "conflict_reason": conflict_reason,
                }
            )
    return overlaps


def detect_jurisdiction_for_point(
    db: Session,
    *,
    latitude: float,
    longitude: float,
) -> tuple[Jurisdiction | None, JurisdictionBoundary | None, str, str | None]:
    """Detect the responsible active, VERIFIED Jurisdiction for (latitude, longitude).

    Only ``VERIFIED`` and active boundaries participate in routing.
    - Returns ``MATCHED`` when one clear authority (or highest hierarchy/priority) matches.
    - Returns ``AMBIGUOUS`` when multiple same-level authorities with equal priority match.
    - Returns ``UNMAPPED`` when no verified boundary covers the point.
    """
    allowed_statuses = ["VERIFIED"]
    if demo_boundaries_enabled():
        allowed_statuses.append("DEMO_ONLY")

    rows = db.execute(
        select(Jurisdiction, JurisdictionBoundary)
        .join(JurisdictionBoundary, JurisdictionBoundary.jurisdiction_id == Jurisdiction.id)
        .where(
            Jurisdiction.is_active.is_(True),
            JurisdictionBoundary.is_active.is_(True),
            JurisdictionBoundary.verification_status.in_(allowed_statuses),
            JurisdictionBoundary.geometry_valid.is_(True),
            JurisdictionBoundary.min_lat <= latitude,
            JurisdictionBoundary.max_lat >= latitude,
            JurisdictionBoundary.min_lng <= longitude,
            JurisdictionBoundary.max_lng >= longitude,
        )
    ).all()

    matches: list[tuple[Jurisdiction, JurisdictionBoundary]] = []
    for jurisdiction, boundary in rows:
        if point_in_geojson(latitude, longitude, boundary.geojson):
            matches.append((jurisdiction, boundary))

    if not matches:
        if pilot_mode_enabled():
            return (
                None,
                None,
                "PILOT_OUT_OF_COVERAGE",
                "Location is outside the four active pilot municipalities (Banur, Rajpura, Chandigarh, Mohali). Queued for Super Admin review.",
            )
        return (
            None,
            None,
            "UNMAPPED",
            "Coordinates did not fall inside any active, verified municipal boundary.",
        )

    matches.sort(key=lambda pair: (-pair[0].hierarchy_level, -pair[0].priority, pair[0].code))
    top_level = matches[0][0].hierarchy_level
    top_priority = matches[0][0].priority

    tied = [
        pair
        for pair in matches
        if pair[0].hierarchy_level == top_level and pair[0].priority == top_priority
    ]
    if len(tied) > 1:
        names = ", ".join(p[0].name for p in tied)
        return (
            None,
            None,
            "AMBIGUOUS",
            f"Multiple equal-priority boundaries matched ({names}); queued for Super Admin review.",
        )

    winner, winner_boundary = matches[0]
    is_demo_match = (
        winner_boundary.verification_status == "DEMO_ONLY"
        or getattr(winner_boundary, "source_type", "") == "SYNTHETIC_DEMO"
        or not getattr(winner_boundary, "is_official", True)
    )
    if pilot_mode_enabled():
        allowed_codes = pilot_allowed_lgd_codes()
        is_allowed_inst = winner.authority_type == "institution"
        if not is_allowed_inst and (winner.lgd_code or "").strip() not in allowed_codes:
            return (
                None,
                None,
                "PILOT_OUT_OF_COVERAGE",
                f"Location matched {winner.name}, which is outside the active four-location pilot. Queued for Super Admin review.",
            )
    if len(matches) > 1:
        runner_up = matches[1][0]
        note = (
            f"Matched {len(matches)} boundaries; selected {winner.name} "
            f"(level={winner.hierarchy_level}, priority={winner.priority}) over {runner_up.name}."
        )
    else:
        tag = "DEMO boundary" if is_demo_match else "verified boundary"
        note = f"Routed automatically to {winner.name} ({tag} v{winner_boundary.version})."

    status = "MATCHED_DEMO" if is_demo_match else "MATCHED"
    return winner, winner_boundary, status, note


def simplify_geojson_for_display(geojson: dict[str, Any], tolerance: float = 0.0005) -> dict[str, Any]:
    """Return a Douglas-Peucker simplified copy of a normalized Polygon/MultiPolygon for map rendering."""
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    if gtype == "Polygon":
        return {"type": "Polygon", "coordinates": [_dp_simplify(ring, tolerance) for ring in coords]}
    if gtype == "MultiPolygon":
        return {
            "type": "MultiPolygon",
            "coordinates": [[_dp_simplify(ring, tolerance) for ring in poly] for poly in coords],
        }
    return geojson


def _ring_geodesic_area_sq_m(ring: list[list[float]]) -> float:
    """Compute geodesic area (m^2) of a closed [lng, lat] ring on WGS84 authalic sphere."""
    if len(ring) < 4:
        return 0.0
    r = 6371007.181  # WGS84 authalic radius in meters
    total = 0.0
    for i in range(len(ring) - 1):
        lng1, lat1 = math.radians(ring[i][0]), math.radians(ring[i][1])
        lng2, lat2 = math.radians(ring[i + 1][0]), math.radians(ring[i + 1][1])
        total += (lng2 - lng1) * (2.0 + math.sin(lat1) + math.sin(lat2))
    return abs(total * (r * r) / 2.0)


def calculate_geojson_area_sq_km(geojson: dict[str, Any]) -> float:
    """Calculate total area in sq. km for a Polygon or MultiPolygon (subtracting holes)."""
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    area_m2 = 0.0
    if gtype == "Polygon" and coords:
        area_m2 += _ring_geodesic_area_sq_m(coords[0])
        for hole in coords[1:]:
            area_m2 -= _ring_geodesic_area_sq_m(hole)
    elif gtype == "MultiPolygon":
        for poly in coords:
            if poly:
                area_m2 += _ring_geodesic_area_sq_m(poly[0])
                for hole in poly[1:]:
                    area_m2 -= _ring_geodesic_area_sq_m(hole)
    return round(max(0.0, area_m2) / 1_000_000.0, 4)


def _haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def calculate_geojson_perimeter_km(geojson: dict[str, Any]) -> float:
    """Calculate exterior ring perimeter in km for Polygon or MultiPolygon."""
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    rings: list[list[list[float]]] = []
    if gtype == "Polygon" and coords:
        rings.append(coords[0])
    elif gtype == "MultiPolygon":
        for poly in coords:
            if poly:
                rings.append(poly[0])
    total = 0.0
    for ring in rings:
        for i in range(len(ring) - 1):
            total += _haversine_km(ring[i][0], ring[i][1], ring[i + 1][0], ring[i + 1][1])
    return round(total, 4)


def build_boundary_validation_report(
    geojson: dict[str, Any],
    bbox: tuple[float, float, float, float],
    *,
    source_crs: str,
) -> dict[str, Any]:
    """Compute a structured validation report (geometry type, vertex count, area, perimeter, bbox, CRS)."""
    gtype = geojson.get("type")
    coords = geojson.get("coordinates") or []
    rings = coords if gtype == "Polygon" else [r for poly in coords for r in poly]
    vertex_count = sum(len(r) for r in rings)
    area_sq_km = calculate_geojson_area_sq_km(geojson)
    perimeter_km = calculate_geojson_perimeter_km(geojson)
    return {
        "geometry_type": gtype,
        "ring_count": len(rings),
        "vertex_count": vertex_count,
        "area_sq_km": area_sq_km,
        "perimeter_km": perimeter_km,
        "area_calculation_crs": "WGS84 Geodesic (R=6371007.181m)",
        "source_crs": source_crs,
        "normalized_crs": "EPSG:4326",
        "bbox": {
            "min_lat": bbox[0],
            "max_lat": bbox[1],
            "min_lng": bbox[2],
            "max_lng": bbox[3],
        },
        "geometry_valid": True,
    }
