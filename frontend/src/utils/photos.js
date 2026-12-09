import { errorText } from '../services/apiClient';

// Stored evidence limit (docs/api-contract.md section 10).
export const ALLOWED_PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
export const HEIC_PHOTO_TYPES = ['image/heic', 'image/heif', 'image/heic-sequence', 'image/heif-sequence'];
export const ALLOWED_CITIZEN_PHOTO_TYPES = [...ALLOWED_PHOTO_TYPES, ...HEIC_PHOTO_TYPES];
export const MAX_PHOTO_BYTES = 5 * 1024 * 1024;

// Bounded authenticity upload limit aligned with backend VISION_MAX_UPLOAD_BYTES (default 15 MB).
const configuredAuthMb = Number(import.meta.env?.VITE_MAX_AUTHENTICITY_MB);
export const MAX_AUTHENTICITY_BYTES =
  Number.isFinite(configuredAuthMb) && configuredAuthMb > 0 && configuredAuthMb <= 50
    ? Math.round(configuredAuthMb * 1024 * 1024)
    : 15 * 1024 * 1024;

const MAX_SIDE_PX = 2560; // longest side after shrinking: plenty for evidence
const HEIC_BRANDS = new Set(['heic', 'heix', 'hevc', 'hevx', 'heis', 'hevm', 'hevs']);
const HEIF_BRANDS = new Set(['mif1', 'msf1']);
const AVIF_BRANDS = new Set(['avif', 'avis']);

export class PhotoValidationError extends Error {
  constructor(message) {
    super(message);
    this.name = 'PhotoValidationError';
  }
}

export function formatFileSize(bytes) {
  return bytes > 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(2)} MB` : `${Math.round(bytes / 1024)} KB`;
}

function readAscii(bytes, start, end) {
  let out = '';
  for (let i = start; i < end && i < bytes.length; i += 1) {
    out += String.fromCharCode(bytes[i]);
  }
  return out;
}

async function readHeaderBytes(file, maxBytes = 64) {
  const slice = typeof file?.slice === 'function' ? file.slice(0, maxBytes) : file;
  if (slice && typeof slice.arrayBuffer === 'function') {
    return new Uint8Array(await slice.arrayBuffer());
  }
  if (typeof FileReader !== 'undefined' && slice) {
    return new Uint8Array(
      await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error || new Error('Could not read file header.'));
        reader.readAsArrayBuffer(slice);
      })
    );
  }
  return new Uint8Array(0);
}

/**
 * Inspect actual container magic bytes rather than trusting browser MIME type or extension.
 * Returns normalized MIME type ('image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif')
 * or null if unrecognized/unsupported.
 */
export async function detectImageMimeFromBytes(file) {
  if (!file || file.size === 0) return null;
  const bytes = await readHeaderBytes(file, 64);
  if (bytes.length < 3) return null;

  if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
    return 'image/jpeg';
  }
  if (
    bytes.length >= 8 &&
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47 &&
    bytes[4] === 0x0d &&
    bytes[5] === 0x0a &&
    bytes[6] === 0x1a &&
    bytes[7] === 0x0a
  ) {
    return 'image/png';
  }
  if (bytes.length >= 12 && readAscii(bytes, 0, 4) === 'RIFF' && readAscii(bytes, 8, 12) === 'WEBP') {
    return 'image/webp';
  }
  if (bytes.length >= 12 && readAscii(bytes, 4, 8) === 'ftyp') {
    const boxSize = ((bytes[0] << 24) | (bytes[1] << 16) | (bytes[2] << 8) | bytes[3]) >>> 0;
    const boxEnd = boxSize === 0 ? bytes.length : Math.min(bytes.length, Math.max(12, boxSize));
    const major = readAscii(bytes, 8, 12);
    if (AVIF_BRANDS.has(major)) return null;

    const compat = [];
    for (let i = 16; i + 4 <= boxEnd; i += 4) {
      compat.push(readAscii(bytes, i, i + 4));
    }
    if (HEIC_BRANDS.has(major) || compat.some((b) => HEIC_BRANDS.has(b))) {
      return 'image/heic';
    }
    if (HEIF_BRANDS.has(major) || compat.some((b) => HEIF_BRANDS.has(b))) {
      return 'image/heif';
    }
  }
  return null;
}

export function isHeicMime(mime) {
  return HEIC_PHOTO_TYPES.includes(String(mime || '').toLowerCase());
}

function normalizeExtension(name, mime) {
  const extMap = {
    'image/jpeg': '.jpg',
    'image/png': '.png',
    'image/webp': '.webp',
    'image/heic': '.heic',
    'image/heif': '.heif',
  };
  const base = (name || 'photo').replace(/\.[^.]+$/, '');
  return `${base}${extMap[mime] || '.jpg'}`;
}

// Returns an error message, or null when the file may be uploaded to /evidence.
export function checkPhoto(file) {
  if (!file || file.size === 0) return 'This photo file is empty.';
  if (!ALLOWED_PHOTO_TYPES.includes(file.type)) return 'Please choose a JPEG, PNG or WebP image.';
  if (file.size > MAX_PHOTO_BYTES) return `This photo is ${formatFileSize(file.size)}. The limit is 5 MB.`;
  return null;
}

function canvasToBlob(canvas, quality) {
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality));
}

async function redrawAsJpegWithinLimit(file, { forceConvert = false } = {}) {
  if (typeof createImageBitmap !== 'function') {
    throw new Error('createImageBitmap unavailable');
  }
  // imageOrientation: 'from-image' keeps phone photos upright when converting/shrinking.
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
  const scale = Math.min(1, MAX_SIDE_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const ctx = canvas.getContext('2d');
  // Composite transparent regions onto a consistent white background for JPEG output.
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();

  for (const quality of [0.85, 0.75, 0.6]) {
    const blob = await canvasToBlob(canvas, quality);
    if (blob && blob.size <= MAX_PHOTO_BYTES) {
      const name = (file.name || 'photo').replace(/\.[^.]+$/, '') + '.jpg';
      return new File([blob], name, { type: 'image/jpeg', lastModified: file.lastModified });
    }
  }
  if (!forceConvert && file.size <= MAX_PHOTO_BYTES) return file;
  throw new PhotoValidationError(
    `This photo could not be compressed under the 5 MB upload limit (${formatFileSize(file.size)}).`
  );
}

/**
 * Inspect actual magic bytes (independent of empty/unreliable browser MIME types),
 * convert HEIC/HEIF into a browser-compatible JPEG copy for preview & evidence upload,
 * and shrink photos > 5 MB to fit the evidence storage limit.
 */
export async function shrinkPhotoIfNeeded(
  file,
  { allowHeic = true, convertHeicRemote = null } = {}
) {
  if (!file || file.size === 0) {
    throw new PhotoValidationError('This photo file is empty.');
  }

  const detectedMime = await detectImageMimeFromBytes(file);
  if (!detectedMime) {
    throw new PhotoValidationError(
      allowHeic
        ? 'Please choose a valid JPEG, PNG, WebP, or HEIC/HEIF image.'
        : 'Please choose a valid JPEG, PNG or WebP image.'
    );
  }

  const heic = isHeicMime(detectedMime);
  if (heic && !allowHeic) {
    throw new PhotoValidationError('Please choose a JPEG, PNG or WebP image.');
  }

  // Wrap untouched bytes with the real detected MIME if browser left type empty/wrong.
  const typedFile =
    file.type === detectedMime
      ? file
      : new File([file], file.name || normalizeExtension(file.name, detectedMime), {
          type: detectedMime,
          lastModified: file.lastModified || Date.now(),
        });

  if (heic) {
    try {
      return await redrawAsJpegWithinLimit(typedFile, { forceConvert: true });
    } catch (err) {
      if (err instanceof PhotoValidationError) throw err;
      if (typeof convertHeicRemote === 'function') {
        if (typedFile.size > MAX_AUTHENTICITY_BYTES) {
          throw new PhotoValidationError(
            `This HEIC/HEIF photo is ${formatFileSize(typedFile.size)}. The maximum upload size is ${Math.round(MAX_AUTHENTICITY_BYTES / (1024 * 1024))} MB.`
          );
        }
        const converted = await convertHeicRemote(typedFile);
        if (converted?.ok && converted.file) return converted.file;
        throw new PhotoValidationError(
          errorText(converted?.error) || 'Could not convert this HEIC/HEIF photo.'
        );
      }
      throw new PhotoValidationError(
        'This browser cannot decode HEIC/HEIF photos directly. Please try another photo.'
      );
    }
  }

  if (typedFile.size <= MAX_PHOTO_BYTES) {
    return typedFile;
  }

  try {
    return await redrawAsJpegWithinLimit(typedFile);
  } catch (err) {
    if (err instanceof PhotoValidationError) throw err;
    throw new PhotoValidationError(
      `This photo is ${formatFileSize(typedFile.size)} and could not be resized under 5 MB.`
    );
  }
}
