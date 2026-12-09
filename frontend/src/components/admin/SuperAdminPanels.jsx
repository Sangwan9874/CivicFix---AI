import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Check,
  CheckCircle2,
  ChevronDown,
  Download,
  KeyRound,
  MapPin,
  Plus,
  Power,
  Printer,
  Search,
  ShieldCheck,
  Trash2,
  Users,
} from 'lucide-react';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../ui/dropdown-menu';
import ManualBoundaryMap from './ManualBoundaryMap';
import ProvisionBoundarySection from './ProvisionBoundarySection';
import ReportsMapView from '../reports/ReportsMapView';
import { ErrorBox, NoteBox, btnPrimary, btnDanger } from '../reports/ui';
import {
  adminCreateOfficialAccount,
  adminDeleteOfficialAccount,
  adminGetAnalytics,
  adminGetProvisioningMetadata,
  adminListAuditLogs,
  adminListJurisdictions,
  adminListOfficialAccounts,
  adminListReports,
  adminPreviewOfficialIds,
  adminResetOfficialPassword,
  adminRouteReport,
  adminSetOfficialAssignments,
  adminSetOfficialStatus,
  listBoundaryMapFeatures,
  listLocationDistricts,
  listLocationStates,
} from '../../services/jurisdictionService';
import { errorText } from '../../services/apiClient';
import { formatDate } from '../../utils/formatters';
import { useToast } from '../../context/ToastContext';
import { useAutoRefresh } from '../../hooks/useAutoRefresh';

function notifyAdminUpdated() {
  window.dispatchEvent(new CustomEvent('civicfix:admin-updated'));
}

function useAdminLiveSync(onSync, { pollIntervalMs = 15000 } = {}) {
  useAutoRefresh(onSync, { minIntervalMs: 3000 });

  useEffect(() => {
    const handleSync = () => {
      onSync();
    };
    window.addEventListener('civicfix:admin-updated', handleSync);
    window.addEventListener('civicfix:admin-refresh', handleSync);
    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        onSync();
      }
    }, pollIntervalMs);
    return () => {
      window.removeEventListener('civicfix:admin-updated', handleSync);
      window.removeEventListener('civicfix:admin-refresh', handleSync);
      window.clearInterval(intervalId);
    };
  }, [onSync, pollIntervalMs]);
}

export function JurisdictionsPanel() {
  const [mapFeatures, setMapFeatures] = useState([]);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const mRes = await listBoundaryMapFeatures();
    if (mRes.ok) {
      setMapFeatures(mRes.data);
      setError('');
    } else {
      setError(errorText(mRes.error));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useAdminLiveSync(load);

  return (
    <div className="space-y-6">
      <ErrorBox>{error}</ErrorBox>

      {/* Jurisdiction Boundary Map */}
      {mapFeatures.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-navy">Configured Jurisdiction Boundaries</h3>
          <ReportsMapView boundaries={mapFeatures} showEmptyWhenNoReports={false} />
        </div>
      )}
    </div>
  );
}

function SearchableSelect({
  label,
  value,
  onChange,
  options,
  groups,
  placeholder,
  searchPlaceholder,
  disabled = false,
  loading = false,
  emptyMessage,
  errorMessage,
}) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const q = search.trim().toLowerCase();

  const selectedLabel = useMemo(() => {
    if (!value) return '';
    if (groups) {
      for (const g of groups) {
        const hit = g.options.find((o) => o.value === value);
        if (hit) return hit.label;
      }
    }
    if (options) {
      const hit = options.find((o) => o.value === value);
      if (hit) return hit.label;
    }
    return '';
  }, [value, groups, options]);

  const filteredFlat = useMemo(() => {
    if (!options) return [];
    if (!q) return options;
    return options.filter((o) => o.label.toLowerCase().includes(q));
  }, [options, q]);

  const filteredGroups = useMemo(() => {
    if (!groups) return null;
    return groups
      .map((g) => ({
        ...g,
        options: q ? g.options.filter((o) => o.label.toLowerCase().includes(q)) : g.options,
      }))
      .filter((g) => g.options.length > 0);
  }, [groups, q]);

  const totalItems = filteredGroups
    ? filteredGroups.reduce((sum, g) => sum + g.options.length, 0)
    : filteredFlat.length;

  const handleSelect = (val) => {
    onChange(val);
    setSearch('');
    setOpen(false);
  };

  return (
    <div className="space-y-1">
      {label && <label className="block text-[11px] font-bold text-navy">{label}</label>}
      <DropdownMenu
        open={open}
        onOpenChange={(next) => {
          if (disabled || loading) return;
          setOpen(next);
          if (!next) setSearch('');
        }}
      >
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            disabled={disabled || loading}
            className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl border border-border bg-surface-canvas text-xs text-navy text-left transition-colors hover:border-primary/60 focus:outline-none focus:ring-2 focus:ring-primary/30 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <span className={selectedLabel ? 'truncate font-medium text-navy' : 'truncate text-muted'}>
              {loading ? 'Loading...' : selectedLabel || placeholder || 'Select...'}
            </span>
            <ChevronDown className="w-4 h-4 shrink-0 text-muted" />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="start"
          className="w-[var(--radix-dropdown-menu-trigger-width)] max-h-72 overflow-y-auto p-1.5"
        >
          <div
            className="sticky top-0 z-10 bg-surface pb-1.5"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => e.stopPropagation()}
          >
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={search}
                autoFocus
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.stopPropagation()}
                placeholder={searchPlaceholder || 'Filter...'}
                className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-border bg-surface-canvas text-xs text-navy focus:outline-none focus:border-primary"
              />
            </div>
          </div>
          {totalItems === 0 ? (
            <div className="px-2.5 py-3 text-xs text-muted text-center">
              {emptyMessage || 'No matching options.'}
            </div>
          ) : filteredGroups ? (
            filteredGroups.map((g, idx) => (
              <DropdownMenuGroup key={g.label}>
                {idx > 0 && <DropdownMenuSeparator />}
                <DropdownMenuLabel className="text-[11px] uppercase tracking-wide text-muted font-bold">
                  {g.label}
                </DropdownMenuLabel>
                {g.options.map((o) => {
                  const isSelected = o.value === value;
                  return (
                    <DropdownMenuItem
                      key={o.value}
                      onSelect={() => handleSelect(o.value)}
                      className="flex items-center justify-between gap-2 text-xs cursor-pointer"
                    >
                      <span className="truncate">{o.label}</span>
                      {isSelected && <Check className="w-3.5 h-3.5 text-primary shrink-0" />}
                    </DropdownMenuItem>
                  );
                })}
              </DropdownMenuGroup>
            ))
          ) : (
            filteredFlat.map((o) => {
              const isSelected = o.value === value;
              return (
                <DropdownMenuItem
                  key={o.value}
                  onSelect={() => handleSelect(o.value)}
                  className="flex items-center justify-between gap-2 text-xs cursor-pointer"
                >
                  <span className="truncate">{o.label}</span>
                  {isSelected && <Check className="w-3.5 h-3.5 text-primary shrink-0" />}
                </DropdownMenuItem>
              );
            })
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      {errorMessage && <div className="text-[11px] text-rose-700 font-medium">{errorMessage}</div>}
    </div>
  );
}

export function OfficialAccountsPanel() {
  const { showToast } = useToast();
  const [officials, setOfficials] = useState([]);
  const [jurisdictions, setJurisdictions] = useState([]);
  const [meta, setMeta] = useState({ states: [], districts: [], designations: [] });
  const [locationStates, setLocationStates] = useState([]);
  const [districtCache, setDistrictCache] = useState({});
  const [districtsLoading, setDistrictsLoading] = useState(false);
  const [districtsError, setDistrictsError] = useState('');
  const [idPreview, setIdPreview] = useState(null);
  const [error, setError] = useState('');
  const [creating, setCreating] = useState(false);
  const [tempCredBanner, setTempCredBanner] = useState(null);
  const [provisionedRecord, setProvisionedRecord] = useState(null);

  const [form, setForm] = useState({
    name: '',
    email: '',
    mobile_number: '',
    state_lgd_code: '',
    state_code: '',
    district_lgd_code: '',
    district_code: '',
    designation: 'Municipal Officer',
    department: '',
    external_employee_id: '',
  });

  const [assigningUserId, setAssigningUserId] = useState(null);
  const [assignForm, setAssignForm] = useState({ authority_type: '', jurisdiction_id: '' });
  const [assigningBusy, setAssigningBusy] = useState(false);
  const [editingBoundaryUserId, setEditingBoundaryUserId] = useState(null);
  const [boundaryNoticeUserId, setBoundaryNoticeUserId] = useState(null);
  const [confirmDeleteUserId, setConfirmDeleteUserId] = useState(null);
  const [deletingUserId, setDeletingUserId] = useState(null);
  const [boundarySection, setBoundarySection] = useState({
    authority_mode: 'existing',
    authority_type: '',
    jurisdiction_id: '',
    new_authority_name: '',
    new_authority_code: '',
    new_authority_lgd_code: '',
    new_authority_city: '',
    validatedPreview: null,
    confirmed: false,
  });

  const load = useCallback(async () => {
    const [oRes, jRes, mRes, stRes] = await Promise.all([
      adminListOfficialAccounts(),
      adminListJurisdictions(true),
      adminGetProvisioningMetadata(),
      listLocationStates(),
    ]);
    if (oRes.ok) setOfficials(oRes.data);
    else setError(errorText(oRes.error));
    if (jRes.ok) {
      setJurisdictions(jRes.data);
    }
    if (mRes.ok && mRes.data) setMeta(mRes.data);
    if (stRes.ok && Array.isArray(stRes.data)) setLocationStates(stRes.data);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useAdminLiveSync(load);

  // Fetch districts dynamically when State/UT changes (cached by state_lgd_code)
  useEffect(() => {
    const lgd = form.state_lgd_code;
    if (!lgd) return;
    if (districtCache[lgd]) return;
    let cancelled = false;
    setDistrictsLoading(true);
    setDistrictsError('');
    listLocationDistricts(lgd).then((res) => {
      if (cancelled) return;
      setDistrictsLoading(false);
      if (res.ok && Array.isArray(res.data)) {
        setDistrictCache((prev) => ({ ...prev, [lgd]: res.data }));
      } else {
        setDistrictsError(errorText(res.error) || 'Could not load districts for this State/UT.');
      }
    });
    return () => {
      cancelled = true;
    };
  }, [form.state_lgd_code, districtCache]);

  // Live preview of auto-generated Official Login ID & Employee ID
  useEffect(() => {
    if (!form.state_code || !form.district_code) {
      setIdPreview(null);
      return;
    }
    adminPreviewOfficialIds({
      state_code: form.state_code,
      district_code: form.district_code,
      authority_code: 'unassigned',
    }).then((res) => {
      if (res.ok) setIdPreview(res.data);
    });
  }, [form.state_code, form.district_code]);

  const stateGroups = useMemo(() => {
    const statesList = locationStates.filter((s) => s.state_type === 'state');
    const utsList = locationStates.filter((s) => s.state_type === 'union_territory');
    return [
      {
        label: `States (${statesList.length})`,
        options: statesList.map((s) => ({
          value: s.lgd_code,
          label: `${s.name} · State (LGD ${s.lgd_code || '-'})`,
        })),
      },
      {
        label: `Union Territories (${utsList.length})`,
        options: utsList.map((s) => ({
          value: s.lgd_code,
          label: `${s.name} · UT (LGD ${s.lgd_code || '-'})`,
        })),
      },
    ];
  }, [locationStates]);

  const activeDistricts = useMemo(
    () => (form.state_lgd_code ? districtCache[form.state_lgd_code] || [] : []),
    [form.state_lgd_code, districtCache],
  );

  const districtOptions = useMemo(
    () =>
      activeDistricts.map((d) => ({
        value: d.lgd_code || d.id,
        label: `${d.name} (LGD ${d.lgd_code || '-'})`,
      })),
    [activeDistricts],
  );

  const designationOptions = useMemo(
    () =>
      (meta.designations.length > 0
        ? meta.designations
        : [
            { name: 'Municipal Commissioner' },
            { name: 'Municipal Officer' },
          ]
      ).map((d) => ({ value: d.name, label: d.name })),
    [meta.designations],
  );

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!boundarySection.validatedPreview?.valid || !boundarySection.validatedPreview?.geojson) {
      setError('Validate the drawn, uploaded, or entered boundary geometry before saving.');
      return;
    }
    if (!boundarySection.confirmed) {
      setError('Confirm the boundary geometry and area preview before creating the account.');
      return;
    }
    const derivedCode = (
      idPreview?.employee_id ||
      idPreview?.official_login_id ||
      `AUTH-${Date.now()}`
    )
      .toString()
      .trim()
      .toUpperCase()
      .slice(0, 40);
    const boundaryConfigPayload = {
      authority_mode: 'new',
      authority_type: 'municipal',
      jurisdiction_id: null,
      new_authority_name: form.name.trim(),
      new_authority_code: derivedCode,
      new_authority_lgd_code: form.district_lgd_code || null,
      new_authority_city: selectedDistrict?.district_name || null,
      geojson: boundarySection.validatedPreview.geojson,
      source_method: boundarySection.validatedPreview.source_method || 'MANUAL_MAP',
      source_filename: boundarySection.validatedPreview.source_filename || null,
      source_crs: boundarySection.validatedPreview.source_crs || 'EPSG:4326',
    };

    setCreating(true);
    setError('');

    const res = await adminCreateOfficialAccount({
      name: form.name,
      email: form.email,
      mobile_number: form.mobile_number || null,
      state_code: form.state_code || null,
      district_code: form.district_code || null,
      state_lgd_code: form.state_lgd_code || null,
      district_lgd_code: form.district_lgd_code || null,
      authority_code: 'unassigned',
      external_employee_id: form.external_employee_id || null,
      auto_generate_ids: true,
      designation: form.designation,
      department: form.department || null,
      jurisdiction_ids: [],
      primary_jurisdiction_id: null,
      boundary_config: boundaryConfigPayload,
      include_children: false,
    });
    setCreating(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setTempCredBanner({
      email: res.data.official.email,
      official_login_id: res.data.official.official_login_id,
      temporary_password: res.data.temporary_password,
    });
    setProvisionedRecord({
      official: res.data.official,
      temporary_password: res.data.temporary_password,
    });
    showToast({
      type: 'success',
      title: boundaryConfigPayload
        ? 'Official provisioned with boundary'
        : 'Official account created (pending configuration)',
      message: res.data.official.official_login_id || res.data.official.email,
    });
    setForm((p) => ({
      ...p,
      name: '',
      email: '',
      mobile_number: '',
      department: '',
      external_employee_id: '',
    }));
    setBoundarySection({
      authority_mode: 'existing',
      authority_type: '',
      jurisdiction_id: '',
      new_authority_name: '',
      new_authority_code: '',
      new_authority_lgd_code: '',
      new_authority_city: '',
      validatedPreview: null,
      confirmed: false,
    });
    load();
  };

  const downloadProvisioningRecord = () => {
    if (!provisionedRecord) return;
    // Exclude temporary_password and any secret data from downloadable record
    const safeRecord = {
      generated_at: new Date().toISOString(),
      official_identity: {
        user_id: provisionedRecord.official.user_id,
        full_name: provisionedRecord.official.name,
        official_login_id: provisionedRecord.official.official_login_id,
        employee_id: provisionedRecord.official.employee_id,
        external_employee_id: provisionedRecord.official.external_employee_id,
        email: provisionedRecord.official.email,
        mobile_number: provisionedRecord.official.mobile_number,
        designation: provisionedRecord.official.designation,
        rbac_role: provisionedRecord.official.role,
      },
      administrative_assignment: provisionedRecord.official.assigned_jurisdictions,
      first_login_password_change_required: provisionedRecord.official.must_change_password,
    };
    const blob = new Blob([JSON.stringify(safeRecord, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `provisioning-record-${provisionedRecord.official.employee_id || 'official'}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleResetPassword = async (u) => {
    const res = await adminResetOfficialPassword(u.user_id);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setTempCredBanner({ email: u.email, temporary_password: res.data.temporary_password });
    showToast({ type: 'success', title: 'Temporary password reset', message: u.email });
    load();
  };

  const handleToggleStatus = async (u) => {
    const res = await adminSetOfficialStatus(u.user_id, { is_active: !u.is_active });
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    showToast({
      type: 'info',
      title: res.data.is_active ? 'Account activated' : 'Account deactivated',
      message: u.email,
    });
    load();
  };

  const handleAssignAuthority = async (u) => {
    if (!assignForm.authority_type || !assignForm.jurisdiction_id) {
      setError('Select both Authority Type and an Authority to assign.');
      return;
    }
    setAssigningBusy(true);
    setError('');
    const res = await adminSetOfficialAssignments(u.user_id, {
      jurisdiction_ids: [assignForm.jurisdiction_id],
      primary_jurisdiction_id: assignForm.jurisdiction_id,
      expected_authority_type: assignForm.authority_type,
      include_children: false,
    });
    setAssigningBusy(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    showToast({
      type: 'success',
      title: 'Authority assigned',
      message: `${u.email} assigned successfully`,
    });
    setAssigningUserId(null);
    setBoundaryNoticeUserId(null);
    setAssignForm({ authority_type: '', jurisdiction_id: '' });
    load();
  };

  const handleDeleteOfficial = async (u) => {
    setDeletingUserId(u.user_id);
    setError('');
    const res = await adminDeleteOfficialAccount(u.user_id);
    setDeletingUserId(null);
    if (!res.ok) {
      setError(errorText(res.error));
      setConfirmDeleteUserId(null);
      return;
    }
    showToast({
      type: 'info',
      title: 'Official account deleted',
      message: `${u.name} (${u.email}) permanently removed`,
    });
    setConfirmDeleteUserId(null);
    if (editingBoundaryUserId === u.user_id) setEditingBoundaryUserId(null);
    if (assigningUserId === u.user_id) setAssigningUserId(null);
    load();
  };

  return (
    <div className="space-y-6">
      <ErrorBox>{error}</ErrorBox>

      {tempCredBanner && (
        <div
          role="alert"
          className="p-4 rounded-2xl bg-emerald-50 border border-emerald-300 text-emerald-950 text-xs sm:text-sm space-y-1"
        >
          <div className="font-semibold flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-700" />
            Temporary Official Credentials (shown once)
          </div>
          <div>
            Email: <span className="font-mono font-bold">{tempCredBanner.email}</span> · Temporary Password:{' '}
            <span className="font-mono font-bold select-all">{tempCredBanner.temporary_password}</span>
          </div>
          <p className="text-[11px] text-emerald-800">
            The official will be forced to change this password on first login.
          </p>
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="bg-surface rounded-2xl border border-border p-5 space-y-5 shadow-2xs"
      >
        <div className="flex items-center gap-2">
          <Users className="w-4 h-4 text-primary" />
          <h2 className="text-sm font-semibold text-navy">Provision Municipal Official Account</h2>
        </div>

        {/* 1. Personal Information */}
        <div className="space-y-2">
          <div className="text-xs font-semibold text-navy">1. Personal information</div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <input
              required
              placeholder="Full Name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
            />
            <input
              required
              type="email"
              placeholder="Official Email Address"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
            />
            <input
              placeholder="Mobile Number (e.g. +91-9876543210)"
              value={form.mobile_number}
              onChange={(e) => setForm({ ...form, mobile_number: e.target.value })}
              className="px-3 py-2 rounded-xl border border-border bg-surface-canvas text-navy"
            />
          </div>
        </div>

        {/* 2. State / UT and Dynamic District */}
        <div className="space-y-2">
          <div className="text-xs font-semibold text-navy">
            2. State / UT &amp; district (LGD directory)
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <SearchableSelect
              label="State / Union Territory (28 States & 8 UTs)"
              value={form.state_lgd_code}
              onChange={(lgdVal) => {
                const st = locationStates.find((s) => s.lgd_code === lgdVal);
                setForm((p) => ({
                  ...p,
                  state_lgd_code: lgdVal,
                  state_code: st?.short_code || lgdVal || '',
                  district_lgd_code: '',
                  district_code: '',
                }));
                setDistrictsError('');
              }}
              groups={stateGroups}
              placeholder="Select State or Union Territory..."
              searchPlaceholder="Search any State, UT, or LGD code..."
              emptyMessage="No matching State or UT."
            />
            <SearchableSelect
              label="District (Auto-loaded for selected State/UT)"
              value={form.district_lgd_code}
              disabled={!form.state_lgd_code}
              loading={districtsLoading}
              onChange={(distLgd) => {
                const dist = activeDistricts.find((d) => (d.lgd_code || d.id) === distLgd);
                setForm((p) => ({
                  ...p,
                  district_lgd_code: distLgd,
                  district_code: dist?.short_code || '',
                }));
              }}
              options={districtOptions}
              placeholder={form.state_lgd_code ? 'Select district...' : 'Select a State/UT first...'}
              searchPlaceholder="Search district name or LGD code..."
              emptyMessage={
                form.state_lgd_code
                  ? 'No districts found for this State/UT in LGD dataset.'
                  : undefined
              }
              errorMessage={districtsError}
            />
          </div>
        </div>

        {/* 3 & 4. Auto-generated Official Login ID & Employee ID */}
        <div className="p-3.5 rounded-xl bg-emerald-50/60 border border-emerald-200 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div>
            <div className="text-[11px] font-semibold text-emerald-900">3. Auto-Generated Official Login ID (Backend)</div>
            <div className="font-mono font-semibold text-sm text-navy mt-0.5 tabular-nums">
              {idPreview?.official_login_id || 'Select state & district...'}
            </div>
          </div>
          <div>
            <div className="text-[11px] font-semibold text-emerald-900">4. Auto-Generated Internal Employee ID (Immutable)</div>
            <div className="font-mono font-semibold text-sm text-navy mt-0.5 tabular-nums">
              {idPreview?.employee_id || 'Select state & district...'}
            </div>
          </div>
        </div>

        <ProvisionBoundarySection
          jurisdictions={jurisdictions}
          value={boundarySection}
          onChange={setBoundarySection}
        />

        <div>
          <button type="submit" disabled={creating} className={btnPrimary}>
            <Plus className="w-4 h-4" />
            {creating ? 'Provisioning...' : 'Create Official Account'}
          </button>
        </div>
      </form>

      {/* 10. Detailed Account Creation Confirmation & Downloadable Record */}
      {provisionedRecord && (
        <div className="bg-surface rounded-2xl border-2 border-emerald-400 p-5 space-y-4 text-xs shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-sm text-emerald-900 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-700" />
              Official Provisioning Confirmation Record
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={downloadProvisioningRecord}
                className="px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-bold inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                Download Record (JSON)
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="px-3 py-1.5 rounded-lg border border-border bg-surface-canvas text-navy font-bold inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Printer className="w-3.5 h-3.5" />
                Print
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="p-3 rounded-xl bg-surface-canvas border border-border space-y-1">
              <div className="font-bold text-navy">Official Identity</div>
              <div>Name: <strong>{provisionedRecord.official.name}</strong></div>
              <div>Login ID: <strong className="font-mono">{provisionedRecord.official.official_login_id}</strong></div>
              <div>Employee ID: <strong className="font-mono">{provisionedRecord.official.employee_id}</strong></div>
              <div>Email: {provisionedRecord.official.email}</div>
              <div>Mobile: {provisionedRecord.official.mobile_number || '-'}</div>
              <div>Designation: {provisionedRecord.official.designation} · RBAC: {provisionedRecord.official.role}</div>
            </div>
            <div className="p-3 rounded-xl bg-surface-canvas border border-border space-y-1">
              <div className="font-bold text-navy">Administrative &amp; Geographical</div>
              {provisionedRecord.official.assigned_jurisdictions.length > 0 ? (
                provisionedRecord.official.assigned_jurisdictions.map((aj) => (
                  <div key={aj.id}>
                    <div><strong>{aj.name}</strong> ({aj.lgd_code || aj.code})</div>
                    <div>{aj.district}, {aj.state}</div>
                    <div>Area: {aj.area_sq_km != null ? `${aj.area_sq_km.toFixed(2)} km²` : 'Not Available'} · v{aj.boundary_version || '-'} ({aj.boundary_verification_status})</div>
                  </div>
                ))
              ) : (
                <div className="text-amber-800">
                  Unassigned — assign an authority separately using <strong>Assign Authority</strong> on the account card below.
                </div>
              )}
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 space-y-1">
              <div className="font-bold text-emerald-950">One-Time Credentials</div>
              <div>Login ID: <strong className="font-mono">{provisionedRecord.official.official_login_id || provisionedRecord.official.email}</strong></div>
              <div>Temp Password: <strong className="font-mono select-all">{provisionedRecord.temporary_password}</strong></div>
              <div className="text-[11px] text-emerald-800">First-login password change is required.</div>
            </div>
          </div>
        </div>
      )}

      <div className="bg-surface rounded-2xl border border-border divide-y divide-border">
        {officials.map((u) => {
          const isAssignOpen = assigningUserId === u.user_id;
          const isBoundaryOpen = editingBoundaryUserId === u.user_id;
          const hasAssignedAuthority = Boolean(u.primary_jurisdiction_id);
          const assignableAuthorities = jurisdictions.filter((j) =>
            assignForm.authority_type === 'institution'
              ? j.authority_type === 'institution'
              : assignForm.authority_type === 'municipal'
                ? j.authority_type !== 'institution'
                : false
          );

          return (
            <div key={u.user_id} className="p-4 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-sm text-navy">{u.name}</span>
                    {u.employee_id && (
                      <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-surface-canvas border border-border">
                        {u.employee_id}
                      </span>
                    )}
                    <span
                      className={`px-2 py-0.5 rounded-full font-semibold ${
                        u.is_active
                          ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                          : 'bg-rose-50 text-rose-700 border border-rose-200'
                      }`}
                    >
                      {u.is_active ? 'Active' : 'Deactivated'}
                    </span>
                    {u.must_change_password && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                        Must Change Password
                      </span>
                    )}
                    {!hasAssignedAuthority && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                        Authority Unassigned
                      </span>
                    )}
                  </div>
                  <div className="text-muted">
                    Login ID: <span className="font-mono text-navy font-semibold">{u.official_login_id || u.email}</span> · {u.designation || 'Official'}
                    {u.department ? ` · ${u.department}` : ''}
                  </div>
                  <div className="text-navy font-medium">
                    Assigned:{' '}
                    {u.assigned_jurisdictions.length > 0
                      ? u.assigned_jurisdictions.map((j) => `${j.name} (${j.code})`).join(', ')
                      : 'Unassigned (configure authority separately)'}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {!hasAssignedAuthority && (
                    <button
                      type="button"
                      onClick={() => {
                        setEditingBoundaryUserId(null);
                        setBoundaryNoticeUserId(null);
                        if (isAssignOpen) {
                          setAssigningUserId(null);
                        } else {
                          setAssignForm({
                            authority_type: '',
                            jurisdiction_id: u.primary_jurisdiction_id || '',
                          });
                          setAssigningUserId(u.user_id);
                        }
                      }}
                      className="px-3 py-1.5 rounded-xl border border-border bg-surface-canvas text-navy font-bold inline-flex items-center gap-1.5 cursor-pointer hover:border-emerald-500/70"
                    >
                      <ShieldCheck className="w-3.5 h-3.5 text-emerald-700" />
                      Assign Authority
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => {
                      setAssigningUserId(null);
                      if (!hasAssignedAuthority) {
                        setEditingBoundaryUserId(null);
                        setBoundaryNoticeUserId((prev) => (prev === u.user_id ? null : u.user_id));
                      } else {
                        setBoundaryNoticeUserId(null);
                        setEditingBoundaryUserId((prev) => (prev === u.user_id ? null : u.user_id));
                      }
                    }}
                    className="px-3 py-1.5 rounded-xl border border-border bg-surface-canvas text-navy font-bold inline-flex items-center gap-1.5 cursor-pointer hover:border-emerald-500/70"
                  >
                    <MapPin className="w-3.5 h-3.5 text-emerald-700" />
                    Edit Boundary
                  </button>

                  <button type="button" onClick={() => handleResetPassword(u)} className={btnPrimary}>
                    <KeyRound className="w-3.5 h-3.5" />
                    Reset Password
                  </button>
                  <button
                    type="button"
                    onClick={() => handleToggleStatus(u)}
                    className={u.is_active ? btnDanger : btnPrimary}
                  >
                    <Power className="w-3.5 h-3.5" />
                    {u.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                  {confirmDeleteUserId === u.user_id ? (
                    <div className="inline-flex items-center gap-1.5 bg-rose-50 border border-rose-300 rounded-xl px-2 py-1">
                      <button
                        type="button"
                        disabled={deletingUserId === u.user_id}
                        onClick={() => handleDeleteOfficial(u)}
                        className="px-2.5 py-1 rounded-lg bg-rose-600 text-white font-bold cursor-pointer disabled:opacity-50"
                      >
                        {deletingUserId === u.user_id ? 'Deleting...' : 'Confirm Delete'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteUserId(null)}
                        className="px-2 py-1 rounded-lg border border-border bg-white text-navy font-semibold cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteUserId(u.user_id)}
                      className="px-3 py-1.5 rounded-xl border border-rose-200 bg-rose-50/70 text-rose-700 font-bold inline-flex items-center gap-1.5 cursor-pointer hover:bg-rose-100"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Delete
                    </button>
                  )}
                </div>
              </div>

              {boundaryNoticeUserId === u.user_id && !hasAssignedAuthority && (
                <NoteBox tone="warning">
                  No authority is assigned to <strong>{u.name}</strong> yet. Use{' '}
                  <strong>Assign Authority</strong> first to select an existing Municipal or Institution authority before editing its boundary.
                </NoteBox>
              )}

              {isAssignOpen && (
                <div className="p-3.5 rounded-xl border border-border bg-surface-canvas grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end">
                  <div className="space-y-1">
                    <label className="block text-[11px] font-bold text-navy">Authority Type</label>
                    <select
                      value={assignForm.authority_type}
                      onChange={(e) =>
                        setAssignForm({ authority_type: e.target.value, jurisdiction_id: '' })
                      }
                      className="w-full px-3 py-2 rounded-xl border border-border bg-surface text-navy font-semibold"
                    >
                      <option value="">Select Authority Type...</option>
                      <option value="municipal">Municipal Authority</option>
                      <option value="institution">Institution / Campus Authority</option>
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label className="block text-[11px] font-bold text-navy">Assigned Authority</label>
                    <select
                      value={assignForm.jurisdiction_id}
                      disabled={!assignForm.authority_type}
                      onChange={(e) =>
                        setAssignForm((p) => ({ ...p, jurisdiction_id: e.target.value }))
                      }
                      className="w-full px-3 py-2 rounded-xl border border-border bg-surface text-navy font-semibold disabled:opacity-50"
                    >
                      <option value="">
                        {assignForm.authority_type
                          ? 'Select an existing authority...'
                          : 'Select Authority Type first...'}
                      </option>
                      {assignableAuthorities.map((j) => (
                        <option key={j.id} value={j.id}>
                          {j.name} ({j.code})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={assigningBusy || !assignForm.authority_type || !assignForm.jurisdiction_id}
                      onClick={() => handleAssignAuthority(u)}
                      className={btnPrimary}
                    >
                      {assigningBusy ? 'Assigning...' : 'Save Authority'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setAssigningUserId(null)}
                      className="px-3 py-1.5 rounded-xl border border-border bg-surface text-navy font-semibold cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              {isBoundaryOpen && hasAssignedAuthority && (
                <ManualBoundaryMap
                  officialUserId={u.user_id}
                  onSaved={() => load()}
                  onCancel={() => setEditingBoundaryUserId(null)}
                />
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ComplaintsRoutingPanel() {
  const { showToast } = useToast();
  const [reports, setReports] = useState([]);
  const [jurisdictions, setJurisdictions] = useState([]);
  const [filterMode, setFilterMode] = useState('UNMAPPED_QUEUE');
  const [routeTarget, setRouteTarget] = useState({});
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const [rRes, jRes] = await Promise.all([
      adminListReports({
        routingStatus: filterMode === 'all' ? undefined : filterMode,
        pageSize: 50,
      }),
      adminListJurisdictions(true),
    ]);
    if (rRes.ok) setReports(rRes.data);
    else setError(errorText(rRes.error));
    if (jRes.ok) setJurisdictions(jRes.data);
  }, [filterMode]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRoute = async (reportId) => {
    const jid = routeTarget[reportId];
    if (!jid) return;
    const res = await adminRouteReport(reportId, { jurisdiction_id: jid });
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    showToast({
      type: 'success',
      title: 'Complaint routed',
      message: res.data.jurisdiction_name || 'Assigned to jurisdiction.',
    });
    load();
  };

  return (
    <div className="space-y-4">
      <ErrorBox>{error}</ErrorBox>

      <div className="flex flex-wrap items-center gap-2">
        {[
          { value: 'UNMAPPED_QUEUE', label: 'Unmapped & Ambiguous Queue' },
          { value: 'all', label: 'All Jurisdictions' },
        ].map((t) => (
          <button
            key={t.value}
            type="button"
            onClick={() => setFilterMode(t.value)}
            className={`px-3.5 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
              filterMode === t.value
                ? 'bg-primary text-white border-primary'
                : 'bg-surface text-navy border-border'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {reports.length === 0 ? (
        <NoteBox>No complaints match this routing filter.</NoteBox>
      ) : (
        <div className="bg-surface rounded-2xl border border-border divide-y divide-border">
          {reports.map((r) => (
            <div key={r.id} className="p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-sm text-navy">{r.title}</span>
                  <span className="px-2 py-0.5 rounded-full font-semibold bg-surface-canvas border border-border">
                    {r.routing_status}
                  </span>
                  {r.jurisdiction_name && (
                    <span className="px-2 py-0.5 rounded-full font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                      {r.jurisdiction_name}
                    </span>
                  )}
                </div>
                <div className="text-muted flex items-center gap-2">
                  <MapPin className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    {r.location_text || `${r.latitude ?? '?'}, ${r.longitude ?? '?'}`} ·{' '}
                    {formatDate(r.created_at)}
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <select
                  value={routeTarget[r.id] || ''}
                  onChange={(e) => setRouteTarget((p) => ({ ...p, [r.id]: e.target.value }))}
                  className="px-2.5 py-1.5 rounded-xl border border-border bg-surface-canvas text-xs text-navy"
                >
                  <option value="">Assign jurisdiction...</option>
                  {jurisdictions.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.name} ({j.code})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!routeTarget[r.id]}
                  onClick={() => handleRoute(r.id)}
                  className={btnPrimary}
                >
                  Route
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function AnalyticsAuditPanel() {
  const [analytics, setAnalytics] = useState(null);
  const [logs, setLogs] = useState([]);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const [aRes, lRes] = await Promise.all([adminGetAnalytics(), adminListAuditLogs(50)]);
    if (aRes.ok) {
      setAnalytics(aRes.data);
      setError('');
    } else {
      setError(errorText(aRes.error));
    }
    if (lRes.ok) setLogs(lRes.data);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useAdminLiveSync(load);

  return (
    <div className="space-y-6">
      <ErrorBox>{error}</ErrorBox>

      {analytics && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[
              { label: 'Total Complaints', value: analytics.total_reports },
              { label: 'Mapped', value: analytics.mapped_reports },
              { label: 'Unmapped', value: analytics.unmapped_reports },
              { label: 'Active Jurisdictions', value: analytics.active_jurisdictions },
              { label: 'Active Officials', value: analytics.active_officials },
            ].map((item) => (
              <div key={item.label} className="bg-surface rounded-2xl border border-border p-4">
                <div className="text-[11px] font-semibold text-muted">{item.label}</div>
                <div className="text-2xl font-semibold tabular-nums text-navy mt-1">{item.value}</div>
              </div>
            ))}
          </div>

          <div className="bg-surface rounded-2xl border border-border overflow-hidden">
            <div className="px-5 py-3 border-b border-border flex items-center gap-2">
              <Activity className="w-4 h-4 text-primary" />
              <h3 className="text-sm font-semibold text-navy">Authority-Wise Analytics</h3>
            </div>
            <div className="divide-y divide-border text-xs">
              {analytics.by_authority.map((row) => (
                <div key={row.code || row.jurisdiction_name} className="px-5 py-3 flex items-center justify-between gap-3">
                  <div>
                    <span className="font-bold text-navy">{row.jurisdiction_name}</span>
                    {row.code && <span className="ml-2 font-mono text-muted">({row.code})</span>}
                  </div>
                  <div className="flex items-center gap-4 font-semibold">
                    <span>Total: {row.total_reports}</span>
                    <span className="text-amber-700">Open: {row.open_reports}</span>
                    <span className="text-emerald-700">Resolved: {row.resolved_reports}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="bg-surface rounded-2xl border border-border overflow-hidden">
        <div className="px-5 py-3 border-b border-border flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-primary" />
          <h3 className="text-sm font-semibold text-navy">Administrative Audit Log</h3>
        </div>
        <div className="divide-y divide-border text-xs">
          {logs.map((log) => (
            <div key={log.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-mono font-bold text-navy">{log.action}</span>
                <span className="text-muted">
                  {' '}
                  · {log.target_type} ({log.target_id.slice(0, 8)}...) · by {log.actor_name || 'Admin'}
                </span>
              </div>
              <span className="text-muted">{formatDate(log.created_at)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
