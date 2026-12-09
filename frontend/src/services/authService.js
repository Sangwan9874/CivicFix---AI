/**
 * src/services/authService.js
 *
 * Login, registration and the current user (api-contract.md section 3).
 *
 * Our POST /auth/login returns only { access_token, token_type }, so after
 * logging in we call GET /auth/me to learn the user's name and role.
 * The role stored here only decides which screens to show; the backend
 * checks permissions on every request.
 */

import { apiRequest, authStorage, getApiBaseUrl } from './apiClient';
import { ROLES } from '../constants/roles';

// Authenticates by email + password; backend detects the account's DB role automatically.
export async function loginUser({ email, password }) {
  const json = { email: email.trim(), password };
  const res = await apiRequest('/auth/login', { method: 'POST', json });
  if (!res.ok) return res;

  authStorage.setToken(res.data.access_token);
  const me = await fetchCurrentUser();
  if (!me.ok) {
    authStorage.clearSession();
    return me;
  }
  return { ok: true, user: me.data };
}

// Legacy direct registration (citizen-only).
export function registerUser({ name, email, password }) {
  return apiRequest('/auth/register', {
    method: 'POST',
    json: { name: name.trim(), email: email.trim(), password },
  });
}

// Step 1 of OTP-verified citizen registration: creates pending citizen & sends 6-digit OTP.
export function requestRegisterOtp({ name, email, password }) {
  return apiRequest('/auth/register/request-otp', {
    method: 'POST',
    json: { name: name.trim(), email: email.trim(), password },
  });
}

// Step 2 of OTP-verified citizen registration: verifies 6-digit OTP & signs citizen in.
export async function verifyRegisterOtp({ email, code }) {
  const res = await apiRequest('/auth/register/verify-otp', {
    method: 'POST',
    json: { email: email.trim(), code: code.trim() },
  });
  if (!res.ok) return res;

  authStorage.setToken(res.data.access_token);
  const me = await fetchCurrentUser();
  if (!me.ok) {
    authStorage.clearSession();
    return me;
  }
  return { ok: true, user: me.data };
}

// Requests a 6-digit OTP for passwordless login or password reset.
export function requestEmailOtp({ email, purpose = 'login' }) {
  return apiRequest('/auth/otp/request', {
    method: 'POST',
    json: { email: email.trim(), purpose },
  });
}

// Verifies a 6-digit login OTP and loads the user's DB role via GET /auth/me.
export async function verifyLoginOtp({ email, code }) {
  const res = await apiRequest('/auth/otp/verify', {
    method: 'POST',
    json: { email: email.trim(), code: code.trim() },
  });
  if (!res.ok) return res;

  authStorage.setToken(res.data.access_token);
  const me = await fetchCurrentUser();
  if (!me.ok) {
    authStorage.clearSession();
    return me;
  }
  return { ok: true, user: me.data };
}

// Confirms password reset using a 6-digit email OTP.
export function confirmPasswordReset({ email, code, newPassword }) {
  return apiRequest('/auth/password-reset/confirm', {
    method: 'POST',
    json: { email: email.trim(), code: code.trim(), new_password: newPassword },
  });
}

export function getGoogleAuthConfig() {
  return apiRequest('/auth/google/config');
}

export function getGoogleOAuthLoginUrl() {
  return `${getApiBaseUrl()}/api/v1/auth/google/login`;
}

// Completes OAuth 2.0 callback login when backend redirects with #google_token=<jwt>.
export async function completeGoogleOAuthToken(accessToken) {
  authStorage.setToken(accessToken);
  const me = await fetchCurrentUser();
  if (!me.ok) {
    authStorage.clearSession();
    return me;
  }
  return { ok: true, user: me.data };
}

// Exchanges a Google OAuth/OIDC ID token for a CivicFix session token.
export async function loginWithGoogle({ idToken }) {
  const res = await apiRequest('/auth/google', {
    method: 'POST',
    json: { id_token: idToken },
  });
  if (!res.ok) return res;

  authStorage.setToken(res.data.access_token);
  const me = await fetchCurrentUser();
  if (!me.ok) {
    authStorage.clearSession();
    return me;
  }
  return { ok: true, user: me.data };
}

// A pending or rejected official corrects their details and applies again.
export async function updateOfficialApplication({ department, jobTitle }) {
  const res = await apiRequest('/auth/me/official-application', {
    method: 'PUT',
    json: { official_department: department.trim(), official_job_title: jobTitle.trim() },
  });
  if (res.ok) authStorage.setUser(res.data);
  return res;
}

// GET /auth/me: refreshes the stored user (name, role, home location).
export async function fetchCurrentUser() {
  const res = await apiRequest('/auth/me');
  if (res.ok) authStorage.setUser(res.data);
  return res;
}

export function getCurrentUser() {
  return authStorage.getUser();
}

export function getActiveRole() {
  return authStorage.getUser()?.role || ROLES.CITIZEN;
}

export function signOutUser() {
  authStorage.clearSession();
}

// PATCH /auth/me: change your own name. The stored user is updated, so the
// sidebar and top bar show the new name at once.
export async function updateProfile({ name }) {
  const res = await apiRequest('/auth/me', { method: 'PATCH', json: { name: name.trim() } });
  if (res.ok) authStorage.setUser(res.data);
  return res;
}

// PUT /auth/me/password. A wrong current password is 400 CURRENT_PASSWORD_INCORRECT
// (not 401, so the user stays signed in). Success is 204 with no body.
export function changePassword({ currentPassword, newPassword }) {
  return apiRequest('/auth/me/password', {
    method: 'PUT',
    json: { current_password: currentPassword, new_password: newPassword },
  });
}

// The home location is private: it is only used to find nearby repairs to verify.
export async function saveHomeLocation({ latitude, longitude }) {
  const res = await apiRequest('/auth/me/home-location', {
    method: 'PUT',
    json: { latitude, longitude },
  });
  if (res.ok) authStorage.setUser(res.data);
  return res;
}

export async function clearHomeLocation() {
  const res = await apiRequest('/auth/me/home-location', { method: 'DELETE' });
  if (res.ok) authStorage.setUser(res.data);
  return res;
}
