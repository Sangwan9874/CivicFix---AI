import { errorText } from '../services/apiClient';
import { MAX_AUTHENTICITY_BYTES, formatFileSize } from './photos';

export const AUTHENTICITY_DISCLAIMER =
  'Photo authenticity checking is experimental and has not yet been calibrated against a verified real-world dataset. An inconclusive result does not mean your photo is AI-generated. You can still submit your complaint.';

export const FUSION_DECISIONS = {
  OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT: 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT',
  OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT: 'OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT',
  AI_SUSPICIOUS_UNCONFIRMED: 'AI_SUSPICIOUS_UNCONFIRMED',
  NO_AI_SIGNAL_DETECTED: 'NO_AI_SIGNAL_DETECTED',
  PROVENANCE_INCONCLUSIVE: 'PROVENANCE_INCONCLUSIVE',
  PROVENANCE_UNAVAILABLE: 'PROVENANCE_UNAVAILABLE',
  MANUAL_REVIEW: 'MANUAL_REVIEW',
  PENDING_HUMAN_REVIEW: 'pending_human_review',
};

export const API_LIMIT_ERROR_MESSAGE =
  'API limit reached. Your image cannot be verified and you cannot continue.';

export const AI_DETECTED_ERROR_MESSAGE =
  'AI-generated image detected. This photo cannot be submitted.';

export const AUTHENTICITY_UI_STATE = {
  ANALYZING: 'analyzing',
  INCONCLUSIVE: 'inconclusive',
  MODEL_UNAVAILABLE: 'model_unavailable',
  RATE_LIMITED: 'rate_limited',
  FAILED: 'failed',
  BLOCKED: 'blocked',
  AI_SUSPECTED: 'ai_suspected',
  NO_SIGNAL: 'no_signal',
  // Unified 7 decision states:
  OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT: 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT',
  OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT: 'OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT',
  AI_SUSPICIOUS_UNCONFIRMED: 'AI_SUSPICIOUS_UNCONFIRMED',
  NO_AI_SIGNAL_DETECTED: 'NO_AI_SIGNAL_DETECTED',
  PROVENANCE_INCONCLUSIVE: 'PROVENANCE_INCONCLUSIVE',
  PROVENANCE_UNAVAILABLE: 'PROVENANCE_UNAVAILABLE',
  MANUAL_REVIEW: 'MANUAL_REVIEW',
  PENDING_HUMAN_REVIEW: 'pending_human_review',
};

export function isRateLimitText(text) {
  return /rate.?limit|quota|usage.?limit|too many requests|resource_exhausted|429/i.test(
    String(text || '')
  );
}

/**
 * Return true when an authenticity state permits the user to click Continue.
 */
export function canContinueWithAuthenticity(authenticity) {
  if (!authenticity) return false;
  if (authenticity.uiState === AUTHENTICITY_UI_STATE.PENDING_HUMAN_REVIEW) return true;
  if (typeof authenticity.canContinue === 'boolean') return authenticity.canContinue;
  if (authenticity.inFlight || authenticity.uiState === AUTHENTICITY_UI_STATE.ANALYZING) return false;
  if (authenticity.uploadBlocked || authenticity.reasonCode === 'AI_DETECTED') return false;
  if (authenticity.isRateLimited || authenticity.uiState === AUTHENTICITY_UI_STATE.RATE_LIMITED) return false;
  if (
    authenticity.uiState === AUTHENTICITY_UI_STATE.FAILED ||
    authenticity.uiState === AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE ||
    authenticity.uiState === AUTHENTICITY_UI_STATE.PROVENANCE_UNAVAILABLE ||
    authenticity.uiState === AUTHENTICITY_UI_STATE.BLOCKED
  ) {
    return false;
  }
  return true;
}

/**
 * Choose the original file whenever within the backend authenticity limit,
 * falling back to the prepared derivative only when the original exceeds it.
 */
export function selectAuthenticityFile(originalFile, preparedFile) {
  const authLimitMb = Math.round(MAX_AUTHENTICITY_BYTES / (1024 * 1024));
  const candidate = originalFile || preparedFile;
  if (candidate && candidate.size <= MAX_AUTHENTICITY_BYTES) {
    return { fileForCheck: candidate, usedDerivativeNote: null };
  }
  const origSize = originalFile ? formatFileSize(originalFile.size) : 'unknown size';
  return {
    fileForCheck: preparedFile,
    usedDerivativeNote: `Note: Your original photo (${origSize}) exceeded the ${authLimitMb} MB authenticity limit, so verification ran on a resized JPEG copy.`,
  };
}

/**
 * Format raw probabilistic DDA scores only with accurate uncalibrated/advisory wording.
 */
export function formatAdvisoryScores(scores, calibrated) {
  if (!scores || typeof scores.ai_generated !== 'number' || typeof scores.real !== 'number') {
    return null;
  }
  const aiPct = (scores.ai_generated * 100).toFixed(1);
  const realPct = (scores.real * 100).toFixed(1);
  if (calibrated === true) {
    return `Advisory DDA model signal: ${aiPct}% synthetic pattern · ${realPct}% photographic pattern (probabilistic, not definitive proof).`;
  }
  return `Uncalibrated experimental DDA output: ${aiPct}% AI signal · ${realPct}% Real signal (thresholds not yet calibrated — not verified real or AI-generated).`;
}

/**
 * Map an authenticity verification response into an accessible, non-blocking UI state.
 * Supports both Unified Multi-Layer (Phase 4/5) and legacy single-layer responses.
 */
export function mapAuthenticityOutcome(authResult, usedDerivativeNote = null) {
  if (!authResult || !authResult.ok) {
    const httpStatus = authResult?.status ?? 0;
    const errorCode = authResult?.error?.code;
    const blockingDetails = authResult?.error?.details?.[0] || null;

    if (errorCode === 'AI_DETECTED') {
      const message =
        authResult?.error?.message ||
        'This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.';
      return {
        uiState: AUTHENTICITY_UI_STATE.BLOCKED,
        uploadBlocked: true,
        label: 'AI-Generated Image Detected',
        tone: 'destructive',
        detailMessage: usedDerivativeNote ? `${message} ${usedDerivativeNote}` : message,
        blockingMessage: message,
        reasonCode: 'AI_DETECTED',
        triggeredBy: blockingDetails?.triggered_by || [],
        detectors: blockingDetails?.detectors || {},
        blocking: blockingDetails,
        scoreText: null,
        rawResponse: authResult?.data || null,
        inFlight: false,
        httpStatus,
        isClientFormatError: false,
        manualReviewRequired: true,
        decision: 'AI_DETECTED',
      };
    }

    const serverMsg = errorText(authResult?.error);
    const isRateLimited =
      httpStatus === 429 ||
      authResult?.error?.code === 'RATE_LIMITED' ||
      isRateLimitText(serverMsg);

    if (isRateLimited) {
      return {
        uiState: AUTHENTICITY_UI_STATE.RATE_LIMITED,
        label: 'API Limit Reached',
        tone: 'destructive',
        detailMessage: usedDerivativeNote
          ? `${API_LIMIT_ERROR_MESSAGE} ${usedDerivativeNote}`
          : API_LIMIT_ERROR_MESSAGE,
        scoreText: null,
        rawResponse: null,
        inFlight: false,
        httpStatus: httpStatus || 429,
        isClientFormatError: false,
        isRateLimited: true,
        uploadBlocked: false,
        canContinue: true,
        humanReviewFallback: true,
        humanReviewReason: 'Verification API rate limit or quota exceeded',
        reasonCode: 'RATE_LIMITED',
        manualReviewRequired: true,
        decision: 'RATE_LIMITED',
      };
    }

    let detailMessage =
      serverMsg ||
      'Verification is unavailable. Your image cannot be verified and you cannot continue.';
    let isClientFormatError = false;

    if (httpStatus === 401) {
      detailMessage =
        'Your session could not be authenticated (HTTP 401). Please sign in again or retry.';
    } else if (httpStatus === 413) {
      detailMessage =
        serverMsg ||
        'This photo exceeded the server upload size limit for authenticity checking (HTTP 413).';
    } else if (httpStatus === 415 || httpStatus === 400) {
      detailMessage =
        serverMsg || 'This file format could not be processed as a supported image.';
      isClientFormatError = true;
    } else if (httpStatus === 422) {
      detailMessage =
        serverMsg ||
        'The authenticity service could not validate this upload payload (HTTP 422).';
    } else if (httpStatus === 0 || httpStatus === 408) {
      detailMessage =
        serverMsg ||
        'Verification timed out or server is unreachable. Your image cannot be verified and you cannot continue.';
    } else if (httpStatus >= 500) {
      detailMessage =
        serverMsg ||
        `Verification service is unavailable (HTTP ${httpStatus}). Your image cannot be verified and you cannot continue.`;
    }

    const canContinue = !isClientFormatError && httpStatus !== 401 && httpStatus !== 413;
    return {
      uiState: AUTHENTICITY_UI_STATE.FAILED,
      label: 'Verification Unavailable',
      tone: canContinue ? 'neutral' : 'destructive',
      detailMessage: usedDerivativeNote ? `${detailMessage} ${usedDerivativeNote}` : detailMessage,
      scoreText: null,
      rawResponse: null,
      inFlight: false,
      httpStatus,
      isClientFormatError,
      isRateLimited: false,
      uploadBlocked: false,
      canContinue,
      humanReviewFallback: canContinue,
      humanReviewReason: canContinue ? `Verification service unavailable (HTTP ${httpStatus || 0})` : null,
      manualReviewRequired: true,
      decision: 'FAILED',
    };
  }

  const data = authResult.data || {};

  // ---------------------------------------------------------------------------
  // 1. Unified Multi-Layer Verification Response (Phase 4 / Phase 5 API)
  // ---------------------------------------------------------------------------
  if (data.fusion || data.blocking?.upload_blocked) {
    const fusion = data.fusion || {
      decision: 'MANUAL_REVIEW',
      badge_label: 'AI-Generated Image Detected',
      badge_tone: 'destructive',
      explanation: data.blocking?.message || '',
    };
    const provenance = data.provenance || {};
    const dda = data.dda || {};
    const decision = fusion.decision;
    const manualReviewRequired = fusion.manual_review_required ?? true;
    const isCalibrated = dda.calibrated === true;

    let scoreText = null;
    if (typeof dda.ai_score === 'number' && typeof dda.real_score === 'number') {
      const aiPct = (dda.ai_score * 100).toFixed(1);
      const realPct = (dda.real_score * 100).toFixed(1);
      scoreText = isCalibrated
        ? `Advisory DDA signal: ${aiPct}% synthetic pattern · ${realPct}% photographic pattern.`
        : `Uncalibrated DDA output: ${aiPct}% AI signal · ${realPct}% Real signal (advisory only).`;
    }

    // Safety rule: Explicitly mention advisory status when uncalibrated
    const advisoryClarification = !isCalibrated
      ? 'Visual assessment is advisory. Human verification required.'
      : null;

    let detailMessage = fusion.explanation || '';
    if (advisoryClarification && !detailMessage.includes('advisory')) {
      detailMessage = detailMessage
        ? `${detailMessage} ${advisoryClarification}`
        : advisoryClarification;
    }
    if (usedDerivativeNote) {
      detailMessage = `${detailMessage} ${usedDerivativeNote}`;
    }

    // Map the 7 decision states
    let uiState = AUTHENTICITY_UI_STATE.INCONCLUSIVE;
    let tone = fusion.badge_tone || 'neutral';
    let label = fusion.badge_label || 'Authenticity Assessment';

    switch (decision) {
      case 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT':
        uiState = AUTHENTICITY_UI_STATE.OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT;
        tone = 'destructive';
        label = 'OpenAI Provenance Detected — Visual Assessment Agrees';
        break;

      case 'OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT':
        uiState = AUTHENTICITY_UI_STATE.OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT;
        tone = 'caution';
        label = 'AI Provenance Confirmed (Visual Discrepancy)';
        break;

      case 'AI_SUSPICIOUS_UNCONFIRMED':
        uiState = AUTHENTICITY_UI_STATE.AI_SUSPICIOUS_UNCONFIRMED;
        tone = 'caution';
        label = 'AI-Suspicious (Origin Unconfirmed)';
        break;

      case 'NO_AI_SIGNAL_DETECTED':
        uiState = AUTHENTICITY_UI_STATE.NO_AI_SIGNAL_DETECTED;
        tone = 'neutral'; // Never display NOT_DETECTED as green "Verified Real"
        label = 'No Recognized AI Provenance Detected';
        break;

      case 'PROVENANCE_INCONCLUSIVE':
        uiState = AUTHENTICITY_UI_STATE.PROVENANCE_INCONCLUSIVE;
        tone = 'neutral';
        label = 'Provenance Inconclusive';
        break;

      case 'PROVENANCE_UNAVAILABLE':
        uiState = AUTHENTICITY_UI_STATE.PROVENANCE_UNAVAILABLE;
        tone = 'neutral';
        label = 'Provenance Service Unavailable';
        break;

      case 'MANUAL_REVIEW':
      default:
        uiState = AUTHENTICITY_UI_STATE.MANUAL_REVIEW;
        tone = 'neutral';
        label = 'Manual Review Required';
        break;
    }

    const blocking = data.blocking || null;
    const isSightengineDetected = data.sightengine?.status === 'DETECTED';
    const isProvenanceDetected = provenance.status === 'DETECTED';
    const isDdaDetected = Boolean(
      dda.calibrated === true &&
      (dda.status === 'AI_GENERATION_SUSPECTED' || dda.classification === 'LIKELY_AI_GENERATED')
    );
    const uploadBlocked = Boolean(
      blocking?.upload_blocked ?? (isSightengineDetected || isProvenanceDetected || isDdaDetected)
    );
    const triggeredBy = blocking?.triggered_by || [
      ...(isDdaDetected ? ['dda'] : []),
      ...(isProvenanceDetected ? ['openai_provenance'] : []),
      ...(isSightengineDetected ? ['sightengine'] : []),
    ];

    const isLayerRateLimited =
      !uploadBlocked &&
      [data.sightengine, provenance, data.gemini].some(
        (layer) =>
          layer &&
          (layer.error_code === 'RATE_LIMITED' ||
            layer.status === 'RATE_LIMITED' ||
            isRateLimitText(layer.details || layer.explanation))
      );

    const isLayerUnavailable =
      !uploadBlocked &&
      !isLayerRateLimited &&
      (decision === 'PROVENANCE_UNAVAILABLE' ||
        dda.status === 'MODEL_UNAVAILABLE' ||
        ['ERROR', 'UNAVAILABLE'].includes(data.sightengine?.status) ||
        ['ERROR', 'UNAVAILABLE'].includes(provenance.status));

    const resolvedUiState = uploadBlocked
      ? AUTHENTICITY_UI_STATE.BLOCKED
      : isLayerRateLimited
      ? AUTHENTICITY_UI_STATE.RATE_LIMITED
      : isLayerUnavailable
      ? AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE
      : uiState;

    const resolvedLabel = uploadBlocked
      ? 'AI-Generated Image Detected'
      : isLayerRateLimited
      ? 'API Limit Reached'
      : isLayerUnavailable
      ? 'Verification Unavailable'
      : label;

    const resolvedTone = uploadBlocked
      ? 'destructive'
      : isLayerRateLimited || isLayerUnavailable
      ? 'caution'
      : tone;

    const resolvedDetailMessage = uploadBlocked
      ? AI_DETECTED_ERROR_MESSAGE
      : isLayerRateLimited
      ? (usedDerivativeNote ? `${API_LIMIT_ERROR_MESSAGE} ${usedDerivativeNote}` : API_LIMIT_ERROR_MESSAGE)
      : isLayerUnavailable
      ? 'Verification service is temporarily unavailable. Your complaint can still be submitted for human review.'
      : detailMessage;

    const canContinue = !uploadBlocked;
    const needsFallback = !uploadBlocked && (isLayerRateLimited || isLayerUnavailable);

    return {
      uiState: resolvedUiState,
      decision,
      label: resolvedLabel,
      blockingLabel: uploadBlocked ? 'AI-Generated Image Detected' : null,
      tone: resolvedTone,
      uploadBlocked,
      isRateLimited: isLayerRateLimited,
      canContinue,
      humanReviewFallback: needsFallback,
      humanReviewReason: needsFallback
        ? isLayerRateLimited
          ? 'Verification API rate limit or quota exceeded'
          : 'Verification service temporarily unavailable'
        : null,
      reasonCode: uploadBlocked
        ? blocking?.reason_code || 'AI_DETECTED'
        : isLayerRateLimited
        ? 'RATE_LIMITED'
        : null,
      blocking,
      triggeredBy,
      detectors: blocking?.detectors || {},
      blockingMessage: uploadBlocked ? AI_DETECTED_ERROR_MESSAGE : null,
      detailMessage: resolvedDetailMessage,
      scoreText,
      manualReviewRequired,
      evidenceAgreement: fusion.evidence_agreement,
      rawResponse: data,
      provenance,
      dda,
      sightengine: data.sightengine || null,
      gemini: data.gemini || null,
      fusion,
      imageSha256: data.image_sha256,
      verificationId: data.verification_id,
      inFlight: false,
      httpStatus: authResult.status ?? 200,
      isClientFormatError: false,
    };
  }

  // ---------------------------------------------------------------------------
  // 2. Legacy / Single-Layer DDA Fallback
  // ---------------------------------------------------------------------------
  const status = data.status;
  const classification = data.classification;
  const calibrated = data.calibrated;
  const scoreText = formatAdvisoryScores(data.scores, calibrated);

  if (
    status === 'MODEL_UNAVAILABLE' ||
    classification === 'MODEL_UNAVAILABLE' ||
    data.model_available === false
  ) {
    const baseMsg =
      'Verification is unavailable. Your image cannot be verified and you cannot continue.';
    return {
      uiState: AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE,
      label: 'Verification Unavailable',
      tone: 'neutral',
      detailMessage: usedDerivativeNote ? `${baseMsg} ${usedDerivativeNote}` : baseMsg,
      scoreText: null,
      rawResponse: data,
      inFlight: false,
      httpStatus: authResult.status ?? 200,
      isClientFormatError: false,
      isRateLimited: false,
      uploadBlocked: false,
      canContinue: true,
      humanReviewFallback: true,
      humanReviewReason: 'DDA authenticity model unavailable during upload',
      manualReviewRequired: true,
      decision: 'MANUAL_REVIEW',
    };
  }

  if (
    calibrated === false ||
    status === 'INCONCLUSIVE' ||
    classification === 'INCONCLUSIVE' ||
    (!status && !classification)
  ) {
    const baseMsg =
      'Authenticity could not be verified. Because calibration is not yet complete, your photo is not classified as AI-generated or verified real. Visual assessment is advisory. Human verification required.';
    return {
      uiState: AUTHENTICITY_UI_STATE.INCONCLUSIVE,
      label: 'Inconclusive — authenticity not yet verified',
      tone: 'neutral',
      detailMessage: usedDerivativeNote ? `${baseMsg} ${usedDerivativeNote}` : baseMsg,
      scoreText,
      rawResponse: data,
      inFlight: false,
      httpStatus: authResult.status ?? 200,
      isClientFormatError: false,
      manualReviewRequired: true,
      decision: 'MANUAL_REVIEW',
    };
  }

  if (status === 'AI_GENERATION_SUSPECTED' || classification === 'LIKELY_AI_GENERATED') {
    const baseMsg =
      'Advisory calibrated signal suggests possible synthetic/AI patterns. You can retry, upload another photo, or continue with your complaint.';
    return {
      uiState: AUTHENTICITY_UI_STATE.AI_SUSPECTED,
      label: 'Synthetic pattern signal — review or continue',
      tone: 'caution',
      detailMessage: usedDerivativeNote ? `${baseMsg} ${usedDerivativeNote}` : baseMsg,
      scoreText,
      rawResponse: data,
      inFlight: false,
      httpStatus: authResult.status ?? 200,
      isClientFormatError: false,
      manualReviewRequired: true,
      decision: 'AI_SUSPICIOUS_UNCONFIRMED',
    };
  }

  const baseMsg =
    'No strong AI-generation signal was detected under current advisory thresholds (probabilistic signal only). Visual assessment is advisory. Human verification required.';
  return {
    uiState: AUTHENTICITY_UI_STATE.NO_SIGNAL,
    label: 'No strong AI signal detected (advisory)',
    tone: 'neutral',
    detailMessage: usedDerivativeNote ? `${baseMsg} ${usedDerivativeNote}` : baseMsg,
    scoreText,
    rawResponse: data,
    inFlight: false,
    httpStatus: authResult.status ?? 200,
    isClientFormatError: false,
    manualReviewRequired: true,
    decision: 'NO_AI_SIGNAL_DETECTED',
  };
}

const REPORT_RECOVERY_KEY = 'civicfix_report_recovery_v1';
const OFFLINE_DRAFT_KEY = 'civicfix_offline_report_draft_v1';
const RECOVERY_TTL_MS = 2 * 60 * 60 * 1000;
const OFFLINE_DRAFT_TTL_MS = 7 * 24 * 60 * 60 * 1000;

/**
 * Persist strictly non-sensitive draft text and photo reminders in tab-scoped sessionStorage
 * AND localStorage (for mobile/Capacitor offline field reporting resilience).
 */
export function saveReportRecoveryDraft({
  title = '',
  description = '',
  category = '',
  sharing = { shared: true, showName: false },
  photoReminders = [],
  createdReportId = null,
}) {
  const hasContent =
    Boolean(createdReportId) ||
    Boolean(String(title).trim()) ||
    Boolean(String(description).trim()) ||
    Boolean(String(category).trim()) ||
    photoReminders.length > 0;
  try {
    if (!hasContent) {
      sessionStorage.removeItem(REPORT_RECOVERY_KEY);
      localStorage.removeItem(OFFLINE_DRAFT_KEY);
      return;
    }
    const serialized = JSON.stringify({
      title: String(title),
      description: String(description),
      category: String(category),
      sharing: {
        shared: Boolean(sharing?.shared ?? true),
        showName: Boolean(sharing?.showName ?? false),
      },
      photoReminders: photoReminders.map((item) => ({
        name: String(item.name || 'photo'),
        size: Number(item.size || 0),
        description: String(item.description || ''),
        authenticityLabel: String(item.authenticityLabel || ''),
      })),
      createdReportId: createdReportId ? String(createdReportId) : null,
      savedAt: Date.now(),
    });
    sessionStorage.setItem(REPORT_RECOVERY_KEY, serialized);
    localStorage.setItem(OFFLINE_DRAFT_KEY, serialized);
  } catch {
    // Ignore storage quota/security errors cleanly.
  }
}

export function loadReportRecoveryDraft() {
  try {
    const raw = sessionStorage.getItem(REPORT_RECOVERY_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === 'object') {
        if (typeof parsed.savedAt === 'number' && Date.now() - parsed.savedAt > RECOVERY_TTL_MS) {
          sessionStorage.removeItem(REPORT_RECOVERY_KEY);
        } else {
          return parsed;
        }
      }
    }

    const offlineRaw = localStorage.getItem(OFFLINE_DRAFT_KEY);
    if (!offlineRaw) return null;
    const offlineParsed = JSON.parse(offlineRaw);
    if (!offlineParsed || typeof offlineParsed !== 'object') return null;
    if (
      typeof offlineParsed.savedAt === 'number' &&
      Date.now() - offlineParsed.savedAt > OFFLINE_DRAFT_TTL_MS
    ) {
      localStorage.removeItem(OFFLINE_DRAFT_KEY);
      return null;
    }
    return offlineParsed;
  } catch {
    return null;
  }
}

/**
 * Return true when verification failed due to API limits, quota, timeout,
 * or temporary service unavailability (NOT invalid file format or AI detection).
 */
export function isHumanReviewEligibleFailure(authenticity) {
  if (!authenticity) return false;
  if (authenticity.inFlight || authenticity.uiState === AUTHENTICITY_UI_STATE.ANALYZING) return false;
  if (authenticity.uploadBlocked || authenticity.reasonCode === 'AI_DETECTED') return false;
  if (authenticity.isClientFormatError || authenticity.httpStatus === 401) return false;
  return Boolean(
    authenticity.isRateLimited ||
      authenticity.uiState === AUTHENTICITY_UI_STATE.RATE_LIMITED ||
      authenticity.uiState === AUTHENTICITY_UI_STATE.FAILED ||
      authenticity.uiState === AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE ||
      authenticity.uiState === AUTHENTICITY_UI_STATE.PROVENANCE_UNAVAILABLE
  );
}

export function deriveHumanReviewReason(authenticity) {
  if (!authenticity) return 'Verification service unavailable';
  if (authenticity.isRateLimited || authenticity.uiState === AUTHENTICITY_UI_STATE.RATE_LIMITED) {
    return 'Verification API rate limit or quota exceeded';
  }
  if (authenticity.httpStatus === 0 || authenticity.httpStatus === 408) {
    return 'Verification request timed out or service unreachable';
  }
  if (authenticity.uiState === AUTHENTICITY_UI_STATE.PROVENANCE_UNAVAILABLE) {
    return 'Provenance verification service unavailable';
  }
  return 'Verification service temporarily unavailable';
}

export function clearReportRecoveryDraft() {
  try {
    sessionStorage.removeItem(REPORT_RECOVERY_KEY);
    localStorage.removeItem(OFFLINE_DRAFT_KEY);
  } catch {
    // Ignore storage errors cleanly.
  }
}
