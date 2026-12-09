import { apiRequest } from './apiClient';

/**
 * Verify a device GPS reading with the backend and receive a short-lived
 * signed location_verification_token + 2 KM geofence reference.
 */
export function verifyGpsLocation({ latitude, longitude, accuracy_m, captured_at, source }) {
  return apiRequest('/location/verify', {
    method: 'POST',
    json: {
      latitude,
      longitude,
      accuracy_m,
      captured_at,
      source,
    },
  });
}
