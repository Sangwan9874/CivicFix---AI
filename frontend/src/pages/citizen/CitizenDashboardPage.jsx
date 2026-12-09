import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  PlusCircle,
} from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import StatCard from '../../components/common/StatCard';
import StatusBadge from '../../components/common/StatusBadge';
import FilterBar from '../../components/common/FilterBar';
import DataTable from '../../components/common/DataTable';
import EmptyState from '../../components/common/EmptyState';
import Pagination from '../../components/common/Pagination';
import { DashboardSkeleton } from '../../components/common/Skeleton';
import ComplaintCard from '../../components/complaints/ComplaintCard';
import ReportsMapView from '../../components/reports/ReportsMapView';
import { ErrorBox } from '../../components/reports/ui';
import { listAllReports } from '../../services/reportService';
import { errorText } from '../../services/apiClient';
import { getCurrentUser } from '../../services/authService';
import { usePersistedViewMode, useUrlFilterState } from '../../hooks/useDashboardFilters';
import { useAutoRefresh } from '../../hooks/useAutoRefresh';
import RefreshButton from '../../components/ui/RefreshButton';
import { CIVIC_CATEGORIES, categoryLabel } from '../../constants/civicCategories';
import { STATUS_FILTER_OPTIONS, OPEN_FILTER, matchesStatusFilter } from '../../constants/complaintStatuses';
import { formatDate } from '../../utils/formatters';
import { ROLES } from '../../constants/roles';
import { staggerContainer, fadeUp } from '../../lib/motion';

/**
 * CitizenDashboardPage
 * The citizen's own reports (GET /reports returns only theirs), with counts,
 * search, filters and a card or table view. Opening a report goes to
 * /citizen/reports/:id.
 */
const CITIZEN_VIEW_MODES = ['grid', 'table', 'map'];
const CITIZEN_FILTER_DEFAULTS = {
  q: '',
  status: OPEN_FILTER,
  category: 'all',
  sort: 'newest',
};
const PAGE_SIZE = 9;

export default function CitizenDashboardPage() {
  const navigate = useNavigate();
  const user = getCurrentUser();
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState('');

  const { getParam, getPage, updateParams, resetAll } = useUrlFilterState(CITIZEN_FILTER_DEFAULTS);
  const search = getParam('q');
  const statusFilter = getParam('status');
  const categoryFilter = getParam('category');
  const sortBy = getParam('sort');
  const currentPage = getPage();

  const setSearch = (val) => updateParams({ q: val });
  const setStatusFilter = (val) => updateParams({ status: val });
  const setCategoryFilter = (val) => updateParams({ category: val });
  const setSortBy = (val) => updateParams({ sort: val });
  const setCurrentPage = (page) => updateParams({ page }, { resetPage: false });

  const [viewMode, setViewMode] = usePersistedViewMode(
    'civicfix_citizen_view_mode',
    'grid',
    CITIZEN_VIEW_MODES,
  );

  const applyReportsResponse = useCallback((res) => {
    if (res.ok) {
      setReports(res.data);
      setError('');
    } else {
      setError(errorText(res.error));
    }
    setIsRefreshing(false);
    setLoading(false);
  }, []);

  const loadReports = useCallback(async () => {
    setIsRefreshing(true);
    const res = await listAllReports();
    applyReportsResponse(res);
  }, [applyReportsResponse]);

  useEffect(() => {
    let cancelled = false;
    listAllReports().then((res) => {
      if (!cancelled) applyReportsResponse(res);
    });
    return () => {
      cancelled = true;
    };
  }, [applyReportsResponse]);

  useAutoRefresh(loadReports);

  const filteredReports = reports
    .filter((r) => {
      const q = search.toLowerCase().trim();
      const matchesSearch =
        !q ||
        r.title.toLowerCase().includes(q) ||
        r.description.toLowerCase().includes(q) ||
        (r.location_text || '').toLowerCase().includes(q);
      const matchesStatus = matchesStatusFilter(r.status, statusFilter);
      const matchesCategory =
        categoryFilter === 'all' || (categoryFilter === 'none' ? !r.category : r.category === categoryFilter);
      return matchesSearch && matchesStatus && matchesCategory;
    })
    .sort((a, b) => {
      const diff = new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      return sortBy === 'oldest' ? diff : -diff;
    });

  const count = (...statuses) => reports.filter((r) => statuses.includes(r.status)).length;
  const hasFilters = search || statusFilter !== OPEN_FILTER || categoryFilter !== 'all';
  // Closed (withdrawn) reports are hidden by default, not deleted.
  const hiddenClosed = statusFilter === OPEN_FILTER ? count('closed') : 0;

  const totalPages = Math.max(1, Math.ceil(filteredReports.length / PAGE_SIZE));
  const safePage = Math.min(currentPage, totalPages);
  const paginatedReports = filteredReports.slice(
    (safePage - 1) * PAGE_SIZE,
    safePage * PAGE_SIZE,
  );

  const resetFilters = resetAll;

  const openReport = (report) => navigate(`/citizen/reports/${report.id}`);

  const columns = [
    {
      key: 'title',
      title: 'Report',
      render: (title, row) => (
        <div className="max-w-xs sm:max-w-md">
          <span className="font-bold text-navy block truncate">{title}</span>
          <span className="text-[11px] text-muted font-medium truncate block">
            {categoryLabel(row.category)}
            {row.location_text ? ` • ${row.location_text}` : ''}
          </span>
        </div>
      ),
    },
    { key: 'status', title: 'Status', render: (st) => <StatusBadge status={st} /> },
    {
      key: 'updated_at',
      title: 'Updated',
      render: (d, row) => (
        <span className="text-muted font-mono text-[11px] tabular-nums">
          {formatDate(d || row.created_at)}
        </span>
      ),
    },
    {
      key: 'created_at',
      title: 'Reported',
      render: (d) => <span className="text-muted font-mono text-[11px] tabular-nums">{formatDate(d)}</span>,
    },
    {
      key: 'actions',
      title: 'Action',
      align: 'right',
      render: (_, row) => (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            openReport(row);
          }}
          className="px-3 py-1.5 rounded-xl border border-border bg-surface hover:bg-surface-canvas text-xs font-bold text-primary transition-colors shadow-2xs cursor-pointer focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none"
        >
          Open
        </button>
      ),
    },
  ];

  return (
    <DashboardLayout
      activeRole={ROLES.CITIZEN}
      title="My reports"
      subtitle="Report civic problems and follow what happens to them."
    >
      {/* Welcome */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-5">
        <h2 className="text-base sm:text-lg font-bold text-navy tracking-tight">
          Welcome back, {user?.name || 'Citizen'}
        </h2>
        <div className="flex flex-wrap items-center gap-2.5 self-start sm:self-center">
          <RefreshButton onClick={loadReports} isRefreshing={isRefreshing} />
          <RefreshButton
            onClick={() => navigate('/citizen/report')}
            label="Report New Issue"
            variant="mint"
            icon={<PlusCircle className="w-4 h-4 shrink-0" strokeWidth={2.25} />}
          />
        </div>
      </div>

      {/* Counts */}
      <motion.div
        variants={staggerContainer(0.06, 0.04)}
        initial="hidden"
        animate="visible"
        className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-6"
      >
        <motion.div variants={fadeUp}>
          <StatCard
            title="Total Reports"
            value={reports.length - count('closed')}
            iconSrc="https://img.icons8.com/?size=100&id=mETKjGErm6nY&format=png&color=000000"
            accentColor="emerald"
            subtext={count('closed') ? `${count('closed')} closed, not counted` : 'Everything not closed'}
            onClick={() => setStatusFilter(OPEN_FILTER)}
            active={statusFilter === OPEN_FILTER}
          />
        </motion.div>
        <motion.div variants={fadeUp}>
          <StatCard
            title="Pending"
            value={count('reported', 'under_review')}
            iconSrc="https://img.icons8.com/?size=100&id=11wP6a01zXmR&format=png&color=000000"
            accentColor="blue"
            subtext="Reported or under review"
            onClick={() => setStatusFilter(statusFilter === 'pending_group' ? OPEN_FILTER : 'pending_group')}
            active={statusFilter === 'pending_group'}
          />
        </motion.div>
        <motion.div variants={fadeUp}>
          <StatCard
            title="In Progress"
            value={count('in_progress', 'awaiting_verification')}
            iconSrc="https://img.icons8.com/?size=100&id=GY998XADYdYh&format=png&color=000000"
            accentColor="purple"
            subtext="In progress or awaiting your check"
            onClick={() => setStatusFilter(statusFilter === 'in_progress_group' ? OPEN_FILTER : 'in_progress_group')}
            active={statusFilter === 'in_progress_group'}
          />
        </motion.div>
        <motion.div variants={fadeUp}>
          <StatCard
            title="Resolved"
            value={count('resolved')}
            iconSrc="https://img.icons8.com/?size=100&id=40318&format=png&color=000000"
            accentColor="emerald"
            subtext="Confirmed by residents"
            onClick={() => setStatusFilter(statusFilter === 'resolved' ? OPEN_FILTER : 'resolved')}
            active={statusFilter === 'resolved'}
          />
        </motion.div>
      </motion.div>

      {/* Filters */}
      <div className="space-y-3 mb-5">
        <FilterBar
          searchQuery={search}
          onSearchChange={setSearch}
          searchPlaceholder="Search by title, description or place..."
          totalResults={filteredReports.length}
          onReset={resetFilters}
          filters={[
            {
              id: 'status',
              label: 'Filter by status',
              menuTitle: 'Report status',
              value: statusFilter,
              defaultValue: OPEN_FILTER,
              onChange: setStatusFilter,
              options: [
                ...STATUS_FILTER_OPTIONS.map((opt) => ({
                  ...opt,
                  count:
                    opt.value === OPEN_FILTER
                      ? reports.length - count('closed')
                      : opt.value === 'all'
                        ? reports.length
                        : count(opt.value),
                })),
                {
                  value: 'pending_group',
                  label: 'Pending',
                  count: count('reported', 'under_review'),
                },
                {
                  value: 'in_progress_group',
                  label: 'In Progress',
                  count: count('in_progress', 'awaiting_verification'),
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
              defaultValue: 'newest',
              onChange: setSortBy,
              options: [
                { value: 'newest', label: 'Newest first' },
                { value: 'oldest', label: 'Oldest first' },
              ],
            },
          ]}
        />

        <div className="flex items-center justify-between text-xs text-muted">
          <div className="font-medium">
            {hiddenClosed > 0 && (
              <>
                {hiddenClosed} closed hidden{' '}
                <button
                  type="button"
                  onClick={() => setStatusFilter('closed')}
                  className="font-semibold text-primary hover:underline cursor-pointer"
                >
                  Show closed
                </button>
              </>
            )}
          </div>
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
      </div>

      <ErrorBox>{error}</ErrorBox>

      {loading ? (
        <DashboardSkeleton count={4} />
      ) : filteredReports.length === 0 ? (
        !error && (
          <EmptyState
            {...(hasFilters
              ? {
                  title: 'No matching reports',
                  description: 'Try other search words or clear the filters.',
                  actionLabel: 'Clear filters',
                  onAction: resetFilters,
                }
              : hiddenClosed > 0
              ? {
                  title: 'No open reports',
                  description: 'All your reports are closed. They are kept, just hidden from this list.',
                  actionLabel: 'Show closed reports',
                  onAction: () => setStatusFilter('closed'),
                }
              : {
                  title: "You haven't reported anything yet",
                  description: 'Seen a pothole, overflowing garbage or a broken streetlight? Report it here.',
                  actionLabel: 'Report your first issue',
                  onAction: () => navigate('/citizen/report'),
                })}
          />
        )
      ) : viewMode === 'map' ? (
        <ReportsMapView reports={filteredReports} onSelectReport={openReport} />
      ) : viewMode === 'grid' ? (
        <>
          <motion.div
            variants={staggerContainer(0.04, 0.02)}
            initial="hidden"
            animate="visible"
            className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
          >
            {paginatedReports.map((r) => (
              <motion.div key={r.id} variants={fadeUp}>
                <ComplaintCard complaint={r} onSelect={openReport} />
              </motion.div>
            ))}
          </motion.div>
          <Pagination
            currentPage={safePage}
            totalPages={totalPages}
            totalItems={filteredReports.length}
            pageSize={PAGE_SIZE}
            onPageChange={setCurrentPage}
          />
        </>
      ) : (
        <>
          <div className="bg-surface rounded-2xl border border-border shadow-2xs overflow-hidden">
            <DataTable columns={columns} data={paginatedReports} onRowClick={openReport} />
          </div>
          <Pagination
            currentPage={safePage}
            totalPages={totalPages}
            totalItems={filteredReports.length}
            pageSize={PAGE_SIZE}
            onPageChange={setCurrentPage}
          />
        </>
      )}
    </DashboardLayout>
  );
}
