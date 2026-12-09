import React, { useState } from 'react';
import { Wrench } from 'lucide-react';
import EvidencePhoto from './EvidencePhoto';
import StatusBadge from '../common/StatusBadge';
import PhotoEvidenceUploader from '../complaints/PhotoEvidenceUploader';
import AuthenticityVerificationCard from '../authenticity/AuthenticityVerificationCard';
import { Section, ErrorBox, NoteBox, btnPrimary, btnSecondary, inputClass } from './ui';
import { errorText } from '../../services/apiClient';
import { formatDate } from '../../utils/formatters';
import { mapAuthenticityOutcome } from '../../utils/authenticity';

const MAX_PHOTOS = 5;

function PhotoGrid({ items, loadFile, authenticityHistory = [] }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
      {items.map((ev) => {
        const evAuth = authenticityHistory.find((a) => a.evidence_id === ev.id);
        return (
          <figure key={ev.id} className="space-y-1">
            <div className="relative">
              <EvidencePhoto
                load={() => loadFile(ev.id)}
                alt={ev.description || 'Evidence photo'}
                className="w-full aspect-square rounded-xl"
              />
              {evAuth && (
                <div className="absolute top-2 right-2">
                  <AuthenticityVerificationCard verification={evAuth} compact />
                </div>
              )}
            </div>
            <figcaption className="text-[10.5px] text-muted leading-snug">
              {ev.description && <span className="block text-navy/80">{ev.description}</span>}
              <span className="tabular-nums">{formatDate(ev.uploaded_at)}</span>
            </figcaption>
          </figure>
        );
      })}
    </div>
  );
}

// Pick a file, optionally describe it, then upload.
function UploadForm({ id, label, onUpload, allowHeic = true }) {
  const [file, setFile] = useState(null);
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [blockedAuth, setBlockedAuth] = useState(null);

  const handleUpload = async () => {
    setBusy(true);
    setError('');
    setBlockedAuth(null);
    const res = await onUpload(file, description);
    setBusy(false);
    if (res.ok) {
      setFile(null);
      setDescription('');
    } else {
      if (res.error?.code === 'AI_DETECTED') {
        const mapped = mapAuthenticityOutcome(res);
        setBlockedAuth(mapped);
        setError(
          'This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.'
        );
      } else {
        setError(errorText(res.error));
      }
    }
  };

  const handleCancel = () => {
    setFile(null);
    setError('');
    setBlockedAuth(null);
  };

  if (!file) {
    return <PhotoEvidenceUploader id={id} label={label} allowHeic={allowHeic} onSelect={setFile} />;
  }

  return (
    <div className="space-y-3 p-3.5 rounded-2xl bg-surface-canvas border border-border">
      <p className="text-xs text-navy">
        Selected: <strong>{file.name}</strong>
      </p>
      <input
        type="text"
        maxLength={500}
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="Optional: what does the photo show?"
        className={inputClass}
        disabled={busy}
      />
      {error && <ErrorBox>{error}</ErrorBox>}
      {blockedAuth && (
        <div className="pt-1">
          <AuthenticityVerificationCard verification={blockedAuth} />
        </div>
      )}
      <div className="flex gap-2">
        <button
          type="button"
          className={btnPrimary}
          onClick={handleUpload}
          disabled={busy || Boolean(blockedAuth)}
        >
          {busy ? 'Uploading...' : 'Upload photo'}
        </button>
        <button type="button" className={btnSecondary} onClick={handleCancel} disabled={busy}>
          {blockedAuth ? 'Choose Another' : 'Cancel'}
        </button>
      </div>
    </div>
  );
}

/**
 * ReportPhotos
 * The citizen's photos of the problem and the official's after-repair photos.
 *
 * Props:
 *   evidence           items from GET /reports/{id}/evidence
 *   loadFile(id)       downloads one photo
 *   canAddReportPhoto  owner, report not locked
 *   canAddRepairPhoto  official, report in_progress
 *   onUploadReportPhoto(file, description), onUploadRepairPhoto(file, description)
 */
export default function ReportPhotos({
  evidence,
  loadFile,
  canAddReportPhoto,
  canAddRepairPhoto,
  onUploadReportPhoto,
  onUploadRepairPhoto,
  lockedReason,
  authenticityHistory = [],
  reportStatus = null,
  embedded = false,
}) {
  const reportPhotos = evidence.filter((e) => e.kind === 'report_photo');
  const repairPhotos = evidence.filter((e) => e.kind === 'repair_photo');

  const content = (
    <div className="space-y-4">
      {embedded && (
        <div className="flex items-center gap-2">
          <img
            src="https://img.icons8.com/?size=100&id=wUqJRyU3Sxwa&format=png&color=000000"
            alt=""
            loading="lazy"
            decoding="async"
            className="w-4 h-4 object-contain shrink-0"
          />
          <h2 className="text-xs font-bold uppercase tracking-wider text-muted">Photos</h2>
        </div>
      )}
      <div className="space-y-5">
        <div className="space-y-3">
          <h3 className="text-xs font-bold text-navy">
            Photos of the problem <span className="text-muted font-medium">({reportPhotos.length}/{MAX_PHOTOS})</span>
          </h3>
          {reportPhotos.length > 0 ? (
            <PhotoGrid items={reportPhotos} loadFile={loadFile} authenticityHistory={authenticityHistory} />
          ) : (
            <p className="text-xs text-muted">No photos yet.</p>
          )}
          {canAddReportPhoto && reportPhotos.length < MAX_PHOTOS && (
            <UploadForm id="report-photo" label="Add a photo of the problem" onUpload={onUploadReportPhoto} />
          )}
          {lockedReason && <p className="text-[11px] text-muted">{lockedReason}</p>}
        </div>

        {(repairPhotos.length > 0 || canAddRepairPhoto) && (
          <div className="space-y-3 pt-4 border-t border-border" data-testid="after-repair-photos-section">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold text-navy flex items-center gap-1.5">
                <Wrench className="w-3.5 h-3.5 text-primary" /> After-Repair Photos (Official)
              </h3>
              {reportStatus && <StatusBadge status={reportStatus} />}
            </div>
            {reportStatus === 'awaiting_verification' && (
              <NoteBox tone="warning">
                A repair photo is the official's claim that the work is done. It is not proof: residents check it.
              </NoteBox>
            )}
            {repairPhotos.length > 0 && <PhotoGrid items={repairPhotos} loadFile={loadFile} />}
            {canAddRepairPhoto && (
              <UploadForm
                id="repair-photo"
                label="Add an after-repair photo"
                allowHeic={false}
                onUpload={onUploadRepairPhoto}
              />
            )}
          </div>
        )}
      </div>
    </div>
  );

  if (embedded) return content;

  return (
    <Section title="Photos" iconSrc="https://img.icons8.com/?size=100&id=wUqJRyU3Sxwa&format=png&color=000000">
      {content}
    </Section>
  );
}
