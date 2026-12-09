/**
 * src/services/apiClient.js
 *
 * The one place that talks HTTP to the CivicFix backend (docs/api-contract.md).
 *
 * - Base URL from VITE_API_BASE_URL (frontend/.env), default http://localhost:8000.
 * - Adds "Authorization: Bearer <token>" when the user is logged in.
 * - Reads the backend's error format: {"error": {"code", "message", "details"}}.
 * - Never invents data: if a request fails, the caller gets ok: false and the
 *   real error. (The teammate's version fell back to mock data, which hid
 *   every failure.)
 */

const DEFAULT_FALLBACK_URL = 'http://localhost:8000';
const DEFAULT_BACKEND_PORT = '8000';
const API_URL_OVERRIDE_KEY = 'civicfix_api_base_url';

/**
 * Validate and normalize an API base URL (http/https only, no trailing slash).
 * Returns null if the value is empty or not a valid HTTP(S) URL.
 */
export function normalizeApiBaseUrl(rawUrl) {
  if (typeof rawUrl !== 'string') return null;
  const trimmed = rawUrl.trim();
  if (!trimmed) return null;

  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return null;
    }
    if (!parsed.hostname) {
      return null;
    }
    const cleanPath = parsed.pathname === '/' ? '' : parsed.pathname.replace(/\/+$/, '');
    return `${parsed.origin}${cleanPath}`;
  } catch {
    return null;
  }
}

/**
 * Detect the backend URL from the current browser location.
 * - http://<host>:<port> -> http://<host>:8000
 * - https://<host>:<port> -> https://<host>:8000 (preserves HTTPS)
 * - https://<host> (standard port 443) -> https://<host> (same-origin HTTPS)
 * - Non-HTTP(S) schemes (e.g. capacitor://, ionic://, file://) -> http://localhost:8000
 */
export function detectRuntimeApiBaseUrl() {
  if (typeof window === 'undefined' || !window.location) {
    return DEFAULT_FALLBACK_URL;
  }

  const { protocol, hostname, port } = window.location;
  if (!hostname || (protocol !== 'http:' && protocol !== 'https:')) {
    return DEFAULT_FALLBACK_URL;
  }

  const formattedHost = hostname.includes(':') && !hostname.startsWith('[') ? `[${hostname}]` : hostname;

  if (protocol === 'https:') {
    return port ? `https://${formattedHost}:${DEFAULT_BACKEND_PORT}` : `https://${formattedHost}`;
  }

  return `http://${formattedHost}:${DEFAULT_BACKEND_PORT}`;
}

/**
 * Return the active backend API base URL along with where it came from.
 * Priority:
 * 1. Valid runtime override in localStorage ('civicfix_api_base_url')
 * 2. Valid build-time Vite environment variable (import.meta.env.VITE_API_BASE_URL)
 * 3. Automatic runtime detection based on window.location
 */
export function getApiBaseUrlInfo() {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      const stored = window.localStorage.getItem(API_URL_OVERRIDE_KEY);
      if (stored && stored.trim()) {
        const normalized = normalizeApiBaseUrl(stored);
        if (normalized) {
          return { url: normalized, source: 'localStorage' };
        }
        console.warn(
          `[CivicFix API] Ignoring invalid localStorage override under "${API_URL_OVERRIDE_KEY}". Expected an http:// or https:// URL.`
        );
      }
    }
  } catch {
    // Ignore storage errors in restricted contexts (e.g. private mode, tests)
  }

  const envUrl = import.meta.env.VITE_API_BASE_URL;
  if (typeof envUrl === 'string' && envUrl.trim()) {
    const normalizedEnv = normalizeApiBaseUrl(envUrl);
    if (normalizedEnv) {
      return { url: normalizedEnv, source: 'env' };
    }
    console.warn(
      '[CivicFix API] Ignoring invalid VITE_API_BASE_URL environment value. Expected an http:// or https:// URL.'
    );
  }

  const detected = detectRuntimeApiBaseUrl();
  const source = typeof window !== 'undefined' && window.location?.hostname ? 'runtime' : 'fallback';
  return { url: detected, source };
}

/**
 * Determine the effective backend API Base URL.
 */
export function getApiBaseUrl() {
  return getApiBaseUrlInfo().url;
}

/**
 * Dynamically set the API base URL at runtime (persisted in localStorage).
 * Useful for physical mobile device testing without needing a complete rebuild.
 *
 * @param {string|null} url - e.g. 'http://192.168.1.15:8000' or null to reset
 * @returns {boolean} true if saved or cleared, false if the URL was invalid
 */
export function setApiBaseUrl(url) {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      if (url === null || url === undefined || (typeof url === 'string' && !url.trim())) {
        window.localStorage.removeItem(API_URL_OVERRIDE_KEY);
        return true;
      }
      const normalized = normalizeApiBaseUrl(url);
      if (!normalized) {
        console.warn('[CivicFix API] Could not set invalid API base URL. Expected an http:// or https:// URL.');
        return false;
      }
      window.localStorage.setItem(API_URL_OVERRIDE_KEY, normalized);
      console.info(`[CivicFix API] Active API override set to ${normalized}`);
      return true;
    }
  } catch {
    // Ignore storage errors
  }
  return false;
}

/**
 * Reset any runtime API base URL override back to env/automatic detection.
 */
export function resetApiBaseUrl() {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(API_URL_OVERRIDE_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

// Preserved constant for backward compatibility; prefer getApiBaseUrl() for dynamic resolution.
export const API_BASE_URL = getApiBaseUrl();
export const API_PREFIX = '/api/v1';
const DEFAULT_TIMEOUT_MS = 15000;

// sessionStorage keeps the login only for this browser tab; it is cleared
// when the tab closes. The token expires after 60 minutes anyway (no refresh).
const TOKEN_KEY = 'civicfix_token';
const USER_KEY = 'civicfix_user';
const RETURN_TO_KEY = 'civicfix_return_to';
export const USER_CHANGED_EVENT = 'civicfix:user-changed';

export function consumeAuthReturnPath() {
  try {
    const val = sessionStorage.getItem(RETURN_TO_KEY);
    sessionStorage.removeItem(RETURN_TO_KEY);
    return val || null;
  } catch {
    return null;
  }
}

export const authStorage = {
  getToken() {
    try {
      return sessionStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  setToken(token) {
    try {
      if (token) sessionStorage.setItem(TOKEN_KEY, token);
      else sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      // Storage blocked (private mode): the user simply stays logged out.
    }
  },
  getUser() {
    try {
      const raw = sessionStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  },
  setUser(user) {
    try {
      if (user) sessionStorage.setItem(USER_KEY, JSON.stringify(user));
      else sessionStorage.removeItem(USER_KEY);
    } catch {
      // Ignore storage errors.
    }
    // Tell useCurrentUser (sidebar, top bar) to show the new name at once.
    if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
      window.dispatchEvent(new Event(USER_CHANGED_EVENT));
    }
  },
  // The stored text itself: unchanged text means an unchanged user (for useCurrentUser).
  getUserSnapshot() {
    try {
      return sessionStorage.getItem(USER_KEY);
    } catch {
      return null;
    }
  },
  isAuthenticated() {
    return Boolean(this.getToken());
  },
  clearSession() {
    this.setToken(null);
    this.setUser(null);
  },
};

// Turn any failure into the same shape: { code, message, details, status }.
function toError(status, data, fallbackMessage) {
  const err = data && typeof data === 'object' ? data.error : null;
  return {
    status,
    code: (err && err.code) || (status ? `HTTP_${status}` : 'NETWORK_ERROR'),
    message: (err && err.message) || fallbackMessage,
    details: (err && Array.isArray(err.details) && err.details) || [],
  };
}

// A message for the screen; adds field details for validation errors.
export function errorText(error) {
  if (!error) return '';
  if (error.code === 'VALIDATION_ERROR' && error.details.length > 0) {
    const parts = error.details.map((d) => `${d.field}: ${d.message}`);
    return `${error.message} ${parts.join('; ')}`;
  }
  return error.message;
}

function goTo(path) {
  if (typeof window !== 'undefined' && window.location.pathname !== path.split('?')[0]) {
    window.location.href = path;
  }
}

// Errors that mean "this account can't be here", not "this request failed".
// sentToken: the token the request was sent with. A late reply to a request
// from before signing out (or from another account) must not log out or move
// whoever is signed in now, so it is ignored here.
function handleAccessErrors(status, error, sentToken) {
  if (sentToken !== authStorage.getToken()) return;
  // The token expired or is invalid: log out and go to the login page.
  // A wrong password on /auth/login is also 401; that is not an expired session.
  if (status === 401 && error.code !== 'INVALID_CREDENTIALS') {
    try {
      const path = typeof window !== 'undefined' ? window.location?.pathname : '';
      if (path && path.startsWith('/') && path !== '/login' && path !== '/signup') {
        sessionStorage.setItem(RETURN_TO_KEY, path);
      }
    } catch {
      // Ignore storage errors in restricted environments.
    }
    authStorage.clearSession();
    goTo('/login?expired=true');
  }
  // An admin rejected (or has not yet approved) this official, perhaps while
  // they were signed in: show their application instead of failing pages.
  if (status === 403 && error.code === 'ACCOUNT_NOT_APPROVED') goTo('/account/pending');
  // Admin accounts only use the admin page.
  if (status === 403 && error.code === 'ADMIN_ACCOUNT') goTo('/admin');
}

async function send(path, { method = 'GET', body, json, timeout = DEFAULT_TIMEOUT_MS, signal } = {}) {
  const headers = { Accept: 'application/json' };
  const token = authStorage.getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let requestBody = body; // FormData for uploads: the browser sets the boundary.
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    requestBody = JSON.stringify(json);
  }

  const controller = new AbortController();
  let timedOut = false;
  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      signal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeout);
  try {
    const baseUrl = getApiBaseUrl();
    return await fetch(`${baseUrl}${API_PREFIX}${path}`, {
      method,
      headers,
      body: requestBody,
      signal: controller.signal,
    });
  } catch (err) {
    if (err?.name === 'AbortError' && !timedOut && signal?.aborted) {
      const abortErr = new Error('Request cancelled.');
      abortErr.name = 'ClientAbortError';
      throw abortErr;
    }
    throw err;
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onExternalAbort);
  }
}

function buildNetworkError(err, defaultMessage) {
  const { url: currentBaseUrl, source } = getApiBaseUrlInfo();
  const isLocalhostTarget = /^(https?:\/\/)?(localhost|127\.0\.0\.1)(:\d+)?(\/.*)?$/i.test(currentBaseUrl);
  const isNativeOrMobile =
    typeof window !== 'undefined' &&
    (Boolean(window.Capacitor?.isNativePlatform?.()) ||
      /iPhone|iPad|iPod|Android/i.test(window.navigator?.userAgent || ''));
  const isOffline =
    typeof navigator !== 'undefined' && navigator.onLine === false;

  let message;
  let code = 'NETWORK_ERROR';
  if (err?.name === 'AbortError') {
    code = 'REQUEST_TIMEOUT';
    message = 'The server did not answer in time. Please try again.';
  } else if (isOffline) {
    message = 'You appear to be offline. Check your network connection and try again.';
  } else if (isLocalhostTarget && isNativeOrMobile) {
    message = `Cannot reach the CivicFix server at ${currentBaseUrl}. On a physical device, 'localhost' refers to the phone itself. Please set VITE_API_BASE_URL in frontend/.env to your Mac's LAN IP (e.g. http://192.168.1.X:8000) or set a runtime override with civicfix_api_base_url, rebuild the app, and ensure both devices are on the same Wi-Fi.`;
  } else {
    const sourceHint = source === 'localStorage' ? ' (from localStorage override)' : '';
    message =
      defaultMessage ||
      `Cannot reach the CivicFix server at ${currentBaseUrl}${sourceHint}. Check that the backend is running and reachable from this device.`;
  }

  return {
    status: 0,
    code,
    message,
    details: [],
  };
}

/**
 * JSON request. Returns { ok: true, status, data } or { ok: false, status, error }.
 *
 * Examples:
 *   apiRequest('/reports')
 *   apiRequest('/reports', { method: 'POST', json: { title, description } })
 *   apiRequest('/reports/ID/evidence', { method: 'POST', body: formData })
 */
export async function apiRequest(path, options = {}) {
  const sentToken = authStorage.getToken(); // the one send() is about to use
  let response;
  try {
    response = await send(path, options);
  } catch (e) {
    if (e.name === 'ClientAbortError') {
      return { ok: false, status: 0, aborted: true, error: toError(0, null, 'Request cancelled.') };
    }
    return { ok: false, status: 0, error: buildNetworkError(e) };
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = toError(response.status, data, `Request failed (HTTP ${response.status}).`);
    handleAccessErrors(response.status, error, sentToken);
    return { ok: false, status: response.status, error };
  }
  return { ok: true, status: response.status, data };
}

/**
 * Fetch a protected binary response as a Blob (reusing auth headers, timeout,
 * and backend error parsing).
 */
export async function apiFetchBlob(path, options = {}) {
  const sentToken = authStorage.getToken();
  let response;
  try {
    response = await send(path, options);
  } catch (e) {
    if (e.name === 'ClientAbortError') {
      return { ok: false, status: 0, aborted: true, error: toError(0, null, 'Request cancelled.') };
    }
    return { ok: false, status: 0, error: buildNetworkError(e) };
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const error = toError(response.status, data, `Could not load the photo (HTTP ${response.status}).`);
    handleAccessErrors(response.status, error, sentToken);
    return { ok: false, status: response.status, error };
  }
  const blob = await response.blob();
  return { ok: true, status: response.status, blob };
}

/**
 * Download a protected file (an evidence photo) as an object URL for <img src>.
 * Call URL.revokeObjectURL(url) when the image is no longer shown.
 */
export async function apiFetchObjectUrl(path) {
  const res = await apiFetchBlob(path);
  if (!res.ok) return { ok: false, error: res.error };
  return { ok: true, url: URL.createObjectURL(res.blob) };
}

// GET /health lives outside /api/v1.
export async function checkBackendHealth() {
  try {
    const baseUrl = getApiBaseUrl();
    const response = await fetch(`${baseUrl}/health`);
    return response.ok;
  } catch {
    return false;
  }
}
