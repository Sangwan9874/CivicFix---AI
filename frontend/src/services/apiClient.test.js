import { describe, it, expect, beforeEach, vi } from 'vitest';
import {
  apiRequest,
  authStorage,
  consumeAuthReturnPath,
  detectRuntimeApiBaseUrl,
  errorText,
  getApiBaseUrl,
  getApiBaseUrlInfo,
  normalizeApiBaseUrl,
  setApiBaseUrl,
  resetApiBaseUrl,
} from './apiClient';

// Tests run in Node, which has no browser storage or page URL, so we give
// the code small stand-ins for sessionStorage, localStorage, and window.location.
function fakeStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}

// A fetch stand-in that answers with one JSON response.
function respondWith(status, body) {
  return vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  });
}

beforeEach(() => {
  vi.stubEnv('VITE_API_BASE_URL', '');
  const local = fakeStorage();
  const session = fakeStorage();
  vi.stubGlobal('sessionStorage', session);
  vi.stubGlobal('localStorage', local);
  vi.stubGlobal('window', {
    location: { protocol: 'http:', hostname: 'localhost', port: '5173', pathname: '/citizen/dashboard', href: '' },
    localStorage: local,
    sessionStorage: session,
  });
});

describe('apiRequest', () => {
  it('returns the data on success', async () => {
    vi.stubGlobal('fetch', respondWith(200, { items: [], total: 0 }));
    const res = await apiRequest('/reports');
    expect(res).toEqual({ ok: true, status: 200, data: { items: [], total: 0 } });
  });

  it('calls the /api/v1 URL and sends the token when logged in', async () => {
    const fetch = respondWith(200, {});
    vi.stubGlobal('fetch', fetch);
    authStorage.setToken('abc123');

    await apiRequest('/reports');

    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe('http://localhost:8000/api/v1/reports');
    expect(options.headers.Authorization).toBe('Bearer abc123');
  });

  it('sends JSON bodies with a JSON content type', async () => {
    const fetch = respondWith(201, {});
    vi.stubGlobal('fetch', fetch);

    await apiRequest('/reports', { method: 'POST', json: { title: 'Pothole' } });

    const [, options] = fetch.mock.calls[0];
    expect(options.headers['Content-Type']).toBe('application/json');
    expect(options.body).toBe('{"title":"Pothole"}');
  });

  it("reads the backend's error format", async () => {
    vi.stubGlobal(
      'fetch',
      respondWith(409, { error: { code: 'REPORT_LOCKED', message: 'The report is locked.', details: [] } })
    );
    const res = await apiRequest('/reports/1', { method: 'PATCH', json: {} });
    expect(res.ok).toBe(false);
    expect(res.error.code).toBe('REPORT_LOCKED');
    expect(res.error.message).toBe('The report is locked.');
  });

  // The teammate's client invented mock data when the server was down.
  it('reports a network failure instead of inventing data', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    const res = await apiRequest('/reports');
    expect(res.ok).toBe(false);
    expect(res.data).toBeUndefined();
    expect(res.error.code).toBe('NETWORK_ERROR');
  });

  it('logs out and goes to /login when the token is no longer valid while saving return path', async () => {
    window.location.pathname = '/citizen/report';
    vi.stubGlobal('fetch', respondWith(401, { error: { code: 'INVALID_TOKEN', message: 'Invalid token.' } }));
    authStorage.setToken('expired');
    authStorage.setUser({ role: 'citizen' });

    await apiRequest('/reports');

    expect(authStorage.getToken()).toBeNull();
    expect(authStorage.getUser()).toBeNull();
    expect(window.location.href).toBe('/login?expired=true');
    expect(consumeAuthReturnPath()).toBe('/citizen/report');
    expect(consumeAuthReturnPath()).toBeNull();
  });

  it('does not treat a wrong password as an expired session', async () => {
    vi.stubGlobal(
      'fetch',
      respondWith(401, { error: { code: 'INVALID_CREDENTIALS', message: 'Invalid email or password.' } })
    );
    const res = await apiRequest('/auth/login', { method: 'POST', json: {} });
    expect(res.error.code).toBe('INVALID_CREDENTIALS');
    expect(window.location.href).toBe('');
  });
});

describe('errorText', () => {
  it('adds field details for validation errors', () => {
    const text = errorText({
      code: 'VALIDATION_ERROR',
      message: 'The request contains invalid fields.',
      details: [{ field: 'title', message: 'Field required' }],
    });
    expect(text).toBe('The request contains invalid fields. title: Field required');
  });

  it('uses the plain message for other errors', () => {
    expect(errorText({ code: 'EMAIL_TAKEN', message: 'Email taken.', details: [] })).toBe('Email taken.');
  });
});

describe('account access errors (api-contract.md section 3)', () => {
  it('sends an official who is not approved to their application page', async () => {
    vi.stubGlobal('fetch', respondWith(403, { error: { code: 'ACCOUNT_NOT_APPROVED', message: 'Not approved.' } }));
    authStorage.setToken('tok');

    await apiRequest('/reports');

    expect(window.location.href).toBe('/account/pending');
    expect(authStorage.getToken()).toBe('tok'); // still signed in: they can read their status
  });

  it('sends an admin to the admin page', async () => {
    vi.stubGlobal('fetch', respondWith(403, { error: { code: 'ADMIN_ACCOUNT', message: 'Admin.' } }));

    await apiRequest('/reports');

    expect(window.location.href).toBe('/admin');
  });

  it('leaves other 403s, like a wrong sign-in choice, to the page', async () => {
    vi.stubGlobal('fetch', respondWith(403, { error: { code: 'WRONG_ACCOUNT_TYPE', message: 'This is a citizen account.' } }));

    const res = await apiRequest('/auth/login', { method: 'POST', json: {} });

    expect(window.location.href).toBe('');
    expect(res.error.code).toBe('WRONG_ACCOUNT_TYPE');
  });
});

describe('late replies to an earlier session', () => {
  it('ignore a 401 for a request sent before someone else signed in', async () => {
    // The official's page asks for a report, then they sign out and a citizen
    // signs in before the answer arrives.
    authStorage.setToken('official-token');
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async () => {
        authStorage.setToken('citizen-token');
        authStorage.setUser({ role: 'citizen' });
        return { ok: false, status: 401, json: async () => ({ error: { code: 'INVALID_TOKEN', message: 'x' } }) };
      })
    );

    const res = await apiRequest('/reports/r1');

    expect(res.ok).toBe(false);
    expect(authStorage.getToken()).toBe('citizen-token'); // the citizen stays signed in
    expect(window.location.href).toBe('');
  });

  it('ignore an ACCOUNT_NOT_APPROVED for an earlier session', async () => {
    authStorage.setToken('old');
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async () => {
        authStorage.setToken('new');
        return { ok: false, status: 403, json: async () => ({ error: { code: 'ACCOUNT_NOT_APPROVED', message: 'x' } }) };
      })
    );

    await apiRequest('/reports');

    expect(window.location.href).toBe('');
  });
});

describe('getApiBaseUrl, setApiBaseUrl, resetApiBaseUrl', () => {
  it('detects localhost automatically when no override or env is set', () => {
    resetApiBaseUrl();
    window.location = { protocol: 'http:', hostname: 'localhost', port: '5173', pathname: '/' };
    expect(getApiBaseUrl()).toBe('http://localhost:8000');
    expect(getApiBaseUrlInfo()).toEqual({ url: 'http://localhost:8000', source: 'runtime' });
  });

  it('detects 127.0.0.1 automatically', () => {
    resetApiBaseUrl();
    window.location = { protocol: 'http:', hostname: '127.0.0.1', port: '5173', pathname: '/' };
    expect(getApiBaseUrl()).toBe('http://127.0.0.1:8000');
  });

  it('detects LAN IP addresses dynamically without hardcoding', () => {
    resetApiBaseUrl();
    window.location = { protocol: 'http:', hostname: '192.168.1.20', port: '5173', pathname: '/' };
    expect(getApiBaseUrl()).toBe('http://192.168.1.20:8000');

    window.location = { protocol: 'http:', hostname: '10.50.1.143', port: '5173', pathname: '/' };
    expect(getApiBaseUrl()).toBe('http://10.50.1.143:8000');
  });

  it('detects LAN hostnames dynamically', () => {
    resetApiBaseUrl();
    window.location = { protocol: 'http:', hostname: 'macbook-pro.local', port: '5173', pathname: '/' };
    expect(getApiBaseUrl()).toBe('http://macbook-pro.local:8000');
  });

  it('preserves HTTPS and avoids mixed-content HTTP downgrades', () => {
    resetApiBaseUrl();
    window.location = { protocol: 'https:', hostname: 'civicfix.example.com', port: '', pathname: '/' };
    expect(getApiBaseUrl()).toBe('https://civicfix.example.com');

    window.location = { protocol: 'https:', hostname: '192.168.1.20', port: '5173', pathname: '/' };
    expect(getApiBaseUrl()).toBe('https://192.168.1.20:8000');
  });

  it('falls back to http://localhost:8000 when window.location is unavailable or non-HTTP(S)', () => {
    window.location = { protocol: 'capacitor:', hostname: 'localhost', port: '', pathname: '/' };
    expect(detectRuntimeApiBaseUrl()).toBe('http://localhost:8000');

    vi.stubGlobal('window', undefined);
    expect(getApiBaseUrl()).toBe('http://localhost:8000');
  });

  it('uses VITE_API_BASE_URL over automatic runtime detection', () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.civicfix.example.com/');
    window.location = { protocol: 'http:', hostname: '192.168.1.20', port: '5173', pathname: '/' };
    expect(getApiBaseUrlInfo()).toEqual({
      url: 'https://api.civicfix.example.com',
      source: 'env',
    });
  });

  it('prioritizes localStorage override over VITE_API_BASE_URL and runtime detection', () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.civicfix.example.com');
    setApiBaseUrl('http://192.168.1.150:8000/');
    expect(getApiBaseUrlInfo()).toEqual({
      url: 'http://192.168.1.150:8000',
      source: 'localStorage',
    });
  });

  it('ignores invalid localStorage overrides and rejects invalid setApiBaseUrl calls', () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});
    localStorage.setItem('civicfix_api_base_url', 'not-a-valid-url');
    window.location = { protocol: 'http:', hostname: '127.0.0.1', port: '5173', pathname: '/' };

    expect(getApiBaseUrl()).toBe('http://127.0.0.1:8000');
    expect(setApiBaseUrl('ftp://bad-scheme.local:8000')).toBe(false);
    expect(normalizeApiBaseUrl('javascript:alert(1)')).toBeNull();
    warnSpy.mockRestore();
  });

  it('resets runtime override back to env or runtime detection', () => {
    setApiBaseUrl('http://10.0.0.5:8000');
    expect(getApiBaseUrl()).toBe('http://10.0.0.5:8000');
    resetApiBaseUrl();
    expect(getApiBaseUrl()).toBe('http://localhost:8000');
  });

  it('distinguishes timeout errors from general network errors', async () => {
    const abortErr = new Error('The operation was aborted.');
    abortErr.name = 'AbortError';
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(abortErr));

    const res = await apiRequest('/reports');
    expect(res.ok).toBe(false);
    expect(res.status).toBe(0);
    expect(res.error.code).toBe('REQUEST_TIMEOUT');
  });

  it('provides an actionable diagnostic error on mobile devices targeting localhost', async () => {
    resetApiBaseUrl();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    window.navigator = { userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)' };

    const res = await apiRequest('/reports');

    expect(res.ok).toBe(false);
    expect(res.error.message).toContain("On a physical device, 'localhost' refers to the phone itself.");
    expect(res.error.message).toContain('Please set VITE_API_BASE_URL in frontend/.env to your Mac\'s LAN IP');
  });
});