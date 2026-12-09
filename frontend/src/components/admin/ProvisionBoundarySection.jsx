import React, { useCallback, useMemo, useState } from 'react';
import { CheckCircle2, FileUp, ListPlus, MapPin, Plus, Trash2 } from 'lucide-react';
import ManualBoundaryMap from './ManualBoundaryMap';
import { NoteBox, btnPrimary } from '../reports/ui';
import { adminParseBoundaryPreview } from '../../services/jurisdictionService';
import { errorText } from '../../services/apiClient';

const INPUT_METHODS = [
  { id: 'draw', label: 'A. Draw Boundary on Map', icon: MapPin, sourceMethod: 'MANUAL_MAP' },
  { id: 'upload', label: 'B. Upload LGD / GIS Data', icon: FileUp, sourceMethod: 'LGD_GIS_UPLOAD' },
  { id: 'coords', label: 'C. Enter Coordinates Manually', icon: ListPlus, sourceMethod: 'COORDINATE_IMPORT' },
];

export default function ProvisionBoundarySection({
  jurisdictions = [],
  value,
  onChange,
}) {
  const [method, setMethod] = useState('draw');
  const [uploadBusy, setUploadBusy] = useState(false);
  const [parseError, setParseError] = useState('');
  const [coordRows, setCoordRows] = useState([
    { lat: '', lng: '' },
    { lat: '', lng: '' },
    { lat: '', lng: '' },
  ]);

  const update = useCallback(
    (patch) => {
      onChange((prev) => ({ ...prev, ...patch }));
    },
    [onChange],
  );

  const filteredAuthorities = useMemo(() => {
    if (!value.authority_type) return [];
    return jurisdictions.filter((j) =>
      value.authority_type === 'institution'
        ? j.authority_type === 'institution'
        : j.authority_type !== 'institution',
    );
  }, [jurisdictions, value.authority_type]);

  const excludeJurId =
    value.authority_mode === 'existing' && value.jurisdiction_id ? value.jurisdiction_id : null;

  const handleValidateGeojson = async (geojson, sourceMethod, sourceFilename = null) => {
    if (!geojson) {
      update({ validatedPreview: null, confirmed: false });
      return;
    }
    setParseError('');
    const fd = new FormData();
    fd.append('geojson_json', JSON.stringify(geojson));
    if (excludeJurId) fd.append('exclude_jurisdiction_id', excludeJurId);
    const res = await adminParseBoundaryPreview(fd);
    if (!res.ok) {
      setParseError(errorText(res.error));
      update({ validatedPreview: null, confirmed: false });
      return;
    }
    if (res.data.has_overlap) {
      setParseError(res.data.overlap_message || 'Boundary overlaps an existing authority.');
    }
    update({
      validatedPreview: {
        ...res.data,
        source_method: sourceMethod,
        source_filename: sourceFilename || res.data.source_filename || null,
      },
      confirmed: false,
    });
  };

  const handleMapGeometryChange = useCallback(
    (geojson, areaSqKm, vertexCount) => {
      if (method !== 'draw') return;
      if (!geojson) {
        update({ validatedPreview: null, confirmed: false });
        return;
      }
      update({
        validatedPreview: {
          valid: false,
          geojson,
          geometry_type: geojson.type,
          area_sq_km: areaSqKm,
          vertex_count: vertexCount,
          source_crs: 'EPSG:4326',
          source_method: 'MANUAL_MAP',
          source_filename: null,
        },
        confirmed: false,
      });
    },
    [method, update],
  );

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadBusy(true);
    setParseError('');
    const fd = new FormData();
    fd.append('file', file);
    if (excludeJurId) fd.append('exclude_jurisdiction_id', excludeJurId);
    const res = await adminParseBoundaryPreview(fd);
    setUploadBusy(false);
    if (!res.ok) {
      setParseError(errorText(res.error));
      update({ validatedPreview: null, confirmed: false });
      return;
    }
    if (res.data.has_overlap) {
      setParseError(res.data.overlap_message || 'Boundary overlaps an existing authority.');
    }
    update({
      validatedPreview: res.data,
      confirmed: false,
    });
  };

  const handlePreviewManualCoords = async () => {
    const parsed = [];
    for (let i = 0; i < coordRows.length; i += 1) {
      const lat = Number(coordRows[i].lat);
      const lng = Number(coordRows[i].lng);
      if (
        coordRows[i].lat.trim() === '' ||
        coordRows[i].lng.trim() === '' ||
        Number.isNaN(lat) ||
        Number.isNaN(lng)
      ) {
        setParseError(`Enter valid numeric Latitude and Longitude on row ${i + 1}.`);
        return;
      }
      parsed.push([lat, lng]);
    }
    if (parsed.length < 3) {
      setParseError('Enter at least 3 coordinate pairs to form a polygon.');
      return;
    }
    setUploadBusy(true);
    setParseError('');
    const fd = new FormData();
    fd.append('coordinates_json', JSON.stringify(parsed));
    if (excludeJurId) fd.append('exclude_jurisdiction_id', excludeJurId);
    const res = await adminParseBoundaryPreview(fd);
    setUploadBusy(false);
    if (!res.ok) {
      setParseError(errorText(res.error));
      update({ validatedPreview: null, confirmed: false });
      return;
    }
    if (res.data.has_overlap) {
      setParseError(res.data.overlap_message || 'Boundary overlaps an existing authority.');
    }
    update({
      validatedPreview: {
        ...res.data,
        source_method: 'COORDINATE_IMPORT',
      },
      confirmed: false,
    });
  };

  const preview = value.validatedPreview;

  return (
    <div className="space-y-3 p-4 rounded-2xl border border-border bg-surface-canvas text-xs">
      <div>
        <div className="text-xs font-semibold text-navy">
          Jurisdiction boundary configuration <span className="text-rose-500">*</span>
        </div>
        <p className="text-[11px] text-muted mt-0.5">
          Define and confirm the authority and geographical boundary while creating this official account.
        </p>
      </div>

      <div className="space-y-4 pt-2 border-t border-border">
          {/* Boundary Input Method Tabs */}
          <div className="flex flex-wrap gap-2">
            {INPUT_METHODS.map((m) => {
              const Icon = m.icon;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => {
                    setMethod(m.id);
                    setParseError('');
                  }}
                  className={`px-3 py-1.5 rounded-xl font-bold inline-flex items-center gap-1.5 cursor-pointer ${
                    method === m.id
                      ? 'bg-primary text-white'
                      : 'border border-border bg-surface text-navy'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {m.label}
                </button>
              );
            })}
          </div>

          {/* Method B: File Upload */}
          {method === 'upload' && (
            <div className="p-3.5 rounded-xl border border-border bg-surface space-y-2.5">
              <NoteBox tone="info">
                Upload <strong>GeoJSON</strong> (<code>.geojson</code>/<code>.json</code>), <strong>Shapefile ZIP</strong> (<code>.zip</code> containing <code>.shp</code>, <code>.shx</code>, <code>.dbf</code>, <code>.prj</code>), or <strong>Coordinate CSV</strong> (<code>latitude, longitude</code>). Administrative LGD CSVs without coordinates will be flagged cleanly.
              </NoteBox>
              <input
                type="file"
                accept=".geojson,.json,.zip,.csv"
                disabled={uploadBusy}
                onChange={handleFileUpload}
                className="block w-full text-xs text-muted file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-border file:bg-surface-canvas file:text-navy file:font-semibold"
              />
            </div>
          )}

          {/* Method C: Manual Coordinate Entry */}
          {method === 'coords' && (
            <div className="p-3.5 rounded-xl border border-border bg-surface space-y-2.5">
              <div className="text-[11px] font-bold text-navy">
                Enter ordered Latitude / Longitude vertices (minimum 3 points):
              </div>
              <div className="space-y-2">
                {coordRows.map((row, idx) => (
                  <div key={idx} className="flex flex-wrap items-center gap-2">
                    <span className="w-6 text-[11px] font-mono text-muted">#{idx + 1}</span>
                    <input
                      type="number"
                      step="any"
                      placeholder="Latitude (e.g. 30.5150)"
                      value={row.lat}
                      onChange={(e) =>
                        setCoordRows((prev) =>
                          prev.map((r, i) => (i === idx ? { ...r, lat: e.target.value } : r)),
                        )
                      }
                      className="flex-1 min-w-0 w-full sm:w-auto sm:min-w-[140px] px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-mono"
                    />
                    <input
                      type="number"
                      step="any"
                      placeholder="Longitude (e.g. 76.6590)"
                      value={row.lng}
                      onChange={(e) =>
                        setCoordRows((prev) =>
                          prev.map((r, i) => (i === idx ? { ...r, lng: e.target.value } : r)),
                        )
                      }
                      className="flex-1 min-w-0 w-full sm:w-auto sm:min-w-[140px] px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-mono"
                    />
                    <button
                      type="button"
                      disabled={coordRows.length <= 3}
                      onClick={() =>
                        setCoordRows((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="px-2 py-1.5 rounded-lg border border-rose-200 text-rose-700 disabled:opacity-40 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setCoordRows((prev) => [...prev, { lat: '', lng: '' }])}
                  className="px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-semibold inline-flex items-center gap-1 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add Coordinate
                </button>
                <button
                  type="button"
                  disabled={uploadBusy}
                  onClick={handlePreviewManualCoords}
                  className={btnPrimary}
                >
                  {uploadBusy ? 'Validating...' : 'Validate & Preview on Map'}
                </button>
              </div>
            </div>
          )}

          {parseError && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3 py-2">
              {parseError}
            </div>
          )}

          {/* Interactive Map Preview */}
          <ManualBoundaryMap
            embedded
            excludeJurisdictionId={excludeJurId}
            externalGeojson={method !== 'draw' ? preview?.geojson || null : null}
            onGeometryChange={handleMapGeometryChange}
          />

          {/* Validate & Confirm Boundary Before Saving */}
          {preview?.geojson && (
            <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-emerald-950 font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700" />
                  <span>
                    {preview.valid ? 'Backend Validated' : 'Pending Backend Validation'} ·{' '}
                    {preview.geometry_type} · <strong>{preview.area_sq_km} km²</strong> ·{' '}
                    {preview.vertex_count ?? '-'} vertices
                    {preview.source_filename ? ` · File: ${preview.source_filename}` : ''}
                  </span>
                </div>
                {!preview.valid && (
                  <button
                    type="button"
                    onClick={() =>
                      handleValidateGeojson(preview.geojson, preview.source_method || 'MANUAL_MAP')
                    }
                    className={btnPrimary}
                  >
                    Validate Drawn Geometry
                  </button>
                )}
              </div>

              {preview.valid && (
                <label className="inline-flex items-center gap-2 font-bold text-emerald-950 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={value.confirmed}
                    onChange={(e) => update({ confirmed: e.target.checked })}
                    className="rounded border-emerald-400 text-emerald-600"
                  />
                  <span>
                    I have inspected the geometry and area ({preview.area_sq_km} km²) and confirm saving this boundary (pending verification).
                  </span>
                </label>
              )}
            </div>
          )}
        </div>
    </div>
  );
}
