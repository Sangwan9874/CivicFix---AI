import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import CitizenReportPage from './CitizenReportPage';
import ReportPhotos from '../../components/reports/ReportPhotos';
import * as reportService from '../../services/reportService';
import * as visionService from '../../services/visionService';
import * as photosUtil from '../../utils/photos';
import * as photoLocationUtil from '../../utils/photoLocation';
import {
  clearReportRecoveryDraft,
  loadReportRecoveryDraft,
  saveReportRecoveryDraft,
} from '../../utils/authenticity';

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
    target: { value: 'Broken storm drain near school' },
  });
  fireEvent.change(screen.getByLabelText(/Description/i), {
    target: { value: 'Water overflowing across the crosswalk since morning.' },
  });
  fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));

  const locInput = await screen.findByLabelText(/Where is it/i);
  fireEvent.change(locInput, { target: { value: 'Sector 14 Main Road' } });
  fireEvent.click(screen.getByRole('button', { name: /Choose on map/i }));
  fireEvent.click(await screen.findByRole('button', { name: /Pick Mock Pin/i }));
  fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
  await screen.findByText(/Photo authenticity checking is experimental/i);
}

describe('CitizenReportPage Part 5 Pre-Submission Authenticity Workflow', () => {
  beforeEach(() => {
    navigateMock.mockReset();
    clearReportRecoveryDraft();
    URL.createObjectURL = vi.fn(() => 'blob:preview-url');
    URL.revokeObjectURL = vi.fn();

    vi.spyOn(reportService, 'listAllReports').mockResolvedValue({ ok: true, data: [] });
    vi.spyOn(reportService, 'createReport').mockResolvedValue({
      ok: true,
      data: { id: 'rep-123' },
    });
    vi.spyOn(reportService, 'uploadReportPhoto').mockResolvedValue({
      ok: true,
      data: { id: 'ev-1' },
    });
    vi.spyOn(reportService, 'setSharing').mockResolvedValue({ ok: true, data: {} });
    vi.spyOn(photoLocationUtil, 'readPhotoGps').mockResolvedValue(null);
    vi.spyOn(photosUtil, 'shrinkPhotoIfNeeded').mockImplementation(async (f) => f);
    vi.spyOn(photosUtil, 'checkPhoto').mockReturnValue(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('runs authenticity check before report creation and allows INCONCLUSIVE submission', async () => {
    let resolveAuth;
    const authSpy = vi.spyOn(visionService, 'checkPhotoAuthenticity').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveAuth = resolve;
        })
    );

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const photo = new File(['cam-bytes'], 'pothole.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(await screen.findByText('Analyzing')).toBeTruthy();
    expect(screen.getByText(/Checking image authenticity\. Please wait\./i)).toBeTruthy();
    // Detector cards must NOT be rendered during analysis
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
    expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();
    expect(authSpy).toHaveBeenCalledTimes(1);
    expect(reportService.createReport).not.toHaveBeenCalled();

    // Resolving with uncalibrated INCONCLUSIVE must unlock review & final submission
    resolveAuth({
      ok: true,
      status: 200,
      data: {
        status: 'INCONCLUSIVE',
        classification: 'INCONCLUSIVE',
        model_available: true,
        calibrated: false,
        scores: { ai_generated: 0.31, real: 0.69 },
      },
    });

    // Unflagged image transitions to ONE unified status box (no 4 separate cards)
    expect(await screen.findByText('Inconclusive — authenticity not yet verified')).toBeTruthy();
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
    expect(reportService.createReport).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
    expect(await screen.findByText(/1 photo\(s\) will be uploaded\./i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Save report/i }));

    await waitFor(() => {
      expect(reportService.createReport).toHaveBeenCalledTimes(1);
      expect(reportService.uploadReportPhoto).toHaveBeenCalledWith('rep-123', photo, '');
      expect(navigateMock).toHaveBeenCalledWith('/citizen/reports/rep-123');
    });
  });

  it('blocks continuation when MODEL_UNAVAILABLE or HTTP 429 errors occur, and recovers on Retry', async () => {
    let resolveRetry;
    const authSpy = vi
      .spyOn(visionService, 'checkPhotoAuthenticity')
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        data: {
          status: 'MODEL_UNAVAILABLE',
          classification: 'MODEL_UNAVAILABLE',
          model_available: false,
        },
      })
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveRetry = resolve;
          })
      );

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const photo = new File(['photo'], 'drain.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(await screen.findByText('Verification Unavailable')).toBeTruthy();
    expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);

    // Retry while in flight should prevent duplicate concurrent requests
    const retryBtn = screen.getByRole('button', { name: /^Retry$/i });
    fireEvent.click(retryBtn);
    expect(await screen.findByText('Analyzing')).toBeTruthy();
    expect(authSpy).toHaveBeenCalledTimes(2);

    resolveRetry({
      ok: false,
      status: 429,
      error: { code: 'RATE_LIMITED', message: 'Too many requests right now.' },
    });

    expect(await screen.findByText('API Limit Reached')).toBeTruthy();
    expect(
      screen.getByText('API limit reached. Your image cannot be verified and you cannot continue.')
    ).toBeTruthy();
    expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);
  });

  it('keeps independent per-photo results and cleans up analysis state when removing a photo', async () => {
    let resolveSecond;
    vi.spyOn(visionService, 'checkPhotoAuthenticity')
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        data: { status: 'INCONCLUSIVE', classification: 'INCONCLUSIVE', calibrated: false },
      })
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveSecond = resolve;
          })
      );

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const first = new File(['111'], 'first.jpg', { type: 'image/jpeg' });
    const second = new File(['222'], 'second.jpg', { type: 'image/jpeg' });

    fireEvent.change(input, { target: { files: [first] } });
    expect(await screen.findByText('Inconclusive — authenticity not yet verified')).toBeTruthy();

    // Adding a second photo must preserve first photo's settled status
    fireEvent.change(input, { target: { files: [second] } });
    expect(await screen.findByText('Analyzing')).toBeTruthy();
    expect(screen.getByText('Inconclusive — authenticity not yet verified')).toBeTruthy();

    // Remove second photo mid-flight and resolve late response cleanly
    const removeButtons = screen.getAllByRole('button', { name: /Remove second\.jpg/i });
    fireEvent.click(removeButtons[0]);
    expect(screen.queryByText('second.jpg')).toBeNull();
    expect(screen.queryByText('Analyzing')).toBeNull();

    resolveSecond({
      ok: true,
      status: 200,
      data: { status: 'MODEL_UNAVAILABLE', model_available: false },
    });

    await waitFor(() => {
      expect(screen.queryByText('Verification Unavailable')).toBeNull();
      expect(screen.getByText('Inconclusive — authenticity not yet verified')).toBeTruthy();
    });
  });

  it('sends untouched original bytes (and HEIC originals) to vision API while uploading prepared JPEG derivative', async () => {
    const heicOriginal = new File([new Uint8Array(6 * 1024 * 1024)], 'IMG_001.HEIC', {
      type: 'image/heic',
    });
    const convertedJpeg = new File([new Uint8Array(800 * 1024)], 'IMG_001.jpg', {
      type: 'image/jpeg',
    });

    vi.spyOn(photosUtil, 'shrinkPhotoIfNeeded').mockResolvedValueOnce(convertedJpeg);
    const authSpy = vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValueOnce({
      ok: true,
      status: 200,
      data: { status: 'INCONCLUSIVE', classification: 'INCONCLUSIVE', calibrated: false },
    });

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    fireEvent.change(input, { target: { files: [heicOriginal] } });

    expect(await screen.findByText('Inconclusive — authenticity not yet verified')).toBeTruthy();
    // Vision API received untouched original HEIC bytes
    expect(authSpy.mock.calls[0][0]).toBe(heicOriginal);

    // Navigating Step 3 -> Step 4 -> Step 3 -> Step 4 preserves state without duplicate API call
    fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
    await screen.findByText(/1 photo\(s\) will be uploaded\./i);
    fireEvent.click(screen.getByRole('button', { name: /Back/i }));
    fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
    expect(authSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Save report/i }));
    await waitFor(() => {
      expect(reportService.uploadReportPhoto).toHaveBeenCalledWith('rep-123', convertedJpeg, '');
    });
  });

  it('keeps official worker repair-photo workflow untouched in ReportPhotos', async () => {
    const onUploadRepairPhoto = vi.fn().mockResolvedValue({ ok: true, data: { id: 'rep-ev' } });
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: { status: 'NO_AI_GENERATION_SIGNAL' },
    });

    const { container } = render(
      <ReportPhotos
        evidence={[]}
        loadFile={vi.fn()}
        canAddReportPhoto={false}
        canAddRepairPhoto
        onUploadReportPhoto={vi.fn()}
        onUploadRepairPhoto={onUploadRepairPhoto}
      />
    );

    const repairInput = container.querySelector('#repair-photo');
    expect(repairInput).toBeTruthy();
    expect(repairInput.getAttribute('accept')).not.toContain('heic');

    const repairFile = new File(['repair-jpg'], 'after_repair.jpg', { type: 'image/jpeg' });
    fireEvent.change(repairInput, { target: { files: [repairFile] } });

    const uploadBtn = await screen.findByRole('button', { name: /Upload photo/i });
    fireEvent.click(uploadBtn);

    await waitFor(() => {
      expect(onUploadRepairPhoto).toHaveBeenCalledWith(repairFile, '');
    });
  });

  it('disables Continue while authenticity check is pending and enables it once verified', async () => {
    let capturedSignal;
    let resolveLateAuth;
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockImplementation((_file, opts = {}) => {
      capturedSignal = opts.signal;
      return new Promise((resolve) => {
        resolveLateAuth = resolve;
      });
    });

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const photo = new File(['slow-cam'], 'slow_pothole.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(await screen.findByText('Analyzing')).toBeTruthy();
    expect(capturedSignal?.aborted).toBe(false);
    expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);

    // Once verification completes, Continue becomes enabled and report can be saved
    resolveLateAuth({
      ok: true,
      status: 200,
      data: { status: 'INCONCLUSIVE', calibrated: false },
    });
    expect(await screen.findByText('Inconclusive — authenticity not yet verified')).toBeTruthy();
    expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Save report/i }));

    await waitFor(() => {
      expect(reportService.createReport).toHaveBeenCalledTimes(1);
      expect(reportService.uploadReportPhoto).toHaveBeenCalledWith('rep-123', photo, '');
      expect(loadReportRecoveryDraft()).toBeNull();
      expect(navigateMock).toHaveBeenCalledWith('/citizen/reports/rep-123');
    });
  });

  it('recovers non-sensitive draft text after 401 expiry without storing GPS/bytes and prevents duplicate report creation', async () => {
    saveReportRecoveryDraft({
      title: 'Recovered clogged storm drain',
      description: 'Water pooling outside Gate 2 after rain.',
      category: 'drainage',
      sharing: { shared: true, showName: false },
      photoReminders: [{ name: 'drain_original.heic', size: 4200000, description: '', authenticityLabel: 'Analyzing' }],
      createdReportId: null,
    });

    const savedDraft = loadReportRecoveryDraft();
    expect(savedDraft).not.toHaveProperty('latitude');
    expect(savedDraft).not.toHaveProperty('longitude');
    expect(savedDraft).not.toHaveProperty('location_text');

    renderPage();
    expect(await screen.findByText(/Recovered draft from your interrupted session/i)).toBeTruthy();
    expect(screen.getByText(/drain_original\.heic/i)).toBeTruthy();
    expect(screen.getByLabelText(/Title/i).value).toBe('Recovered clogged storm drain');
    expect(screen.getByLabelText(/Description/i).value).toBe(
      'Water pooling outside Gate 2 after rain.'
    );

    fireEvent.click(screen.getByRole('button', { name: /Discard draft/i }));
    expect(screen.queryByText(/Recovered draft from your interrupted session/i)).toBeNull();
    expect(screen.getByLabelText(/Title/i).value).toBe('');

    // Simulate recovery when createReport already succeeded right before mid-upload 401
    saveReportRecoveryDraft({
      title: 'Already saved report',
      description: 'Saved before expiry.',
      createdReportId: 'rep-saved-999',
    });
    renderPage();
    expect(
      await screen.findByText(/Your complaint report was already saved before your session expired\./i)
    ).toBeTruthy();
    const openLink = screen.getByRole('link', { name: /Open saved report/i });
    expect(openLink.getAttribute('href')).toBe('/citizen/reports/rep-saved-999');
  });

  it('prevents proceeding to Step 4 when a photo is blocked by AI image detection policy and prompts removal', async () => {
    let resolveAuth;
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveAuth = resolve;
        })
    );

    await advanceToPhotosStep();
    const input = document.getElementById('report-photo-picker');
    const photo = new File(['fake-ai-bytes'], 'midjourney_pothole.jpg', { type: 'image/jpeg' });
    fireEvent.change(input, { target: { files: [photo] } });

    expect(await screen.findByText('Analyzing')).toBeTruthy();

    // Resolving with Sightengine DETECTED / upload_blocked
    resolveAuth({
      ok: true,
      status: 200,
      data: {
        blocking: {
          upload_blocked: true,
          reason_code: 'AI_DETECTED',
          message:
            'This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.',
          triggered_by: ['sightengine'],
          detectors: {
            sightengine: {
              status: 'DETECTED',
              ai_score: 0.99,
              model: 'genai',
              triggered: true,
            },
          },
        },
        sightengine: {
          status: 'DETECTED',
          ai_score: 0.99,
          explanation: 'Sightengine detected synthetic indicators.',
        },
        fusion: {
          decision: 'MANUAL_REVIEW',
          badge_label: 'Manual Review Required',
        },
      },
    });

    // Verify ONLY the ONE red "AI-Generated Image Detected" card is displayed
    expect(await screen.findByText('AI-Generated Image Detected')).toBeTruthy();
    expect(
      screen.getByText('AI-generated image detected. This photo cannot be submitted.')
    ).toBeTruthy();
    expect(screen.getByText('UPLOAD BLOCKED')).toBeTruthy();
    expect(screen.getByText(/Flagged by: Sightengine AI Image Detection/i)).toBeTruthy();
    expect(screen.queryByText('Why was this image flagged?')).toBeNull();

    // Verify completely removed: separate detector cards, assessment, review badges, duplicate banner
    expect(screen.queryByText(/Upload blocked — please remove this photo/i)).toBeNull();
    expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
    expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
    expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
    expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
    expect(screen.queryByText(/Human Review Required/i)).toBeNull();
    expect(screen.queryByText(/Manual Review Required/i)).toBeNull();

    // Continue button must be disabled when blocked
    expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);
    expect(screen.queryByText(/photo\(s\) will be uploaded\./i)).toBeNull();

    // Removing the blocked photo removes the error
    const removeBtn = screen.getAllByRole('button', { name: /Remove midjourney_pothole\.jpg/i })[0];
    fireEvent.click(removeBtn);

    expect(screen.queryByText('midjourney_pothole.jpg')).toBeNull();
  });

  // ---------------------------------------------------------------------------
  // 10 Requirements Test Suite: Clean Asynchronous Upload-Analysis UI Lifecycle
  // ---------------------------------------------------------------------------
  describe('Clean Asynchronous Upload-Analysis UI Lifecycle', () => {
    it('1 & 2 & 3: newly selected image shows analyzing state, suppresses detector cards, and avoids duplicate requests', async () => {
      let resolveAuth;
      const authSpy = vi.spyOn(visionService, 'checkPhotoAuthenticity').mockImplementation(
        () =>
          new Promise((resolve) => {
            resolveAuth = resolve;
          })
      );

      await advanceToPhotosStep();
      const input = document.getElementById('report-photo-picker');
      const photo = new File(['road-bytes'], 'road_damage.jpg', { type: 'image/jpeg' });
      fireEvent.change(input, { target: { files: [photo] } });

      // 1. Shows analyzing state with clean loading indicator
      expect(await screen.findByText('Analyzing')).toBeTruthy();
      expect(screen.getByText(/Checking image authenticity\. Please wait\./i)).toBeTruthy();

      // Thumbnail, filename, size, remove button, and description input are present
      expect(screen.getByText(/road_damage\.jpg/i)).toBeTruthy();
      expect(screen.getByPlaceholderText('Optional: what does the photo show?')).toBeTruthy();
      expect(screen.getAllByRole('button', { name: /Remove road_damage\.jpg/i })[0]).toBeTruthy();

      // 2. Detector cards are NOT shown during analysis
      expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
      expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
      expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
      expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
      expect(screen.queryByText(/Human Review Required/i)).toBeNull();
      expect(screen.queryByText(/Manual Review Required/i)).toBeNull();
      expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();

      // 3. No duplicate analysis request is triggered
      expect(authSpy).toHaveBeenCalledTimes(1);

      // Clean up
      resolveAuth({ ok: true, data: { fusion: { decision: 'NO_AI_SIGNAL_DETECTED' } } });
      expect(await screen.findByText('No Recognized AI Provenance Detected')).toBeTruthy();
    });

    it('4 & 5 & 6: AI-detected image transitions to simplified red blocking card without dropdown or detector cards', async () => {
      vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValueOnce({
        ok: true,
        status: 200,
        data: {
          blocking: {
            upload_blocked: true,
            reason_code: 'AI_DETECTED',
            message:
              'This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.',
            triggered_by: ['openai_provenance'],
            detectors: {
              openai_provenance: {
                status: 'DETECTED',
                triggered: true,
              },
            },
          },
          provenance: {
            status: 'DETECTED',
            issuer: 'OpenAI OpCo, LLC',
          },
          fusion: {
            decision: 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT',
            badge_label: 'AI Provenance Detected',
          },
        },
      });

      await advanceToPhotosStep();
      const input = document.getElementById('report-photo-picker');
      const photo = new File(['dalle-bytes'], 'synthetic_street.png', { type: 'image/png' });
      fireEvent.change(input, { target: { files: [photo] } });

      // 4. Transitions to single red blocking card
      expect(await screen.findByText('AI-Generated Image Detected')).toBeTruthy();
      expect(
        screen.getByText('AI-generated image detected. This photo cannot be submitted.')
      ).toBeTruthy();
      expect(screen.getByText('UPLOAD BLOCKED')).toBeTruthy();
      expect(screen.getByText(/Flagged by: OpenAI Content Provenance/i)).toBeTruthy();

      // Preserves thumbnail, filename, size, remove button, description input
      expect(screen.getByText(/synthetic_street\.png/i)).toBeTruthy();
      expect(screen.getByPlaceholderText('Optional: what does the photo show?')).toBeTruthy();
      expect(screen.getAllByRole('button', { name: /Remove synthetic_street\.png/i })[0]).toBeTruthy();

      // 5. The dropdown is completely removed
      expect(screen.queryByText('Why was this image flagged?')).toBeNull();

      // 6. No DDA, OpenAI, Sightengine or Overall Assessment cards appear in the upload item
      expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
      expect(screen.queryByText('OpenAI Image Provenance Verification')).toBeNull();
      expect(screen.queryByText('Sightengine AI Image Detection')).toBeNull();
      expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
      expect(screen.queryByText(/Human Review Required/i)).toBeNull();
      expect(screen.queryByText(/Manual Review Required/i)).toBeNull();
    });

    it('7: non-flagged images transition to normal ready state with authenticity assessment cards', async () => {
      vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValueOnce({
        ok: true,
        status: 200,
        data: {
          status: 'NO_AI_SIGNAL_DETECTED',
          scores: { ai_generated: 0.05, real: 0.95 },
          fusion: { decision: 'NO_AI_SIGNAL_DETECTED', badge_label: 'No AI Signal' },
        },
      });

      await advanceToPhotosStep();
      const input = document.getElementById('report-photo-picker');
      const photo = new File(['camera-bytes'], 'real_curb.jpg', { type: 'image/jpeg' });
      fireEvent.change(input, { target: { files: [photo] } });

      // 7. Transitions to Ready state with authenticity assessment cards
      expect(await screen.findByText('No Recognized AI Provenance Detected')).toBeTruthy();

      // Keeps normal preview and description field
      expect(screen.getByText(/real_curb\.jpg/i)).toBeTruthy();
      expect(screen.getByPlaceholderText('Optional: what does the photo show?')).toBeTruthy();

      // Unified status box is rendered; 4 separate cards are NOT rendered
      expect(screen.queryByText('DDA Visual Authenticity Analysis')).toBeNull();
      expect(screen.queryByText('Overall CivicFix Assessment')).toBeNull();
      expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();

      // Proceeding to Step 4 is allowed
      fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
      expect(await screen.findByText(/1 photo\(s\) will be uploaded\./i)).toBeTruthy();
    });

    it('8: retry works after an analysis error', async () => {
      const authSpy = vi
        .spyOn(visionService, 'checkPhotoAuthenticity')
        .mockResolvedValueOnce({
          ok: false,
          status: 503,
          error: { code: 'SERVICE_UNAVAILABLE', message: 'Visual service is temporarily down.' },
        })
        .mockResolvedValueOnce({
          ok: true,
          status: 200,
          data: { fusion: { decision: 'NO_AI_SIGNAL_DETECTED' } },
        });

      await advanceToPhotosStep();
      const input = document.getElementById('report-photo-picker');
      const photo = new File(['bytes'], 'failed_then_retry.jpg', { type: 'image/jpeg' });
      fireEvent.change(input, { target: { files: [photo] } });

      // Shows unified error message and Retry button; Continue is disabled
      expect(await screen.findByText('Verification Unavailable')).toBeTruthy();
      expect(screen.getByText(/Visual service is temporarily down\./i)).toBeTruthy();
      expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);
      const retryBtn = screen.getByRole('button', { name: /^Retry$/i });

      // Trigger retry
      fireEvent.click(retryBtn);
      expect(authSpy).toHaveBeenCalledTimes(2);

      // Successfully recovers to unified ready state and enables Continue
      expect(await screen.findByText('No Recognized AI Provenance Detected')).toBeTruthy();
      expect(screen.queryByText('Verification Unavailable')).toBeNull();
      expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(false);
    });

    it('9: removing an image works during and after analysis', async () => {
      let resolveAuth;
      vi.spyOn(visionService, 'checkPhotoAuthenticity').mockImplementation(
        () =>
          new Promise((resolve) => {
            resolveAuth = resolve;
          })
      );

      await advanceToPhotosStep();
      const input = document.getElementById('report-photo-picker');
      const photo = new File(['temp-bytes'], 'cancel_me.jpg', { type: 'image/jpeg' });
      fireEvent.change(input, { target: { files: [photo] } });

      expect(await screen.findByText('Analyzing')).toBeTruthy();

      // Remove during analysis
      const removeBtn = screen.getAllByRole('button', { name: /Remove cancel_me\.jpg/i })[0];
      fireEvent.click(removeBtn);

      expect(screen.queryByText('cancel_me.jpg')).toBeNull();
      expect(screen.queryByText('Analyzing')).toBeNull();

      // Late resolution does not resurrect the removed image
      resolveAuth({ ok: true, data: { status: 'NO_AI_SIGNAL_DETECTED' } });
      await new Promise((r) => setTimeout(r, 20));
      expect(screen.queryByText('cancel_me.jpg')).toBeNull();
    });

    it('10: multi-image upload works with independent states per image', async () => {
      let resolveFirst;
      let resolveSecond;
      vi.spyOn(visionService, 'checkPhotoAuthenticity')
        .mockImplementationOnce(
          () =>
            new Promise((resolve) => {
              resolveFirst = resolve;
            })
        )
        .mockImplementationOnce(
          () =>
            new Promise((resolve) => {
              resolveSecond = resolve;
            })
        );

      await advanceToPhotosStep();
      const input = document.getElementById('report-photo-picker');
      const photo1 = new File(['bytes1'], 'photo_one.jpg', { type: 'image/jpeg' });
      const photo2 = new File(['bytes2'], 'photo_two.jpg', { type: 'image/jpeg' });

      // Add photo 1
      fireEvent.change(input, { target: { files: [photo1] } });
      expect(await screen.findByText('photo_one.jpg')).toBeTruthy();

      // Add photo 2
      fireEvent.change(input, { target: { files: [photo2] } });
      expect(await screen.findByText('photo_two.jpg')).toBeTruthy();

      // Resolve photo 1 as unflagged
      resolveFirst({ ok: true, data: { fusion: { decision: 'NO_AI_SIGNAL_DETECTED' } } });
      expect(await screen.findByText('No Recognized AI Provenance Detected')).toBeTruthy();

      // Photo 2 is still analyzing independently -> Continue is disabled
      expect(screen.getByText('photo_two.jpg')).toBeTruthy();
      expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);

      // Resolve photo 2 as AI-detected / blocked
      resolveSecond({
        ok: true,
        data: {
          blocking: {
            upload_blocked: true,
            reason_code: 'AI_DETECTED',
            message: 'AI-generated image detected. This photo cannot be submitted.',
            triggered_by: ['sightengine'],
          },
        },
      });

      // Photo 1 has unified status, photo 2 has red blocked card, Continue remains disabled
      expect(await screen.findByText('AI-Generated Image Detected')).toBeTruthy();
      expect(screen.getByText('UPLOAD BLOCKED')).toBeTruthy();
      expect(screen.getByText('No Recognized AI Provenance Detected')).toBeTruthy();
      expect(screen.queryByText('Why was this image flagged?')).toBeNull();
      expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(true);

      // Removing photo 2 leaves photo 1 and enables Continue
      const removePhoto2 = screen.getAllByRole('button', { name: /Remove photo_two\.jpg/i })[0];
      fireEvent.click(removePhoto2);

      expect(screen.queryByText('photo_two.jpg')).toBeNull();
      expect(screen.getByRole('button', { name: /^Continue$/i }).disabled).toBe(false);
      expect(screen.queryByText('AI-Generated Image Detected')).toBeNull();

      // Now continuing succeeds
      fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
      expect(await screen.findByText(/1 photo\(s\) will be uploaded\./i)).toBeTruthy();
    });
  });

  // ---------------------------------------------------------------------------
  // Step 1 "Describe" Screen — Category Field Removal Tests
  // ---------------------------------------------------------------------------
  describe('Step 1 "Describe" Screen — Category Field Removal', () => {
    it('displays only Title and Description inputs in Step 1, with no category label, dropdown, or icon', () => {
      renderPage();

      // Title and Description inputs are present
      expect(screen.getByLabelText(/Title/i)).toBeTruthy();
      expect(screen.getByLabelText(/Description/i)).toBeTruthy();

      // Category label, dropdown, and helper options are completely removed
      expect(screen.queryByLabelText(/Category/i)).toBeNull();
      expect(screen.queryByText(/Category \(optional\)/i)).toBeNull();
      expect(screen.queryByRole('combobox', { name: /Category/i })).toBeNull();
      expect(document.getElementById('report-category')).toBeNull();
      expect(screen.queryByText(/Not sure \(the AI can suggest one later\)/i)).toBeNull();

      // Action buttons / links are present
      expect(screen.getByRole('link', { name: /Cancel/i })).toBeTruthy();
      expect(screen.getByRole('button', { name: /^Continue$/i })).toBeTruthy();
    });

    it('validates Title and Description and allows continuing with no category selected', async () => {
      renderPage();

      // Clicking Continue with empty inputs triggers validation errors
      fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
      expect(await screen.findByText('Please enter a title.')).toBeTruthy();
      expect(screen.getByText('Please describe the problem.')).toBeTruthy();

      // Fill in valid title and description (without any category)
      fireEvent.change(screen.getByLabelText(/Title/i), {
        target: { value: 'Broken sidewalk tile' },
      });
      fireEvent.change(screen.getByLabelText(/Description/i), {
        target: { value: 'Tripping hazard near the community library entrance.' },
      });

      // Continue succeeds to Step 2 (Location)
      fireEvent.click(screen.getByRole('button', { name: /^Continue$/i }));
      expect(await screen.findByLabelText(/Where is it/i)).toBeTruthy();
    });
  });
});
