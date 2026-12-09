export const MAX_GPS_ACCURACY_METERS = 50;
export const MAX_GEOFENCE_RADIUS_KM = 2;

/**
 * Detect whether the app is running inside a native Capacitor iOS/Android shell.
 */
export function getLocationSource() {
  if (typeof window !== 'undefined' && window.Capacitor?.isNativePlatform?.()) {
    const platform = window.Capacitor.getPlatform?.();
    if (platform === 'ios') return 'capacitor_ios';
    if (platform === 'android') return 'capacitor_android';
  }
  return 'browser_gps';
}

/**
 * Request high-accuracy GPS coordinates from the device (Web or Capacitor WKWebView).
 * Rejects with a typed error `{ code, message }` where `code` is one of:
 *   - 'PERMISSION_DENIED'
 *   - 'GPS_UNAVAILABLE'
 *   - 'TIMEOUT'
 *   - 'ACCURACY_TOO_LOW'
 */
export async function getDeviceGpsLocation({
  maxAccuracyMeters = MAX_GPS_ACCURACY_METERS,
  timeoutMs = 15000,
} = {}) {
  const source = getLocationSource();

  // If Capacitor Geolocation plugin is registered on window.Capacitor.Plugins, prefer it.
  const capGeo =
    typeof window !== 'undefined' ? window.Capacitor?.Plugins?.Geolocation : null;

  if (capGeo && typeof capGeo.getCurrentPosition === 'function') {
    try {
      if (typeof capGeo.requestPermissions === 'function') {
        const perm = await capGeo.requestPermissions();
        if (perm?.location === 'denied') {
          const err = new Error(
            'Location permission was denied. CivicFix requires your GPS location to verify you are within 2 km of the issue.'
          );
          err.code = 'PERMISSION_DENIED';
          throw err;
        }
      }
      const pos = await capGeo.getCurrentPosition({
        enableHighAccuracy: true,
        timeout: timeoutMs,
        maximumAge: 0,
      });
      const accuracy = Math.round(pos.coords.accuracy);
      if (!Number.isFinite(accuracy) || accuracy <= 0 || accuracy > maxAccuracyMeters) {
        const err = new Error(
          'Your location accuracy is too low. Please enable GPS and try again.'
        );
        err.code = 'ACCURACY_TOO_LOW';
        err.accuracy = accuracy;
        throw err;
      }
      return {
        latitude: Number(pos.coords.latitude.toFixed(5)),
        longitude: Number(pos.coords.longitude.toFixed(5)),
        accuracy,
        captured_at: new Date(pos.timestamp || Date.now()).toISOString(),
        source,
      };
    } catch (err) {
      if (err?.code) throw err;
      const msg = String(err?.message || '').toLowerCase();
      const mapped = new Error(
        msg.includes('denied') || msg.includes('permission')
          ? 'Location permission was denied. CivicFix requires your GPS location to verify you are within 2 km of the issue.'
          : 'Could not obtain GPS location. Please enable location services and try again.'
      );
      mapped.code = msg.includes('denied') || msg.includes('permission')
        ? 'PERMISSION_DENIED'
        : 'GPS_UNAVAILABLE';
      throw mapped;
    }
  }

  return new Promise((resolve, reject) => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      const err = new Error('GPS location is unavailable in this browser or device.');
      err.code = 'GPS_UNAVAILABLE';
      reject(err);
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const accuracy = Math.round(pos.coords.accuracy);
        if (!Number.isFinite(accuracy) || accuracy <= 0 || accuracy > maxAccuracyMeters) {
          const err = new Error(
            'Your location accuracy is too low. Please enable GPS and try again.'
          );
          err.code = 'ACCURACY_TOO_LOW';
          err.accuracy = accuracy;
          reject(err);
          return;
        }
        resolve({
          latitude: Number(pos.coords.latitude.toFixed(5)),
          longitude: Number(pos.coords.longitude.toFixed(5)),
          accuracy,
          captured_at: new Date(pos.timestamp || Date.now()).toISOString(),
          source,
        });
      },
      (geoErr) => {
        if (geoErr?.code === 1) {
          const err = new Error(
            'Location permission was denied. CivicFix requires your GPS location to verify you are within 2 km of the issue.'
          );
          err.code = 'PERMISSION_DENIED';
          reject(err);
          return;
        }
        if (geoErr?.code === 3) {
          const err = new Error(
            'Location request timed out. Please move to an open area with GPS signal and try again.'
          );
          err.code = 'TIMEOUT';
          reject(err);
          return;
        }
        const err = new Error(
          'GPS is unavailable. Please enable device location services and try again.'
        );
        err.code = 'GPS_UNAVAILABLE';
        reject(err);
      },
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 0 }
    );
  });
}

/**
 * Legacy helper for non-geofenced pickers (e.g. HomeLocationCard).
 */
export function getBrowserLocation() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('This browser cannot share its location. Place the pin on the map instead.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        resolve({
          latitude: Number(pos.coords.latitude.toFixed(5)),
          longitude: Number(pos.coords.longitude.toFixed(5)),
          accuracy: Math.round(pos.coords.accuracy),
        }),
      (err) =>
        reject(
          new Error(
            err.code === err.PERMISSION_DENIED
              ? 'Location permission was denied. Place the pin on the map instead.'
              : 'Could not get your location. Place the pin on the map instead.'
          )
        ),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });
}

/**
 * Checks a report's location: a place description and both coordinates are
 * required. Returns an error message, or '' when the location is fine.
 */
export function validateLocation({ location_text, latitude, longitude }) {
  if (!String(location_text ?? '').trim()) return 'Describe where the problem is.';
  if (latitude === '' || latitude == null || longitude === '' || longitude == null) {
    return 'Verify your GPS location to set the spot.';
  }
  const lat = Number(latitude);
  const lng = Number(longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
    return 'Latitude must be between -90 and 90, longitude between -180 and 180.';
  }
  return '';
}

/**
 * Great-circle distance in km between two points (the haversine formula, the
 * same as the backend's distance_km).
 */
export function distanceKm(lat1, lon1, lat2, lon2) {
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(a));
}

export function isWithinGeofence(refLat, refLng, targetLat, targetLng, maxKm = MAX_GEOFENCE_RADIUS_KM) {
  if (
    refLat == null ||
    refLng == null ||
    targetLat == null ||
    targetLng == null ||
    !Number.isFinite(Number(refLat)) ||
    !Number.isFinite(Number(refLng)) ||
    !Number.isFinite(Number(targetLat)) ||
    !Number.isFinite(Number(targetLng))
  ) {
    return false;
  }
  return distanceKm(Number(refLat), Number(refLng), Number(targetLat), Number(targetLng)) <= maxKm;
}

// 0.042 km -> "40 m", 1.26 km -> "1.3 km"
export function formatDistance(km) {
  return km < 1 ? `${Math.round((km * 1000) / 10) * 10} m` : `${km.toFixed(1)} km`;
}
