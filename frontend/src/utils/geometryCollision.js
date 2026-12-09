/**
 * Pure-JS 2D computational geometry helpers for real-time boundary collision
 * prevention in the interactive Leaflet polygon editor.
 */

function pointOnSegment(px, py, ax, ay, bx, by) {
  const eps = 1e-10;
  const cross = (py - ay) * (bx - ax) - (px - ax) * (by - ay);
  if (Math.abs(cross) > eps) return false;
  const dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay);
  if (dot < -eps) return false;
  const lenSq = (bx - ax) ** 2 + (by - ay) ** 2;
  return dot <= lenSq + eps;
}

export function pointStrictlyInsideRing(lat, lng, ringLngLat) {
  if (!Array.isArray(ringLngLat) || ringLngLat.length < 3) return false;
  for (let i = 0; i < ringLngLat.length - 1; i += 1) {
    const [ax, ay] = ringLngLat[i];
    const [bx, by] = ringLngLat[i + 1];
    if (pointOnSegment(lng, lat, ax, ay, bx, by)) return false;
  }
  let inside = false;
  for (let i = 0; i < ringLngLat.length - 1; i += 1) {
    const [x1, y1] = ringLngLat[i];
    const [x2, y2] = ringLngLat[i + 1];
    if ((y1 > lat) !== (y2 > lat) && lng < ((x2 - x1) * (lat - y1)) / (y2 - y1 || 1e-18) + x1) {
      inside = !inside;
    }
  }
  return inside;
}

export function pointStrictlyInsideGeojson(lat, lng, geojson) {
  if (!geojson || !geojson.type || !Array.isArray(geojson.coordinates)) return false;
  const checkPoly = (rings) => {
    if (!rings || !rings[0] || !pointStrictlyInsideRing(lat, lng, rings[0])) return false;
    for (let i = 1; i < rings.length; i += 1) {
      if (pointStrictlyInsideRing(lat, lng, rings[i])) return false;
    }
    return true;
  };
  if (geojson.type === 'Polygon') return checkPoly(geojson.coordinates);
  if (geojson.type === 'MultiPolygon') return geojson.coordinates.some((p) => checkPoly(p));
  return false;
}

function segmentsStrictlyCross(a1, a2, b1, b2) {
  const orient = (p, q, r) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]);
  const o1 = orient(a1, a2, b1);
  const o2 = orient(a1, a2, b2);
  const o3 = orient(b1, b2, a1);
  const o4 = orient(b1, b2, a2);
  const eps = 1e-11;
  return o1 * o2 < -eps && o3 * o4 < -eps;
}

function iterOuterRings(geojson) {
  if (!geojson || !Array.isArray(geojson.coordinates)) return [];
  if (geojson.type === 'Polygon' && geojson.coordinates[0]) return [geojson.coordinates[0]];
  if (geojson.type === 'MultiPolygon') return geojson.coordinates.map((p) => p[0]).filter(Boolean);
  return [];
}

function interiorSamples(geojson) {
  const samples = [];
  for (const ring of iterOuterRings(geojson)) {
    const pts = ring.length > 1 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]
      ? ring.slice(0, -1)
      : ring;
    if (pts.length < 3) continue;
    const cx = pts.reduce((s, p) => s + p[0], 0) / pts.length;
    const cy = pts.reduce((s, p) => s + p[1], 0) / pts.length;
    if (pointStrictlyInsideGeojson(cy, cx, geojson)) samples.push([cy, cx]);
  }
  return samples;
}

export function polygonsInteriorOverlap(geojsonA, geojsonB) {
  const ringsA = iterOuterRings(geojsonA);
  const ringsB = iterOuterRings(geojsonB);

  for (const ra of ringsA) {
    for (let i = 0; i < ra.length - 1; i += 1) {
      const a1 = ra[i];
      const a2 = ra[i + 1];
      for (const rb of ringsB) {
        for (let j = 0; j < rb.length - 1; j += 1) {
          if (segmentsStrictlyCross(a1, a2, rb[j], rb[j + 1])) return 'edge_crossing';
        }
      }
    }
  }

  for (const ra of ringsA) {
    for (let i = 0; i < ra.length - 1; i += 1) {
      if (pointStrictlyInsideGeojson(ra[i][1], ra[i][0], geojsonB)) return 'interior_overlap';
      const mlng = (ra[i][0] + ra[i + 1][0]) / 2;
      const mlat = (ra[i][1] + ra[i + 1][1]) / 2;
      if (pointStrictlyInsideGeojson(mlat, mlng, geojsonB)) return 'interior_overlap';
    }
  }

  for (const rb of ringsB) {
    for (let j = 0; j < rb.length - 1; j += 1) {
      if (pointStrictlyInsideGeojson(rb[j][1], rb[j][0], geojsonA)) return 'containment';
      const mlng = (rb[j][0] + rb[j + 1][0]) / 2;
      const mlat = (rb[j][1] + rb[j + 1][1]) / 2;
      if (pointStrictlyInsideGeojson(mlat, mlng, geojsonA)) return 'containment';
    }
  }

  for (const [lat, lng] of interiorSamples(geojsonA)) {
    if (pointStrictlyInsideGeojson(lat, lng, geojsonB)) return 'containment';
  }
  for (const [lat, lng] of interiorSamples(geojsonB)) {
    if (pointStrictlyInsideGeojson(lat, lng, geojsonA)) return 'containment';
  }
  return null;
}

export function findVertexCollision(lat, lng, lockedBoundaries = []) {
  for (const b of lockedBoundaries) {
    if (pointStrictlyInsideGeojson(lat, lng, b.geojson)) {
      return b;
    }
  }
  return null;
}

export function findEdgeCollision(ptA, ptB, lockedBoundaries = []) {
  const a1 = [ptA[1], ptA[0]];
  const a2 = [ptB[1], ptB[0]];
  const mlat = (ptA[0] + ptB[0]) / 2;
  const mlng = (ptA[1] + ptB[1]) / 2;
  for (const b of lockedBoundaries) {
    if (pointStrictlyInsideGeojson(mlat, mlng, b.geojson)) return b;
    for (const rb of iterOuterRings(b.geojson)) {
      for (let j = 0; j < rb.length - 1; j += 1) {
        if (segmentsStrictlyCross(a1, a2, rb[j], rb[j + 1])) return b;
      }
    }
  }
  return null;
}

export function findGeojsonOverlaps(geojson, lockedBoundaries = []) {
  if (!geojson) return [];
  const conflicts = [];
  for (const b of lockedBoundaries) {
    const reason = polygonsInteriorOverlap(geojson, b.geojson);
    if (reason) {
      conflicts.push({
        jurisdiction_id: b.jurisdiction_id,
        jurisdiction_name: b.jurisdiction_name,
        jurisdiction_code: b.jurisdiction_code,
        conflict_reason: reason,
      });
    }
  }
  return conflicts;
}
