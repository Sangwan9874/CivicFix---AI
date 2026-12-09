import React, { useEffect, useMemo, useState } from 'react';
import { GeoJSON, MapContainer, Marker, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet';
import L from 'leaflet';
import { MapPin } from 'lucide-react';
import { pinIcon, useMapTiles, STATUS_PIN_COLORS } from './mapSetup';
import { STATUS_CONFIG } from '../../constants/complaintStatuses';
import { categoryLabel } from '../../constants/civicCategories';
import { listBoundaryMapFeatures } from '../../services/jurisdictionService';
import { formatDate } from '../../utils/formatters';

function FitReportsBounds({ reports, boundaries }) {
  const map = useMap();

  useEffect(() => {
    map.invalidateSize();
    const coords = reports.map((r) => [r.latitude, r.longitude]);
    if (coords.length === 0 && boundaries.length > 0) {
      const bCoords = boundaries.flatMap((b) => [
        [b.min_lat, b.min_lng],
        [b.max_lat, b.max_lng],
      ]);
      const bounds = L.latLngBounds(bCoords);
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 14 });
      return;
    }
    if (coords.length === 0) return;
    if (coords.length === 1 && boundaries.length === 0) {
      map.setView(coords[0], 15);
      return;
    }
    const allCoords = [
      ...coords,
      ...boundaries.flatMap((b) => [
        [b.min_lat, b.min_lng],
        [b.max_lat, b.max_lng],
      ]),
    ];
    const bounds = L.latLngBounds(allCoords);
    map.fitBounds(bounds, { padding: [32, 32], maxZoom: 16 });
  }, [map, reports, boundaries]);

  return null;
}

/**
 * ReportsMapView
 * Spatial map view for filtered reports and jurisdiction boundaries on Citizen,
 * Official, and Super Admin dashboards.
 */
export default function ReportsMapView({
  reports = [],
  onSelectReport,
  boundaries: externalBoundaries = null,
  showEmptyWhenNoReports = true,
}) {
  const tiles = useMapTiles();
  const [fetchedBoundaries, setFetchedBoundaries] = useState([]);

  useEffect(() => {
    if (externalBoundaries !== null) return undefined;
    let active = true;
    listBoundaryMapFeatures().then((res) => {
      if (active && res.ok && Array.isArray(res.data)) {
        setFetchedBoundaries(res.data);
      }
    });
    return () => {
      active = false;
    };
  }, [externalBoundaries]);

  const boundaries = externalBoundaries !== null ? externalBoundaries : fetchedBoundaries;

  const mappable = useMemo(
    () =>
      reports.filter(
        (r) =>
          typeof r.latitude === 'number' &&
          Number.isFinite(r.latitude) &&
          typeof r.longitude === 'number' &&
          Number.isFinite(r.longitude),
      ),
    [reports],
  );

  const statuses = useMemo(
    () => [...new Set(mappable.map((r) => r.status).filter(Boolean))],
    [mappable],
  );

  if (mappable.length === 0 && (showEmptyWhenNoReports || boundaries.length === 0)) {
    return (
      <div className="bg-surface rounded-2xl border border-border p-10 text-center flex flex-col items-center justify-center">
        <div className="w-12 h-12 rounded-xl bg-surface-canvas border border-border flex items-center justify-center mb-3 text-muted">
          <MapPin className="w-5 h-5" />
        </div>
        <h3 className="text-sm font-bold text-navy mb-1">No pinned locations in these reports</h3>
        <p className="text-xs text-muted max-w-md">
          None of the matching reports include map coordinates. Switch to Cards or Table view to inspect them.
        </p>
      </div>
    );
  }

  const center =
    mappable.length > 0
      ? [mappable[0].latitude, mappable[0].longitude]
      : [
          (boundaries[0].min_lat + boundaries[0].max_lat) / 2,
          (boundaries[0].min_lng + boundaries[0].max_lng) / 2,
        ];

  return (
    <div className="relative isolate h-80 sm:h-[440px] lg:h-[520px] rounded-2xl overflow-hidden border border-border shadow-2xs bg-surface">
      <MapContainer
        center={center}
        zoom={13}
        className={`h-full w-full ${tiles.styled ? 'cf-styled' : ''}`}
        scrollWheelZoom={false}
      >
        <TileLayer key={tiles.url} url={tiles.url} attribution={tiles.attribution} />
        <FitReportsBounds reports={mappable} boundaries={boundaries} />

        {boundaries.map((b) => (
          <GeoJSON
            key={`${b.jurisdiction_id}-v${b.boundary_version}`}
            data={b.geojson}
            style={{
              color: b.color_hex || '#059669',
              weight: 2,
              opacity: 0.85,
              fillColor: b.color_hex || '#059669',
              fillOpacity: 0.12,
            }}
          >
            <Tooltip sticky>
              <span className="font-semibold">{b.name}</span> ({b.code})
            </Tooltip>
          </GeoJSON>
        ))}

        {mappable.map((report) => (
          <Marker
            key={report.id}
            position={[report.latitude, report.longitude]}
            icon={pinIcon(STATUS_PIN_COLORS[report.status])}
          >
            <Popup>
              <button
                type="button"
                onClick={() => onSelectReport?.(report)}
                className="font-bold text-[13px] text-left hover:underline cursor-pointer"
              >
                {report.title}
              </button>
              <div className="text-xs text-muted mt-0.5">
                {STATUS_CONFIG[report.status]?.label || report.status} · {categoryLabel(report.category)}
              </div>
              {report.jurisdiction_name && (
                <div className="text-[11px] font-semibold text-emerald-700 mt-0.5">
                  {report.jurisdiction_name}
                </div>
              )}
              {report.location_text && (
                <div className="text-[11px] text-muted mt-1 line-clamp-1">
                  {report.location_text}
                </div>
              )}
              <div className="text-[11px] text-muted mt-1">
                {formatDate(report.created_at)}
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>

      {(statuses.length > 0 || boundaries.length > 0) && (
        <div className="absolute top-3 right-3 z-[1000] max-w-[60%] rounded-xl bg-surface/90 backdrop-blur border border-border shadow-md px-3 py-2 space-y-1 text-[11px] text-navy">
          {statuses.map((status) => (
            <div key={status} className="flex items-center gap-2">
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ background: STATUS_PIN_COLORS[status] }}
              />
              <span>{STATUS_CONFIG[status]?.label || status}</span>
            </div>
          ))}
          {boundaries.length > 0 && (
            <div className="pt-1 mt-1 border-t border-border/60 space-y-1">
              {boundaries.slice(0, 6).map((b) => (
                <div key={b.jurisdiction_id} className="flex items-center gap-2">
                  <span
                    className="w-2.5 h-2.5 rounded-xs shrink-0 border"
                    style={{ background: b.color_hex || '#059669', borderColor: b.color_hex || '#059669' }}
                  />
                  <span className="truncate">{b.name}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
