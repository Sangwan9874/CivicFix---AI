import React, { useCallback, useEffect, useState } from 'react';
import {
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Clock,
  MapPin,
  Calendar,
  UserRound,
  Image as ImageIcon,
  FileText,
  MessageSquarePlus,
  X,
} from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import RefreshButton from '../../components/ui/RefreshButton';
import StatCard from '../../components/common/StatCard';
import FilterBar from '../../components/common/FilterBar';
import EmptyState from '../../components/common/EmptyState';
import { DashboardSkeleton } from '../../components/common/Skeleton';
import CategoryIcon from '../../components/icons3d/CategoryIcon';
import { ErrorBox, btnPrimary, btnSecondary, btnDanger, inputClass } from '../../components/reports/ui';
import {
  addHumanReviewNote,
  approveHumanReview,
  fetchHumanReviewEvidenceFile,
  getHumanReviewDetail,
  listHumanReviewReports,
  rejectHumanReview,
} from '../../services/humanReviewService';
import { getActiveRole } from '../../services/authService';
import { errorText } from '../../services/apiClient';
import { useToast } from '../../context/ToastContext';
import { CIVIC_CATEGORIES, categoryLabel } from '../../constants/civicCategories';
import { formatDate } from '../../utils/formatters';

function ReviewEvidencePreview({ reportId, evidence }) {
  const [url, setUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl = null;
    fetchHumanReviewEvidenceFile(reportId, evidence.id).then((res) => {
      if (!active) {
        if (res.ok) URL.revokeObjectURL(res.url);
        return;
      }
      if (res.ok) {
        objectUrl = res.url;
        setUrl(res.url);
      } else {
        setFailed(true);
      }
    });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [reportId, evidence.id]);

  return (
    <div className="rounded-xl border border-border bg-surface-canvas overflow-hidden">
      <div className="aspect-video bg-stone-100 dark:bg-stone-900 flex items-center justify-center overflow-hidden">
        {url ? (
          <img src={url} alt={evidence.file_name} className="w-full h-full object-contain" />
        ) : failed ? (
          <span className="text-xs text-muted">Could not load image</span>
        ) : (
          <span className="text-xs text-muted">Loading image...</span>
        )}
      </div>
      <div className="p-2.5 flex items-center justify-between gap-2 text-[11px] text-muted">
        <span className="truncate font-semibold text-navy">{evidence.file_name}</span>
        <span className="shrink-0 tabular-nums">{Math.round(evidence.file_size_bytes / 1024)} KB</span>
      </div>
      {evidence.description && (
        <p className="px-2.5 pb-2.5 text-xs text-navy/85">{evidence.description}</p>
      )}
    </div>
  );
}

const REVIEW_BADGE_STYLES = {
  PENDING: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/40 dark:text-amber-200 dark:border-amber-800',
  APPROVED: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-200 dark:border-emerald-800',
  REJECTED: 'bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/40 dark:text-rose-200 dark:border-rose-800',
};

const AUTH_STATUS_LABELS = {
  PENDING_HUMAN_REVIEW: 'Pending Human Review',
  HUMAN_VERIFIED: 'Human Verified',
  HUMAN_REJECTED: 'Human Rejected',
};

export default function HumanReviewPage() {
  const role = getActiveRole();
  const { showToast } = useToast();

  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState({ pending: 0, approved: 0, rejected: 0 });
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const [statusFilter, setStatusFilter] = useState('PENDING');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [search, setSearch] = useState('');

  const [selectedDetail, setSelectedDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [noteInput, setNoteInput] = useState('');
  const [busy, setBusy] = useState('');
  const [actionError, setActionError] = useState('');

  // Confirmation dialog state: { mode: 'approve' | 'reject', report }
  const [confirmDialog, setConfirmDialog] = useState(null);
  const [decisionNote, setDecisionNote] = useState('');
  const [rejectionReason, setRejectionReason] = useState('');

  const applyHumanReviewResponse = useCallback((res) => {
    if (res.ok) {
      setItems(res.data.items || []);
      setCounts(res.data.counts || { pending: 0, approved: 0, rejected: 0 });
      setError('');
    } else {
      setError(errorText(res.error));
    }
    setRefreshing(false);
    setLoading(false);
  }, []);

  const load = useCallback(async () => {
    setRefreshing(true);
    const res = await listHumanReviewReports({
      status: statusFilter,
      category: categoryFilter,
      search,
    });
    applyHumanReviewResponse(res);
  }, [statusFilter, categoryFilter, search, applyHumanReviewResponse]);

  useEffect(() => {
    let cancelled = false;
    listHumanReviewReports({
      status: statusFilter,
      category: categoryFilter,
      search,
    }).then((res) => {
      if (!cancelled) applyHumanReviewResponse(res);
    });
    return () => {
      cancelled = true;
    };
  }, [statusFilter, categoryFilter, search, applyHumanReviewResponse]);

  const openDetail = async (reportId) => {
    setDetailLoading(true);
    setActionError('');
    setNoteInput('');
    const res = await getHumanReviewDetail(reportId);
    if (res.ok) {
      setSelectedDetail(res.data);
    } else {
      showToast({ type: 'error', title: 'Could not load review details', message: errorText(res.error) });
    }
    setDetailLoading(false);
  };

  const handleAddNote = async (e) => {
    e.preventDefault();
    if (!selectedDetail || !noteInput.trim()) return;
    setBusy('note');
    setActionError('');
    const res = await addHumanReviewNote(selectedDetail.report.id, noteInput);
    if (res.ok) {
      setNoteInput('');
      showToast({ type: 'success', title: 'Review note saved', message: '' });
      await Promise.all([openDetail(selectedDetail.report.id), load()]);
    } else {
      setActionError(errorText(res.error));
    }
    setBusy('');
  };

  const handleConfirmDecision = async () => {
    if (!confirmDialog) return;
    const { mode, report } = confirmDialog;
    if (mode === 'reject' && rejectionReason.trim().length < 3) {
      setActionError('Please enter a rejection reason (at least 3 characters).');
      return;
    }

    setBusy(mode);
    setActionError('');
    const res =
      mode === 'approve'
        ? await approveHumanReview(report.id, decisionNote)
        : await rejectHumanReview(report.id, rejectionReason, decisionNote);

    if (res.ok) {
      showToast({
        type: mode === 'approve' ? 'success' : 'info',
        title: mode === 'approve' ? 'Complaint approved for municipal work' : 'Complaint rejected',
        message:
          mode === 'approve'
            ? 'The complaint is now eligible for normal municipal processing.'
            : 'The rejection decision and audit trail have been recorded.',
      });
      setConfirmDialog(null);
      setDecisionNote('');
      setRejectionReason('');
      await load();
      if (selectedDetail?.report?.id === report.id) {
        await openDetail(report.id);
      }
    } else {
      setActionError(errorText(res.error));
    }
    setBusy('');
  };

  return (
    <DashboardLayout
      activeRole={role}
      title="Human Review"
      subtitle="Manually verify complaints whose photo authenticity check could not complete automatically."
      breadcrumbs={[{ label: 'Human Review' }]}
      primaryAction={<RefreshButton onClick={load} isRefreshing={refreshing} />}
    >
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <StatCard
          title="Pending Review"
          value={counts.pending}
          icon={Clock}
          accentColor="amber"
          subtext="Awaiting official verification"
          onClick={() => setStatusFilter('PENDING')}
          active={statusFilter === 'PENDING'}
        />
        <StatCard
          title="Approved"
          value={counts.approved}
          icon={CheckCircle2}
          accentColor="emerald"
          subtext="Passed manual verification"
          onClick={() => setStatusFilter('APPROVED')}
          active={statusFilter === 'APPROVED'}
        />
        <StatCard
          title="Rejected"
          value={counts.rejected}
          icon={XCircle}
          accentColor="rose"
          subtext="Blocked from municipal work"
          onClick={() => setStatusFilter('REJECTED')}
          active={statusFilter === 'REJECTED'}
        />
      </div>

      <FilterBar
        searchQuery={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by title, location, or review reason..."
        totalResults={items.length}
        onReset={() => {
          setSearch('');
          setStatusFilter('PENDING');
          setCategoryFilter('all');
        }}
        filters={[
          {
            id: 'review-status',
            label: 'Review status',
            value: statusFilter,
            defaultValue: 'PENDING',
            onChange: setStatusFilter,
            options: [
              { value: 'PENDING', label: 'Pending Review' },
              { value: 'APPROVED', label: 'Approved' },
              { value: 'REJECTED', label: 'Rejected' },
              { value: 'all', label: 'All Reviews' },
            ],
          },
          {
            id: 'review-category',
            label: 'Category',
            value: categoryFilter,
            onChange: setCategoryFilter,
            options: [
              { value: 'all', label: 'All categories' },
              ...CIVIC_CATEGORIES.map((c) => ({ value: c.id, label: c.label })),
            ],
          },
        ]}
      />

      <ErrorBox>{error}</ErrorBox>

      {loading ? (
        <DashboardSkeleton />
      ) : items.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="No complaints in this review queue"
          description="Complaints submitted when automated photo verification is unavailable will appear here for manual inspection."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((item) => (
            <div
              key={item.id}
              className="rounded-2xl border border-border bg-surface p-4 sm:p-5 shadow-2xs flex flex-col justify-between gap-3"
            >
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <CategoryIcon category={item.category || 'other'} size={22} />
                    <span className="text-xs font-bold text-navy truncate">
                      {categoryLabel(item.category)}
                    </span>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full border text-[11px] font-bold ${
                      REVIEW_BADGE_STYLES[item.human_review_status] || REVIEW_BADGE_STYLES.PENDING
                    }`}
                  >
                    {AUTH_STATUS_LABELS[item.authenticity_status] || item.human_review_status}
                  </span>
                </div>

                <div>
                  <h3 className="text-sm font-bold text-navy line-clamp-1">{item.title}</h3>
                  <p className="text-[11px] font-mono text-muted truncate">ID: {item.id}</p>
                </div>

                <p className="text-xs text-muted line-clamp-2">{item.description}</p>

                <div className="space-y-1 text-[11.5px] text-muted">
                  {item.location_text && (
                    <p className="flex items-center gap-1.5 truncate">
                      <MapPin className="w-3.5 h-3.5 shrink-0" />
                      <span className="truncate">{item.location_text}</span>
                    </p>
                  )}
                  <p className="flex items-center gap-1.5">
                    <UserRound className="w-3.5 h-3.5 shrink-0" />
                    <span>{item.reporter_name || 'Anonymous resident'}</span>
                  </p>
                  <p className="flex items-center gap-1.5 tabular-nums">
                    <Calendar className="w-3.5 h-3.5 shrink-0" />
                    <span>Submitted {formatDate(item.created_at)}</span>
                    <span className="ml-auto inline-flex items-center gap-1 font-semibold text-navy">
                      <ImageIcon className="w-3.5 h-3.5" /> {item.photo_count} photo(s)
                    </span>
                  </p>
                </div>

                {item.human_review_reason && (
                  <div className="p-2.5 rounded-xl bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 text-[11px] text-amber-900 dark:text-amber-200">
                    <span className="font-bold">Reason:</span> {item.human_review_reason}
                  </div>
                )}
              </div>

              <div className="pt-3 border-t border-border flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => openDetail(item.id)}
                  className={btnSecondary}
                >
                  <FileText className="w-3.5 h-3.5" />
                  <span>Inspect details</span>
                </button>

                {item.human_review_status === 'PENDING' && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setActionError('');
                        setDecisionNote('');
                        setRejectionReason('');
                        setConfirmDialog({ mode: 'reject', report: item });
                      }}
                      className={btnDanger}
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      <span>Reject</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setActionError('');
                        setDecisionNote('');
                        setConfirmDialog({ mode: 'approve', report: item });
                      }}
                      className={btnPrimary}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Approve</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {(selectedDetail || detailLoading) && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Human Review Details"
          className="fixed inset-0 z-40 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs"
        >
          <div className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-2xl border border-border bg-surface p-5 sm:p-6 shadow-xl space-y-5">
            {detailLoading || !selectedDetail ? (
              <p className="text-sm text-muted py-8 text-center">Loading complaint details...</p>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3 border-b border-border pb-3">
                  <div>
                    <h2 className="text-base sm:text-lg font-bold text-navy">
                      {selectedDetail.report.title}
                    </h2>
                    <p className="text-[11px] font-mono text-muted">
                      Complaint ID: {selectedDetail.report.id}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedDetail(null)}
                    aria-label="Close details"
                    className="p-1.5 rounded-lg border border-border hover:bg-surface-canvas text-muted cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  <div className="p-3 rounded-xl bg-surface-canvas border border-border space-y-1">
                    <p>
                      <span className="font-bold text-navy">Category:</span>{' '}
                      {categoryLabel(selectedDetail.report.category)}
                    </p>
                    <p>
                      <span className="font-bold text-navy">Submitted by:</span>{' '}
                      {selectedDetail.report.reporter_name || 'Anonymous resident'}
                    </p>
                    <p>
                      <span className="font-bold text-navy">Location:</span>{' '}
                      {selectedDetail.report.location_text || 'Not specified'}
                    </p>
                    <p>
                      <span className="font-bold text-navy">Submitted:</span>{' '}
                      {formatDate(selectedDetail.report.created_at)}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-surface-canvas border border-border space-y-1">
                    <p>
                      <span className="font-bold text-navy">Authenticity Status:</span>{' '}
                      {AUTH_STATUS_LABELS[selectedDetail.report.authenticity_status] ||
                        selectedDetail.report.authenticity_status}
                    </p>
                    <p>
                      <span className="font-bold text-navy">Review Status:</span>{' '}
                      {selectedDetail.report.human_review_status}
                    </p>
                    <p>
                      <span className="font-bold text-navy">Reason:</span>{' '}
                      {selectedDetail.report.human_review_reason || '—'}
                    </p>
                    {selectedDetail.report.human_reviewed_at && (
                      <p>
                        <span className="font-bold text-navy">Reviewed:</span>{' '}
                        {formatDate(selectedDetail.report.human_reviewed_at)}
                        {selectedDetail.report.human_reviewer_name
                          ? ` by ${selectedDetail.report.human_reviewer_name}`
                          : ''}
                      </p>
                    )}
                  </div>
                </div>

                <div className="space-y-1">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-muted">
                    Complaint Description
                  </h3>
                  <p className="text-xs sm:text-sm text-navy whitespace-pre-wrap p-3 rounded-xl bg-surface-canvas border border-border">
                    {selectedDetail.report.description}
                  </p>
                </div>

                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-muted">
                    Submitted Evidence Photos ({selectedDetail.evidence.length})
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {selectedDetail.evidence.map((ev) => (
                      <ReviewEvidencePreview
                        key={ev.id}
                        reportId={selectedDetail.report.id}
                        evidence={ev}
                      />
                    ))}
                  </div>
                </div>

                <form onSubmit={handleAddNote} className="space-y-2 pt-2 border-t border-border">
                  <label htmlFor="internal-review-note" className="block text-xs font-bold text-navy">
                    Internal Review Notes (officials only)
                  </label>
                  {selectedDetail.report.human_review_notes && (
                    <pre className="text-xs text-navy whitespace-pre-wrap p-3 rounded-xl bg-surface-canvas border border-border font-sans">
                      {selectedDetail.report.human_review_notes}
                    </pre>
                  )}
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      id="internal-review-note"
                      value={noteInput}
                      onChange={(e) => setNoteInput(e.target.value)}
                      placeholder="Add an internal note..."
                      className={inputClass}
                      disabled={busy === 'note'}
                    />
                    <button
                      type="submit"
                      disabled={busy === 'note' || !noteInput.trim()}
                      className={`${btnSecondary} shrink-0`}
                    >
                      <MessageSquarePlus className="w-3.5 h-3.5" />
                      <span>{busy === 'note' ? 'Saving...' : 'Add Note'}</span>
                    </button>
                  </div>
                </form>

                {selectedDetail.audit_history?.length > 0 && (
                  <div className="space-y-2 pt-2 border-t border-border">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-muted">
                      Audit History
                    </h3>
                    <ul className="space-y-1.5 text-xs">
                      {selectedDetail.audit_history.map((a) => (
                        <li
                          key={a.id}
                          className="p-2.5 rounded-xl bg-surface-canvas border border-border flex flex-wrap justify-between gap-2"
                        >
                          <div>
                            <span className="font-bold text-navy">{a.action}</span>
                            {a.actor_name && <span className="text-muted"> by {a.actor_name}</span>}
                            {a.reason && <p className="text-muted">Reason: {a.reason}</p>}
                            {a.notes && <p className="text-muted">Note: {a.notes}</p>}
                          </div>
                          <span className="text-[11px] font-mono text-muted">
                            {formatDate(a.created_at)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <ErrorBox>{actionError}</ErrorBox>

                {selectedDetail.report.human_review_status === 'PENDING' && (
                  <div className="flex justify-end gap-2 pt-3 border-t border-border">
                    <button
                      type="button"
                      onClick={() => {
                        setActionError('');
                        setDecisionNote('');
                        setRejectionReason('');
                        setConfirmDialog({ mode: 'reject', report: selectedDetail.report });
                      }}
                      className={btnDanger}
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      <span>Reject Complaint</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setActionError('');
                        setDecisionNote('');
                        setConfirmDialog({ mode: 'approve', report: selectedDetail.report });
                      }}
                      className={btnPrimary}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Approve Complaint</span>
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* Confirmation Dialog for Approve / Reject */}
      {confirmDialog && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={
            confirmDialog.mode === 'approve'
              ? 'Confirm Human Review Approval'
              : 'Confirm Human Review Rejection'
          }
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55 backdrop-blur-xs"
        >
          <div className="w-full max-w-md max-h-[90vh] overflow-y-auto rounded-2xl border border-border bg-surface p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-navy">
              {confirmDialog.mode === 'approve'
                ? 'Approve complaint for municipal processing?'
                : 'Reject complaint during human review?'}
            </h3>
            <p className="text-xs text-muted leading-relaxed">
              {confirmDialog.mode === 'approve'
                ? 'This marks the photo as Human Verified (not AI-verified) and allows the complaint to enter the normal municipal workflow.'
                : 'Rejected complaints cannot proceed into municipal work. Uploaded evidence and audit records are preserved.'}
            </p>

            {confirmDialog.mode === 'reject' && (
              <div>
                <label htmlFor="rejection-reason" className="block text-xs font-bold text-navy mb-1">
                  Rejection reason (shared with citizen) <span className="text-rose-500">*</span>
                </label>
                <textarea
                  id="rejection-reason"
                  rows={2}
                  value={rejectionReason}
                  onChange={(e) => setRejectionReason(e.target.value)}
                  placeholder="Explain why this photo/complaint could not be approved..."
                  className={inputClass}
                />
              </div>
            )}

            <div>
              <label htmlFor="decision-note" className="block text-xs font-bold text-navy mb-1">
                Internal review note (optional)
              </label>
              <textarea
                id="decision-note"
                rows={2}
                value={decisionNote}
                onChange={(e) => setDecisionNote(e.target.value)}
                placeholder="Internal note for municipal officials..."
                className={inputClass}
              />
            </div>

            <ErrorBox>{actionError}</ErrorBox>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setConfirmDialog(null)}
                disabled={Boolean(busy)}
                className={btnSecondary}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDecision}
                disabled={Boolean(busy)}
                className={confirmDialog.mode === 'approve' ? btnPrimary : btnDanger}
              >
                {busy
                  ? 'Saving...'
                  : confirmDialog.mode === 'approve'
                  ? 'Confirm Approve'
                  : 'Confirm Reject'}
              </button>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}
