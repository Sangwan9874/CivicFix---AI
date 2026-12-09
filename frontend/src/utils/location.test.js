import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  validateLocation,
  distanceKm,
  formatDistance,
  isWithinGeofence,
  getDeviceGpsLocation,
} from './location';

// A report must say where the problem is, in words and as coordinates.
describe('validateLocation', () => {
  const ok = { location_text: 'Opposite the bus stop', latitude: '30.741', longitude: '76.782' };

  it('accepts a description plus both coordinates', () => {
    expect(validateLocation(ok)).toBe('');
  });

  it('requires a place description', () => {
    expect(validateLocation({ ...ok, location_text: '   ' })).not.toBe('');
  });

  it('requires both coordinates', () => {
    expect(validateLocation({ ...ok, latitude: '' })).not.toBe('');
    expect(validateLocation({ ...ok, longitude: '' })).not.toBe('');
    expect(validateLocation({ ...ok, latitude: null, longitude: null })).not.toBe('');
  });

  it('rejects coordinates outside the valid range', () => {
    expect(validateLocation({ ...ok, latitude: '91' })).not.toBe('');
    expect(validateLocation({ ...ok, longitude: '-181' })).not.toBe('');
  });

  it('accepts numbers as well as strings (the edit form starts from the saved report)', () => {
    expect(validateLocation({ ...ok, latitude: 30.741, longitude: 76.782 })).toBe('');
  });
});

describe('distanceKm', () => {
  it('matches the backend: 0.009 degrees of latitude is about 1 km', () => {
    expect(distanceKm(30.7, 76.8, 30.709, 76.8)).toBeCloseTo(1.0, 1);
    expect(distanceKm(30.7, 76.8, 30.7, 76.8)).toBe(0);
  });

  it('formats short distances in metres and long ones in km', () => {
    expect(formatDistance(0.042)).toBe('40 m');
    expect(formatDistance(1.26)).toBe('1.3 km');
  });
});

describe('isWithinGeofence', () => {
  const refLat = 30.7333;
  const refLng = 76.7794;

  it('allows points within 2 km and at the 2 km boundary, and rejects beyond 2 km', () => {
    expect(isWithinGeofence(refLat, refLng, 30.7423, refLng)).toBe(true); // ~1.0 km
    expect(isWithinGeofence(refLat, refLng, 30.7512, refLng)).toBe(true); // ~1.99 km
    expect(isWithinGeofence(refLat, refLng, 30.7560, refLng)).toBe(false); // ~2.5 km
    expect(isWithinGeofence(refLat, refLng, 28.6139, 77.2090)).toBe(false); // Delhi
    expect(isWithinGeofence(refLat, refLng, null, refLng)).toBe(false);
  });
});

describe('getDeviceGpsLocation', () => {
  const origGeo = navigator.geolocation;
  const origCap = window.Capacitor;

  afterEach(() => {
    Object.defineProperty(navigator, 'geolocation', { value: origGeo, configurable: true });
    window.Capacitor = origCap;
    vi.restoreAllMocks();
  });

  it('resolves when GPS permission is granted and accuracy <= 50 m', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (ok) =>
          ok({ coords: { latitude: 30.7333, longitude: 76.7794, accuracy: 18 }, timestamp: 1700000000000 }),
      },
    });
    const res = await getDeviceGpsLocation();
    expect(res.latitude).toBe(30.7333);
    expect(res.longitude).toBe(76.7794);
    expect(res.accuracy).toBe(18);
    expect(res.source).toBe('browser_gps');
  });

  it('rejects with ACCURACY_TOO_LOW when accuracy exceeds 50 m', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (ok) =>
          ok({ coords: { latitude: 30.7333, longitude: 76.7794, accuracy: 120 }, timestamp: Date.now() }),
      },
    });
    await expect(getDeviceGpsLocation()).rejects.toMatchObject({ code: 'ACCURACY_TOO_LOW' });
  });

  it('rejects with PERMISSION_DENIED, TIMEOUT, and GPS_UNAVAILABLE on geolocation errors', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: { getCurrentPosition: (_ok, err) => err({ code: 1 }) },
    });
    await expect(getDeviceGpsLocation()).rejects.toMatchObject({ code: 'PERMISSION_DENIED' });

    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: { getCurrentPosition: (_ok, err) => err({ code: 3 }) },
    });
    await expect(getDeviceGpsLocation()).rejects.toMatchObject({ code: 'TIMEOUT' });

    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: undefined,
    });
    await expect(getDeviceGpsLocation()).rejects.toMatchObject({ code: 'GPS_UNAVAILABLE' });
  });

  it('uses Capacitor Geolocation plugin on native iOS when available', async () => {
    window.Capacitor = {
      isNativePlatform: () => true,
      getPlatform: () => 'ios',
      Plugins: {
        Geolocation: {
          requestPermissions: vi.fn().mockResolvedValue({ location: 'granted' }),
          getCurrentPosition: vi.fn().mockResolvedValue({
            coords: { latitude: 30.7333, longitude: 76.7794, accuracy: 12 },
            timestamp: Date.now(),
          }),
        },
      },
    };
    const res = await getDeviceGpsLocation();
    expect(res.source).toBe('capacitor_ios');
    expect(res.accuracy).toBe(12);
  });
});
