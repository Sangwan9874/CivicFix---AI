import { apiFetchBlob, apiRequest } from './apiClient';

const VISION_TIMEOUT_MS = 60000;

/**
 * Verify photo authenticity using the unified multi-layer verification API (Layer 1 + Layer 2 + Fusion).
 * Sends the untouched original File before any browser-side shrinking,
 * recompression, rotation, or format conversion when within the upload limit.
 *
 * @param {File} file - Image file selected by user
 * @param {object} [options]
 * @param {string} [options.reportId] - Optional report UUID
 * @param {string} [options.evidenceId] - Optional evidence UUID
 * @param {AbortSignal} [options.signal] - Optional cancellation signal
 * @returns {Promise<{ ok: boolean, status: number, data?: object, error?: object }>}
 */
export async function verifyPhotoAuthenticity(file, options = {}) {
  const formData = new FormData();
  formData.append('file', file);
  if (options.reportId) {
    formData.append('report_id', options.reportId);
  }
  if (options.evidenceId) {
    formData.append('evidence_id', options.evidenceId);
  }

  return apiRequest('/authenticity/verify', {
    method: 'POST',
    body: formData,
    timeout: VISION_TIMEOUT_MS,
    ...(options.signal ? { signal: options.signal } : {}),
  });
}

/**
 * Retrieve the full historical authenticity verification audit trail for a report.
 *
 * @param {string} reportId - UUID of the report
 * @returns {Promise<{ ok: boolean, status: number, data?: Array, error?: object }>}
 */
export async function getReportAuthenticityHistory(reportId) {
  return apiRequest(`/authenticity/reports/${reportId}`, {
    method: 'GET',
    timeout: VISION_TIMEOUT_MS,
  });
}

/**
 * Check photo authenticity using the CivicFix vision API.
 * Preserved for backward compatibility with existing tests and single-layer callers.
 *
 * @param {File} file - Image file selected by user
 * @returns {Promise<{ ok: boolean, status: number, data?: object, error?: object }>}
 */
export async function checkPhotoAuthenticity(file, options = {}) {
  const formData = new FormData();
  formData.append('file', file);

  return apiRequest('/vision/authenticity-check', {
    method: 'POST',
    body: formData,
    timeout: VISION_TIMEOUT_MS,
    ...(options.signal ? { signal: options.signal } : {}),
  });
}

/**
 * Fallback converter for HEIC/HEIF files in browsers (e.g. Chrome/Firefox)
 * that cannot natively decode HEIC via createImageBitmap for preview/upload.
 *
 * @param {File} file - Original HEIC/HEIF file
 * @returns {Promise<{ ok: boolean, status?: number, file?: File, error?: object }>}
 */
export async function convertHeicForUpload(file) {
  const formData = new FormData();
  formData.append('file', file);

  const res = await apiFetchBlob('/vision/convert-heic', {
    method: 'POST',
    body: formData,
    timeout: VISION_TIMEOUT_MS,
  });
  if (!res.ok) return res;

  const baseName = (file.name || 'photo').replace(/\.[^.]+$/, '');
  const converted = new File([res.blob], `${baseName}.jpg`, {
    type: 'image/jpeg',
    lastModified: file.lastModified || Date.now(),
  });
  return { ok: true, status: res.status, file: converted };
}
