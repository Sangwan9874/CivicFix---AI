import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import PhotoEvidenceUploader from './PhotoEvidenceUploader';
import * as visionService from '../../services/visionService';
import * as photosUtil from '../../utils/photos';

describe('PhotoEvidenceUploader Authenticity Workflow', () => {
  let onSelectMock;

  beforeEach(() => {
    onSelectMock = vi.fn();
    // Default shrinkPhotoIfNeeded to return file as is
    vi.spyOn(photosUtil, 'shrinkPhotoIfNeeded').mockImplementation(async (f) => f);
    vi.spyOn(photosUtil, 'checkPhoto').mockReturnValue(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const createDummyFile = (name = 'sample.jpg', type = 'image/jpeg') =>
    new File(['dummy content'], name, { type });

  // ---------------------------------------------------------------------------
  // 1. Loading State
  // ---------------------------------------------------------------------------
  it('displays loading state indicator while authenticity verification is in progress', async () => {
    let resolveVerification;
    const verificationPromise = new Promise((resolve) => {
      resolveVerification = resolve;
    });
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockReturnValue(verificationPromise);

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');
    const file = createDummyFile();

    fireEvent.change(input, { target: { files: [file] } });

    // While verification is running, loading indicator should be visible
    expect(await screen.findByText(/Verifying photo authenticity\.\.\./i)).toBeTruthy();
    expect(onSelectMock).not.toHaveBeenCalled();

    // Resolve verification with safe signal
    resolveVerification({
      ok: true,
      data: { status: 'NO_AI_GENERATION_SIGNAL' },
    });

    await waitFor(() => {
      expect(screen.queryByText(/Verifying photo authenticity\.\.\./i)).toBeNull();
      expect(onSelectMock).toHaveBeenCalledTimes(1);
    });
  });

  // ---------------------------------------------------------------------------
  // 2. Suspicious Image Warning
  // ---------------------------------------------------------------------------
  it('displays warning modal with required title, message, and actions when AI generation is suspected', async () => {
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: {
        status: 'AI_GENERATION_SUSPECTED',
        scores: { ai_generated: 0.95, real: 0.05 },
      },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');
    const file = createDummyFile('ai_photo.png', 'image/png');

    fireEvent.change(input, { target: { files: [file] } });

    // Warning modal should appear
    expect(
      await screen.findByText('Potentially AI-Generated Image Detected')
    ).toBeTruthy();

    expect(
      screen.getByText(
        'CivicFix detected signals associated with AI-generated imagery. Please upload an original photograph if possible.'
      )
    ).toBeTruthy();

    expect(screen.getByRole('button', { name: /Upload Another Photo/i })).toBeTruthy();
    expect(screen.getByRole('button', { name: /Continue Anyway/i })).toBeTruthy();

    // Verification does NOT automatically call onSelect; user must decide
    expect(onSelectMock).not.toHaveBeenCalled();
  });

  // ---------------------------------------------------------------------------
  // 3. Upload Another Photo Action
  // ---------------------------------------------------------------------------
  it('allows user to dismiss warning and select another photo', async () => {
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: {
        status: 'AI_GENERATION_SUSPECTED',
      },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');
    const file = createDummyFile();

    fireEvent.change(input, { target: { files: [file] } });

    const uploadAnotherBtn = await screen.findByRole('button', {
      name: /Upload Another Photo/i,
    });

    fireEvent.click(uploadAnotherBtn);

    // Modal should close and onSelect must NOT have been called
    await waitFor(() => {
      expect(screen.queryByText('Potentially AI-Generated Image Detected')).toBeNull();
    });
    expect(onSelectMock).not.toHaveBeenCalled();
  });

  // ---------------------------------------------------------------------------
  // 4. Continue Anyway Action
  // ---------------------------------------------------------------------------
  it('allows user to continue anyway when AI generation is suspected without blocking', async () => {
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: {
        status: 'AI_GENERATION_SUSPECTED',
      },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');
    const file = createDummyFile();

    fireEvent.change(input, { target: { files: [file] } });

    const continueBtn = await screen.findByRole('button', {
      name: /Continue Anyway/i,
    });

    fireEvent.click(continueBtn);

    // Modal should close and onSelect is now called
    await waitFor(() => {
      expect(screen.queryByText('Potentially AI-Generated Image Detected')).toBeNull();
    });
    expect(onSelectMock).toHaveBeenCalledTimes(1);
    expect(onSelectMock).toHaveBeenCalledWith(file, file);
  });

  // ---------------------------------------------------------------------------
  // 5. Model Unavailable State
  // ---------------------------------------------------------------------------
  it('shows neutral message and allows manual continuation when model is unavailable or inconclusive', async () => {
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: {
        status: 'MODEL_UNAVAILABLE',
        model_available: false,
      },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');
    const file = createDummyFile();

    fireEvent.change(input, { target: { files: [file] } });

    // Neutral message should appear without accusing the user
    expect(await screen.findByText('Authenticity Check Unavailable')).toBeTruthy();
    expect(
      screen.getByText(
        'CivicFix authenticity verification service is currently unavailable. You may continue with your submission.'
      )
    ).toBeTruthy();

    const continueBtn = screen.getByRole('button', { name: /^Continue$/i });
    expect(continueBtn).toBeTruthy();

    fireEvent.click(continueBtn);

    await waitFor(() => {
      expect(screen.queryByText('Authenticity Check Unavailable')).toBeNull();
    });
    expect(onSelectMock).toHaveBeenCalledTimes(1);
  });

  // ---------------------------------------------------------------------------
  // 6. Large Photo (5 MB < size <= 15 MB) Sends Untouched Original to Check
  // ---------------------------------------------------------------------------
  it('sends untouched original file (>5 MB and <=15 MB) to authenticity check while passing shrunk prepared to onSelect', async () => {
    const hugeOriginal = new File([new Uint8Array(7 * 1024 * 1024)], 'iphone_7mb.jpg', {
      type: 'image/jpeg',
    });
    const smallPrepared = new File([new Uint8Array(900 * 1024)], 'iphone_7mb.jpg', {
      type: 'image/jpeg',
    });

    vi.spyOn(photosUtil, 'shrinkPhotoIfNeeded').mockResolvedValue(smallPrepared);
    const authSpy = vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: { status: 'NO_AI_GENERATION_SIGNAL' },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');

    fireEvent.change(input, { target: { files: [hugeOriginal] } });

    await waitFor(() => {
      expect(onSelectMock).toHaveBeenCalledTimes(1);
    });
    expect(authSpy).toHaveBeenCalledWith(hugeOriginal);
    expect(onSelectMock).toHaveBeenCalledWith(smallPrepared, hugeOriginal);
  });

  // ---------------------------------------------------------------------------
  // 7. Derivative Fallback & Explicit Disclosure for >15 MB Uploads
  // ---------------------------------------------------------------------------
  it('uses shrunk derivative with explicit notice when original exceeds 15 MB authenticity limit', async () => {
    const giantOriginal = new File([new Uint8Array(18 * 1024 * 1024)], 'raw_18mb.jpg', {
      type: 'image/jpeg',
    });
    const smallPrepared = new File([new Uint8Array(1.2 * 1024 * 1024)], 'raw_18mb.jpg', {
      type: 'image/jpeg',
    });

    vi.spyOn(photosUtil, 'shrinkPhotoIfNeeded').mockResolvedValue(smallPrepared);
    const authSpy = vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: true,
      data: { status: 'NO_AI_GENERATION_SIGNAL' },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');

    fireEvent.change(input, { target: { files: [giantOriginal] } });

    await waitFor(() => {
      expect(onSelectMock).toHaveBeenCalledTimes(1);
    });
    expect(authSpy).toHaveBeenCalledWith(smallPrepared);
    expect(screen.getByText(/verification ran on a resized JPEG copy/i)).toBeTruthy();
  });

  // ---------------------------------------------------------------------------
  // 8. Client Validation Errors (413/415) Not Misclassified as Model Unavailable
  // ---------------------------------------------------------------------------
  it('shows validation error directly on HTTP 415/413 instead of Model Unavailable modal', async () => {
    vi.spyOn(visionService, 'checkPhotoAuthenticity').mockResolvedValue({
      ok: false,
      status: 415,
      error: { code: 'UNSUPPORTED_FILE_TYPE', message: 'The file must be a JPEG, PNG, WebP, or HEIC/HEIF image.' },
    });

    const { container } = render(<PhotoEvidenceUploader onSelect={onSelectMock} />);
    const input = container.querySelector('input[type="file"]');

    fireEvent.change(input, { target: { files: [createDummyFile('bad.gif', 'image/gif')] } });

    expect(
      await screen.findByText(/The file must be a JPEG, PNG, WebP, or HEIC\/HEIF image\./i)
    ).toBeTruthy();
    expect(screen.queryByText('Authenticity Check Unavailable')).toBeNull();
    expect(onSelectMock).not.toHaveBeenCalled();
  });

  // ---------------------------------------------------------------------------
  // 9. Deferred Authenticity Mode Passes Original & Prepared Directly to Parent
  // ---------------------------------------------------------------------------
  it('calls onSelect immediately with prepared and original files when deferAuthenticityCheck is true', async () => {
    const authSpy = vi.spyOn(visionService, 'checkPhotoAuthenticity');
    const { container } = render(
      <PhotoEvidenceUploader onSelect={onSelectMock} deferAuthenticityCheck />
    );
    const input = container.querySelector('input[type="file"]');
    const file = createDummyFile('citizen.jpg', 'image/jpeg');

    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => {
      expect(onSelectMock).toHaveBeenCalledTimes(1);
    });
    expect(onSelectMock).toHaveBeenCalledWith(file, file, { usedDerivativeNote: null });
    expect(authSpy).not.toHaveBeenCalled();
  });
});

