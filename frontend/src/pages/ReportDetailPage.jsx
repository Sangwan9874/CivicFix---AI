import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Pencil, Lock, XCircle } from 'lucide-react';
import DashboardLayout from '../components/layout/DashboardLayout';
import StatusBadge from '../components/common/StatusBadge';
import LoadingState from '../components/common/LoadingState';
import ConfirmationDialog from '../components/common/ConfirmationDialog';
import DeleteExpandButton from '../components/ui/DeleteExpandButton';
import CategoryIcon from '../components/icons3d/CategoryIcon';
import ComplaintTimeline from '../components/complaints/ComplaintTimeline';
import ReportPhotos from '../components/reports/ReportPhotos';
import AuthenticityVerificationCard from '../components/authenticity/AuthenticityVerificationCard';
import StatusActionsPanel from '../components/reports/StatusActionsPanel';
import ReportEditForm from '../components/reports/ReportEditForm';
import SharingPanel from '../components/reports/SharingPanel';
import { Section, ErrorBox, NoteBox, btnSecondary, btnDanger } from '../components/reports/ui';
import { useToast } from '../context/ToastContext';
import { errorText } from '../services/apiClient';
import { getActiveRole } from '../services/authService';
import { getReportAuthenticityHistory } from '../services/visionService';
import * as api from '../services/reportService';
import { ROLES, ROLE_PATHS } from '../constants/roles';
import { categoryLabel } from '../constants/civicCategories';
import {
  HUMAN_REVIEW_STATUS,
  HUMAN_REVIEW_STATUS_CONFIG,
  STATUS_CONFIG,
  isLocked,
  ownerCanClose,
  REPORT_STATUS,
} from '../constants/complaintStatuses';
import { formatDate } from '../utils/formatters';

/**
 * ReportDetailPage
 * One report. Citizens can only open their own reports (others are 404), so
 * a citizen here is always the owner. Officials see every report and get the
 * status and repair-photo tools instead of drafts and AI.
 */
export default function ReportDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const role = getActiveRole();
  const isOfficial = role === ROLES.OFFICIAL;
  const backPath = ROLE_PATHS[role];

  const [report, setReport] = useState(null);
  const [events, setEvents] = useState([]);
  const [evidence, setEvidence] = useState([]);
  const [authenticityHistory, setAuthenticityHistory] = useState([]);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);

  // Which action is running, and the last error for each panel.
  const [busy, setBusy] = useState('');
  const [errors, setErrors] = useState({});
  const [editing, setEditing] = useState(false);
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);

  const setError = (panel, message) => setErrors((prev) => ({ ...prev, [panel]: message }));

  // Load everything this role may see. Called again after each change, so
  // the screen always shows what the backend actually saved.
  const load = useCallback(async () => {
    const reportRes = await api.getReport(id);
    if (!reportRes.ok) {
      setLoadError(errorText(reportRes.error));
      setLoading(false);
      return;
    }
    const [eventsRes, evidenceRes, ...roleRest] = await Promise.all([
      api.listReportEvents(id),
      api.listEvidence(id),
      ...(isOfficial ? [getReportAuthenticityHistory(id)] : []),
    ]);

    setReport(reportRes.data);
    setEvents(eventsRes.ok ? eventsRes.data.items : []);
    setEvidence(evidenceRes.ok ? evidenceRes.data.items : []);
    if (isOfficial) {
      const [authHistRes] = roleRest;
      setAuthenticityHistory(authHistRes.ok && Array.isArray(authHistRes.data) ? authHistRes.data : []);
    } else {
      setAuthenticityHistory([]);
    }
    setLoadError('');
    setLoading(false);
  }, [id, isOfficial]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) return load();
      return undefined;
    });
    return () => {
      cancelled = true;
    };
  }, [load]);

  // Runs one action: marks it busy, shows its error, reloads on success.
  const runAction = async (panel, request, successMessage) => {
    setBusy(panel);
    setError(panel, '');
    const res = await request();
    if (res.ok) {
      if (successMessage) showToast({ type: 'success', title: successMessage, message: '' });
      await load();
    } else {
      setError(panel, errorText(res.error));
    }
    setBusy('');
    return res;
  };

  if (loading) {
    return (
      <DashboardLayout activeRole={role}>
        <LoadingState message="Loading report..." cardsCount={2} />
      </DashboardLayout>
    );
  }

  if (loadError) {
    return (
      <DashboardLayout activeRole={role} title="Report">
        <ErrorBox>{loadError}</ErrorBox>
        <Link to={backPath} className={`${btnSecondary} mt-4`}>
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </Link>
      </DashboardLayout>
    );
  }

  const locked = isLocked(report);
  // Closed is final, so a closed report is read-only too (nothing left to edit or send).
  const closed = report.status === REPORT_STATUS.CLOSED;
  const readOnly = locked || closed;
  const lockedReason = locked
    ? 'This report was sent for submission, so new photos cannot be added.'
    : closed
    ? 'This report is closed, so new photos cannot be added.'
    : '';

  // --- Owner actions --------------------------------------------------------

  const handleSaveEdit = async (changes) => {
    const res = await runAction('edit', () => api.updateReport(id, changes), 'Report updated');
    if (res.ok) setEditing(false);
    return res.ok;
  };

  // After withdrawing, go back to the list (where closed reports are hidden).
  const handleWithdraw = async () => {
    setBusy('withdraw');
    setError('withdraw', '');
    const res = await api.changeReportStatus(id, REPORT_STATUS.CLOSED, 'Withdrawn by the reporter.');
    setBusy('');
    setConfirmWithdraw(false);
    if (res.ok) {
      showToast({ type: 'success', title: 'Report withdrawn', message: 'It is closed and hidden from your list.' });
      navigate(backPath);
    } else {
      setError('withdraw', errorText(res.error));
    }
  };

  const handleSaveSharing = async (shared, showName) => {
    const message = shared ? 'Shared with nearby residents' : 'Sharing saved';
    const res = await runAction('sharing', () => api.setSharing(id, shared, showName), message);
    return res.ok;
  };

  // --- Official actions -----------------------------------------------------

  const handleChangeStatus = async (status, note) => {
    const res = await runAction('status', () => api.changeReportStatus(id, status, note), `Status: ${STATUS_CONFIG[status]?.label}`);
    return res.ok;
  };

  const handleClaimRepair = async (files, note) => {
    const res = await runAction('status', () => api.claimRepair(id, files, note), 'Repair claimed & complaint resolved');
    return res.ok;
  };

  const latestStatusEvent = [...events]
    .reverse()
    .find((ev) => ev.event_type === 'report_status_changed');

  const uploadWith = (upload) => async (file, description) => {
    const res = await upload(id, file, description);
    if (res.ok) {
      showToast({ type: 'success', title: 'Photo uploaded', message: '' });
      await load();
    }
    return res;
  };

  return (
    <DashboardLayout
      activeRole={role}
      title={report.title}
      subtitle={STATUS_CONFIG[report.status]?.description}
      breadcrumbs={[
        { label: isOfficial ? 'All reports' : 'My reports', to: backPath },
        { label: 'Report' },
      ]}
      primaryAction={
        <DeleteExpandButton to={backPath} label="Back" variant="back" />
      }
    >
      {!isOfficial ? (
        <div
          data-testid="citizen-unified-report"
          className="bg-surface rounded-2xl border border-border shadow-2xs overflow-hidden"
        >
          <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-border/70">
            {/* Main column: Report Details + Photos */}
            <div className="lg:col-span-7 divide-y divide-border/70">
              <div className="p-5 sm:p-6 space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <img
                      src="https://img.icons8.com/?size=100&id=nnukf2baG2vC&format=png&color=000000"
                      alt=""
                      loading="lazy"
                      decoding="async"
                      className="w-4 h-4 object-contain shrink-0"
                    />
                    <h2 className="text-xs font-bold uppercase tracking-wider text-muted">
                      Report Details
                    </h2>
                  </div>
                  {!readOnly && !editing && (
                    <button type="button" className={btnSecondary} onClick={() => setEditing(true)}>
                      <Pencil className="w-3.5 h-3.5" /> Edit
                    </button>
                  )}
                </div>

                {editing ? (
                  <ReportEditForm
                    report={report}
                    busy={busy === 'edit'}
                    error={errors.edit}
                    onSave={handleSaveEdit}
                    onCancel={() => setEditing(false)}
                  />
                ) : (
                  <div className="space-y-3.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={report.status} />
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-navy">
                        <CategoryIcon category={report.category || 'other'} size={20} />
                        {categoryLabel(report.category)}
                      </span>
                      {locked && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-bold text-muted">
                          <Lock className="w-3 h-3" /> Locked
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-navy whitespace-pre-wrap leading-relaxed">
                      {report.description}
                    </p>
                    <div className="space-y-1.5 text-xs text-muted">
                      {report.location_text && (
                        <p className="flex items-start gap-1.5">
                          <img
                            src="/images/location-pin-icon.png"
                            alt=""
                            loading="lazy"
                            decoding="async"
                            className="w-4 h-4 mt-px object-contain shrink-0"
                          />
                          <span>{report.location_text}</span>
                        </p>
                      )}
                      <p className="tabular-nums">
                        {report.latitude != null && report.longitude != null
                          ? `Coordinates: ${report.latitude}, ${report.longitude}`
                          : 'No coordinates: only the reporter can confirm a repair.'}
                      </p>
                      <p className="flex items-center gap-1.5 tabular-nums">
                        <img
                          src="/images/profile-calendar-icon.png"
                          alt=""
                          loading="lazy"
                          decoding="async"
                          className="w-4 h-4 object-contain shrink-0"
                        />
                        <span>
                          Reported {formatDate(report.created_at)} · updated {formatDate(report.updated_at)}
                        </span>
                      </p>
                    </div>

                    {report.human_review_status &&
                      report.human_review_status !== HUMAN_REVIEW_STATUS.NOT_REQUIRED &&
                      HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status] && (
                        <div
                          role="status"
                          className={`p-3 rounded-xl border text-xs space-y-1 ${
                            HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].badgeClass
                          }`}
                        >
                          <div className="font-bold">
                            {HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].label}
                          </div>
                          <p className="leading-relaxed">
                            {HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].message}
                          </p>
                          {report.human_review_status === HUMAN_REVIEW_STATUS.REJECTED &&
                            report.human_rejection_reason && (
                              <p className="font-semibold pt-0.5">
                                Reason: {report.human_rejection_reason}
                              </p>
                            )}
                        </div>
                      )}

                    {latestStatusEvent && (
                      <div
                        role="status"
                        data-testid="latest-official-update"
                        className="p-3.5 rounded-xl border border-emerald-200 bg-emerald-50/60 dark:bg-emerald-950/20 dark:border-emerald-900 text-xs space-y-1"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold text-navy">Latest Official Update</span>
                          <span className="text-[11px] text-muted tabular-nums">
                            {formatDate(latestStatusEvent.created_at)}
                          </span>
                        </div>
                        <p className="text-navy/90 leading-relaxed">{latestStatusEvent.description}</p>
                      </div>
                    )}

                    {report.status === REPORT_STATUS.AWAITING_VERIFICATION && (
                      <NoteBox tone="info">
                        An official says this is repaired. Please check it and vote on the{' '}
                        <Link to="/citizen/verifications" className="font-bold underline">
                          Verify repairs
                        </Link>{' '}
                        page.
                      </NoteBox>
                    )}

                    {ownerCanClose(report.status) && (
                      <div className="pt-3 border-t border-border/70">
                        <button
                          type="button"
                          className={btnDanger}
                          onClick={() => setConfirmWithdraw(true)}
                        >
                          <XCircle className="w-3.5 h-3.5" /> Withdraw report
                        </button>
                        <ErrorBox>{errors.withdraw}</ErrorBox>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="p-5 sm:p-6">
                <ReportPhotos
                  embedded
                  evidence={evidence}
                  loadFile={(evidenceId) => api.fetchEvidenceFile(id, evidenceId)}
                  canAddReportPhoto={!readOnly}
                  canAddRepairPhoto={false}
                  onUploadReportPhoto={uploadWith(api.uploadReportPhoto)}
                  onUploadRepairPhoto={uploadWith(api.uploadRepairPhoto)}
                  lockedReason={lockedReason}
                  authenticityHistory={[]}
                  reportStatus={report.status}
                />
              </div>
            </div>

            {/* Secondary column: Sharing + Report History */}
            <div className="lg:col-span-5 divide-y divide-border/70">
              <div className="p-5 sm:p-6">
                <SharingPanel
                  embedded
                  key={`${report.shared_at}-${report.show_name}`}
                  report={report}
                  busy={busy === 'sharing'}
                  error={errors.sharing}
                  onSave={handleSaveSharing}
                />
              </div>
              <div className="p-5 sm:p-6 space-y-3">
                <div className="flex items-center gap-2">
                  <img
                    src="https://img.icons8.com/?size=100&id=21517&format=png&color=000000"
                    alt=""
                    loading="lazy"
                    decoding="async"
                    className="w-4 h-4 object-contain shrink-0"
                  />
                  <h2 className="text-xs font-bold uppercase tracking-wider text-muted">
                    Report History
                  </h2>
                </div>
                <ComplaintTimeline events={events} />
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-5">
            {/* Details */}
            <Section
              title="Details"
              iconSrc="https://img.icons8.com/?size=100&id=nnukf2baG2vC&format=png&color=000000"
            >
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={report.status} />
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-navy">
                    <CategoryIcon category={report.category || 'other'} size={20} />
                    {categoryLabel(report.category)}
                  </span>
                  {locked && (
                    <span className="inline-flex items-center gap-1 text-[11px] font-bold text-muted">
                      <Lock className="w-3 h-3" /> Locked
                    </span>
                  )}
                </div>
                <p className="text-sm text-navy whitespace-pre-wrap leading-relaxed">{report.description}</p>
                <div className="space-y-1 text-xs text-muted">
                  {report.location_text && (
                    <p className="flex items-start gap-1.5">
                      <img src="/images/location-pin-icon.png" alt="" loading="lazy" decoding="async" className="w-4 h-4 mt-px object-contain shrink-0" /> {report.location_text}
                    </p>
                  )}
                  <p className="tabular-nums">
                    {report.latitude != null && report.longitude != null
                      ? `Coordinates: ${report.latitude}, ${report.longitude}`
                      : 'No coordinates: only the reporter can confirm a repair.'}
                  </p>
                  <p className="flex items-center gap-1.5 tabular-nums">
                    <img src="/images/profile-calendar-icon.png" alt="" loading="lazy" decoding="async" className="w-4 h-4 object-contain shrink-0" /> Reported {formatDate(report.created_at)} · updated{' '}
                    {formatDate(report.updated_at)}
                  </p>
                  <p className="flex items-center gap-1.5">
                    <img src="https://img.icons8.com/?size=100&id=81272&format=png&color=000000" alt="" loading="lazy" decoding="async" className="w-4 h-4 object-contain shrink-0" />
                    Reported by {report.reporter_name || 'an anonymous resident'}
                    {report.support_count > 0 &&
                      ` · ${report.support_count} resident${report.support_count === 1 ? '' : 's'} nearby see${report.support_count === 1 ? 's' : ''} this too`}
                  </p>
                </div>

                {report.human_review_status &&
                  report.human_review_status !== HUMAN_REVIEW_STATUS.NOT_REQUIRED &&
                  HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status] && (
                    <div
                      role="status"
                      className={`p-3.5 rounded-xl border text-xs space-y-1 ${
                        HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].badgeClass
                      }`}
                    >
                      <div className="font-bold">
                        {HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].label}
                      </div>
                      <p className="leading-relaxed">
                        {HUMAN_REVIEW_STATUS_CONFIG[report.human_review_status].message}
                      </p>
                      {report.human_review_status === HUMAN_REVIEW_STATUS.REJECTED &&
                        report.human_rejection_reason && (
                          <p className="font-semibold pt-0.5">
                            Reason: {report.human_rejection_reason}
                          </p>
                        )}
                      {report.human_review_reason && (
                        <p className="pt-0.5">
                          <span className="font-semibold">Routed for review:</span> {report.human_review_reason}
                        </p>
                      )}
                      {report.human_review_status === HUMAN_REVIEW_STATUS.PENDING && (
                        <p className="pt-1">
                          <Link to="/official/human-review" className="font-bold underline">
                            Open Human Review queue to approve or reject
                          </Link>
                        </p>
                      )}
                    </div>
                  )}
              </div>
            </Section>

            <StatusActionsPanel
              report={report}
              busy={busy === 'status'}
              error={errors.status}
              onChangeStatus={handleChangeStatus}
              onClaimRepair={handleClaimRepair}
            />

            <ReportPhotos
              evidence={evidence}
              loadFile={(evidenceId) => api.fetchEvidenceFile(id, evidenceId)}
              canAddReportPhoto={false}
              canAddRepairPhoto={false}
              onUploadReportPhoto={uploadWith(api.uploadReportPhoto)}
              onUploadRepairPhoto={uploadWith(api.uploadRepairPhoto)}
              lockedReason=""
              authenticityHistory={[]}
              reportStatus={report.status}
            />
          </div>

          <div className="space-y-5">
            <Section title="History" iconSrc="https://img.icons8.com/?size=100&id=21517&format=png&color=000000">
              <ComplaintTimeline events={events} />
            </Section>
          </div>
        </div>
      )}

      <ConfirmationDialog
        isOpen={confirmWithdraw}
        title="Withdraw this report?"
        message="The report will be closed. Closing is final and cannot be undone."
        confirmLabel="Withdraw report"
        isDestructive
        isProcessing={busy === 'withdraw'}
        onConfirm={handleWithdraw}
        onCancel={() => setConfirmWithdraw(false)}
      />
    </DashboardLayout>
  );
}
