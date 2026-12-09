import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  PhotoValidationError,
  checkPhoto,
  detectImageMimeFromBytes,
  shrinkPhotoIfNeeded,
} from './photos';

function makeBytesFile(bytes, name, type = '') {
  return new File([new Uint8Array(bytes)], name, { type });
}

function makeHeicHeaderBytes(major = 'heic', compat = ['mif1', 'heic']) {
  const size = 16 + compat.length * 4;
  const buf = new Uint8Array(size + 8);
  buf[0] = (size >> 24) & 0xff;
  buf[1] = (size >> 16) & 0xff;
  buf[2] = (size >> 8) & 0xff;
  buf[3] = size & 0xff;
  'ftyp'.split('').forEach((ch, idx) => {
    buf[4 + idx] = ch.charCodeAt(0);
  });
  major.split('').forEach((ch, idx) => {
    buf[8 + idx] = ch.charCodeAt(0);
  });
  compat.forEach((brand, bIdx) => {
    brand.split('').forEach((ch, idx) => {
      buf[16 + bIdx * 4 + idx] = ch.charCodeAt(0);
    });
  });
  return buf;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('photos magic-byte format inspection & HEIC support', () => {
  it('detects JPEG, PNG, WebP, and HEIC/HEIF from magic bytes even with empty MIME type', async () => {
    const jpeg = makeBytesFile([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10], 'IMG_001.bin', '');
    const png = makeBytesFile([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00], 'photo', '');
    const webp = makeBytesFile(
      [0x52, 0x49, 0x46, 0x46, 0x10, 0x00, 0x00, 0x00, 0x57, 0x45, 0x42, 0x50],
      'pic.unknown',
      'application/octet-stream'
    );
    const heic = makeBytesFile(makeHeicHeaderBytes('heic', ['mif1', 'heic']), 'iphone.HEIC', '');
    const heif = makeBytesFile(makeHeicHeaderBytes('mif1', ['mif1', 'hevc']), 'photo.heif', '');

    expect(await detectImageMimeFromBytes(jpeg)).toBe('image/jpeg');
    expect(await detectImageMimeFromBytes(png)).toBe('image/png');
    expect(await detectImageMimeFromBytes(webp)).toBe('image/webp');
    expect(await detectImageMimeFromBytes(heic)).toBe('image/heic');
    expect(await detectImageMimeFromBytes(heif)).toBe('image/heic');
  });

  it('rejects disguised PDFs, text files, GIFs, and AVIF files despite misleading extension or MIME', async () => {
    const fakePdf = makeBytesFile([0x25, 0x50, 0x44, 0x46, 0x2d, 0x31, 0x2e, 0x34], 'fake.jpg', 'image/jpeg');
    const gif = makeBytesFile([0x47, 0x49, 0x46, 0x38, 0x39, 0x61], 'anim.gif', 'image/gif');
    const avif = makeBytesFile(makeHeicHeaderBytes('avif', ['avif', 'mif1']), 'img.avif', 'image/avif');

    expect(await detectImageMimeFromBytes(fakePdf)).toBeNull();
    expect(await detectImageMimeFromBytes(gif)).toBeNull();
    expect(await detectImageMimeFromBytes(avif)).toBeNull();

    await expect(shrinkPhotoIfNeeded(fakePdf)).rejects.toBeInstanceOf(PhotoValidationError);
    await expect(shrinkPhotoIfNeeded(gif)).rejects.toBeInstanceOf(PhotoValidationError);
  });

  it('normalizes empty browser MIME on valid JPEG without modifying bytes', async () => {
    const raw = new Uint8Array([0xff, 0xd8, 0xff, 0xe1, 0x12, 0x34, 0xff, 0xd9]);
    const emptyMimeJpeg = new File([raw], 'whatsapp_photo.jpg', { type: '' });

    const prepared = await shrinkPhotoIfNeeded(emptyMimeJpeg);
    expect(prepared.type).toBe('image/jpeg');
    expect(prepared.size).toBe(raw.length);
    expect(checkPhoto(prepared)).toBeNull();
  });

  it('rejects HEIC when allowHeic is false (municipal repair photo flow)', async () => {
    const heic = makeBytesFile(makeHeicHeaderBytes('heic'), 'repair.heic', 'image/heic');
    await expect(shrinkPhotoIfNeeded(heic, { allowHeic: false })).rejects.toThrow(
      /JPEG, PNG or WebP/i
    );
  });

  it('uses remote HEIC conversion fallback when browser cannot decode HEIC natively', async () => {
    const heic = makeBytesFile(makeHeicHeaderBytes('heic'), 'IMG_42.heic', '');
    const convertedFile = makeBytesFile([0xff, 0xd8, 0xff, 0xd9], 'IMG_42.jpg', 'image/jpeg');
    const convertHeicRemote = vi.fn().mockResolvedValue({ ok: true, file: convertedFile });

    const prepared = await shrinkPhotoIfNeeded(heic, {
      allowHeic: true,
      convertHeicRemote,
    });

    expect(convertHeicRemote).toHaveBeenCalledTimes(1);
    expect(prepared).toBe(convertedFile);
  });
});

