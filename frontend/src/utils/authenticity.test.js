import { describe, it, expect } from 'vitest';
import {
  AI_DETECTED_ERROR_MESSAGE,
  API_LIMIT_ERROR_MESSAGE,
  AUTHENTICITY_DISCLAIMER,
  AUTHENTICITY_UI_STATE,
  canContinueWithAuthenticity,
  formatAdvisoryScores,
  mapAuthenticityOutcome,
  selectAuthenticityFile,
} from './authenticity';
import { getDDACardState } from './authenticityCardState';

describe('authenticity utility helpers', () => {
  it('prefers untouched original within 15 MB limit and discloses derivative above limit', () => {
    const originalOk = new File([new Uint8Array(4 * 1024 * 1024)], 'cam.heic', { type: 'image/heic' });
    const prepared = new File([new Uint8Array(600 * 1024)], 'cam.jpg', { type: 'image/jpeg' });
    expect(selectAuthenticityFile(originalOk, prepared)).toEqual({
      fileForCheck: originalOk,
      usedDerivativeNote: null,
    });

    const hugeOriginal = new File([new Uint8Array(18 * 1024 * 1024)], 'raw.jpg', { type: 'image/jpeg' });
    const deriv = selectAuthenticityFile(hugeOriginal, prepared);
    expect(deriv.fileForCheck).toBe(prepared);
    expect(deriv.usedDerivativeNote).toMatch(/exceeded the 15 MB authenticity limit/i);
  });

  it('never applies a 0.5 cutoff when calibrated is false or status is INCONCLUSIVE', () => {
    const highRawUncalibrated = mapAuthenticityOutcome({
      ok: true,
      status: 200,
      data: {
        status: 'INCONCLUSIVE',
        classification: 'INCONCLUSIVE',
        calibrated: false,
        model_available: true,
        scores: { ai_generated: 0.92, real: 0.08 },
      },
    });
    expect(highRawUncalibrated.uiState).toBe(AUTHENTICITY_UI_STATE.INCONCLUSIVE);
    expect(highRawUncalibrated.label).toBe('Inconclusive — authenticity not yet verified');
    expect(highRawUncalibrated.scoreText).toMatch(/Uncalibrated experimental DDA output: 92\.0% AI signal/i);
    expect(highRawUncalibrated.scoreText).toMatch(/not yet calibrated/i);
    expect(AUTHENTICITY_DISCLAIMER).toMatch(/does not mean your photo is AI-generated/i);
  });

  it('maps MODEL_UNAVAILABLE safely without fabricating scores and allows continuation', () => {
    const res = mapAuthenticityOutcome({
      ok: true,
      status: 200,
      data: {
        status: 'MODEL_UNAVAILABLE',
        classification: 'MODEL_UNAVAILABLE',
        model_available: false,
        scores: null,
      },
    });
    expect(res.uiState).toBe(AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE);
    expect(res.label).toBe('Verification Unavailable');
    expect(res.tone).toBe('neutral');
    expect(res.canContinue).toBe(true);
    expect(res.humanReviewFallback).toBe(true);
    expect(res.scoreText).toBeNull();
  });

  it('maps HTTP 429 and provider RATE_LIMITED responses to non-blocking human review fallback', () => {
    const http429 = mapAuthenticityOutcome({ ok: false, status: 429, error: { message: 'Rate limited' } });
    expect(http429.uiState).toBe(AUTHENTICITY_UI_STATE.RATE_LIMITED);
    expect(http429.label).toBe('API Limit Reached');
    expect(http429.tone).toBe('destructive');
    expect(http429.detailMessage).toBe(API_LIMIT_ERROR_MESSAGE);
    expect(http429.canContinue).toBe(true);
    expect(http429.humanReviewFallback).toBe(true);
    expect(canContinueWithAuthenticity(http429)).toBe(true);

    const layer429 = mapAuthenticityOutcome({
      ok: true,
      status: 200,
      data: {
        fusion: { decision: 'NO_AI_SIGNAL_DETECTED', badge_tone: 'neutral', explanation: 'ok' },
        provenance: { status: 'NOT_CONFIGURED' },
        dda: { status: 'INCONCLUSIVE', calibrated: false },
        sightengine: { status: 'UNAVAILABLE', error_code: 'RATE_LIMITED', explanation: 'Quota reached' },
      },
    });
    expect(layer429.uiState).toBe(AUTHENTICITY_UI_STATE.RATE_LIMITED);
    expect(layer429.detailMessage).toBe(API_LIMIT_ERROR_MESSAGE);
    expect(layer429.canContinue).toBe(true);
    expect(layer429.humanReviewFallback).toBe(true);
  });

  it.each([
    [0, null, /timed out|unreachable/i, true, 'neutral'],
    [401, { message: 'Not authenticated' }, /401/i, false, 'destructive'],
    [413, { message: 'File exceeds upload limit.' }, /File exceeds upload limit/i, false, 'destructive'],
    [422, { message: 'Unprocessable image' }, /Unprocessable image/i, true, 'neutral'],
    [500, { message: 'Internal failure' }, /Internal failure/i, true, 'neutral'],
    [503, null, /HTTP 503/i, true, 'neutral'],
  ])('maps HTTP %s errors appropriately without blocking server/network failures', (httpStatus, error, pattern, expectedCanContinue, expectedTone) => {
    const mapped = mapAuthenticityOutcome({ ok: false, status: httpStatus, error });
    expect(mapped.uiState).toBe(AUTHENTICITY_UI_STATE.FAILED);
    expect(mapped.label).toBe('Verification Unavailable');
    expect(mapped.tone).toBe(expectedTone);
    expect(mapped.canContinue).toBe(expectedCanContinue);
    expect(mapped.detailMessage).toMatch(pattern);
  });

  it('formats advisory scores only when numbers are valid', () => {
    expect(formatAdvisoryScores(null, false)).toBeNull();
    expect(formatAdvisoryScores({ ai_generated: 0.25, real: 0.75 }, true)).toMatch(
      /Advisory DDA model signal: 25\.0% synthetic pattern/i
    );
  });

  it('maps unified OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT to blocked destructive state', () => {
    const res = mapAuthenticityOutcome({
      ok: true,
      status: 200,
      data: {
        fusion: {
          decision: 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT',
          badge_label: null,
          badge_tone: 'destructive',
          explanation: 'OpenAI C2PA credentials detected and DDA visual assessment agrees.',
          manual_review_required: false,
        },
        provenance: { status: 'DETECTED', issuer: 'OpenAI OpCo, LLC' },
        dda: { status: 'AI_GENERATION_SUSPECTED', ai_score: 0.95, real_score: 0.05, calibrated: true },
      },
    });
    expect(res.uiState).toBe(AUTHENTICITY_UI_STATE.BLOCKED);
    expect(res.label).toBe('AI-Generated Image Detected');
    expect(res.detailMessage).toBe(AI_DETECTED_ERROR_MESSAGE);
    expect(res.uploadBlocked).toBe(true);
    expect(res.canContinue).toBe(false);
    expect(res.tone).toBe('destructive');
  });

  it('maps NO_AI_SIGNAL_DETECTED without claiming verified real and mandates human review when uncalibrated', () => {
    const res = mapAuthenticityOutcome({
      ok: true,
      status: 200,
      data: {
        fusion: {
          decision: 'NO_AI_SIGNAL_DETECTED',
          badge_label: null,
          badge_tone: 'neutral',
          explanation: 'No recognized OpenAI provenance detected.',
          manual_review_required: true,
        },
        provenance: { status: 'NOT_DETECTED' },
        dda: { status: 'NO_AI_GENERATION_SIGNAL', ai_score: 0.08, real_score: 0.92, calibrated: false },
      },
    });
    expect(res.label).toBe('No Recognized AI Provenance Detected');
    expect(res.label).not.toMatch(/Verified Real/i);
    expect(res.detailMessage).toMatch(/Visual assessment is advisory\. Human verification required\./i);
    expect(res.manualReviewRequired).toBe(true);
  });

  it('safely maps unknown or future fusion decisions to Manual Review Required', () => {
    const res = mapAuthenticityOutcome({
      ok: true,
      status: 200,
      data: {
        fusion: {
          decision: 'FUTURE_EXPERIMENTAL_STATE_99',
          explanation: 'Unknown state.',
        },
      },
    });
    expect(res.label).toBe('Manual Review Required');
    expect(res.tone).toBe('neutral');
    expect(res.manualReviewRequired).toBe(true);
  });

  it.each([
    [0.74, 0.26, 'AI_GENERATED'],
    [0.70, 0.30, 'AI_GENERATED'],
    [0.51, 0.49, 'INCONCLUSIVE'],
    [0.60, 0.40, 'INCONCLUSIVE'],
    [0.30, 0.70, 'REAL'],
    [0.26, 0.74, 'REAL'],
  ])(
    'getDDACardState applies 0.70 operational policy (%s AI, %s Real -> %s) without claiming calibration',
    (aiScore, realScore, expectedDecision) => {
      const card = getDDACardState({
        dda: {
          ai_score: aiScore,
          real_score: realScore,
          calibrated: false,
        },
      });
      expect(card.decision).toBe(expectedDecision);
      expect(card.isCalibrated).toBe(false);
      expect(card.calibrationText).toBe('UNCALIBRATED');
    }
  );
});

