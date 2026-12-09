import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import AuthenticityVerificationCard from './AuthenticityVerificationCard';
import {
  safeTimestampMs,
  sortVerificationHistory,
} from '../../utils/authenticityCardState';
import { AUTHENTICITY_UI_STATE } from '../../utils/authenticity';

describe('AuthenticityVerificationCard Component (Unified Status Box)', () => {
  it('renders ONE unified status box without the 4 separate detector cards', () => {
    const verification = {
      decision: 'NO_AI_SIGNAL_DETECTED',
      label: 'No Recognized AI Provenance Detected',
      tone: 'neutral',
      detailMessage: 'No recognized AI provenance detected. Visual assessment found no synthetic patterns.',
      manualReviewRequired: true,
      verification_timestamp: '2026-11-18T12:00:00Z',
    };

    render(<AuthenticityVerificationCard verification={verification} />);

    expect(screen.getByText('No Recognized AI Provenance Detected')).toBeTruthy();
    expect(screen.getByText(/No recognized AI provenance detected\./i)).toBeTruthy();
    expect(screen.getByText(/Human Review Required/i)).toBeTruthy();
    expect(screen.getByText(/Analysis completed:/i)).toBeTruthy();
    expect(screen.queryByText(/Verified Real/i)).toBeNull();

    // 4 separate cards must NOT be rendered
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
  });

  it('renders unified red error box when AI-generated image is detected', () => {
    const verification = {
      uploadBlocked: true,
      reasonCode: 'AI_DETECTED',
      sightengine: { status: 'DETECTED', ai_score: 0.985 },
      provenance: { status: 'NOT_DETECTED' },
      dda: { status: 'NO_AI_GENERATION_SIGNAL', calibrated: false },
    };

    render(<AuthenticityVerificationCard verification={verification} />);

    const alert = screen.getByRole('alert');
    expect(alert).toBeTruthy();
    expect(screen.getByText('AI-Generated Image Detected')).toBeTruthy();
    expect(
      screen.getByText('AI-generated image detected. This photo cannot be submitted.')
    ).toBeTruthy();
    expect(screen.getByText('UPLOAD BLOCKED')).toBeTruthy();
    expect(screen.getByText(/Flagged by: Sightengine AI Image Detection/i)).toBeTruthy();
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
  });

  it('renders unified red error box with exact API limit message and Retry button', () => {
    const onRetry = vi.fn();
    const verification = {
      uiState: AUTHENTICITY_UI_STATE.RATE_LIMITED,
      isRateLimited: true,
      reasonCode: 'RATE_LIMITED',
      label: 'API Limit Reached',
      detailMessage: 'API limit reached. Your image cannot be verified and you cannot continue.',
    };

    render(<AuthenticityVerificationCard verification={verification} onRetry={onRetry} />);

    expect(screen.getByRole('alert')).toBeTruthy();
    expect(screen.getByText('API Limit Reached')).toBeTruthy();
    expect(
      screen.getByText('API limit reached. Your image cannot be verified and you cannot continue.')
    ).toBeTruthy();
    expect(screen.getByText('API LIMIT')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /^Retry$/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders unified red error box when verification is unavailable or failed', () => {
    const onRetry = vi.fn();
    const verification = {
      uiState: AUTHENTICITY_UI_STATE.FAILED,
      label: 'Verification Unavailable',
      detailMessage: 'Verification is unavailable. Your image cannot be verified and you cannot continue.',
    };

    render(<AuthenticityVerificationCard verification={verification} onRetry={onRetry} />);

    expect(screen.getByRole('alert')).toBeTruthy();
    expect(screen.getByText('Verification Unavailable')).toBeTruthy();
    expect(
      screen.getByText('Verification is unavailable. Your image cannot be verified and you cannot continue.')
    ).toBeTruthy();
    expect(screen.queryByText('CANNOT CONTINUE')).toBeNull();

    const buttons = screen.getAllByRole('button');
    expect(buttons).toHaveLength(1);
    expect(buttons[0].textContent).toMatch(/Retry/i);

    fireEvent.click(screen.getByRole('button', { name: /^Retry$/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders clean analyzing indicator and suppresses cards while in flight', () => {
    render(
      <AuthenticityVerificationCard
        verification={{ inFlight: true, uiState: AUTHENTICITY_UI_STATE.ANALYZING }}
      />
    );

    expect(screen.getByText('Analyzing')).toBeTruthy();
    expect(screen.getByText(/Checking image authenticity\. Please wait\./i)).toBeTruthy();
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();
  });

  it('allows officials to inspect technical telemetry while hiding it from citizens', () => {
    const verification = {
      decision: 'NO_AI_SIGNAL_DETECTED',
      label: 'No Recognized AI Provenance Detected',
      provenance: { status: 'DETECTED', issuer: 'OpenAI OpCo, LLC', model: 'dall-e-3', signals: [{ type: 'synthid' }] },
      dda: { status: 'AI_GENERATION_SUSPECTED', ai_score: 0.94, real_score: 0.06, confidence: 0.94, calibrated: true },
      imageSha256: 'a1b2c3d4',
    };

    const { unmount } = render(<AuthenticityVerificationCard verification={verification} isOfficial={false} />);
    expect(screen.queryByText(/Inspect layers & provenance/i)).toBeNull();
    unmount();

    render(<AuthenticityVerificationCard verification={verification} isOfficial={true} />);
    fireEvent.click(screen.getByText(/Inspect layers & provenance/i));
    expect(screen.getByText('Municipal Authenticity Telemetry')).toBeTruthy();
    expect(screen.getByText(/94\.0% AI · 6\.0% Real/i)).toBeTruthy();
  });

  it('renders concise badges in compact mode', () => {
    render(
      <AuthenticityVerificationCard
        verification={{ uploadBlocked: true, reasonCode: 'AI_DETECTED' }}
        compact={true}
      />
    );
    expect(screen.getByText('UPLOAD BLOCKED')).toBeTruthy();
  });

  it('displays read-only verification history attempts', () => {
    const history = [
      { id: 'h1', fusion_decision: 'MANUAL_REVIEW', verification_timestamp: '2026-11-18T10:00:00Z' },
      { id: 'h2', fusion_decision: 'NO_AI_SIGNAL_DETECTED', verification_timestamp: '2026-11-18T11:00:00Z' },
    ];
    render(
      <AuthenticityVerificationCard
        verification={{ decision: 'NO_AI_SIGNAL_DETECTED', label: 'No Recognized AI Provenance Detected' }}
        history={history}
      />
    );
    fireEvent.click(screen.getByText(/Verification History \(2 attempts recorded\)/i));
    expect(screen.getByText('MANUAL_REVIEW')).toBeTruthy();
    expect(screen.getByText('NO_AI_SIGNAL_DETECTED')).toBeTruthy();
  });

  describe('sortVerificationHistory helper', () => {
    it('sorts valid ISO timestamps newest-first and handles missing/malformed timestamps safely', () => {
      expect(safeTimestampMs(null)).toBe(0);
      expect(safeTimestampMs('not-a-date')).toBe(0);
      const sorted = sortVerificationHistory([
        { id: 'old', verification_timestamp: '2026-11-18T08:00:00Z' },
        { id: 'bad', verification_timestamp: 'invalid' },
        { id: 'newest', verification_timestamp: '2026-11-18T14:30:00Z' },
      ]);
      expect(sorted.map((x) => x.id)).toEqual(['newest', 'old', 'bad']);
    });
  });
});
