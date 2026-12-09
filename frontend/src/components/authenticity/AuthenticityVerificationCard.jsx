import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Clock,
  Fingerprint,
  Info,
  Loader2,
  RotateCcw,
  ShieldAlert,
  UserCheck,
} from 'lucide-react';
import { formatDate } from '../../utils/formatters';
import { AUTHENTICITY_UI_STATE } from '../../utils/authenticity';
import {
  sortVerificationHistory,
  getProvenanceCardState,
  getSightengineCardState,
  getDDACardState,
  getExplainabilityState,
  getOverallCardState,
} from '../../utils/authenticityCardState';

const TONE_CLASSES = {
  destructive: {
    badge: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800',
    card: 'bg-rose-50/50 border-rose-200 text-rose-900 dark:bg-rose-950/20 dark:border-rose-900 dark:text-rose-200',
    icon: ShieldAlert,
  },
  caution: {
    badge: 'bg-amber-50 text-amber-800 border-amber-300 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-800',
    card: 'bg-amber-50/50 border-amber-200 text-amber-900 dark:bg-amber-950/20 dark:border-amber-900 dark:text-amber-200',
    icon: AlertTriangle,
  },
  neutral: {
    badge: 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
    card: 'bg-slate-50 border-slate-200 text-slate-800 dark:bg-slate-900/40 dark:border-slate-800 dark:text-slate-200',
    icon: Info,
  },
};

/**
 * AuthenticityVerificationCard
 *
 * Renders independent authenticity result presentation:
 * 1. DDA Visual Authenticity Analysis Card
 * 2. OpenAI Image Provenance Verification Card
 * 3. Overall CivicFix Assessment Card (authoritative Evidence Fusion decision)
 *
 * Props:
 *   verification: Normalized verification object or history record
 *   compact: If true, renders a concise inline badge
 *   isOfficial: If true, expands technical municipal assessment details
 *   history: Optional array of previous verification attempts for this report/image
 *   onRetry: Optional callback to retry verification
 *   disabled: If true, disables interaction
 */
export default function AuthenticityVerificationCard({
  verification,
  compact = false,
  isOfficial = false,
  history = [],
  onRetry,
  disabled = false,
}) {
  const [showHistory, setShowHistory] = useState(false);
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);

  const sortedHistory = useMemo(() => sortVerificationHistory(history), [history]);

  if (!verification) return null;

  const inFlight = Boolean(verification.inFlight);
  const explainability = getExplainabilityState(verification, isOfficial);
  const provCard = getProvenanceCardState(verification);
  const ddaCard = getDDACardState(verification);
  const sightengineCard = getSightengineCardState(verification);
  const overallCard = getOverallCardState(verification);

  const toneConfig = TONE_CLASSES[overallCard.tone] || TONE_CLASSES.neutral;
  const ToneIcon = toneConfig.icon;

  const timestamp =
    verification.verification_timestamp ||
    verification.fusion?.fused_at ||
    verification.savedAt;

  const sha256 = verification.imageSha256 || verification.image_sha256;

  // Compact Mode (for list rows or upload item tags)
  if (compact) {
    if (explainability?.isBlocked) {
      return (
        <span
          role="status"
          aria-label="Authenticity status: Upload Blocked (AI-Generated Image Detected)"
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-bold tracking-wide bg-rose-50 text-rose-700 border-rose-300 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800"
        >
          <ShieldAlert className="w-3 h-3 shrink-0" />
          <span>UPLOAD BLOCKED</span>
        </span>
      );
    }
    return (
      <span
        role="status"
        aria-label={`Authenticity status: ${overallCard.label}`}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold tracking-wide ${toneConfig.badge}`}
      >
        {inFlight ? (
          <Loader2 className="w-3 h-3 animate-spin shrink-0" />
        ) : (
          <ToneIcon className="w-3 h-3 shrink-0" />
        )}
        <span>{overallCard.label}</span>
      </span>
    );
  }

  // ---------------------------------------------------------------------------
  // ANALYZING STATE:
  // Render loading indicator; do not render detector cards prematurely.
  // ---------------------------------------------------------------------------
  if (inFlight || verification.uiState === 'analyzing') {
    return (
      <div
        role="status"
        aria-label="Checking image authenticity"
        className="flex items-start gap-2.5 p-3 rounded-xl bg-surface border border-border text-xs text-navy"
      >
        <Loader2 className="w-4 h-4 animate-spin text-primary shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div className="flex items-center gap-1.5 font-semibold text-xs text-navy">
            <span>Analyzing</span>
            <span className="text-muted font-normal">image...</span>
          </div>
          <p className="text-[11px] text-muted leading-relaxed">
            Checking image authenticity. Please wait.
          </p>
        </div>
      </div>
    );
  }

  // ---------------------------------------------------------------------------
  // PENDING HUMAN REVIEW STATE:
  // User chose "Continue with Human Review" after a temporary verification failure.
  // ---------------------------------------------------------------------------
  if (verification.uiState === AUTHENTICITY_UI_STATE.PENDING_HUMAN_REVIEW) {
    return (
      <div
        role="region"
        aria-label="Image Authenticity Verification"
        className="text-xs leading-relaxed"
      >
        <div className="pt-1 text-amber-950 dark:text-amber-100 space-y-2.5">
          <div className="flex flex-wrap items-start justify-between gap-2.5">
            <div className="flex items-start gap-2.5 flex-1 min-w-0">
              <UserCheck className="w-5 h-5 text-amber-700 dark:text-amber-400 shrink-0 mt-0.5" />
              <div className="space-y-0.5 min-w-0">
                <h3 className="font-bold text-sm text-amber-900 dark:text-amber-100">
                  Pending Human Review
                </h3>
                <p className="text-xs text-amber-800 dark:text-amber-200 leading-relaxed">
                  Your complaint will be submitted for manual verification by municipal officials.
                </p>
              </div>
            </div>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                disabled={disabled}
                aria-label="Retry Verification"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-amber-300 dark:border-amber-700 bg-surface hover:bg-amber-100 dark:hover:bg-amber-900/50 text-amber-900 dark:text-amber-100 text-xs font-bold transition-colors cursor-pointer disabled:opacity-50 shrink-0"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Retry Verification</span>
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ---------------------------------------------------------------------------
  // BLOCKED / API LIMIT / VERIFICATION UNAVAILABLE OR FAILED STATE:
  // Render ONE unified RED alert/error box. No separate detector cards.
  // ---------------------------------------------------------------------------
  const isRateLimited = Boolean(
    verification.isRateLimited ||
    verification.reasonCode === 'RATE_LIMITED' ||
    verification.uiState === AUTHENTICITY_UI_STATE.RATE_LIMITED
  );
  const isVerificationError = Boolean(
    !inFlight &&
    !explainability?.isBlocked &&
    (isRateLimited ||
      verification.uiState === AUTHENTICITY_UI_STATE.FAILED ||
      verification.uiState === AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE ||
      verification.uiState === AUTHENTICITY_UI_STATE.PROVENANCE_UNAVAILABLE)
  );

  if (explainability?.isBlocked || isVerificationError) {
    const isAiBlocked = Boolean(explainability?.isBlocked);
    const title = isAiBlocked
      ? 'AI-Generated Image Detected'
      : isRateLimited
      ? 'API Limit Reached'
      : 'Verification Unavailable';
    const message = isAiBlocked
      ? 'AI-generated image detected. This photo cannot be submitted.'
      : isRateLimited
      ? 'API limit reached. Your image cannot be verified and you cannot continue.'
      : verification.detailMessage ||
        'Verification is unavailable. Your image cannot be verified and you cannot continue.';
    const badgeText = isAiBlocked
      ? 'UPLOAD BLOCKED'
      : isRateLimited
      ? 'API LIMIT'
      : null;

    return (
      <div
        role="region"
        aria-label="Image Authenticity Verification"
        className="text-xs leading-relaxed"
      >
        <div
          role="alert"
          aria-label={title}
          className="rounded-2xl border-2 border-rose-300 bg-rose-50/95 dark:bg-rose-950/40 dark:border-rose-800 p-4 shadow-sm text-rose-950 dark:text-rose-100 space-y-3"
        >
          <div className="flex flex-wrap items-start justify-between gap-2.5">
            <div className="flex items-start gap-2.5 flex-1 min-w-0">
              <ShieldAlert className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
              <div className="space-y-0.5 min-w-0">
                <h3 className="font-bold text-sm text-rose-900 dark:text-rose-100">
                  {title}
                </h3>
                <p className="text-xs text-rose-800 dark:text-rose-200 leading-relaxed">
                  {message}
                </p>
                {isAiBlocked && explainability?.triggeredSummary && (
                  <p className="text-[11px] font-semibold text-rose-700 dark:text-rose-300 pt-0.5">
                    Flagged by: {explainability.triggeredSummary}
                  </p>
                )}
              </div>
            </div>

            {badgeText && (
              <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-rose-100 text-rose-800 border border-rose-300 dark:bg-rose-900/60 dark:text-rose-200 dark:border-rose-700 uppercase tracking-wide shrink-0">
                {badgeText}
              </span>
            )}
          </div>

          {!isAiBlocked && onRetry && (
            <div className="flex items-center justify-end pt-0.5">
              <button
                type="button"
                onClick={onRetry}
                disabled={disabled}
                aria-label="Retry"
                className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 active:bg-rose-800 text-white text-xs font-bold shadow-xs transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-rose-500 focus-visible:outline-none"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Retry</span>
              </button>
            </div>
          )}
        </div>
      </div>
    );
  }

  // ---------------------------------------------------------------------------
  // UNIFIED STATUS BOX (SUCCESS / PASSED):
  // Single compact status card replacing the 4 separate detector boxes.
  // ---------------------------------------------------------------------------
  return (
    <div
      role="region"
      aria-label="Image Authenticity Verification"
      className="text-xs leading-relaxed"
    >
      <div className={`rounded-2xl border p-3.5 shadow-2xs space-y-2.5 transition-colors ${toneConfig.card}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-bold tracking-wide shadow-2xs ${toneConfig.badge}`}
            >
              <ToneIcon className="w-3.5 h-3.5 shrink-0" />
              <span>{overallCard.label}</span>
            </span>

            {overallCard.manualReviewRequired && (
              <span
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10.5px] font-semibold bg-surface border border-border text-navy/90"
                title="Official human verification is required before taking administrative action."
              >
                <UserCheck className="w-3 h-3 text-amber-600 shrink-0" />
                <span>Human Review Required</span>
              </span>
            )}
          </div>

          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              disabled={disabled}
              aria-label="Retry"
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-border bg-surface hover:bg-surface-canvas text-navy text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50"
            >
              <RotateCcw className="w-3 h-3 text-muted" />
              <span>Retry</span>
            </button>
          )}
        </div>

        <p className="text-[11.5px] text-navy/90 leading-relaxed">
          {overallCard.reason}
        </p>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-current/15 text-[11px] text-muted">
          <div className="flex items-center gap-1.5">
            {timestamp ? (
              <span className="flex items-center gap-1">
                <Clock className="w-3 h-3 text-muted" />
                <span>Analysis completed: {formatDate(timestamp)}</span>
              </span>
            ) : (
              <span>Authenticity check recorded</span>
            )}
          </div>

          {isOfficial && (
            <button
              type="button"
              onClick={() => setShowTechnicalDetails((v) => !v)}
              className="inline-flex items-center gap-1 font-bold underline cursor-pointer text-navy hover:text-navy/80"
            >
              <span>{showTechnicalDetails ? 'Hide technical layers' : 'Inspect layers & provenance'}</span>
              {showTechnicalDetails ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            </button>
          )}
        </div>

        {isOfficial && showTechnicalDetails && (
          <div className="mt-2 pt-2 border-t border-current/15 space-y-2 text-[11px] bg-surface/60 rounded-xl p-3 border border-border">
            <h4 className="font-bold text-navy flex items-center gap-1.5 uppercase text-[10px] tracking-wider">
              <Fingerprint className="w-3.5 h-3.5 text-primary" />
              Municipal Authenticity Telemetry
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-navy/90">
              <div className="rounded-lg p-2 bg-surface border border-border space-y-1">
                <p className="font-bold text-navy">Layer 1: OpenAI Content Provenance</p>
                <p>Status: <span className="font-mono font-semibold">{provCard.status}</span></p>
                <p>Decision: <span className="font-mono">{provCard.decision}</span></p>
                <p>Watermark: <span className="font-medium">{provCard.signals ? 'SynthID Verified' : 'None detected'}</span></p>
              </div>
              <div className="rounded-lg p-2 bg-surface border border-border space-y-1">
                <p className="font-bold text-navy">Layer 2: Dual Data Alignment (DDA)</p>
                <p>Classification: <span className="font-mono font-semibold">{ddaCard.status}</span></p>
                <p>Scores: <span className="font-mono">{ddaCard.hasScores ? `${ddaCard.aiSignal} AI · ${ddaCard.realSignal} Real` : 'Unavailable'}</span></p>
                <p>Confidence: <span className="font-medium">{ddaCard.confidence != null ? `${(ddaCard.confidence * 100).toFixed(1)}%` : 'N/A'}</span></p>
                <p>Calibration: <span className="font-medium">{ddaCard.isCalibrated ? 'Empirically Calibrated' : 'Uncalibrated (Advisory)'}</span></p>
              </div>
              <div className="rounded-lg p-2 bg-surface border border-border space-y-1">
                <p className="font-bold text-navy">Layer 3: Sightengine AI Detection</p>
                <p>Status: <span className="font-mono font-semibold">{sightengineCard.status}</span></p>
                <p>Assessment: <span className="font-mono truncate block">{sightengineCard.badgeLabel}</span></p>
                <p>AI Score: <span className="font-mono">{sightengineCard.hasScore ? sightengineCard.aiSignal : 'N/A'}</span></p>
                {sightengineCard.model && <p>Model: <span className="font-mono">{sightengineCard.model}</span></p>}
              </div>
            </div>
            {sha256 && (
              <div className="text-[10px] text-muted font-mono truncate pt-1">
                SHA-256 Digest: {sha256}
              </div>
            )}
          </div>
        )}

        {sortedHistory.length > 1 && (
          <div className="pt-2 border-t border-current/15">
            <button
              type="button"
              onClick={() => setShowHistory((v) => !v)}
              className="flex items-center justify-between w-full text-[11px] font-bold text-navy hover:text-navy/80 cursor-pointer"
            >
              <span>Verification History ({sortedHistory.length} attempts recorded)</span>
              {showHistory ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
            {showHistory && (
              <div className="mt-2 space-y-1.5">
                {sortedHistory.map((attempt, idx) => (
                  <div
                    key={attempt.id || idx}
                    className="rounded-lg p-2 bg-surface border border-border text-[10.5px] flex items-center justify-between gap-2"
                  >
                    <div>
                      <span className="font-bold text-navy block">
                        {attempt.fusion_decision || attempt.fusion?.decision || 'VERIFIED'}
                      </span>
                      <span className="text-muted block">
                        {attempt.verification_timestamp ? formatDate(attempt.verification_timestamp) : 'Recorded'}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-[10px] px-1.5 py-0.5 rounded border border-border font-medium bg-surface-canvas text-navy">
                        {attempt.dda_calibrated ? 'Calibrated' : 'Uncalibrated'}
                      </span>
                      <span className="text-muted text-[10px] block mt-0.5">
                        {attempt.manual_review_required ? 'Human review required' : 'Standard'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
