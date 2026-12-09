import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Database,
  Download,
  FileSpreadsheet,
  Globe,
  Map as MapIcon,
  Search,
  ShieldAlert,
  Upload,
  XCircle,
} from 'lucide-react';
import { ErrorBox, NoteBox, btnDanger, btnPrimary } from '../reports/ui';
import {
  adminBulkImportBoundaries,
  adminBulkImportCsv,
  adminCreateDistrict,
  adminGetPanIndiaCoverage,
  adminImportLgdBatch,
  adminListDataSources,
  adminListImportHistory,
  adminListIndiaStates,
  adminListPendingBoundaries,
  adminListStateDistricts,
  adminUpdateIndiaState,
  adminVerifyBoundary,
} from '../../services/jurisdictionService';
import { formatDate } from '../../utils/formatters';
import { errorText } from '../../services/apiClient';
import { useToast } from '../../context/ToastContext';

export default function IndiaJurisdictionPanel() {
  const { showToast } = useToast();
  const [coverage, setCoverage] = useState(null);
  const [states, setStates] = useState([]);
  const [selectedState, setSelectedState] = useState(null);
  const [districts, setDistricts] = useState([]);
  const [dataSources, setDataSources] = useState([]);
  const [pendingBoundaries, setPendingBoundaries] = useState([]);
  const [stateSearch, setStateSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // District form
  const [districtName, setDistrictName] = useState('');
  const [districtLgd, setDistrictLgd] = useState('');
  const [subDistrict, setSubDistrict] = useState('');

  // Bulk CSV & LGD multi-file import
  const [lgdFiles, setLgdFiles] = useState([]);
  const [lgdBatchResult, setLgdBatchResult] = useState(null);
  const [importHistory, setImportHistory] = useState([]);
  const [csvText, setCsvText] = useState('');
  const [csvResult, setCsvResult] = useState(null);
  const [importingCsv, setImportingCsv] = useState(false);

  // Bulk Boundary import
  const [boundaryFile, setBoundaryFile] = useState(null);
  const [boundarySource, setBoundarySource] = useState('Local Government Directory (LGD)');
  const [boundaryCrs, setBoundaryCrs] = useState('EPSG:4326');
  const [boundaryResult, setBoundaryResult] = useState(null);
  const [importingBoundary, setImportingBoundary] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    const [covRes, stRes, dsRes, pbRes, ihRes] = await Promise.all([
      adminGetPanIndiaCoverage(),
      adminListIndiaStates(stateSearch),
      adminListDataSources(),
      adminListPendingBoundaries(),
      adminListImportHistory(),
    ]);
    if (covRes.ok) setCoverage(covRes.data);
    else setError(errorText(covRes.error));
    if (stRes.ok) setStates(stRes.data);
    if (dsRes.ok) setDataSources(dsRes.data);
    if (pbRes.ok) setPendingBoundaries(pbRes.data);
    if (ihRes.ok) setImportHistory(ihRes.data);
    setLoading(false);
  }, [stateSearch]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSelectState = async (st) => {
    setSelectedState(st);
    const res = await adminListStateDistricts(st.id);
    if (res.ok) setDistricts(res.data);
  };

  const handleToggleState = async (st) => {
    const res = await adminUpdateIndiaState(st.id, !st.is_active);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    showToast({
      type: 'info',
      title: res.data.is_active ? 'State activated' : 'State deactivated',
      message: res.data.name,
    });
    loadAll();
  };

  const handleCreateDistrict = async (e) => {
    e.preventDefault();
    if (!selectedState || !districtName.trim()) return;
    setError('');
    const res = await adminCreateDistrict({
      state_id: selectedState.id,
      name: districtName,
      lgd_code: districtLgd || null,
      sub_district_or_tehsil: subDistrict || null,
      source_name: 'Super Admin Console',
    });
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    showToast({ type: 'success', title: 'District added', message: res.data.name });
    setDistrictName('');
    setDistrictLgd('');
    setSubDistrict('');
    handleSelectState(selectedState);
    loadAll();
  };

  const runLgdBatchImport = async (dryRun) => {
    if (lgdFiles.length === 0) return;
    setImportingCsv(true);
    setError('');
    const fd = new FormData();
    lgdFiles.forEach((f) => fd.append('files', f));
    fd.append('dry_run', String(dryRun));
    const res = await adminImportLgdBatch(fd);
    setImportingCsv(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setLgdBatchResult(res.data);
    if (!dryRun) {
      showToast({
        type: 'success',
        title: 'LGD CSV batch committed',
        message: `${res.data.new_records} new, ${res.data.existing_records} updated.`,
      });
      loadAll();
    }
  };

  const handleCsvFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setCsvText(await file.text());
  };

  const runCsvImport = async (dryRun) => {
    if (!csvText.trim()) return;
    setImportingCsv(true);
    setError('');
    const res = await adminBulkImportCsv({ csv_text: csvText, dry_run: dryRun });
    setImportingCsv(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setCsvResult(res.data);
    if (!dryRun && res.data.imported > 0) {
      showToast({
        type: 'success',
        title: 'CSV import completed',
        message: `${res.data.imported} authorities imported.`,
      });
      loadAll();
    }
  };

  const downloadErrors = (errors, filename) => {
    const blob = new Blob([JSON.stringify(errors, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const runBoundaryImport = async (dryRun) => {
    if (!boundaryFile) return;
    setImportingBoundary(true);
    setError('');
    const fd = new FormData();
    fd.append('file', boundaryFile);
    fd.append('source', boundarySource);
    fd.append('source_crs', boundaryCrs);
    fd.append('dry_run', String(dryRun));
    const res = await adminBulkImportBoundaries(fd);
    setImportingBoundary(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setBoundaryResult(res.data);
    if (!dryRun && res.data.imported > 0) {
      showToast({
        type: 'success',
        title: 'Boundaries imported as PENDING',
        message: `${res.data.imported} boundaries queued for verification.`,
      });
      loadAll();
    }
  };

  const handleVerifyBoundary = async (boundaryId, status) => {
    const res = await adminVerifyBoundary(boundaryId, {
      verification_status: status,
      verification_notes:
        status === 'VERIFIED'
          ? 'Verified by Super Admin for active routing.'
          : 'Rejected during boundary verification.',
    });
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    showToast({
      type: status === 'VERIFIED' ? 'success' : 'info',
      title: `Boundary ${status}`,
      message: `Version ${res.data.version}`,
    });
    loadAll();
  };

  return (
    <div className="space-y-6">
      <ErrorBox message={error} />

      {/* Coverage KPIs */}
      {coverage && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
            {[
              { label: 'States & UTs', value: coverage.total_states },
              { label: 'Districts', value: coverage.total_districts },
              { label: 'Local Authorities', value: coverage.total_authorities },
              { label: 'Verified Boundaries', value: coverage.authorities_with_verified_boundaries },
              { label: 'Missing Boundaries', value: coverage.authorities_missing_boundaries },
              { label: 'Pending Review', value: coverage.pending_boundary_verifications },
              { label: 'Verified Coverage', value: `${coverage.coverage_percentage}%` },
            ].map((k) => (
              <div key={k.label} className="bg-surface rounded-2xl border border-border p-3.5">
                <div className="text-[11px] font-semibold text-muted">{k.label}</div>
                <div className="text-xl font-black text-navy mt-1">{k.value}</div>
              </div>
            ))}
          </div>
          <NoteBox>{coverage.coverage_denominator_note}</NoteBox>
        </div>
      )}

      {/* States/UTs Explorer + District Management */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-surface rounded-2xl border border-border p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Globe className="w-4 h-4 text-primary" />
              <h2 className="text-sm font-extrabold text-navy">
                States &amp; Union Territories ({loading ? '...' : states.length})
              </h2>
            </div>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-2.5" />
              <input
                placeholder="Search state or LGD..."
                value={stateSearch}
                onChange={(e) => setStateSearch(e.target.value)}
                className="pl-8 pr-3 py-1.5 rounded-xl border border-border bg-surface-canvas text-xs text-navy"
              />
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto divide-y divide-border border border-border rounded-xl">
            {states.map((st) => (
              <div
                key={st.id}
                className={`px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs cursor-pointer ${
                  selectedState?.id === st.id ? 'bg-emerald-50/70 dark:bg-emerald-950/30' : 'hover:bg-surface-canvas'
                }`}
                onClick={() => handleSelectState(st)}
              >
                <div>
                  <div className="font-bold text-navy">
                    {st.name}{' '}
                    <span className="font-mono text-[10px] text-muted">
                      (LGD {st.lgd_code || '-'} · {st.state_type === 'union_territory' ? 'UT' : 'State'})
                    </span>
                  </div>
                  <div className="text-[11px] text-muted">
                    {st.district_count} districts · {st.authority_count} authorities ({st.verified_authority_count} verified)
                  </div>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleToggleState(st);
                  }}
                  className={`px-2.5 py-1 rounded-lg font-semibold border ${
                    st.is_active
                      ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                      : 'bg-rose-50 text-rose-700 border-rose-200'
                  }`}
                >
                  {st.is_active ? 'Active' : 'Inactive'}
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-surface rounded-2xl border border-border p-5 space-y-3">
          <div className="flex items-center gap-2">
            <MapIcon className="w-4 h-4 text-primary" />
            <h2 className="text-sm font-extrabold text-navy">
              {selectedState ? `Districts in ${selectedState.name}` : 'Select a State/UT to Manage Districts'}
            </h2>
          </div>

          {selectedState ? (
            <>
              <form onSubmit={handleCreateDistrict} className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                <input
                  required
                  placeholder="District Name"
                  value={districtName}
                  onChange={(e) => setDistrictName(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
                />
                <input
                  placeholder="LGD Code (optional)"
                  value={districtLgd}
                  onChange={(e) => setDistrictLgd(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
                />
                <input
                  placeholder="Sub-District / Tehsil"
                  value={subDistrict}
                  onChange={(e) => setSubDistrict(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
                />
                <button type="submit" className={`${btnPrimary} sm:col-span-3 justify-center`}>
                  Add District
                </button>
              </form>

              <div className="max-h-56 overflow-y-auto divide-y divide-border border border-border rounded-xl text-xs">
                {districts.length === 0 ? (
                  <div className="p-4 text-muted text-center">No districts configured yet.</div>
                ) : (
                  districts.map((d) => (
                    <div key={d.id} className="px-3.5 py-2 flex items-center justify-between">
                      <div>
                        <span className="font-bold text-navy">{d.name}</span>
                        {d.sub_district_or_tehsil && (
                          <span className="text-muted"> · {d.sub_district_or_tehsil}</span>
                        )}
                      </div>
                      <span className="font-mono text-[11px] text-muted">
                        {d.lgd_code ? `LGD ${d.lgd_code}` : 'No LGD'}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </>
          ) : (
            <div className="p-8 text-center text-xs text-muted border border-dashed border-border rounded-xl">
              Click any State or Union Territory on the left to inspect and add districts.
            </div>
          )}
        </div>
      </div>

      {/* Original LGD CSV Multi-File Auto-Detection & Import */}
      <div className="bg-surface rounded-2xl border border-border p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="w-4 h-4 text-primary" />
            <h2 className="text-sm font-extrabold text-navy">
              Original LGD CSV Multi-File Import (Auto-Detect &amp; Mapping)
            </h2>
          </div>
          <span className="text-[11px] font-semibold text-muted">
            Supports States/UTs, Districts, Sub-Districts, Urban &amp; Rural Local Bodies
          </span>
        </div>

        <input
          type="file"
          multiple
          accept=".csv,text/csv"
          onChange={(e) => {
            setLgdFiles(Array.from(e.target.files || []));
            setLgdBatchResult(null);
          }}
          className="block w-full text-xs text-muted file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-border file:bg-surface-canvas file:text-navy file:font-semibold"
        />

        {lgdFiles.length > 0 && (
          <div className="text-xs text-navy">
            Selected files ({lgdFiles.length}):{' '}
            <span className="font-mono">{lgdFiles.map((f) => f.name).join(', ')}</span>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={importingCsv || lgdFiles.length === 0}
            onClick={() => runLgdBatchImport(true)}
            className={btnPrimary}
          >
            Preview LGD Files (Dry Run)
          </button>
          <button
            type="button"
            disabled={importingCsv || lgdFiles.length === 0 || !lgdBatchResult || !lgdBatchResult.dry_run}
            onClick={() => runLgdBatchImport(false)}
            className={btnPrimary}
          >
            <Upload className="w-3.5 h-3.5" />
            Confirm &amp; Commit Import
          </button>
          {lgdBatchResult?.errors?.length > 0 && (
            <button
              type="button"
              onClick={() => downloadErrors(lgdBatchResult.errors, 'lgd-import-errors.json')}
              className={btnDanger}
            >
              <Download className="w-3.5 h-3.5" />
              Download Errors ({lgdBatchResult.errors.length})
            </button>
          )}
        </div>

        {lgdBatchResult && (
          <div className="space-y-3 p-4 rounded-xl bg-surface-canvas border border-border text-xs">
            <div className="font-bold text-navy">
              {lgdBatchResult.dry_run ? 'Dry-Run Preview Summary' : 'Committed Import Summary'}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
              <div>Total: <strong>{lgdBatchResult.total_rows}</strong></div>
              <div>Valid: <strong>{lgdBatchResult.valid_rows}</strong></div>
              <div>New: <strong>{lgdBatchResult.new_records}</strong></div>
              <div>Existing: <strong>{lgdBatchResult.existing_records}</strong></div>
              <div>Dup LGD: <strong>{lgdBatchResult.duplicate_lgd_codes}</strong></div>
              <div>Missing Parent: <strong>{lgdBatchResult.missing_parent_relationships}</strong></div>
              <div>Invalid: <strong>{lgdBatchResult.invalid_rows}</strong></div>
            </div>

            {lgdBatchResult.files?.map((f) => (
              <div key={f.filename} className="p-2.5 rounded-lg bg-surface border border-border space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-navy">{f.filename}</span>
                  <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
                    Detected: {f.detected_dataset_type}
                  </span>
                </div>
                <div className="text-[11px] text-muted font-mono">
                  Mapped columns: {Object.entries(f.column_mapping).map(([k, v]) => `${k}→${v}`).join(', ') || 'None'}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Bulk Imports: CSV + GeoJSON/Shapefile ZIP */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-surface rounded-2xl border border-border p-5 space-y-3">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="w-4 h-4 text-primary" />
            <h2 className="text-sm font-extrabold text-navy">Bulk CSV Administrative Import</h2>
          </div>
          <p className="text-[11px] text-muted">
            Required headers: <code>state,district,authority_name,authority_type,code</code> (optional: <code>lgd_code,sub_district,city,ward_or_zone</code>).
          </p>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={handleCsvFile}
            className="block w-full text-xs text-muted file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-border file:bg-surface-canvas file:text-navy file:font-semibold"
          />
          <textarea
            rows={4}
            placeholder="state,district,authority_name,authority_type,code,lgd_code"
            value={csvText}
            onChange={(e) => setCsvText(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy font-mono text-[11px]"
          />
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={importingCsv || !csvText.trim()} onClick={() => runCsvImport(true)} className={btnPrimary}>
              Preview (Dry Run)
            </button>
            <button type="button" disabled={importingCsv || !csvText.trim()} onClick={() => runCsvImport(false)} className={btnPrimary}>
              <Upload className="w-3.5 h-3.5" />
              Import CSV
            </button>
            {csvResult?.errors?.length > 0 && (
              <button
                type="button"
                onClick={() => downloadErrors(csvResult.errors, 'csv-import-errors.json')}
                className={btnDanger}
              >
                <Download className="w-3.5 h-3.5" />
                Errors ({csvResult.errors.length})
              </button>
            )}
          </div>
          {csvResult && (
            <div className="p-3 rounded-xl bg-surface-canvas border border-border text-xs">
              {csvResult.dry_run ? 'Preview' : 'Imported'}: <strong>{csvResult.imported}</strong> · Duplicates:{' '}
              <strong>{csvResult.duplicates}</strong> · Failed: <strong>{csvResult.failed}</strong>
            </div>
          )}
        </div>

        <div className="bg-surface rounded-2xl border border-border p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-primary" />
            <h2 className="text-sm font-extrabold text-navy">Bulk Boundary Import (GeoJSON / ZIP Shapefile)</h2>
          </div>
          <input
            type="file"
            accept=".geojson,.json,.zip"
            onChange={(e) => setBoundaryFile(e.target.files?.[0] || null)}
            className="block w-full text-xs text-muted file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-border file:bg-surface-canvas file:text-navy file:font-semibold"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            <input
              value={boundarySource}
              onChange={(e) => setBoundarySource(e.target.value)}
              placeholder="Source organization"
              className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
            />
            <select
              value={boundaryCrs}
              onChange={(e) => setBoundaryCrs(e.target.value)}
              className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
            >
              <option value="EPSG:4326">WGS84 (EPSG:4326)</option>
              <option value="EPSG:3857">Web Mercator (EPSG:3857)</option>
              <option value="EPSG:32643">UTM Zone 43N (EPSG:32643)</option>
              <option value="EPSG:32644">UTM Zone 44N (EPSG:32644)</option>
            </select>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={importingBoundary || !boundaryFile} onClick={() => runBoundaryImport(true)} className={btnPrimary}>
              Preview Boundaries
            </button>
            <button type="button" disabled={importingBoundary || !boundaryFile} onClick={() => runBoundaryImport(false)} className={btnPrimary}>
              Import as PENDING
            </button>
            {boundaryResult?.errors?.length > 0 && (
              <button
                type="button"
                onClick={() => downloadErrors(boundaryResult.errors, 'boundary-import-errors.json')}
                className={btnDanger}
              >
                <Download className="w-3.5 h-3.5" />
                Errors ({boundaryResult.errors.length})
              </button>
            )}
          </div>
          {boundaryResult && (
            <div className="p-3 rounded-xl bg-surface-canvas border border-border text-xs">
              {boundaryResult.dry_run ? 'Preview' : 'Imported'}: <strong>{boundaryResult.imported}</strong> · Failed:{' '}
              <strong>{boundaryResult.failed}</strong>
            </div>
          )}
        </div>
      </div>

      {/* Pending Boundary Verification Queue */}
      <div className="bg-surface rounded-2xl border border-border overflow-hidden">
        <div className="px-5 py-3 border-b border-border flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-amber-600" />
          <h3 className="text-sm font-extrabold text-navy">
            Pending Boundary Verification ({pendingBoundaries.length})
          </h3>
        </div>
        {pendingBoundaries.length === 0 ? (
          <div className="p-5 text-xs text-muted">No boundaries awaiting verification.</div>
        ) : (
          <div className="divide-y divide-border text-xs">
            {pendingBoundaries.map((b) => (
              <div key={b.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-0.5">
                  <div className="font-bold text-navy flex items-center gap-2">
                    <span>{b.jurisdiction_name} ({b.jurisdiction_code}) · v{b.version}</span>
                    {b.verification_status === 'DEMO_ONLY' && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-amber-100 text-amber-800 border border-amber-300">
                        DEMO DATA
                      </span>
                    )}
                  </div>
                  <div className="text-muted">
                    {b.district}, {b.state} · CRS: {b.source_crs} · Source: {b.source || 'Unspecified'}
                    {b.area_sq_km != null ? ` · Area: ${b.area_sq_km.toFixed(2)} sq. km` : ''}
                    {b.has_overlap ? ' · ⚠ Overlap detected' : ''}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleVerifyBoundary(b.id, 'VERIFIED')}
                    className={btnPrimary}
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Verify &amp; Activate
                  </button>
                  <button
                    type="button"
                    onClick={() => handleVerifyBoundary(b.id, 'REJECTED')}
                    className={btnDanger}
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Official Data Source Registry */}
      <div className="bg-surface rounded-2xl border border-border overflow-hidden">
        <div className="px-5 py-3 border-b border-border flex items-center gap-2">
          <Database className="w-4 h-4 text-primary" />
          <h3 className="text-sm font-extrabold text-navy">Official &amp; Authoritative Data Source Registry</h3>
        </div>
        <div className="divide-y divide-border text-xs">
          {dataSources.map((ds) => (
            <div key={ds.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="font-bold text-navy">
                  {ds.name}{' '}
                  <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-surface-canvas border border-border">
                    {ds.source_type}
                  </span>
                </div>
                <div className="text-muted">{ds.coverage_notes}</div>
                <div className="text-[11px] text-muted">License: {ds.license_terms}</div>
              </div>
              <a
                href={ds.url}
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-emerald-700 hover:underline"
              >
                Open Source
              </a>
            </div>
          ))}
        </div>
      </div>

      {/* Import History */}
      <div className="bg-surface rounded-2xl border border-border overflow-hidden">
        <div className="px-5 py-3 border-b border-border flex items-center gap-2">
          <FileSpreadsheet className="w-4 h-4 text-primary" />
          <h3 className="text-sm font-extrabold text-navy">Administrative &amp; Boundary Import History</h3>
        </div>
        {importHistory.length === 0 ? (
          <div className="p-5 text-xs text-muted">No imports committed yet.</div>
        ) : (
          <div className="divide-y divide-border text-xs">
            {importHistory.map((item) => (
              <div key={item.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono font-bold text-navy">{item.action}</span>
                  <span className="text-muted"> · by {item.actor_name || 'Admin'}</span>
                </div>
                <span className="text-muted">{formatDate(item.created_at)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
