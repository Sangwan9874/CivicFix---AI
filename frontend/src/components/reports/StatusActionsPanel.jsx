import React, { useEffect, useState } from 'react';
import { Camera, CheckCircle2, Trash2 } from 'lucide-react';
import { Section, ErrorBox, NoteBox, btnPrimary, btnSecondary, inputClass, labelClass } from './ui';
import ConfirmationDialog from '../common/ConfirmationDialog';
import DeleteExpandButton from '../ui/DeleteExpandButton';
import PhotoEvidenceUploader from '../complaints/PhotoEvidenceUploader';
import { verifyPhotoAuthenticity } from '../../services/visionService';
import {
  AUTHENTICITY_UI_STATE,
  mapAuthenticityOutcome,
  selectAuthenticityFile,
} from '../../utils/authenticity';
import { formatFileSize } from '../../utils/photos';
import {
  REPORT_STATUS,
  STATUS_TRANSITIONS,
  STATUS_CONFIG,
  transitionLabel,
} from '../../constants/complaintStatuses';

const MAX_REPAIR_UPLOAD_FILES = 5;

/**
 * StatusActionsPanel (officials)
 * Buttons for the allowed status changes (api-contract.md section 4), plus
 * the dedicated "Claim Repair — Upload After-Repair Photo" workflow that
 * submits after-repair photo(s) and repair completion note atomically.
 *
 * Props: report, busy, error, onChangeStatus(status, note), onClaimRepair(files, note)
 */
export default function StatusActionsPanel({ report, busy, error, onChangeStatus, onClaimRepair }) {
  const [note, setNote] = useState('');
  const [confirmClose, setConfirmClose] = useState(false);
  const [claimRepairOpen, setClaimRepairOpen] = useState(false);
  const [repairFiles, setRepairFiles] = useState([]);
  const [repairError, setRepairError] = useState('');

  useEffect(() => {
    return () => {
      repairFiles.forEach((item) => {
        if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
      });
    };
  }, [repairFiles]);

  const isHrPending =
    report.human_review_status === 'PENDING' ||
    report.authenticity_status === 'PENDING_HUMAN_REVIEW';
  const isHrRejected =
    report.human_review_status === 'REJECTED' ||
    report.authenticity_status === 'HUMAN_REJECTED';

  const canClaimRepair =
    !isHrPending &&
    !isHrRejected &&
    Boolean(onClaimRepair) &&
    [REPORT_STATUS.REPORTED, REPORT_STATUS.UNDER_REVIEW, REPORT_STATUS.IN_PROGRESS].includes(report.status);

  // Keep non-repair status transitions available; remove the old separate awaiting_verification
  // button when the integrated Claim Repair flow is enabled.
  const targets = (STATUS_TRANSITIONS[report.status] || []).filter((next) => {
    if (isHrRejected && next !== REPORT_STATUS.CLOSED) return false;
    if (isHrPending && (next === REPORT_STATUS.IN_PROGRESS || next === REPORT_STATUS.AWAITING_VERIFICATION)) {
      return false;
    }
    if (onClaimRepair && next === REPORT_STATUS.AWAITING_VERIFICATION) {
      return false;
    }
    return true;
  });

  const run = async (status) => {
    const ok = await onChangeStatus(status, note);
    if (ok) setNote('');
    setConfirmClose(false);
  };

  const handleSelectRepairPhoto = async (prepared, original, meta = {}) => {
    setRepairError('');
    const itemId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    const originalFile = original || prepared;
    const { fileForCheck, usedDerivativeNote } = selectAuthenticityFile(originalFile, prepared);
    const derivativeNote = meta?.usedDerivativeNote || usedDerivativeNote || null;

    setRepairFiles((prev) => {
      if (prev.length >= MAX_REPAIR_UPLOAD_FILES) return prev;
      const previewUrl = URL.createObjectURL(prepared);
      return [
        ...prev,
        {
          id: itemId,
          file: prepared,
          previewUrl,
          authenticity: {
            uiState: AUTHENTICITY_UI_STATE.ANALYZING,
            label: 'Analyzing',
            tone: 'neutral',
            detailMessage: 'Checking after-repair photo authenticity (calibrated multi-layer check)...',
            scoreText: null,
            rawResponse: null,
            inFlight: true,
          },
        },
      ];
    });

    let authResult;
    try {
      authResult = await verifyPhotoAuthenticity(fileForCheck, { reportId: report.id });
    } catch {
      authResult = { ok: false, status: 0 };
    }

    const mapped = mapAuthenticityOutcome(authResult, derivativeNote);
    const ddaStatus = String(authResult?.data?.dda?.status || '').toUpperCase();
    const isAiFlagged =
      mapped.uiState === AUTHENTICITY_UI_STATE.BLOCKED ||
      Boolean(authResult?.data?.blocking?.upload_blocked) ||
      authResult?.data?.sightengine?.status === 'DETECTED' ||
      authResult?.data?.provenance?.status === 'DETECTED' ||
      ddaStatus === 'AI_GENERATION_SUSPECTED';

    let finalOutcome = mapped;
    if (isAiFlagged) {
      finalOutcome = {
        ...mapped,
        uiState: AUTHENTICITY_UI_STATE.BLOCKED,
        label: 'AI-Generated Image Detected',
        tone: 'danger',
        detailMessage:
          'This image was flagged as AI-generated and cannot be uploaded as an after-repair photo. Please remove it and upload a real photo.',
        inFlight: false,
      };
    } else if (authResult?.ok) {
      finalOutcome = {
        ...mapped,
        uiState: AUTHENTICITY_UI_STATE.LIKELY_REAL,
        label: 'No AI Detected',
        tone: 'success',
        detailMessage:
          'No AI generation signals were detected in this after-repair photo. You can submit this repair claim.',
        inFlight: false,
      };
    }

    setRepairFiles((prev) =>
      prev.map((item) => (item.id === itemId ? { ...item, authenticity: finalOutcome } : item))
    );
    if (isAiFlagged) {
      setRepairError('AI-generated image detected. Please remove it and upload a real after-repair photo.');
    }
  };

  const removeRepairPhoto = (photoId) => {
    setRepairFiles((prev) => {
      const removed = prev.find((item) => item.id === photoId);
      if (removed?.previewUrl) URL.revokeObjectURL(removed.previewUrl);
      return prev.filter((item) => item.id !== photoId);
    });
  };

  const hasAnalyzingRepairPhoto = repairFiles.some((item) => item.authenticity?.inFlight);
  const hasBlockedRepairPhoto = repairFiles.some(
    (item) =>
      item.authenticity?.uiState === AUTHENTICITY_UI_STATE.BLOCKED ||
      item.authenticity?.rawResponse?.blocking?.upload_blocked
  );

  const handleSubmitClaimRepair = async () => {
    if (repairFiles.length === 0) {
      setRepairError('Please upload at least one after-repair photo before submitting.');
      return;
    }
    if (hasAnalyzingRepairPhoto) {
      setRepairError('Please wait for photo authenticity verification to finish.');
      return;
    }
    if (hasBlockedRepairPhoto) {
      setRepairError('An AI-generated image was detected. Please remove it and upload a real after-repair photo.');
      return;
    }
    setRepairError('');
    const ok = await onClaimRepair(
      repairFiles.map((item) => item.file),
      note
    );
    if (ok) {
      repairFiles.forEach((item) => {
        if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
      });
      setRepairFiles([]);
      setNote('');
      setClaimRepairOpen(false);
    }
  };

  return (
    <Section title="Update status" iconSrc="https://img.icons8.com/?size=100&id=107170&format=png&color=000000">
      <div className="space-y-3">
        <p className="text-xs text-muted">
          Current status: <strong className="text-navy">{STATUS_CONFIG[report.status]?.label}</strong>
        </p>

        {isHrPending && (
          <NoteBox tone="warning">
            This complaint is awaiting Human Review approval. Municipal work cannot begin until an official approves it in Human Review.
          </NoteBox>
        )}
        {isHrRejected && (
          <NoteBox tone="danger">
            This complaint was rejected during Human Review and cannot proceed into municipal work.
          </NoteBox>
        )}
        {report.status === REPORT_STATUS.AWAITING_VERIFICATION && (
          <NoteBox tone="info">
            Residents are checking your repair claim. You cannot resolve or close the report now, but you can
            withdraw the claim.
          </NoteBox>
        )}

        {targets.length === 0 && !canClaimRepair ? (
          <p className="text-xs text-muted">
            {report.status === REPORT_STATUS.RESOLVED
              ? 'This complaint is resolved. You can still reopen or close it below if needed.'
              : 'This report is closed. No further changes are possible.'}
          </p>
        ) : (
          <>
            <div>
              <label htmlFor="status-note" className={labelClass}>
                {claimRepairOpen ? 'Repair completion note (optional, shown to citizen)' : 'Note (optional, shown in the history)'}
              </label>
              <input
                id="status-note"
                type="text"
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder={claimRepairOpen ? 'e.g. Pothole patched and road leveled.' : 'e.g. Crew scheduled for Monday.'}
                className={inputClass}
                disabled={busy}
              />
            </div>
            <ErrorBox>{error}</ErrorBox>
            <div className="flex flex-wrap items-center gap-2.5">
              {targets.map((to) =>
                to === REPORT_STATUS.CLOSED ? (
                  <DeleteExpandButton
                    key={to}
                    label={transitionLabel(report.status, to)}
                    onClick={() => setConfirmClose(true)}
                    disabled={busy}
                  />
                ) : (
                  <button
                    key={to}
                    type="button"
                    className={to === REPORT_STATUS.IN_PROGRESS && report.status !== REPORT_STATUS.UNDER_REVIEW ? btnSecondary : btnPrimary}
                    onClick={() => run(to)}
                    disabled={busy}
                  >
                    {transitionLabel(report.status, to)}
                  </button>
                )
              )}

              {canClaimRepair && !claimRepairOpen && (
                <button
                  type="button"
                  className={btnPrimary}
                  onClick={() => setClaimRepairOpen(true)}
                  disabled={busy}
                >
                  <Camera className="w-3.5 h-3.5" />
                  Claim Repair — Upload After-Repair Photo
                </button>
              )}
            </div>

            {canClaimRepair && claimRepairOpen && (
              <div className="mt-3 p-4 rounded-2xl border border-emerald-200 bg-emerald-50/50 dark:bg-emerald-950/20 dark:border-emerald-900 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-bold text-navy">
                      After-Repair Photos (Official)
                    </h3>
                    <p className="text-[11px] text-muted">
                      Attach at least 1 after-repair photo. Submitting resolves the complaint and shares the photo with the citizen.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setClaimRepairOpen(false);
                      setRepairError('');
                    }}
                    disabled={busy}
                    className="text-xs font-semibold text-muted hover:text-navy cursor-pointer"
                  >
                    Cancel
                  </button>
                </div>

                {repairFiles.length > 0 && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                      {repairFiles.map((item) => (
                        <div key={item.id} className="relative rounded-xl overflow-hidden border border-border bg-surface">
                          <img
                            src={item.previewUrl}
                            alt="After-repair preview"
                            className="w-full h-28 object-cover"
                          />
                          <div className="px-2 py-1 flex items-center justify-between gap-1 text-[10px] text-muted">
                            <span className="truncate">{formatFileSize(item.file.size)}</span>
                            <button
                              type="button"
                              onClick={() => removeRepairPhoto(item.id)}
                              disabled={busy}
                              className="text-rose-600 hover:text-rose-700 inline-flex items-center gap-0.5 font-semibold cursor-pointer"
                              aria-label="Remove after-repair photo"
                            >
                              <Trash2 className="w-3 h-3" /> Remove
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {repairFiles.length < MAX_REPAIR_UPLOAD_FILES && (
                  <PhotoEvidenceUploader
                    id="claim-repair-photo-uploader"
                    deferAuthenticityCheck
                    multiple
                    maxFiles={MAX_REPAIR_UPLOAD_FILES - repairFiles.length}
                    allowHeic
                    disabled={busy}
                    label={`After-Repair Photos (Official) (${repairFiles.length}/${MAX_REPAIR_UPLOAD_FILES})`}
                    onSelect={handleSelectRepairPhoto}
                  />
                )}

                <ErrorBox>{repairError}</ErrorBox>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={handleSubmitClaimRepair}
                    disabled={busy || repairFiles.length === 0 || hasAnalyzingRepairPhoto || hasBlockedRepairPhoto}
                    className={btnPrimary}
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {busy
                      ? 'Submitting repair...'
                      : hasAnalyzingRepairPhoto
                      ? 'Verifying photo...'
                      : 'Submit Repair Claim & Resolve'}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      <ConfirmationDialog
        isOpen={confirmClose}
        title="Close this report?"
        message="Closing is final: the report cannot be reopened."
        confirmLabel="Close report"
        isDestructive
        isProcessing={busy}
        onConfirm={() => run(REPORT_STATUS.CLOSED)}
        onCancel={() => setConfirmClose(false)}
      />
    </Section>
  );
}
