import React, { useState, useRef } from 'react';
import { Capacitor } from '@capacitor/core';
import { Camera as CapCamera, CameraResultType, CameraSource } from '@capacitor/camera';
import { AlertCircle, AlertTriangle, Camera, ImagePlus, Info, Loader2 } from 'lucide-react';
import {
  MAX_AUTHENTICITY_BYTES,
  checkPhoto,
  formatFileSize,
  shrinkPhotoIfNeeded,
} from '../../utils/photos';
import {
  AUTHENTICITY_DISCLAIMER,
  AUTHENTICITY_UI_STATE,
  mapAuthenticityOutcome,
  selectAuthenticityFile,
} from '../../utils/authenticity';
import { checkPhotoAuthenticity, convertHeicForUpload } from '../../services/visionService';
import { errorText } from '../../services/apiClient';
import AuthenticityVerificationCard from '../authenticity/AuthenticityVerificationCard';

// Phones and tablets: a coarse (finger) pointer.
const isTouchDevice = () => typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches;

const FORMAT_TO_MIME = {
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  png: 'image/png',
  webp: 'image/webp',
  heic: 'image/heic',
  heif: 'image/heif',
};

function isCameraCancelledError(err) {
  const msg = String(err?.message || err || '').toLowerCase();
  return msg.includes('cancel') || msg.includes('didcancel');
}

function isPermissionError(err) {
  const msg = String(err?.message || err || '').toLowerCase();
  return msg.includes('denied') || msg.includes('permission') || msg.includes('authorized');
}

async function nativePhotoToFile(photo, index = 0) {
  const rawUri = photo?.webPath || (photo?.path ? Capacitor.convertFileSrc(photo.path) : null);
  if (!rawUri) {
    throw new Error('Could not read the selected image from the device.');
  }
  const response = await fetch(rawUri);
  if (!response.ok) {
    throw new Error('Could not load the selected image data.');
  }
  const blob = await response.blob();
  if (!blob || blob.size === 0) {
    throw new Error('The selected image file is empty.');
  }
  const format = String(photo?.format || '').toLowerCase();
  const mime = FORMAT_TO_MIME[format] || (blob.type && blob.type.startsWith('image/') ? blob.type : 'image/jpeg');
  const ext = format || mime.split('/')[1] || 'jpg';
  return new File([blob], `civicfix-photo-${Date.now()}-${index}.${ext}`, {
    type: mime,
    lastModified: Date.now(),
  });
}

/**
 * PhotoEvidenceUploader
 * Pick a photo by drag-and-drop or the file chooser, or (on phones) take one
 * with the camera. Prepares photos (HEIC support, >5 MB shrinking) while
 * preserving untouched original bytes for DDA authenticity verification.
 *
 * Props:
 *   onSelect(prepared, original, meta?) called with prepared & untouched original File
 *   deferAuthenticityCheck  when true, skips standalone verification modal and lets
 *                           the parent workflow track per-photo checks cleanly
 *   multiple, maxFiles      allow multi-file selection when parent handles per-photo state
 *   disabled, label, helperText, id, allowHeic
 */
export default function PhotoEvidenceUploader({
  onSelect,
  deferAuthenticityCheck = false,
  multiple = false,
  maxFiles = 5,
  disabled = false,
  allowHeic = true,
  id = 'photo-evidence-uploader',
  label = 'Add a photo',
  helperText,
}) {
  const [isDragging, setIsDragging] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [modalState, setModalState] = useState(null);
  const [error, setError] = useState(null);
  const [derivativeNotice, setDerivativeNotice] = useState(null);
  const fileInputRef = useRef(null);
  const cameraInputRef = useRef(null);
  const inProgressRef = useRef(false);
  const isNativeApp = Capacitor.isNativePlatform();
  const [showCamera] = useState(() => isTouchDevice() || Capacitor.isNativePlatform());
  const busy = disabled || preparing || verifying;
  const authLimitMb = Math.round(MAX_AUTHENTICITY_BYTES / (1024 * 1024));
  const resolvedHelperText =
    helperText ??
    (allowHeic
      ? `JPEG, PNG, WebP or HEIC/HEIF. Original photos up to ${authLimitMb} MB are verified directly; photos over 5 MB are resized for report storage. Location data (GPS) is removed when saved.`
      : 'JPEG, PNG or WebP. Large photos are shrunk to fit the 5 MB limit. Location data (GPS) is removed when the photo is saved.');

  const prepareSingleFile = async (file) => {
    const prepared = await shrinkPhotoIfNeeded(file, {
      allowHeic,
      convertHeicRemote: convertHeicForUpload,
    });
    const problem = checkPhoto(prepared);
    if (problem) {
      throw new Error(problem);
    }

    const { fileForCheck, usedDerivativeNote } = selectAuthenticityFile(file, prepared);
    if (fileForCheck.size > MAX_AUTHENTICITY_BYTES) {
      throw new Error(
        `This photo is ${formatFileSize(fileForCheck.size)}. The authenticity check limit is ${authLimitMb} MB.`
      );
    }
    return { prepared, fileForCheck, usedDerivativeNote };
  };

  const processStandaloneFile = async (file) => {
    if (inProgressRef.current) return;
    inProgressRef.current = true;
    setError(null);
    setDerivativeNotice(null);
    setPreparing(true);

    let preparedResult;
    try {
      preparedResult = await prepareSingleFile(file);
    } catch (err) {
      inProgressRef.current = false;
      setPreparing(false);
      setError(err?.message || 'Could not read this photo. Please choose a valid image.');
      return;
    }
    setPreparing(false);

    const { prepared, fileForCheck, usedDerivativeNote } = preparedResult;

    setVerifying(true);
    let authResult;
    try {
      authResult = await checkPhotoAuthenticity(fileForCheck);
    } catch {
      authResult = { ok: false, status: 0 };
    }
    setVerifying(false);
    inProgressRef.current = false;

    // Check Multi-Detector Blocking Policy first
    const blockingData = authResult?.data?.blocking || authResult?.error?.details?.[0] || null;
    const isAiDetectedBlocked =
      authResult?.error?.code === 'AI_DETECTED' ||
      Boolean(blockingData?.upload_blocked) ||
      authResult?.data?.sightengine?.status === 'DETECTED' ||
      authResult?.data?.provenance?.status === 'DETECTED' ||
      Boolean(
        (authResult?.data?.dda?.calibrated === true &&
          (authResult?.data?.dda?.status === 'AI_GENERATION_SUSPECTED' ||
            authResult?.data?.dda?.classification === 'LIKELY_AI_GENERATED')) ||
          (authResult?.data?.calibrated === true &&
            authResult?.data?.status === 'AI_GENERATION_SUSPECTED')
      );

    if (isAiDetectedBlocked) {
      const mapped = mapAuthenticityOutcome(authResult, usedDerivativeNote);
      setModalState({
        isOpen: true,
        type: 'BLOCKED',
        title: 'AI-Generated Image Detected',
        message:
          'This image was flagged by at least one AI detection system and cannot be uploaded as complaint evidence.',
        pendingFile: null,
        preparedFile: null,
        mappedVerification: mapped,
      });
      return;
    }

    // Client validation/auth errors (400/401/403/413/415/422) must be shown clearly,
    // never misclassified as "Authenticity Check Unavailable".
    if (
      !authResult?.ok &&
      authResult?.status >= 400 &&
      authResult?.status < 500 &&
      authResult?.status !== 408 &&
      authResult?.status !== 429
    ) {
      setError(errorText(authResult.error) || 'Could not verify this photo.');
      return;
    }

    const fusionDecision = authResult?.data?.fusion?.decision;
    const isSuspectedAI =
      fusionDecision === 'OPENAI_PROVENANCE_AND_VISUAL_AI_AGREEMENT' ||
      fusionDecision === 'OPENAI_PROVENANCE_WITH_VISUAL_DISAGREEMENT' ||
      fusionDecision === 'AI_SUSPICIOUS_UNCONFIRMED' ||
      (authResult?.data?.calibrated !== false && authResult?.data?.status === 'AI_GENERATION_SUSPECTED');

    if (authResult?.ok && isSuspectedAI) {
      setModalState({
        isOpen: true,
        type: 'SUSPECTED',
        title: 'Potentially AI-Generated Image Detected',
        message: usedDerivativeNote
          ? `CivicFix detected signals associated with AI-generated imagery. Please upload an original photograph if possible. ${usedDerivativeNote}`
          : 'CivicFix detected signals associated with AI-generated imagery. Please upload an original photograph if possible.',
        pendingFile: file,
        preparedFile: prepared,
      });
      return;
    }

    const isUnavailable =
      !authResult?.ok ||
      authResult?.data?.status === 'MODEL_UNAVAILABLE' ||
      authResult?.data?.dda?.status === 'MODEL_UNAVAILABLE';

    const isInconclusive =
      fusionDecision === 'PROVENANCE_INCONCLUSIVE' ||
      fusionDecision === 'MANUAL_REVIEW' ||
      authResult?.data?.status === 'INCONCLUSIVE' ||
      (authResult?.data?.calibrated === false && !fusionDecision);

    if (!authResult?.ok || isUnavailable || isInconclusive) {
      const baseMessage = isUnavailable
        ? 'CivicFix authenticity verification service is currently unavailable. You may continue with your submission.'
        : AUTHENTICITY_DISCLAIMER;
      setModalState({
        isOpen: true,
        type: isUnavailable ? AUTHENTICITY_UI_STATE.MODEL_UNAVAILABLE : AUTHENTICITY_UI_STATE.INCONCLUSIVE,
        title: isUnavailable
          ? 'Authenticity Check Unavailable'
          : 'Inconclusive — Authenticity Not Yet Verified',
        message: usedDerivativeNote ? `${baseMessage} ${usedDerivativeNote}` : baseMessage,
        pendingFile: file,
        preparedFile: prepared,
      });
      return;
    }

    if (usedDerivativeNote) {
      setDerivativeNotice(usedDerivativeNote);
    }
    onSelect(prepared, file);
  };

  const processDeferredFiles = async (files) => {
    if (inProgressRef.current) return;
    inProgressRef.current = true;
    setError(null);
    setDerivativeNotice(null);
    setPreparing(true);

    const selected = files.slice(0, Math.max(1, maxFiles));
    const errors = [];
    let lastDerivativeNotice = null;
    try {
      for (const file of selected) {
        try {
          const { prepared, usedDerivativeNote } = await prepareSingleFile(file);
          if (usedDerivativeNote) lastDerivativeNotice = usedDerivativeNote;
          onSelect(prepared, file, { usedDerivativeNote });
        } catch (err) {
          errors.push(
            `${file.name || 'Photo'}: ${err?.message || 'Could not read this photo. Please choose a valid image.'}`
          );
        }
      }
    } finally {
      inProgressRef.current = false;
      setPreparing(false);
    }

    if (errors.length > 0) setError(errors.join(' '));
    if (lastDerivativeNotice) setDerivativeNotice(lastDerivativeNotice);
  };

  const handleSelectedFiles = (fileList) => {
    const files = Array.from(fileList || []).filter(Boolean);
    if (files.length === 0) return;
    if (deferAuthenticityCheck) {
      processDeferredFiles(multiple ? files : [files[0]]);
    } else {
      processStandaloneFile(files[0]);
    }
  };

  const handleUploadAnother = () => {
    setModalState(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
      fileInputRef.current.click();
    }
  };

  const handleContinueAnyway = () => {
    if (modalState?.preparedFile && modalState?.pendingFile) {
      onSelect(modalState.preparedFile, modalState.pendingFile);
    }
    setModalState(null);
  };

  const stop = (e) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDrop = (e) => {
    stop(e);
    setIsDragging(false);
    if (busy) return;
    if (e.dataTransfer?.files?.length) {
      handleSelectedFiles(e.dataTransfer.files);
    }
  };

  const handleInputChange = (e) => {
    if (e.target.files?.length) {
      handleSelectedFiles(e.target.files);
    }
    // Reset so choosing the same file again still fires onChange.
    e.target.value = '';
  };

  const handleTakePhotoClick = async () => {
    if (busy) return;
    if (!isNativeApp) {
      cameraInputRef.current?.click();
      return;
    }

    setError(null);
    setDerivativeNotice(null);
    try {
      const perm = await CapCamera.checkPermissions();
      if (perm.camera !== 'granted') {
        const requested = await CapCamera.requestPermissions({ permissions: ['camera'] });
        if (requested.camera === 'denied') {
          setError('Camera permission was denied. Please enable Camera access for CivicFix AI in iPhone Settings.');
          return;
        }
      }

      const photo = await CapCamera.getPhoto({
        source: CameraSource.Camera,
        resultType: CameraResultType.Uri,
        quality: 92,
        allowEditing: false,
        saveToGallery: false,
        correctOrientation: true,
      });

      setPreparing(true);
      const file = await nativePhotoToFile(photo, 0);
      setPreparing(false);
      handleSelectedFiles([file]);
    } catch (err) {
      setPreparing(false);
      if (isCameraCancelledError(err)) {
        return;
      }
      if (isPermissionError(err)) {
        setError('Camera permission was denied. Please enable Camera access for CivicFix AI in iPhone Settings.');
        return;
      }
      const msg = String(err?.message || '').toLowerCase();
      if (msg.includes('unavailable') || msg.includes('not available') || msg.includes('no camera')) {
        setError('Camera is unavailable on this device. You can choose a photo from your gallery instead.');
        return;
      }
      setError(err?.message || 'Could not capture photo from camera. Please try again.');
    }
  };

  const handleFromGalleryClick = async () => {
    if (busy) return;
    if (!isNativeApp) {
      fileInputRef.current?.click();
      return;
    }

    setError(null);
    setDerivativeNotice(null);
    try {
      if (multiple) {
        const limit = Math.max(1, maxFiles);
        const result = await CapCamera.pickImages({
          quality: 92,
          limit,
          correctOrientation: true,
        });
        const picked = Array.isArray(result?.photos) ? result.photos : [];
        if (picked.length === 0) return;

        setPreparing(true);
        const files = [];
        for (let i = 0; i < Math.min(picked.length, limit); i += 1) {
          files.push(await nativePhotoToFile(picked[i], i));
        }
        setPreparing(false);
        handleSelectedFiles(files);
      } else {
        const photo = await CapCamera.getPhoto({
          source: CameraSource.Photos,
          resultType: CameraResultType.Uri,
          quality: 92,
          allowEditing: false,
          correctOrientation: true,
        });
        setPreparing(true);
        const file = await nativePhotoToFile(photo, 0);
        setPreparing(false);
        handleSelectedFiles([file]);
      }
    } catch (err) {
      setPreparing(false);
      if (isCameraCancelledError(err)) {
        return;
      }
      if (isPermissionError(err)) {
        setError('Photo library permission was denied. Please enable Photos access for CivicFix AI in iPhone Settings.');
        return;
      }
      setError(err?.message || 'Could not load selected photos from gallery. Please try again.');
    }
  };

  return (
    <div className="space-y-2">
      <label htmlFor={id} className="block text-xs font-bold text-navy">
        {label}
      </label>

      {/* Hidden inputs: one opens the file chooser, the other the camera. */}
      <input
        ref={fileInputRef}
        id={id}
        type="file"
        multiple={multiple}
        accept={
          allowHeic
            ? '.jpg,.jpeg,.png,.webp,.heic,.heif,image/jpeg,image/png,image/webp,image/heic,image/heif'
            : '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp'
        }
        onChange={handleInputChange}
        className="sr-only"
        tabIndex={-1}
        disabled={busy}
      />
      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        onChange={handleInputChange}
        className="sr-only"
        tabIndex={-1}
        disabled={busy}
        aria-hidden="true"
      />

      {showCamera && (
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={handleTakePhotoClick}
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-primary hover:bg-emerald-600 text-white text-xs font-bold shadow-xs disabled:opacity-50 cursor-pointer"
          >
            <Camera className="w-4 h-4" /> Take photo
          </button>
          <button
            type="button"
            onClick={handleFromGalleryClick}
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 px-3 py-3 rounded-2xl border border-border bg-surface hover:bg-surface-canvas text-navy text-xs font-bold disabled:opacity-50 cursor-pointer"
          >
            <ImagePlus className="w-4 h-4" /> From gallery
          </button>
        </div>
      )}

      {!showCamera && (
        <div
          role="button"
          tabIndex={busy ? -1 : 0}
          aria-disabled={busy}
          onDragOver={(e) => {
            stop(e);
            if (!busy) setIsDragging(true);
          }}
          onDragLeave={(e) => {
            stop(e);
            setIsDragging(false);
          }}
          onDrop={handleDrop}
          onClick={() => !busy && fileInputRef.current?.click()}
          onKeyDown={(e) => {
            if (!busy && (e.key === 'Enter' || e.key === ' ')) {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`relative p-5 sm:p-6 rounded-2xl border-2 border-dashed transition-all text-center group ${
            busy
              ? 'opacity-50 cursor-not-allowed border-border bg-surface-canvas'
              : isDragging
              ? 'cursor-pointer border-emerald-500 bg-emerald-50/80 ring-4 ring-emerald-500/10'
              : 'cursor-pointer border-border hover:border-emerald-400 bg-surface-canvas hover:bg-surface'
          }`}
        >
          <div className="flex flex-col items-center justify-center space-y-2">
            <div className="w-11 h-11 rounded-2xl bg-surface border border-border flex items-center justify-center text-muted group-hover:text-emerald-700 group-hover:border-emerald-300 transition-all shadow-2xs">
              <img
                src="https://img.icons8.com/?size=100&id=81810&format=png&color=000000"
                alt=""
                loading="lazy"
                decoding="async"
                className="w-6 h-6 object-contain"
              />
            </div>
            <p className="text-xs sm:text-sm font-bold text-navy">
              <span className="text-emerald-700 underline underline-offset-2">Click to choose</span>
              <span>{multiple ? ' or drag & drop photos' : ' or drag & drop a photo'}</span>
            </p>
          </div>
        </div>
      )}

      {preparing && (
        <p className="text-[11px] text-primary font-semibold flex items-center gap-1.5" role="status">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Preparing photo...
        </p>
      )}
      {verifying && (
        <p className="text-[11px] text-primary font-semibold flex items-center gap-1.5" role="status">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Verifying photo authenticity...
        </p>
      )}
      {error ? (
        <div role="alert" className="flex items-start gap-1.5 text-xs text-rose-600 bg-rose-50 border border-rose-200 px-3 py-1.5 rounded-lg">
          <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
          <span className="min-w-0 break-words">{error}</span>
        </div>
      ) : (
        <p className="text-[10.5px] text-muted">{resolvedHelperText}</p>
      )}
      {derivativeNotice && !error && (
        <p role="status" className="text-[10.5px] text-amber-700">
          {derivativeNotice}
        </p>
      )}

      {/* Standalone mode dialog modal (skipped when deferAuthenticityCheck=true) */}
      {modalState?.isOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="authenticity-modal-title"
          aria-describedby="authenticity-modal-desc"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs animate-fadeIn"
        >
          <div className="bg-surface rounded-3xl border border-border p-6 max-w-lg w-full shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            {modalState.type === 'BLOCKED' && modalState.mappedVerification ? (
              <AuthenticityVerificationCard
                verification={modalState.mappedVerification}
                compact={false}
              />
            ) : (
              <div className="flex items-start gap-3">
                <div
                  className={`w-10 h-10 rounded-2xl flex items-center justify-center shrink-0 ${
                    modalState.type === 'SUSPECTED'
                      ? 'bg-amber-50 text-amber-600 border border-amber-200'
                      : 'bg-blue-50 text-blue-600 border border-blue-200'
                  }`}
                >
                  {modalState.type === 'SUSPECTED' ? (
                    <AlertTriangle className="w-5 h-5" />
                  ) : (
                    <Info className="w-5 h-5" />
                  )}
                </div>
                <div className="space-y-1">
                  <h3
                    id="authenticity-modal-title"
                    className="text-sm font-bold text-navy"
                  >
                    {modalState.title}
                  </h3>
                  <p
                    id="authenticity-modal-desc"
                    className="text-xs text-muted leading-relaxed"
                  >
                    {modalState.message}
                  </p>
                </div>
              </div>
            )}

            <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-border">
              <button
                type="button"
                onClick={handleUploadAnother}
                className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-colors cursor-pointer ${
                  modalState.type === 'BLOCKED'
                    ? 'bg-primary hover:bg-emerald-600 text-white'
                    : 'border border-border bg-surface hover:bg-surface-canvas text-navy'
                }`}
              >
                {modalState.type === 'BLOCKED' ? 'Choose Another Photo' : 'Upload Another Photo'}
              </button>
              {modalState.type !== 'BLOCKED' && (
                <button
                  type="button"
                  onClick={handleContinueAnyway}
                  className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-colors cursor-pointer ${
                    modalState.type === 'SUSPECTED'
                      ? 'bg-amber-600 hover:bg-amber-700 text-white'
                      : 'bg-primary hover:bg-emerald-600 text-white'
                  }`}
                >
                  {modalState.type === 'SUSPECTED' ? 'Continue Anyway' : 'Continue'}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
