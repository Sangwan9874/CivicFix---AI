import { describe, it, expect, beforeEach, vi } from 'vitest';
import { checkPhotoAuthenticity, convertHeicForUpload } from './visionService';

function fakeStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}

const mockResponse = (status, body) =>
  vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  });

beforeEach(() => {
  vi.stubGlobal('sessionStorage', fakeStorage());
  vi.stubGlobal('window', { location: { pathname: '/citizen/reports/new', href: '' } });
});

describe('visionService - checkPhotoAuthenticity', () => {
  it('sends POST request to /vision/authenticity-check with FormData containing the original file', async () => {
    const fetch = mockResponse(200, {
      status: 'NO_AI_GENERATION_SIGNAL',
      model_available: true,
      predicted_label: 'REAL',
      scores: { ai_generated: 0.04, real: 0.96 },
      warning: 'AI authenticity predictions are probabilistic.',
    });
    vi.stubGlobal('fetch', fetch);

    const file = new File(['dummy-bytes'], 'photo.jpg', { type: 'image/jpeg' });
    const res = await checkPhotoAuthenticity(file);

    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, options] = fetch.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/vision\/authenticity-check$/);
    expect(options.method).toBe('POST');
    expect(options.body).toBeInstanceOf(FormData);
    expect(options.body.get('file')).toBe(file);
    expect(res.ok).toBe(true);
    expect(res.data.status).toBe('NO_AI_GENERATION_SIGNAL');
  });

  it('handles AI_GENERATION_SUSPECTED response correctly', async () => {
    const fetch = mockResponse(200, {
      status: 'AI_GENERATION_SUSPECTED',
      model_available: true,
      predicted_label: 'AI_GENERATED',
      scores: { ai_generated: 0.93, real: 0.07 },
    });
    vi.stubGlobal('fetch', fetch);

    const file = new File(['fake-bytes'], 'ai.png', { type: 'image/png' });
    const res = await checkPhotoAuthenticity(file);

    expect(res.ok).toBe(true);
    expect(res.data.status).toBe('AI_GENERATION_SUSPECTED');
    expect(res.data.scores.ai_generated).toBe(0.93);
  });

  it('handles MODEL_UNAVAILABLE response gracefully', async () => {
    const fetch = mockResponse(200, {
      status: 'MODEL_UNAVAILABLE',
      model_available: false,
      predicted_label: null,
      scores: null,
      details: 'Model offline',
    });
    vi.stubGlobal('fetch', fetch);

    const file = new File(['bytes'], 'img.webp', { type: 'image/webp' });
    const res = await checkPhotoAuthenticity(file);

    expect(res.ok).toBe(true);
    expect(res.data.status).toBe('MODEL_UNAVAILABLE');
    expect(res.data.model_available).toBe(false);
  });

  it('calls POST /vision/convert-heic and wraps the returned JPEG blob as a File', async () => {
    const jpegBlob = new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xd9])], { type: 'image/jpeg' });
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      blob: async () => jpegBlob,
    });
    vi.stubGlobal('fetch', fetch);

    const heicFile = new File([new Uint8Array([0, 0, 0, 24])], 'IMG_1024.HEIC', { type: 'image/heic' });
    const res = await convertHeicForUpload(heicFile);

    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, options] = fetch.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/vision\/convert-heic$/);
    expect(options.method).toBe('POST');
    expect(res.ok).toBe(true);
    expect(res.file).toBeInstanceOf(File);
    expect(res.file.type).toBe('image/jpeg');
    expect(res.file.name).toBe('IMG_1024.jpg');
  });
});

