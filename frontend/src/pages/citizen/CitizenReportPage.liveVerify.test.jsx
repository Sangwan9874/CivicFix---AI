import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import CitizenReportPage from './CitizenReportPage';
import * as reportService from '../../services/reportService';
import * as visionService from '../../services/visionService';
import * as photoLocationUtil from '../../utils/photoLocation';
import * as photosUtil from '../../utils/photos';
import { clearReportRecoveryDraft } from '../../utils/authenticity';

const navigateMock = vi.fn();

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => navigateMock,
  };
});

vi.mock('../../components/layout/DashboardLayout', () => ({
  default: ({ children, title }) => (
    <div data-testid="dashboard-layout">
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

vi.mock('../../components/reports/MapPreview', () => ({
  default: () => <div data-testid="map-preview" />,
}));

vi.mock('../../components/reports/MapPickerDialog', () => ({
  default: ({ open, onConfirm }) =>
    open ? (
      <button
        type="button"
        onClick={() =>
          onConfirm({
            latitude: 30.741,
            longitude: 76.782,
            address: 'Sector 14 Main Road',
          })
        }
      >
        Pick Mock Pin
      </button>
    ) : null,
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <CitizenReportPage />
    </MemoryRouter>
  );
}

async function advanceToPhotosStep() {
  renderPage();
  fireEvent.change(screen.getByLabelText(/Title/i), {
    target: { value: 'Pothole on Main Street' },
  });
  fireEvent.change(screen.getByLabelText(/Description/i), {
    target: { value: 'Large pothole damaging vehicle suspensions.' },
  });
  fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));

  const locInput = await screen.findByLabelText(/Where is it/i);
  fireEvent.change(locInput, { target: { value: 'Main Street' } });
  fireEvent.click(screen.getByRole('button', { name: /Choose on map/i }));
  fireEvent.click(await screen.findByRole('button', { name: /Pick Mock Pin/i }));
  fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
  await screen.findByText(/Photo authenticity checking is experimental/i);
}

describe('CitizenReportPage Multi-Detector AI Authenticity & Flow Verification', () => {
  beforeEach(() => {
    navigateMock.mockReset();
    clearReportRecoveryDraft();
    URL.createObjectURL = vi.fn(() => 'blob:preview-url');
    URL.revokeObjectURL = vi.fn();

    vi.spyOn(reportService, 'listAllReports').mockResolvedValue({ ok: true, data: [] });
    vi.spyOn(reportService, 'createReport').mockResolvedValue({
      ok: true,
      data: { id: 'rep-live-1' },
    });
    vi.spyOn(reportService, 'uploadReportPhoto').mockResolvedValue({
      ok: true,
      data: { id: 'ev-live-1' },
    });
    vi.spyOn(reportService, 'setSharing').mockResolvedValue({ ok: true, data: {} });
    vi.spyOn(photoLocationUtil, 'readPhotoGps').mockResolvedValue(null);
    vi.spyOn(photosUtil, 'shrinkPhotoIfNeeded').mockImplementation(async (f) => f);
    vi.spyOn(photosUtil, 'checkPhoto').mockReturnValue(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('Test Case 1 (AI-Generated Image): shows analyzing spinner, then transitions to single red blocked card without accordion, and blocks upload', async () => {
    let resolveVerify;
    vi.spyOn(visionService, 'verifyPhotoAuthenticity').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveVerify = resolve;
        })
    );

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const aiPhoto = new File(['fake-ai-bytes'], 'edited_real_pothole_01.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [aiPhoto] } });

    // 1. Initial analyzing state
    expect(await screen.findByText('Analyzing')).toBeTruthy();
    expect(screen.getByText('Checking image authenticity. Please wait.')).toBeTruthy();
    // Image thumbnail, filename, size, remove button, description input are visible
    expect(screen.getByText(/edited_real_pothole_01\.jpg/i)).toBeTruthy();
    expect(screen.getByPlaceholderText('Optional: what does the photo show?')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /Remove edited_real_pothole_01\.jpg/i })[0]).toBeTruthy();

    // Verify detector cards are SUPPRESSED during analysis
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
    expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();

    // 2. Resolve with actual Sightengine DETECTED blocking response payload
    resolveVerify({
      ok: true,
      status: 200,
      data: {
        verification_id: 'v-101',
        image_sha256: 'abc123sha',
        blocking: {
          upload_blocked: true,
          reason_code: 'AI_DETECTED',
          message:
            'This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.',
          triggered_by: ['sightengine'],
          detectors: {
            sightengine: {
              detector_id: 'sightengine',
              name: 'Sightengine AI Image Detection',
              provider: 'Sightengine',
              status: 'DETECTED',
              decision: 'DETECTED',
              flagged: true,
              triggered: true,
              ai_score: 0.99,
              model: 'genai',
            },
          },
        },
        sightengine: {
          provider: 'sightengine',
          status: 'DETECTED',
          ai_score: 0.99,
          explanation: 'Sightengine detected indicators consistent with AI generation (confidence: 99.0%).',
        },
        dda: {
          status: 'INCONCLUSIVE',
          ai_score: 0.1933,
          real_score: 0.8067,
          calibrated: false,
        },
        fusion: {
          decision: 'MANUAL_REVIEW',
          badge_label: 'Manual Review Required',
        },
      },
    });

    // 3. Final state for blocked image: ONE red card with UPLOAD BLOCKED badge
    expect(await screen.findByText('AI-Generated Image Detected')).toBeTruthy();
    expect(
      screen.getByText('AI-generated image detected. This photo cannot be submitted.')
    ).toBeTruthy();
    expect(screen.getByText('UPLOAD BLOCKED')).toBeTruthy();
    expect(screen.getByText(/Flagged by: Sightengine AI Image Detection/i)).toBeTruthy();

    // Accordion / dropdown is completely REMOVED
    expect(screen.queryByText('Why was this image flagged?')).toBeNull();

    // Individual detector cards and assessment are completely SUPPRESSED
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();

    // Unified red error message is shown and Continue button is disabled
    expect(
      screen.getByText('AI-generated image detected. This photo cannot be submitted.')
    ).toBeTruthy();
    const continueBtn = screen.getByRole('button', { name: /^Continue$/i });
    expect(continueBtn.disabled).toBe(true);
    expect(screen.queryByText(/1 photo\(s\) will be uploaded\./i)).toBeNull();
  });

  it('Test Case 2 (Edited/Compressed Genuine Photo): shows analyzing, then displays ONE unified status box and allows continuing', async () => {
    let resolveVerify;
    vi.spyOn(visionService, 'verifyPhotoAuthenticity').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveVerify = resolve;
        })
    );

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const editedPhoto = new File(['screenshot-bytes'], 'screenshot_real_pothole_01.png', {
      type: 'image/png',
    });
    fireEvent.change(input, { target: { files: [editedPhoto] } });

    // Initial analyzing state: Continue is disabled while pending
    expect(await screen.findByText('Analyzing')).toBeTruthy();
    expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);

    // Resolve with actual backend response for screenshot_real_pothole_01.png
    resolveVerify({
      ok: true,
      status: 200,
      data: {
        verification_id: 'v-102',
        image_sha256: 'def456sha',
        blocking: {
          upload_blocked: false,
          reason_code: null,
          message: 'No eligible detection system identified sufficient indicators of AI generation.',
          triggered_by: [],
        },
        sightengine: {
          provider: 'sightengine',
          status: 'INCONCLUSIVE',
          ai_score: 0.68,
          explanation: 'Sightengine returned an intermediate confidence score (68.0%).',
        },
        dda: {
          status: 'INCONCLUSIVE',
          ai_score: 0.5458,
          real_score: 0.4542,
          calibrated: false,
          details: 'Uncalibrated DDA advisory scores recorded (AI=0.5458, Real=0.4542).',
        },
        provenance: {
          status: 'NOT_CONFIGURED',
        },
        fusion: {
          decision: 'MANUAL_REVIEW',
          badge_label: 'Manual Review Required',
          badge_tone: 'neutral',
          explanation: 'DDA visual authenticity analysis returned inconclusive. Manual review required.',
          manual_review_required: true,
        },
      },
    });

    // ONE unified status box is shown; 4 separate cards are NOT rendered
    expect(await screen.findByText('Manual Review Required')).toBeTruthy();
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
    expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();

    // Citizen can proceed to Review and submit report
    const continueBtn = screen.getByRole('button', { name: /^Continue$/i });
    expect(continueBtn.disabled).toBe(false);
    fireEvent.click(continueBtn);
    expect(await screen.findByText(/1 photo\(s\) will be uploaded\./i)).toBeTruthy();
  });

  it('Test Case 3 (Genuine Photo): shows analyzing, completes with ONE unified status box, and allows report submission', async () => {
    vi.spyOn(visionService, 'verifyPhotoAuthenticity').mockResolvedValueOnce({
      ok: true,
      status: 200,
      data: {
        verification_id: 'v-103',
        image_sha256: 'ghi789sha',
        blocking: {
          upload_blocked: false,
          reason_code: null,
          triggered_by: [],
        },
        sightengine: {
          provider: 'sightengine',
          status: 'NOT_DETECTED',
          ai_score: 0.001,
          explanation: 'Sightengine automated visual analysis did not identify significant AI indicators.',
        },
        dda: {
          status: 'INCONCLUSIVE',
          ai_score: 0.05,
          real_score: 0.95,
          calibrated: false,
          details: 'Photographic pattern observed. Thresholds uncalibrated.',
        },
        provenance: {
          status: 'NOT_DETECTED',
        },
        fusion: {
          decision: 'NO_AI_SIGNAL_DETECTED',
          badge_label: 'No Recognized AI Provenance Detected',
          badge_tone: 'neutral',
          explanation: 'No AI provenance detected. DDA advisory signal indicates photographic pattern.',
          manual_review_required: false,
        },
      },
    });

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const genuinePhoto = new File(['genuine-cam-bytes'], 'cam_real_pothole_01.jpg', {
      type: 'image/jpeg',
    });
    fireEvent.change(input, { target: { files: [genuinePhoto] } });

    // Displays unified status box and no 4 separate cards
    expect(await screen.findByText('No Recognized AI Provenance Detected')).toBeTruthy();
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
    expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();

    // Proceed to Step 4 and submit
    fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
    expect(await screen.findByText(/1 photo\(s\) will be uploaded\./i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Save report/i }));

    await waitFor(() => {
      expect(reportService.createReport).toHaveBeenCalledTimes(1);
      expect(reportService.uploadReportPhoto).toHaveBeenCalledWith('rep-live-1', genuinePhoto, '');
      expect(navigateMock).toHaveBeenCalledWith('/citizen/reports/rep-live-1');
    });
  });

  it('Test Case 4 (API Rate Limit): displays verification unavailable popup and allows Continue with Human Review', async () => {
    vi.spyOn(visionService, 'verifyPhotoAuthenticity').mockResolvedValueOnce({
      ok: false,
      status: 429,
      error: { code: 'RATE_LIMITED', message: 'Too many requests' },
    });

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const photo = new File(['cam-bytes'], 'pothole.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(await screen.findByText('Verification temporarily unavailable')).toBeTruthy();
    expect(screen.queryByText('CANNOT CONTINUE')).toBeNull();
    expect(screen.getByRole('button', { name: /Continue$/i }).disabled).toBe(true);

    fireEvent.click(screen.getByRole('button', { name: /Continue with Human Review/i }));
    expect(await screen.findByText('Pending Human Review')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Continue$/i }).disabled).toBe(false);
  });

  it('Test Case 5 (Verification Unavailable): displays popup with Retry Verification and Continue with Human Review', async () => {
    vi.spyOn(visionService, 'verifyPhotoAuthenticity')
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        error: { code: 'SERVICE_UNAVAILABLE', message: 'Verification service unavailable.' },
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        data: {
          verification_id: 'ver-retry-1',
          verification_timestamp: '2026-11-25T10:00:00Z',
          image_sha256: 'abc123',
          blocking: { upload_blocked: false, reason_code: null, triggered_by: [] },
          fusion: {
            decision: 'NO_AI_SIGNAL_DETECTED',
            badge_label: 'No Recognized AI Provenance Detected',
            badge_tone: 'neutral',
            explanation: 'No AI provenance detected.',
            manual_review_required: false,
          },
          provenance: { status: 'NOT_DETECTED' },
          sightengine: { status: 'NOT_DETECTED' },
          dda: { status: 'INCONCLUSIVE', calibrated: false },
        },
      });

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const photo = new File(['cam-bytes'], 'pothole.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(await screen.findByText('Verification temporarily unavailable')).toBeTruthy();
    expect(screen.queryByText('CANNOT CONTINUE')).toBeNull();
    expect(screen.getByRole('button', { name: /Continue$/i }).disabled).toBe(true);

    fireEvent.click(screen.getByRole('button', { name: /Retry Verification/i }));
    expect(await screen.findByText(/No Recognized AI Provenance Detected/i)).toBeTruthy();
    expect(visionService.verifyPhotoAuthenticity).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('button', { name: /Continue$/i }).disabled).toBe(false);
  });
});
