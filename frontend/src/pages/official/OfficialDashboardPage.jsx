import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ClipboardList } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import RefreshButton from '../../components/ui/RefreshButton';
import StatCard from '../../components/common/StatCard';
import StatusBadge from '../../components/common/StatusBadge';
import FilterBar from '../../components/common/FilterBar';
import DataTable from '../../components/common/DataTable';
import EmptyState from '../../components/common/EmptyState';
import Pagination from '../../components/common/Pagination';
import { DashboardSkeleton } from '../../components/common/Skeleton';
import CategoryIcon from '../../components/icons3d/CategoryIcon';
import ComplaintCard from '../../components/complaints/ComplaintCard';
import ReportsMapView from '../../components/reports/ReportsMapView';
import { ErrorBox } from '../../components/reports/ui';
import { listAllReports } from '../../services/reportService';
import { getUniversityDashboard, listBoundaryMapFeatures, listMyJurisdictions } from '../../services/jurisdictionService';
import { errorText } from '../../services/apiClient';
import { getCurrentUser } from '../../services/authService';
import { usePersistedViewMode, useUrlFilterState } from '../../hooks/useDashboardFilters';
import { useAutoRefresh } from '../../hooks/useAutoRefresh';
import { CIVIC_CATEGORIES, categoryLabel } from '../../constants/civicCategories';
import { STATUS_FILTER_OPTIONS, OPEN_FILTER, matchesStatusFilter } from '../../constants/complaintStatuses';
import { ROLES } from '../../constants/roles';
import { formatDate } from '../../utils/formatters';
import { staggerContainer, fadeUp } from '../../lib/motion';

/**
 * OfficialDashboardPage
 * Officials see every report (GET /reports). They open a report to change
 * its status or add after-repair photos. They cannot edit reports, see
 * drafts, or vote on repairs.
 */
const OFFICIAL_VIEW_MODES = ['grid', 'table', 'map'];
const OFFICIAL_FILTER_DEFAULTS = {
  q: '',
  status: OPEN_FILTER,
  review: 'all',
  category: 'all',
  sort: 'oldest',
};
const PAGE_SIZE = 10;

export default function OfficialDashboardPage() {
  const navigate = useNavigate();
  const user = getCurrentUser();
  const [reports, setReports] = useState([]);
  const [myJurisdictions, setMyJurisdictions] = useState([]);
  const [myBoundaries, setMyBoundaries] = useState([]);
  const [universityData, setUniversityData] = useState(null);
  const [selectedJurisdiction, setSelectedJurisdiction] = useState('all');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const { getParam, getPage, updateParams, resetAll } = useUrlFilterState(OFFICIAL_FILTER_DEFAULTS);
  const search = getParam('q');
  const statusFilter = getParam('status');
  const reviewFilter = getParam('review');
  const categoryFilter = getParam('category');
  const sortBy = getParam('sort');
  const currentPage = getPage();

  const setSearch = (val) => updateParams({ q: val });
  const setStatusFilter = (val) => updateParams({ status: val });
  const setReviewFilter = (val) => updateParams({ review: val });
  const setCategoryFilter = (val) => updateParams({ category: val });
  const setSortBy = (val) => updateParams({ sort: val });
  const setCurrentPage = (page) => updateParams({ page }, { resetPage: false });

  const [viewMode, setViewMode] = usePersistedViewMode(
    'civicfix_official_view_mode',
    'table',
    OFFICIAL_VIEW_MODES,
  );

  const applyReportsResponse = useCallback((res) => {
    if (res.ok) {
      setReports(res.data);
      setError('');
    } else {
      setError(errorText(res.error));
    }
    setRefreshing(false);
    setLoading(false);
  }, []);

  const load = useCallback(async () => {
    setRefreshing(true);
    const [reportsRes, jRes, bRes] = await Promise.all([
      listAllReports(),
      listMyJurisdictions(),
      listBoundaryMapFeatures(),
    ]);
    applyReportsResponse(reportsRes);
    if (jRes.ok && Array.isArray(jRes.data)) {
      setMyJurisdictions(jRes.data);
    }
    if (bRes.ok && Array.isArray(bRes.data)) {
      setMyBoundaries(bRes.data);
    }
  }, [applyReportsResponse]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([listAllReports(), listMyJurisdictions(), getUniversityDashboard(), listBoundaryMapFeatures()]).then(([reportsRes, jRes, uniRes, bRes]) => {
      if (cancelled) return;
      applyReportsResponse(reportsRes);
      if (jRes.ok && Array.isArray(jRes.data)) {
        setMyJurisdictions(jRes.data);
      }
      if (uniRes.ok && uniRes.data?.institution) {
        setUniversityData(uniRes.data);
      }
      if (bRes.ok && Array.isArray(bRes.data)) {
        setMyBoundaries(bRes.data);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [applyReportsResponse]);

  useAutoRefresh(load);

  useEffect(() => {
    const handleStorage = (e) => {
      if (e.key === 'civicfix:boundary-updated') load();
    };
    window.addEventListener('storage', handleStorage);

    let channel;
    if (typeof BroadcastChannel !== 'undefined') {
      channel = new BroadcastChannel('civicfix-boundary-sync');
      channel.onmessage = () => {
        load();
      };
    }

    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        load();
      }
    }, 15000);

    return () => {
      window.removeEventListener('storage', handleStorage);
      if (channel) channel.close();
      window.clearInterval(intervalId);
    };
  }, [load]);

  const count = (status) => reports.filter((r) => r.status === status).length;

  const visible = reports
    .filter((r) => selectedJurisdiction === 'all' || r.jurisdiction_id === selectedJurisdiction)
    .filter((r) => {
      const q = search.toLowerCase().trim();
      const matchesSearch =
        !q ||
        r.title.toLowerCase().includes(q) ||
        r.description.toLowerCase().includes(q) ||
        (r.location_text || '').toLowerCase().includes(q) ||
        (r.human_review_reason || '').toLowerCase().includes(q);
      const matchesStatus = matchesStatusFilter(r.status, statusFilter);
      const matchesReview =
        reviewFilter === 'all' ||
        r.human_review_status === reviewFilter ||
        (reviewFilter === 'PENDING' && r.authenticity_status === 'PENDING_HUMAN_REVIEW') ||
        (reviewFilter === 'APPROVED' && r.authenticity_status === 'HUMAN_VERIFIED') ||
        (reviewFilter === 'REJECTED' && r.authenticity_status === 'HUMAN_REJECTED');
      const matchesCategory =
        categoryFilter === 'all' || (categoryFilter === 'none' ? !r.category : r.category === categoryFilter);
      return matchesSearch && matchesStatus && matchesReview && matchesCategory;
    })
    .sort((a, b) => {
      const diff = new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      return sortBy === 'oldest' ? diff : -diff;
    });

  const totalPages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const safePage = Math.min(currentPage, totalPages);
  const paginatedVisible = visible.slice(
    (safePage - 1) * PAGE_SIZE,
    safePage * PAGE_SIZE,
  );

  const openReport = (report) => navigate(`/official/reports/${report.id}`);

  const columns = [
    {
      key: 'title',
      title: 'Report',
      render: (title, row) => (
        <div className="flex items-center gap-2.5 max-w-xs sm:max-w-md">
          <CategoryIcon category={row.category || 'other'} size={24} />
          <div className="min-w-0">
            <span className="font-bold text-navy block truncate">{title}</span>
            <span className="text-[11px] text-muted font-medium truncate block">
              {categoryLabel(row.category)}
              {row.location_text ? ` • ${row.location_text}` : ''}
            </span>
          </div>
        </div>
      ),
    },
    {
      key: 'status',
      title: 'Status',
      render: (st, row) => {
        const isPendingHr =
          row.human_review_status === 'PENDING' || row.authenticity_status === 'PENDING_HUMAN_REVIEW';
        const isApprovedHr =
          row.human_review_status === 'APPROVED' || row.authenticity_status === 'HUMAN_VERIFIED';
        const isRejectedHr =
          row.human_review_status === 'REJECTED' || row.authenticity_status === 'HUMAN_REJECTED';
        return (
          <div className="flex flex-col items-start gap-1">
            <StatusBadge status={st} />
            {isPendingHr && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full border text-[10px] font-extrabold tracking-wide bg-amber-50 text-amber-800 border-amber-300 dark:bg-amber-950/40 dark:text-amber-200 dark:border-amber-800">
                PENDING HUMAN REVIEW
              </span>
            )}
            {isApprovedHr && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full border text-[10px] font-extrabold tracking-wide bg-emerald-50 text-emerald-800 border-emerald-300 dark:bg-emerald-950/40 dark:text-emerald-200 dark:border-emerald-800">
                HUMAN VERIFIED
              </span>
            )}
            {isRejectedHr && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full border text-[10px] font-extrabold tracking-wide bg-rose-50 text-rose-800 border-rose-300 dark:bg-rose-950/40 dark:text-rose-200 dark:border-rose-800">
                HUMAN REVIEW REJECTED
              </span>
            )}
          </div>
        );
      },
    },
    {
      key: 'created_at',
      title: 'Reported',
      render: (d) => <span className="text-muted font-mono text-[11px] tabular-nums">{formatDate(d)}</span>,
    },
    {
      key: 'support_count',
      title: 'Me too',
      align: 'right',
      render: (n) => <span className="tabular-nums font-semibold text-navy">{n}</span>,
    },
    {
      key: 'updated_at',
      title: 'Last change',
      render: (d) => <span className="text-muted font-mono text-[11px] tabular-nums">{formatDate(d)}</span>,
    },
  ];

  const statCard = (title, status, iconSrc, accentColor, subtext) => (
    <motion.div variants={fadeUp}>
      <StatCard
        title={title}
        value={count(status)}
        iconSrc={iconSrc}
        accentColor={accentColor}
        subtext={subtext}
        onClick={() => setStatusFilter(statusFilter === status ? OPEN_FILTER : status)}
      />
    </motion.div>
  );

  return (
    <DashboardLayout
      activeRole={ROLES.OFFICIAL}
      title={universityData ? `${universityData.institution.name} — Campus Portal` : 'Reports queue'}
      subtitle={
        universityData
          ? 'Review campus complaints, inspect evidence, and record resolution remarks.'
          : 'Review reports, record progress, and claim repairs.'
      }
    >
      {universityData && (
        <div className="mb-5 p-4 rounded-2xl border border-emerald-200 bg-emerald-50/60 dark:bg-emerald-950/20 dark:border-emerald-800 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-emerald-900 dark:text-emerald-200">
              University Campus Admin · {universityData.institution.code}
            </div>
            <div className="text-xs text-muted">
              Total: <strong>{universityData.kpis.total}</strong> · Pending: <strong>{universityData.kpis.pending}</strong> · In Progress: <strong>{universityData.kpis.in_progress}</strong> · Resolved: <strong>{universityData.kpis.resolved}</strong>
            </div>
          </div>
          {Object.keys(universityData.by_category || {}).length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(universityData.by_category).map(([cat, cnt]) => (
                <span key={cat} className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-surface border border-border text-navy">
                  {categoryLabel(cat)}: {cnt}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
      {/* Welcome */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-5">
        <h2 className="text-base sm:text-lg font-bold text-navy tracking-tight">
          Welcome back, {user?.name || 'Official'}
        </h2>
        <div className="flex flex-wrap items-center gap-2.5 self-start sm:self-center">
          {myJurisdictions.length === 1 && (
            <span className="px-3 py-1.5 rounded-full text-xs font-bold bg-emerald-50 text-emerald-800 border border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800">
              {myJurisdictions[0].name}
            </span>
          )}
          {myJurisdictions.length > 1 && (
            <select
              aria-label="Filter by assigned jurisdiction"
              value={selectedJurisdiction}
              onChange={(e) => setSelectedJurisdiction(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-border bg-surface text-xs font-bold text-navy focus:outline-none focus:ring-2 focus:ring-emerald-500/30"
            >
              <option value="all">All assigned jurisdictions ({myJurisdictions.length})</option>
              {myJurisdictions.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.name} ({j.code})
                </option>
              ))}
            </select>
          )}
          <RefreshButton onClick={load} isRefreshing={refreshing} />
        </div>
      </div>

      <motion.div
        variants={staggerContainer(0.06, 0.04)}
        initial="hidden"
        animate="visible"
        className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-6"
      >
        {statCard('New', 'reported', 'https://img.icons8.com/?size=100&id=mETKjGErm6nY&format=png&color=000000', 'amber', 'Not reviewed yet')}
        {statCard('Under review', 'under_review', 'https://img.icons8.com/?size=100&id=11wP6a01zXmR&format=png&color=000000', 'blue', 'Being looked at')}
        {statCard('In progress', 'in_progress', 'https://img.icons8.com/?size=100&id=GY998XADYdYh&format=png&color=000000', 'teal', 'Repair started')}
        {statCard('Awaiting residents', 'awaiting_verification', 'https://img.icons8.com/?size=100&id=40318&format=png&color=000000', 'purple', 'Repair claimed, being checked')}
      </motion.div>

      <div className="mb-5">
        <FilterBar
          searchQuery={search}
          onSearchChange={setSearch}
          searchPlaceholder="Search by title, description or place..."
          totalResults={visible.length}
          onReset={resetAll}
          filters={[
            {
              id: 'status',
              label: 'Filter by status',
              menuTitle: 'Report status',
              value: statusFilter,
              defaultValue: OPEN_FILTER,
              onChange: setStatusFilter,
              options: STATUS_FILTER_OPTIONS.map((opt) => ({
                ...opt,
                count:
                  opt.value === OPEN_FILTER
                    ? reports.length - count('closed')
                    : opt.value === 'all'
                      ? reports.length
                      : count(opt.value),
              })),
            },
            {
              id: 'human-review',
              label: 'Filter by human review',
              menuTitle: 'Human review',
              value: reviewFilter,
              onChange: setReviewFilter,
              options: [
                { value: 'all', label: 'All Reports', count: reports.length },
                {
                  value: 'PENDING',
                  label: 'Pending Human Review',
                  count: reports.filter(
                    (r) =>
                      r.human_review_status === 'PENDING' ||
                      r.authenticity_status === 'PENDING_HUMAN_REVIEW',
                  ).length,
                },
                {
                  value: 'APPROVED',
                  label: 'Human Verified',
                  count: reports.filter(
                    (r) =>
                      r.human_review_status === 'APPROVED' ||
                      r.authenticity_status === 'HUMAN_VERIFIED',
                  ).length,
                },
                {
                  value: 'REJECTED',
                  label: 'Human Review Rejected',
                  count: reports.filter(
                    (r) =>
                      r.human_review_status === 'REJECTED' ||
                      r.authenticity_status === 'HUMAN_REJECTED',
                  ).length,
                },
              ],
            },
            {
              id: 'category',
              label: 'Filter by category',
              menuTitle: 'Category',
              value: categoryFilter,
              onChange: setCategoryFilter,
              options: [
                { value: 'all', label: 'All categories', count: reports.length },
                ...CIVIC_CATEGORIES.map((c) => ({
                  value: c.id,
                  label: c.label,
                  count: reports.filter((r) => r.category === c.id).length,
                })),
                {
                  value: 'none',
                  label: 'Category not set',
                  count: reports.filter((r) => !r.category).length,
                },
              ],
            },
            {
              id: 'sort',
              label: 'Sort by date',
              menuTitle: 'Sort order',
              value: sortBy,
              defaultValue: 'oldest',
              onChange: setSortBy,
              options: [
                { value: 'oldest', label: 'Oldest first' },
                { value: 'newest', label: 'Newest first' },
              ],
            },
          ]}
        />
      </div>

      <ErrorBox>{error}</ErrorBox>
      {loading ? (
        <DashboardSkeleton count={4} />
      ) : visible.length === 0 ? (
        <div className="space-y-4">
          {!error && <EmptyState title="No reports here" description="No report matches these filters." />}
          {myBoundaries.length > 0 && (
            <ReportsMapView
              reports={[]}
              boundaries={myBoundaries}
              showEmptyWhenNoReports={false}
              onSelectReport={openReport}
            />
          )}
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between mb-3">
            <p className="text-[11px] text-muted">
              Select a report to view photos, location, and review or update status.
            </p>
            <div className="flex items-center gap-0.5 p-0.5 bg-surface rounded-full border border-border">
              {[
                { mode: 'grid', label: 'Cards', iconSrc: 'https://img.icons8.com/?size=100&id=jTitZ36ff5Xn&format=png&color=000000' },
                { mode: 'table', label: 'Table', iconSrc: 'https://img.icons8.com/?size=100&id=X7lDUtxlXIZY&format=png&color=000000' },
                { mode: 'map', label: 'Map', iconSrc: 'https://img.icons8.com/?size=100&id=aREqE_6a_Aq0&format=png&color=000000' },
              ].map(({ mode, label, iconSrc }) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setViewMode(mode)}
                  className={`px-3 py-1 rounded-full flex items-center gap-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                    viewMode === mode
                      ? 'bg-surface-raised text-navy border border-border/80 shadow-2xs'
                      : 'text-muted hover:text-navy border border-transparent'
                  }`}
                >
                  <img src={iconSrc} alt="" loading="lazy" decoding="async" className="w-4 h-4 object-contain shrink-0" />
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </div>

          {viewMode === 'map' ? (
            <ReportsMapView
              reports={visible}
              boundaries={myBoundaries}
              showEmptyWhenNoReports={false}
              onSelectReport={openReport}
            />
          ) : viewMode === 'grid' ? (
            <>
              <motion.div
                variants={staggerContainer(0.04, 0.02)}
                initial="hidden"
                animate="visible"
                className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
              >
                {paginatedVisible.map((r) => (
                  <motion.div key={r.id} variants={fadeUp}>
                    <ComplaintCard complaint={r} onSelect={openReport} />
                  </motion.div>
                ))}
              </motion.div>
              <Pagination
                currentPage={safePage}
                totalPages={totalPages}
                totalItems={visible.length}
                pageSize={PAGE_SIZE}
                onPageChange={setCurrentPage}
              />
            </>
          ) : (
            <>
              <section
                aria-label="Reports list"
                className="bg-surface rounded-2xl border border-border shadow-2xs overflow-hidden"
              >
                <div className="px-4 sm:px-5 py-3.5 border-b border-border flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ClipboardList className="w-4 h-4 text-primary shrink-0" />
                    <h2 className="text-sm font-bold text-navy">Reports</h2>
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-surface-canvas border border-border text-muted tabular-nums">
                      {visible.length}
                    </span>
                  </div>
                </div>
                <DataTable
                  columns={columns}
                  data={paginatedVisible}
                  onRowClick={openReport}
                  className="border-0 rounded-none shadow-none"
                />
              </section>
              <Pagination
                currentPage={safePage}
                totalPages={totalPages}
                totalItems={visible.length}
                pageSize={PAGE_SIZE}
                onPageChange={setCurrentPage}
              />
            </>
          )}
        </>
      )}
    </DashboardLayout>
  );
}
