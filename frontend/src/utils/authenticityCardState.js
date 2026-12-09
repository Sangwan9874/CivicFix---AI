/**
 * Safely parse timestamp to epoch milliseconds.
 * Returns 0 if missing or invalid, preventing NaN in sort comparators.
 */
export function safeTimestampMs(val) {
  if (!val) return 0;
  const ms = new Date(val).getTime();
  return Number.isNaN(ms) ? 0 : ms;
}

/**
 * Sort verification history attempts chronologically (newest first).
 * Does not mutate original array and safely handles corrupt/missing timestamps.
 */
export function sortVerificationHistory(items) {
  if (!Array.isArray(items) || items.length === 0) return [];
  return [...items].sort((a, b) => {
    const timeB = safeTimestampMs(b?.verification_timestamp);
    const timeA = safeTimestampMs(a?.verification_timestamp);
    return timeB - timeA;
  });
}

/**
 * Extract structured Layer 1 OpenAI Provenance Card state.
 */
export function getProvenanceCardState(verification) {
  if (!verification) {
    return {
      provider: 'OpenAI',
      status: 'UNAVAILABLE',
      reason: 'No verification data available.',
      decision: 'UNAVAILABLE',
      tone: 'neutral',
    };
  }

  const prov = verification.provenance || {};
  const statusRaw = String(prov.status || verification.provenance_status || '').toUpperCase();
  const errorCode = prov.error_code || verification.provenance_error_code;
  const provDetails = prov.details || '';
  const explanation =
    verification.detailMessage ||
    verification.fusion?.explanation ||
    verification.fusion_reason ||
    '';

  const isNotConfigured =
    statusRaw === 'NOT_CONFIGURED' ||
    errorCode === 'API_KEY_MISSING' ||
    provDetails.includes('API_KEY_MISSING') ||
    provDetails.includes('OPENAI_API_KEY is not configured') ||
    explanation.includes('OPENAI_API_KEY is not configured');

  if (isNotConfigured) {
    return {
      provider: 'OpenAI',
      status: 'NOT CONFIGURED',
      reason: 'OPENAI_API_KEY is not configured.',
      decision: 'UNAVAILABLE',
      tone: 'neutral',
    };
  }

  if (statusRaw === 'DETECTED') {
    return {
      provider: 'OpenAI',
      status: 'DETECTED',
      reason: 'Recognized, supported OpenAI provenance signal detected.',
      decision: 'DETECTED',
      tone: 'caution',
      issuer: prov.issuer || verification.provenance_issuer || null,
      model: prov.model || verification.provenance_model || null,
      generatedAt: prov.generated_at || verification.provenance_generated_at || null,
      signals: prov.signals || verification.provenance_signals || null,
    };
  }

  if (statusRaw === 'NOT_DETECTED') {
    return {
      provider: 'OpenAI',
      status: 'NOT DETECTED',
      reason:
        'Verification completed successfully, but no recognized supported OpenAI provenance signal was detected.',
      decision: 'NOT DETECTED',
      tone: 'neutral',
    };
  }

  if (statusRaw === 'INCONCLUSIVE') {
    return {
      provider: 'OpenAI',
      status: 'INCONCLUSIVE',
      reason:
        'Verification completed but did not produce a decisive result (credentials corrupted, untrusted, or incomplete).',
      decision: 'INCONCLUSIVE',
      tone: 'neutral',
    };
  }

  // ERROR or UNAVAILABLE or Fallback
  return {
    provider: 'OpenAI',
    status: 'ERROR / UNAVAILABLE',
    reason: provDetails || 'Provider request failed, timed out, or returned an unavailable response.',
    decision: 'UNAVAILABLE',
    tone: 'neutral',
  };
}

/**
 * Extract structured Layer 3 Sightengine AI Image Detection Card state.
 */
export function getSightengineCardState(verification) {
  if (!verification) {
    return {
      provider: 'Sightengine',
      status: 'UNAVAILABLE',
      badgeLabel: 'DETECTION COULD NOT BE COMPLETED',
      decision: 'UNAVAILABLE',
      explanation: 'No verification data available.',
      tone: 'neutral',
      isConfigured: false,
      hasScore: false,
      aiScore: null,
      aiSignal: 'N/A',
      generators: null,
      model: 'genai',
      errorCode: null,
    };
  }

  const se = verification.sightengine || verification.gemini || {};
  const statusRaw = String(se.status || verification.sightengine_status || verification.gemini_status || '').toUpperCase();
  const errorCode = se.error_code || verification.sightengine_error_code || verification.gemini_error_code;
  const explanation = se.explanation || verification.sightengine_explanation || verification.gemini_explanation || '';
  const aiScore = typeof se.ai_score === 'number'
    ? se.ai_score
    : (typeof verification.sightengine_ai_score === 'number' ? verification.sightengine_ai_score : null);
  const generators = se.generators || null;
  const model = se.model || verification.sightengine_model || verification.gemini_model || 'genai';
  const hasScore = typeof aiScore === 'number';
  const aiSignal = hasScore ? `${(aiScore * 100).toFixed(1)}%` : 'N/A';

  const isNotConfigured =
    !statusRaw ||
    statusRaw === 'NOT_CONFIGURED' ||
    errorCode === 'API_USER_MISSING' ||
    errorCode === 'API_KEY_MISSING' ||
    explanation.includes('SIGHTENGINE_API_USER') ||
    explanation.includes('GEMINI_API_KEY');

  if (isNotConfigured) {
    return {
      provider: 'Sightengine',
      status: 'NOT_CONFIGURED',
      badgeLabel: 'SIGHTENGINE NOT CONFIGURED',
      decision: 'UNAVAILABLE',
      explanation: 'SIGHTENGINE_API_USER or SIGHTENGINE_API_SECRET is not configured.',
      tone: 'neutral',
      isConfigured: false,
      hasScore: false,
      aiScore: null,
      aiSignal: 'N/A',
      generators: null,
      errorCode,
      model,
    };
  }

  if (statusRaw === 'DETECTED') {
    return {
      provider: 'Sightengine',
      status: 'DETECTED',
      badgeLabel: 'AI-GENERATED INDICATORS DETECTED',
      decision: 'DETECTED',
      explanation:
        explanation ||
        'Sightengine automated visual analysis identified signals consistent with AI generation.',
      tone: 'caution',
      isConfigured: true,
      hasScore,
      aiScore,
      aiSignal,
      generators,
      errorCode,
      model,
    };
  }

  if (statusRaw === 'NOT_DETECTED') {
    return {
      provider: 'Sightengine',
      status: 'NOT_DETECTED',
      badgeLabel: 'AI-GENERATED INDICATORS NOT DETECTED',
      decision: 'NOT DETECTED',
      explanation:
        explanation ||
        'Sightengine automated visual analysis did not identify significant AI indicators. This does not prove the image is genuine.',
      tone: 'neutral',
      isConfigured: true,
      hasScore,
      aiScore,
      aiSignal,
      generators,
      errorCode,
      model,
    };
  }

  if (statusRaw === 'INCONCLUSIVE') {
    return {
      provider: 'Sightengine',
      status: 'INCONCLUSIVE',
      badgeLabel: 'INCONCLUSIVE',
      decision: 'INCONCLUSIVE',
      explanation:
        explanation ||
        'Sightengine visual analysis was inconclusive or produced an intermediate confidence score.',
      tone: 'neutral',
      isConfigured: true,
      hasScore,
      aiScore,
      aiSignal,
      generators,
      errorCode,
      model,
    };
  }

  // ERROR or UNAVAILABLE
  return {
    provider: 'Sightengine',
    status: statusRaw || 'ERROR / UNAVAILABLE',
    badgeLabel: 'DETECTION COULD NOT BE COMPLETED',
    decision: 'UNAVAILABLE',
    explanation:
      explanation ||
      'Sightengine AI image detection could not be completed at this time.',
    tone: 'neutral',
    isConfigured: true,
    hasScore,
    aiScore,
    aiSignal,
    generators,
    errorCode,
    model,
  };
}

/**
 * Backward compatibility wrapper for getGeminiCardState
 */
export function getGeminiCardState(verification) {
  return getSightengineCardState(verification);
}

/**
 * Extract structured Layer 2 DDA Visual Authenticity Card state.
 */
export function getDDACardState(verification) {
  if (!verification) {
    return {
      status: 'INCONCLUSIVE',
      decision: 'INCONCLUSIVE',
      aiSignal: 'N/A',
      realSignal: 'N/A',
      rawAi: null,
      rawReal: null,
      hasScores: false,
      isCalibrated: false,
      calibrationText: 'UNCALIBRATED',
      explanation: 'No DDA visual assessment data available.',
    };
  }

  const dda = verification.dda || {};
  const status =
    dda.status ||
    verification.dda_status ||
    verification.rawResponse?.status ||
    verification.rawResponse?.classification ||
    'INCONCLUSIVE';

  const rawAi =
    dda.ai_score ??
    verification.dda_ai_score ??
    verification.rawResponse?.scores?.ai_generated;
  const rawReal =
    dda.real_score ??
    verification.dda_real_score ??
    verification.rawResponse?.scores?.real;

  const hasScores = typeof rawAi === 'number' && typeof rawReal === 'number';
  const isCalibrated = Boolean(dda.calibrated === true || verification.dda_calibrated === true);

  let decision = 'INCONCLUSIVE';
  if (status === 'MODEL_UNAVAILABLE') {
    decision = 'MODEL_UNAVAILABLE';
  } else if (
    status === 'AI_GENERATION_SUSPECTED' ||
    dda.predicted_label === 'AI_GENERATED' ||
    (hasScores && rawAi >= 0.7 && rawAi > rawReal)
  ) {
    decision = 'AI_GENERATED';
  } else if (
    status === 'NO_AI_GENERATION_SIGNAL' ||
    dda.predicted_label === 'REAL' ||
    (hasScores && rawReal >= 0.7 && rawReal > rawAi)
  ) {
    decision = 'REAL';
  }

  let explanation = '';
  if (status === 'MODEL_UNAVAILABLE') {
    explanation = 'CivicFix visual classification model is currently unavailable.';
  } else if (!isCalibrated) {
    if (decision === 'AI_GENERATED') {
      explanation =
        'Operational DDA classification: AI_GENERATED (>= 70% AI threshold). Empirical calibration against verified genuine civic photographs is not yet complete; human review recommended.';
    } else if (decision === 'REAL') {
      explanation =
        'Operational DDA classification: REAL (>= 70% Real threshold). Empirical calibration against verified genuine civic photographs is not yet complete; output is advisory.';
    } else if (hasScores) {
      explanation =
        'Operational DDA classification: INCONCLUSIVE (neither AI nor Real score reached the 70% threshold). Empirical calibration is not yet complete; human verification required.';
    } else {
      explanation =
        'DDA visual assessment is currently uncalibrated and operating under 70% operational thresholds. Human verification required.';
    }
  } else {
    explanation = 'Evaluated using empirically calibrated CivicFix decision thresholds.';
  }

  return {
    status,
    decision,
    rawAi,
    rawReal,
    aiSignal: hasScores ? `${(rawAi * 100).toFixed(1)}%` : 'N/A',
    realSignal: hasScores ? `${(rawReal * 100).toFixed(1)}%` : 'N/A',
    hasScores,
    confidence: dda.confidence ?? verification.dda_confidence ?? null,
    isCalibrated,
    calibrationText: isCalibrated ? 'EMPIRICALLY CALIBRATED' : 'UNCALIBRATED',
    explanation: dda.details || explanation,
  };
}

/**
 * Extract structured Explainability State for Multi-Detector AI Image Blocking.
 */
export function getExplainabilityState(verification, isOfficial = false) {
  if (!verification) return null;
  const provCard = getProvenanceCardState(verification);
  const ddaCard = getDDACardState(verification);
  const seCard = getSightengineCardState(verification);
  const blocking = verification.blocking || {};
  const detectorsData = blocking.detectors || verification.detectors || {};

  // DDA detector state
  const ddaTriggered = Boolean(
    detectorsData.dda?.triggered ??
      ((ddaCard.status === 'AI_GENERATION_SUSPECTED' ||
        ddaCard.decision === 'AI_GENERATION_SUSPECTED' ||
        ddaCard.decision === 'LIKELY_AI_GENERATED') &&
        ddaCard.isCalibrated === true)
  );
  let ddaBadge = 'Did Not Trigger Blocking';
  let ddaBadgeTone = 'neutral';
  if (ddaTriggered) {
    ddaBadge = 'Triggered Blocking';
    ddaBadgeTone = 'destructive';
  } else if (!ddaCard.isCalibrated) {
    ddaBadge = 'Uncalibrated (Did Not Trigger)';
    ddaBadgeTone = 'neutral';
  } else if (ddaCard.status === 'MODEL_UNAVAILABLE') {
    ddaBadge = 'Service Unavailable';
    ddaBadgeTone = 'neutral';
  } else if (ddaCard.status === 'INCONCLUSIVE' || ddaCard.decision === 'INCONCLUSIVE') {
    ddaBadge = 'Inconclusive (Did Not Trigger)';
    ddaBadgeTone = 'neutral';
  }

  // OpenAI Content Provenance detector state
  const provTriggered = Boolean(
    detectorsData.openai_provenance?.triggered ?? (provCard.status === 'DETECTED')
  );
  let provBadge = 'Did Not Trigger Blocking';
  let provBadgeTone = 'neutral';
  if (provTriggered) {
    provBadge = 'Triggered Blocking';
    provBadgeTone = 'destructive';
  } else if (provCard.status === 'NOT CONFIGURED') {
    provBadge = 'Not Configured';
    provBadgeTone = 'neutral';
  } else if (provCard.status === 'ERROR / UNAVAILABLE') {
    provBadge = 'Service Unavailable';
    provBadgeTone = 'neutral';
  } else if (provCard.status === 'INCONCLUSIVE') {
    provBadge = 'Inconclusive (Did Not Trigger)';
    provBadgeTone = 'neutral';
  }

  // Sightengine AI Image Detection detector state
  const seTriggered = Boolean(
    detectorsData.sightengine?.triggered ?? (seCard.status === 'DETECTED')
  );
  let seBadge = 'Did Not Trigger Blocking';
  let seBadgeTone = 'neutral';
  if (seTriggered) {
    seBadge = 'Triggered Blocking';
    seBadgeTone = 'destructive';
  } else if (seCard.status === 'NOT_CONFIGURED') {
    seBadge = 'Not Configured';
    seBadgeTone = 'neutral';
  } else if (seCard.status.includes('UNAVAILABLE') || seCard.status.includes('ERROR')) {
    seBadge = 'Service Unavailable';
    seBadgeTone = 'neutral';
  } else if (seCard.status === 'INCONCLUSIVE') {
    seBadge = 'Inconclusive (Did Not Trigger)';
    seBadgeTone = 'neutral';
  }

  const triggeredNames = [];
  if (ddaTriggered) triggeredNames.push('Dual Data Alignment (DDA)');
  if (provTriggered) triggeredNames.push('OpenAI Content Provenance');
  if (seTriggered) triggeredNames.push('Sightengine AI Image Detection');

  const isBlocked = Boolean(
    !isOfficial && (
      verification.uploadBlocked ||
      verification.reasonCode === 'AI_DETECTED' ||
      verification.uiState === 'blocked' ||
      blocking.upload_blocked
    )
  );

  return {
    isBlocked,
    triggeredNames,
    triggeredSummary:
      triggeredNames.length > 0
        ? triggeredNames.join(', ')
        : (isBlocked ? 'Eligible AI detector' : ''),
    dda: {
      name: 'Dual Data Alignment (DDA)',
      status: ddaCard.status,
      decision: ddaCard.decision,
      aiSignal: ddaCard.aiSignal,
      realSignal: ddaCard.realSignal,
      isCalibrated: ddaCard.isCalibrated,
      calibrationText: ddaCard.calibrationText,
      explanation: ddaCard.explanation,
      badge: ddaBadge,
      badgeTone: ddaBadgeTone,
      triggered: ddaTriggered,
    },
    provenance: {
      name: 'OpenAI Content Provenance',
      provider: provCard.provider || 'OpenAI',
      status: provCard.status,
      decision: provCard.decision,
      reason: provCard.reason,
      c2paSignalFound:
        provCard.status === 'DETECTED'
          ? 'Found (Cryptographically Verified)'
          : 'No cryptographic AI provenance detected',
      badge: provBadge,
      badgeTone: provBadgeTone,
      triggered: provTriggered,
    },
    sightengine: {
      name: 'Sightengine AI Image Detection',
      provider: seCard.provider || 'Sightengine',
      status: seCard.status,
      decision: seCard.decision,
      aiScore: seCard.hasScore
        ? seCard.aiSignal
        : typeof detectorsData.sightengine?.ai_score === 'number'
          ? `${(detectorsData.sightengine.ai_score * 100).toFixed(1)}%`
          : 'N/A',
      model: seCard.model || detectorsData.sightengine?.model || 'genai',
      explanation: seCard.explanation,
      badge: seBadge,
      badgeTone: seBadgeTone,
      triggered: seTriggered,
    },
  };
}

/**
 * Extract structured Overall CivicFix Assessment Card state.
 */
export function getOverallCardState(verification) {
  const decision =
    verification.decision ||
    verification.fusion?.decision ||
    verification.fusion_decision ||
    'MANUAL_REVIEW';

  const label =
    verification.label ||
    verification.fusion?.badge_label ||
    (decision === 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT'
      ? 'OpenAI Provenance Detected — Visual Assessment Agrees'
      : decision === 'OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT'
        ? 'AI Provenance Confirmed (Visual Discrepancy)'
        : decision === 'AI_SUSPICIOUS_UNCONFIRMED'
          ? 'AI-Suspicious (Origin Unconfirmed)'
          : decision === 'NO_AI_SIGNAL_DETECTED'
            ? 'No Recognized AI Provenance Detected'
            : decision === 'PROVENANCE_INCONCLUSIVE'
              ? 'Provenance Inconclusive'
              : decision === 'PROVENANCE_UNAVAILABLE'
                ? 'Provenance Service Unavailable'
                : 'Manual Review Required');

  const rawTone =
    verification.tone ||
    verification.fusion?.badge_tone ||
    (decision === 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT'
      ? 'destructive'
      : decision === 'OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT' ||
          decision === 'AI_SUSPICIOUS_UNCONFIRMED'
        ? 'caution'
        : 'neutral');

  const reason =
    verification.detailMessage ||
    verification.fusion?.explanation ||
    verification.fusion_reason ||
    'DDA visual assessment is currently uncalibrated and OpenAI provenance verification is unavailable.';

  const manualReviewRequired =
    verification.manualReviewRequired ??
    verification.fusion?.manual_review_required ??
    verification.manual_review_required ??
    true;

  return {
    decision,
    label,
    reason,
    tone: rawTone,
    manualReviewRequired,
  };
}
