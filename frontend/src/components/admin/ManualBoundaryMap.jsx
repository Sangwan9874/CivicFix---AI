import React, { useCallback, useEffect, useMemo, useState } from 'react';
import L from 'leaflet';
import { MapContainer, Marker, Polygon, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet';
import {
  AlertTriangle,
  CheckCircle2,
  Layers,
  Lock,
  MousePointerClick,
  Plus,
  RotateCcw,
  Save,
  Search,
  Trash2,
  Undo2,
  X,
} from 'lucide-react';
import { useMapTiles } from '../reports/mapSetup';
import {
  adminCreateManualBoundary,
  adminGetOfficialBoundary,
  adminListLockedBoundaries,
  adminSaveOfficialBoundary,
} from '../../services/jurisdictionService';
import { errorText } from '../../services/apiClient';
import {
  findEdgeCollision,
  findGeojsonOverlaps,
  findVertexCollision,
} from '../../utils/geometryCollision';

const EARTH_RADIUS_M = 6378137;

function ringAreaSqMeters(ringLatLng) {
  if (!Array.isArray(ringLatLng) || ringLatLng.length < 3) return 0;
  const closed = [...ringLatLng, ringLatLng[0]];
  let total = 0;
  for (let i = 0; i < closed.length - 1; i += 1) {
    const [lat1, lng1] = closed[i];
    const [lat2, lng2] = closed[i + 1];
    const phi1 = (lat1 * Math.PI) / 180;
    const phi2 = (lat2 * Math.PI) / 180;
    const dLam = ((lng2 - lng1) * Math.PI) / 180;
    total += dLam * (2 + Math.sin(phi1) + Math.sin(phi2));
  }
  return Math.abs((total * EARTH_RADIUS_M * EARTH_RADIUS_M) / 2);
}

export function calculatePartsAreaSqKm(parts) {
  if (!Array.isArray(parts) || parts.length === 0) return 0;
  const sqMeters = parts.reduce((sum, ring) => sum + ringAreaSqMeters(ring), 0);
  return Number((sqMeters / 1_000_000).toFixed(4));
}

export function geojsonToParts(geojson) {
  if (!geojson || !geojson.type || !Array.isArray(geojson.coordinates)) return [];
  const toLatLngRing = (ring) => {
    const pts = ring.map(([lng, lat]) => [Number(lat), Number(lng)]);
    if (
      pts.length > 1 &&
      Math.abs(pts[0][0] - pts[pts.length - 1][0]) < 1e-9 &&
      Math.abs(pts[0][1] - pts[pts.length - 1][1]) < 1e-9
    ) {
      pts.pop();
    }
    return pts;
  };
  if (geojson.type === 'Polygon' && geojson.coordinates[0]) {
    return [toLatLngRing(geojson.coordinates[0])];
  }
  if (geojson.type === 'MultiPolygon') {
    return geojson.coordinates
      .filter((poly) => Array.isArray(poly) && Array.isArray(poly[0]))
      .map((poly) => toLatLngRing(poly[0]));
  }
  return [];
}

export function partsToGeojson(parts) {
  const validParts = parts.filter((ring) => Array.isArray(ring) && ring.length >= 3);
  if (validParts.length === 0) return null;
  const toClosedLngLat = (ring) => [
    ...ring.map(([lat, lng]) => [Number(lng.toFixed(7)), Number(lat.toFixed(7))]),
    [Number(ring[0][1].toFixed(7)), Number(ring[0][0].toFixed(7))],
  ];
  if (validParts.length === 1) {
    return { type: 'Polygon', coordinates: [toClosedLngLat(validParts[0])] };
  }
  return {
    type: 'MultiPolygon',
    coordinates: validParts.map((ring) => [toClosedLngLat(ring)]),
  };
}

function vertexIcon(isDeleteMode) {
  return L.divIcon({
    className: 'civicfix-vertex-handle',
    html: `<div style="width:14px;height:14px;border-radius:9999px;background:${
      isDeleteMode ? '#e11d48' : '#059669'
    };border:2px solid #ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.45);cursor:${
      isDeleteMode ? 'pointer' : 'grab'
    };"></div>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7],
  });
}

const midpointIcon = L.divIcon({
  className: 'civicfix-midpoint-handle',
  html: '<div style="width:10px;height:10px;border-radius:9999px;background:#ffffff;border:2px solid #059669;opacity:0.85;cursor:pointer;"></div>',
  iconSize: [10, 10],
  iconAnchor: [5, 5],
});

function MapClickDrawer({ enabled, onAddPoint }) {
  useMapEvents({
    click(e) {
      if (enabled) {
        onAddPoint([e.latlng.lat, e.latlng.lng]);
      }
    },
  });
  return null;
}

function FitBoundaryView({ parts, center }) {
  const map = useMap();
  useEffect(() => {
    const allPts = parts.flat();
    if (allPts.length >= 3) {
      const bounds = L.latLngBounds(allPts);
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [36, 36], maxZoom: 16 });
        return;
      }
    }
    if (center) {
      map.setView(center, 14);
    }
  }, [center, map]); // intentionally fit on load/recenter only
  return null;
}

export default function ManualBoundaryMap({
  jurisdictionId = null,
  officialUserId = null,
  excludeJurisdictionId = null,
  onSaved,
  onCancel,
  embedded = false,
  externalGeojson = null,
  onGeometryChange,
}) {
  const tiles = useMapTiles();
  const [loading, setLoading] = useState(Boolean(officialUserId));
  const [meta, setMeta] = useState(null); // { authority, current_boundary, version_count }
  const [lockedBoundaries, setLockedBoundaries] = useState([]);
  const [showLocked, setShowLocked] = useState(true);
  const [savedParts, setSavedParts] = useState([]);
  const [parts, setParts] = useState([]);
  const [activePartIndex, setActivePartIndex] = useState(0);
  const [history, setHistory] = useState([]);
  const [mode, setMode] = useState('edit'); // 'edit' | 'add' | 'delete'
  const [searchQuery, setSearchQuery] = useState('');
  const [center, setCenter] = useState([30.515, 76.659]);
  const [saving, setSaving] = useState(false);
  const [confirmSave, setConfirmSave] = useState(false);
  const [error, setError] = useState('');
  const [savedBoundary, setSavedBoundary] = useState(null);

  const loadOfficialBoundary = useCallback(async () => {
    if (!officialUserId) return;
    setLoading(true);
    setError('');
    const res = await adminGetOfficialBoundary(officialUserId);
    setLoading(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setMeta(res.data);
    const loadedParts = geojsonToParts(res.data?.current_boundary?.geojson);
    setSavedParts(loadedParts);
    setParts(loadedParts);
    setActivePartIndex(0);
    setHistory([]);
    setConfirmSave(false);
    setMode(loadedParts.length > 0 ? 'edit' : 'add');
    if (loadedParts[0]?.[0]) {
      setCenter(loadedParts[0][0]);
    }
  }, [officialUserId]);

  useEffect(() => {
    loadOfficialBoundary();
  }, [loadOfficialBoundary]);

  const effectiveExcludeId = meta?.authority?.id || jurisdictionId || excludeJurisdictionId || null;

  useEffect(() => {
    let cancelled = false;
    adminListLockedBoundaries(effectiveExcludeId).then((res) => {
      if (!cancelled && res.ok && Array.isArray(res.data)) {
        setLockedBoundaries(res.data);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [effectiveExcludeId]);

  useEffect(() => {
    if (externalGeojson) {
      const extParts = geojsonToParts(externalGeojson);
      if (extParts.length > 0) {
        setParts(extParts);
        setActivePartIndex(0);
        setHistory([]);
        setMode('edit');
        if (extParts[0]?.[0]) {
          setCenter(extParts[0][0]);
        }
      }
    }
  }, [externalGeojson]);

  const commitParts = (updater) => {
    setParts((prev) => {
      const next = typeof updater === 'function' ? updater(prev) : updater;
      setHistory((h) => [...h.slice(-24), prev]);
      return next;
    });
    setConfirmSave(false);
    setSavedBoundary(null);
  };

  const handleAddVertex = (latlng) => {
    const vHit = findVertexCollision(latlng[0], latlng[1], lockedBoundaries);
    if (vHit) {
      setError(
        `Boundary overlaps an existing authority: ${vHit.jurisdiction_name}. This area is excluded from the new boundary.`,
      );
      return;
    }
    const curRing = parts[Math.min(activePartIndex, Math.max(0, parts.length - 1))] || [];
    if (curRing.length > 0) {
      const eHit = findEdgeCollision(curRing[curRing.length - 1], latlng, lockedBoundaries);
      if (eHit) {
        setError(
          `Edge crosses an existing authority: ${eHit.jurisdiction_name}. This area is excluded from the new boundary.`,
        );
        return;
      }
    }
    setError('');
    commitParts((prev) => {
      if (prev.length === 0) {
        setActivePartIndex(0);
        return [[latlng]];
      }
      const idx = Math.min(activePartIndex, prev.length - 1);
      return prev.map((ring, i) => (i === idx ? [...ring, latlng] : ring));
    });
  };

  const handleDragVertex = (partIdx, vertexIdx, newLatLng) => {
    const vHit = findVertexCollision(newLatLng[0], newLatLng[1], lockedBoundaries);
    if (vHit) {
      setError(
        `Boundary overlaps an existing authority: ${vHit.jurisdiction_name}. This area is excluded from the new boundary.`,
      );
      setParts((prev) => [...prev]); // force marker snap-back
      return;
    }
    const ring = parts[partIdx] || [];
    if (ring.length >= 2) {
      const prevPt = ring[(vertexIdx - 1 + ring.length) % ring.length];
      const nextPt = ring[(vertexIdx + 1) % ring.length];
      const eHit =
        findEdgeCollision(prevPt, newLatLng, lockedBoundaries) ||
        findEdgeCollision(newLatLng, nextPt, lockedBoundaries);
      if (eHit) {
        setError(
          `Edge crosses an existing authority: ${eHit.jurisdiction_name}. This area is excluded from the new boundary.`,
        );
        setParts((prev) => [...prev]);
        return;
      }
    }
    setError('');
    commitParts((prev) =>
      prev.map((r, pIdx) =>
        pIdx === partIdx
          ? r.map((pt, vIdx) => (vIdx === vertexIdx ? newLatLng : pt))
          : r
      )
    );
  };

  const handleInsertMidpoint = (partIdx, afterIdx, midpoint) => {
    commitParts((prev) =>
      prev.map((ring, pIdx) => {
        if (pIdx !== partIdx) return ring;
        const copy = [...ring];
        copy.splice(afterIdx + 1, 0, midpoint);
        return copy;
      })
    );
  };

  const handleDeleteVertex = (partIdx, vertexIdx) => {
    const targetRing = parts[partIdx] || [];
    if (targetRing.length <= 3) {
      setError('A polygon must keep at least 3 vertices.');
      return;
    }
    setError('');
    commitParts((prev) =>
      prev.map((ring, pIdx) =>
        pIdx === partIdx ? ring.filter((_, vIdx) => vIdx !== vertexIdx) : ring
      )
    );
  };

  const handleAddPolygonPart = () => {
    commitParts((prev) => {
      const next = [...prev, []];
      setActivePartIndex(next.length - 1);
      return next;
    });
    setMode('add');
  };

  const handleUndo = () => {
    if (history.length === 0) return;
    const previous = history[history.length - 1];
    setHistory((h) => h.slice(0, -1));
    setParts(previous);
    setActivePartIndex((idx) => Math.max(0, Math.min(idx, previous.length - 1)));
    setConfirmSave(false);
  };

  const handleResetToSaved = () => {
    setParts(savedParts);
    setActivePartIndex(0);
    setHistory([]);
    setConfirmSave(false);
    setError('');
  };

  const handleSearch = async () => {
    const q = searchQuery.trim();
    if (!q) return;
    setError('');
    const coordMatch = q.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (coordMatch) {
      const lat = Number(coordMatch[1]);
      const lng = Number(coordMatch[2]);
      if (lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
        setCenter([lat, lng]);
        return;
      }
    }
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(q)}`,
      );
      const data = await res.json();
      if (Array.isArray(data) && data.length > 0) {
        setCenter([Number(data[0].lat), Number(data[0].lon)]);
      } else {
        setError('Location not found. Try city, locality, or "lat, lng" coordinates.');
      }
    } catch {
      setError('Location search failed. Pan directly or enter "lat, lng".');
    }
  };

  const liveAreaSqKm = useMemo(() => calculatePartsAreaSqKm(parts), [parts]);
  const totalVertices = useMemo(() => parts.reduce((sum, ring) => sum + ring.length, 0), [parts]);
  const currentGeojson = useMemo(() => partsToGeojson(parts), [parts]);
  const liveOverlaps = useMemo(
    () => findGeojsonOverlaps(currentGeojson, lockedBoundaries),
    [currentGeojson, lockedBoundaries],
  );

  useEffect(() => {
    if (onGeometryChange) {
      onGeometryChange(currentGeojson, liveAreaSqKm, totalVertices, liveOverlaps);
    }
  }, [currentGeojson, liveAreaSqKm, totalVertices, liveOverlaps, onGeometryChange]);

  const handleConfirmAndSave = async () => {
    const geojson = partsToGeojson(parts);
    if (!geojson) {
      setError('Draw at least 3 vertices on the map to form a valid closed polygon.');
      return;
    }
    setSaving(true);
    setError('');

    const res = officialUserId
      ? await adminSaveOfficialBoundary(officialUserId, { geojson, source_crs: 'EPSG:4326' })
      : await adminCreateManualBoundary(jurisdictionId, {
          geojson,
          source: 'Manual Map Selection (MANUALLY_DEFINED_PENDING_VERIFICATION)',
          source_crs: 'EPSG:4326',
        });

    setSaving(false);
    setConfirmSave(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setSavedBoundary(res.data);
    const newParts = geojsonToParts(res.data?.geojson);
    if (newParts.length > 0) {
      setSavedParts(newParts);
      setParts(newParts);
      setHistory([]);
    }
    if (officialUserId) {
      await loadOfficialBoundary();
    }
    try {
      window.localStorage.setItem('civicfix:boundary-updated', String(Date.now()));
      window.dispatchEvent(new CustomEvent('civicfix:admin-updated'));
      if (typeof BroadcastChannel !== 'undefined') {
        const ch = new BroadcastChannel('civicfix-boundary-sync');
        ch.postMessage({ type: 'boundary-updated', ts: Date.now() });
        ch.close();
      }
    } catch {
      // ignore storage/channel errors in restricted contexts
    }
    if (onSaved) onSaved(res.data);
  };

  const vHandle = useMemo(() => vertexIcon(mode === 'delete'), [mode]);
  const activeRing = parts[activePartIndex] || [];

  if (loading) {
    return (
      <div className="p-4 rounded-xl border border-border bg-surface text-xs text-muted">
        Loading assigned authority boundary...
      </div>
    );
  }

  return (
    <div className="space-y-3 p-4 rounded-2xl border border-border bg-surface shadow-2xs">
      {/* Authority & Boundary Metadata Header */}
      {meta?.authority && (
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 p-3 rounded-xl bg-surface-canvas border border-border text-xs">
          <div className="sm:col-span-2">
            <div className="text-[10px] font-bold uppercase tracking-wider text-muted">Authority</div>
            <div className="font-extrabold text-navy">{meta.authority.name}</div>
          </div>
          <div>
            <div className="text-[10px] font-bold uppercase tracking-wider text-muted">Authority Type</div>
            <div className="font-semibold text-navy capitalize">
              {meta.authority.authority_type.replace(/_/g, ' ')}
            </div>
          </div>
          <div>
            <div className="text-[10px] font-bold uppercase tracking-wider text-muted">Version &amp; Status</div>
            <div className="font-semibold text-navy">
              {meta.current_boundary
                ? `v${meta.current_boundary.version} · ${meta.current_boundary.verification_status}`
                : 'No saved boundary'}
            </div>
          </div>
          <div>
            <div className="text-[10px] font-bold uppercase tracking-wider text-muted">Calculated Area</div>
            <div className="font-mono font-bold text-emerald-700">{liveAreaSqKm.toFixed(4)} km²</div>
          </div>
        </div>
      )}

      {/* Editing Instructions */}
      <div className="text-[11px] text-muted bg-emerald-50/50 border border-emerald-200/80 rounded-xl px-3 py-2">
        <strong>Instructions:</strong> Drag green vertex handles to reshape the boundary, click small white edge midpoints to insert vertices, switch to <strong>Add Vertex</strong> to click new points on the map, or use <strong>Delete Vertex</strong> to remove unwanted corners.
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <div className="flex-1 min-w-0 w-full sm:w-auto sm:min-w-[190px] flex flex-wrap sm:flex-nowrap gap-1.5">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search locality or '30.5157, 76.6592'..."
            className="flex-1 px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy"
          />
          <button
            type="button"
            onClick={handleSearch}
            className="px-2.5 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-semibold inline-flex items-center gap-1 cursor-pointer"
          >
            <Search className="w-3.5 h-3.5" />
            Find
          </button>
        </div>

        <button
          type="button"
          onClick={() => setMode('edit')}
          className={`px-2.5 py-1.5 rounded-lg font-semibold inline-flex items-center gap-1 cursor-pointer ${
            mode === 'edit' ? 'bg-primary text-white' : 'border border-border bg-surface-canvas text-navy'
          }`}
        >
          <MousePointerClick className="w-3.5 h-3.5" />
          Move / Reshape
        </button>

        <button
          type="button"
          onClick={() => setMode('add')}
          className={`px-2.5 py-1.5 rounded-lg font-semibold inline-flex items-center gap-1 cursor-pointer ${
            mode === 'add' ? 'bg-primary text-white' : 'border border-border bg-surface-canvas text-navy'
          }`}
        >
          <Plus className="w-3.5 h-3.5" />
          Add Vertex
        </button>

        <button
          type="button"
          onClick={() => setMode('delete')}
          className={`px-2.5 py-1.5 rounded-lg font-semibold inline-flex items-center gap-1 cursor-pointer ${
            mode === 'delete'
              ? 'bg-rose-600 text-white'
              : 'border border-rose-200 bg-surface-canvas text-rose-700'
          }`}
        >
          <Trash2 className="w-3.5 h-3.5" />
          Delete Vertex
        </button>

        <button
          type="button"
          onClick={handleAddPolygonPart}
          className="px-2.5 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-semibold inline-flex items-center gap-1 cursor-pointer"
        >
          <Layers className="w-3.5 h-3.5" />
          + Polygon Section
        </button>

        <button
          type="button"
          onClick={handleUndo}
          disabled={history.length === 0}
          className="px-2.5 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer"
        >
          <Undo2 className="w-3.5 h-3.5" />
          Undo
        </button>

        <button
          type="button"
          onClick={handleResetToSaved}
          disabled={savedParts.length === 0 && parts.length === 0}
          className="px-2.5 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          Reset
        </button>

        <button
          type="button"
          onClick={() => commitParts([])}
          disabled={parts.length === 0}
          className="px-2.5 py-1.5 rounded-lg border border-rose-200 bg-surface-canvas text-rose-700 inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
          Clear
        </button>
      </div>

      {/* MultiPolygon Part Selector */}
      {parts.length > 1 && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="font-bold text-muted">Polygon Sections:</span>
          {parts.map((_, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setActivePartIndex(idx)}
              className={`px-2.5 py-1 rounded-lg font-bold cursor-pointer ${
                activePartIndex === idx
                  ? 'bg-emerald-600 text-white'
                  : 'border border-border bg-surface-canvas text-navy'
              }`}
            >
              Part {idx + 1}
            </button>
          ))}
        </div>
      )}

      {/* Boundary Legend & Visibility Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-surface-canvas border border-border text-[11px]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5 font-semibold text-navy">
            <span className="w-3 h-3 rounded-sm border-2 border-dashed border-slate-500 bg-slate-400/20 inline-block" />
            Locked Authorities ({lockedBoundaries.length})
          </span>
          <span className="inline-flex items-center gap-1.5 font-semibold text-navy">
            <span className="w-3 h-3 rounded-sm border-2 border-emerald-600 bg-emerald-500/25 inline-block" />
            Editable Boundary
          </span>
          <span className="inline-flex items-center gap-1.5 font-semibold text-navy">
            <span className="w-3 h-3 rounded-sm border-2 border-rose-600 bg-rose-500/25 inline-block" />
            Overlap / Conflict
          </span>
        </div>
        <label className="inline-flex items-center gap-1.5 font-semibold text-navy cursor-pointer">
          <input
            type="checkbox"
            checked={showLocked}
            onChange={(e) => setShowLocked(e.target.checked)}
            className="rounded border-border text-emerald-600"
          />
          <Lock className="w-3 h-3 text-muted" />
          <span>Show Existing Boundaries</span>
        </label>
      </div>

      {/* Interactive Map */}
      <div className="h-[340px] w-full rounded-xl overflow-hidden border border-border relative z-0">
        <MapContainer center={center} zoom={14} className="h-full w-full">
          <TileLayer url={tiles.url} attribution={tiles.attribution} />
          <FitBoundaryView parts={parts} center={center} />
          <MapClickDrawer enabled={mode === 'add'} onAddPoint={handleAddVertex} />

          {/* Locked non-editable existing authority boundaries */}
          {showLocked &&
            lockedBoundaries.map((lb) =>
              geojsonToParts(lb.geojson).map((ring, rIdx) =>
                ring.length >= 3 ? (
                  <Polygon
                    key={`locked-${lb.jurisdiction_id}-${rIdx}`}
                    positions={ring}
                    pathOptions={{
                      color: '#475569',
                      weight: 2,
                      dashArray: '6 4',
                      fillColor: '#64748b',
                      fillOpacity: 0.16,
                    }}
                  >
                    <Tooltip sticky>
                      {lb.jurisdiction_name} (Locked · {lb.verification_status})
                    </Tooltip>
                  </Polygon>
                ) : null,
              ),
            )}

          {parts.map((ring, pIdx) =>
            ring.length >= 3 ? (
              <Polygon
                key={`poly-${pIdx}`}
                positions={ring}
                pathOptions={{
                  color:
                    liveOverlaps.length > 0
                      ? '#e11d48'
                      : pIdx === activePartIndex
                        ? '#059669'
                        : '#0f766e',
                  weight: pIdx === activePartIndex ? 3 : 2,
                  fillOpacity: liveOverlaps.length > 0 ? 0.28 : pIdx === activePartIndex ? 0.22 : 0.12,
                }}
              />
            ) : null
          )}

          {/* Active part draggable / deletable vertices */}
          {activeRing.map((pt, vIdx) => (
            <Marker
              key={`v-${activePartIndex}-${vIdx}-${pt[0]}-${pt[1]}`}
              position={pt}
              icon={vHandle}
              draggable={mode !== 'delete'}
              eventHandlers={{
                dragend: (e) => {
                  const ll = e.target.getLatLng();
                  handleDragVertex(activePartIndex, vIdx, [ll.lat, ll.lng]);
                },
                click: () => {
                  if (mode === 'delete') {
                    handleDeleteVertex(activePartIndex, vIdx);
                  }
                },
              }}
            />
          ))}

          {/* Midpoint insertion handles on active polygon */}
          {mode !== 'delete' &&
            activeRing.length >= 3 &&
            activeRing.map((pt, vIdx) => {
              const nextPt = activeRing[(vIdx + 1) % activeRing.length];
              const mid = [(pt[0] + nextPt[0]) / 2, (pt[1] + nextPt[1]) / 2];
              return (
                <Marker
                  key={`mid-${activePartIndex}-${vIdx}`}
                  position={mid}
                  icon={midpointIcon}
                  eventHandlers={{
                    click: () => handleInsertMidpoint(activePartIndex, vIdx, mid),
                  }}
                />
              );
            })}
        </MapContainer>
      </div>

      {/* Footer: Stats & Save Confirmation */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="text-muted">
          Vertices: <strong className="text-navy">{totalVertices}</strong> · Sections:{' '}
          <strong className="text-navy">{parts.length}</strong> · Area:{' '}
          <strong className="font-mono text-navy">{liveAreaSqKm.toFixed(4)} km²</strong> ·{' '}
          <span className={parts.some((r) => r.length >= 3) ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold'}>
            {parts.some((r) => r.length >= 3) ? 'Valid Polygon Ready' : 'Draw at least 3 vertices'}
          </span>
        </div>

        {!embedded && (
        <div className="flex flex-wrap items-center gap-2">
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              className="px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-semibold inline-flex items-center gap-1 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
              Cancel
            </button>
          )}
          {!confirmSave ? (
            <button
              type="button"
              onClick={() => setConfirmSave(true)}
              disabled={saving || parts.every((r) => r.length < 3) || liveOverlaps.length > 0}
              className="px-3.5 py-1.5 rounded-lg bg-primary text-white font-bold inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
            >
              <Save className="w-3.5 h-3.5" />
              Save Updated Boundary
            </button>
          ) : (
            <div className="flex items-center gap-2 bg-amber-50 border border-amber-300 rounded-lg px-2.5 py-1">
              <span className="text-amber-900 font-semibold">
                Save new version ({liveAreaSqKm.toFixed(4)} km²)?
              </span>
              <button
                type="button"
                onClick={handleConfirmAndSave}
                disabled={saving}
                className="px-2.5 py-1 rounded bg-emerald-700 text-white font-bold cursor-pointer disabled:opacity-50"
              >
                {saving ? 'Saving...' : 'Confirm Save'}
              </button>
              <button
                type="button"
                onClick={() => setConfirmSave(false)}
                className="px-2 py-1 rounded border border-border bg-white text-navy font-semibold cursor-pointer"
              >
                Back
              </button>
            </div>
          )}
        </div>
        )}
      </div>

      {liveOverlaps.length > 0 && (
        <div className="text-xs text-rose-800 bg-rose-50 border border-rose-300 rounded-lg px-3 py-2 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <span>
            <strong>Boundary Conflict:</strong> Boundary overlaps an existing authority:{' '}
            {liveOverlaps.map((o) => o.jurisdiction_name).join(', ')}. This area is excluded from the new boundary.
          </span>
        </div>
      )}

      {error && (
        <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
          {error}
        </div>
      )}

      {savedBoundary && (
        <div className="text-xs text-emerald-900 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
          <span>
            Saved boundary <strong>v{savedBoundary.version}</strong> ({savedBoundary.verification_status}) · Area:{' '}
            <strong>{savedBoundary.area_sq_km ?? liveAreaSqKm} km²</strong>. Previous versions remain preserved.
          </span>
        </div>
      )}
    </div>
  );
}
