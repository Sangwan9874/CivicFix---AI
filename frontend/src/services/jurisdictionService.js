/**
 * src/services/jurisdictionService.js
 *
 * API client for jurisdiction management, GeoJSON boundary maps,
 * Super Admin official provisioning, unmapped complaint routing, and audit logs.
 */

import { apiRequest } from './apiClient';

export function listMyJurisdictions() {
  return apiRequest('/jurisdictions/mine');
}

export function listBoundaryMapFeatures() {
  return apiRequest('/jurisdictions/boundaries/map');
}

export function adminListJurisdictions(activeOnly = false) {
  const qs = activeOnly ? '?active_only=true' : '';
  return apiRequest(`/admin/jurisdictions${qs}`);
}

export function adminCreateJurisdiction(payload) {
  return apiRequest('/admin/jurisdictions', { method: 'POST', json: payload });
}

export function adminUpdateJurisdiction(jurisdictionId, payload) {
  return apiRequest(`/admin/jurisdictions/${jurisdictionId}`, { method: 'PATCH', json: payload });
}

export function adminListBoundaries(jurisdictionId) {
  return apiRequest(`/admin/jurisdictions/${jurisdictionId}/boundaries`);
}

export function adminUploadBoundary(jurisdictionId, { geojson, source }) {
  return apiRequest(`/admin/jurisdictions/${jurisdictionId}/boundaries`, {
    method: 'POST',
    json: { geojson, source: source || null },
  });
}

export function adminListOfficialAccounts() {
  return apiRequest('/admin/official-accounts');
}

export function adminCreateOfficialAccount(payload) {
  return apiRequest('/admin/official-accounts', { method: 'POST', json: payload });
}

export function adminSetOfficialAssignments(userId, payload) {
  return apiRequest(`/admin/official-accounts/${userId}/assignments`, {
    method: 'PUT',
    json: payload,
  });
}

export function adminTransferOfficial(userId, payload) {
  return apiRequest(`/admin/official-accounts/${userId}/transfer`, {
    method: 'POST',
    json: payload,
  });
}

export function adminSetOfficialStatus(userId, { is_active, note }) {
  return apiRequest(`/admin/official-accounts/${userId}/status`, {
    method: 'PATCH',
    json: { is_active, note: note || null },
  });
}

export function adminResetOfficialPassword(userId) {
  return apiRequest(`/admin/official-accounts/${userId}/reset-password`, {
    method: 'POST',
  });
}

export function adminListReports({ routingStatus, jurisdictionId, page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (routingStatus) params.set('routing_status', routingStatus);
  if (jurisdictionId) params.set('jurisdiction_id', jurisdictionId);
  return apiRequest(`/admin/reports?${params.toString()}`);
}

export function adminRouteReport(reportId, { jurisdiction_id, note }) {
  return apiRequest(`/admin/reports/${reportId}/route`, {
    method: 'POST',
    json: { jurisdiction_id, note: note || null },
  });
}

export function adminGetAnalytics() {
  return apiRequest('/admin/analytics');
}

export function adminListAuditLogs(limit = 50) {
  return apiRequest(`/admin/audit-logs?limit=${limit}`);
}

export function adminListIndiaStates(search = '') {
  const qs = search ? `?search=${encodeURIComponent(search)}` : '';
  return apiRequest(`/admin/india/states${qs}`);
}

export function adminUpdateIndiaState(stateId, isActive) {
  return apiRequest(`/admin/india/states/${stateId}`, {
    method: 'PATCH',
    json: { is_active: isActive },
  });
}

export function adminListStateDistricts(stateId) {
  return apiRequest(`/admin/india/states/${stateId}/districts`);
}

export function adminCreateDistrict(payload) {
  return apiRequest('/admin/india/districts', { method: 'POST', json: payload });
}

export function adminListDataSources() {
  return apiRequest('/admin/india/data-sources');
}

export function adminBulkImportCsv({ csv_text, dry_run = false }) {
  return apiRequest('/admin/india/import-csv', {
    method: 'POST',
    json: { csv_text, dry_run },
  });
}

export function adminBulkImportBoundaries(formData) {
  return apiRequest('/admin/india/import-boundaries', {
    method: 'POST',
    body: formData,
  });
}

export function adminListPendingBoundaries() {
  return apiRequest('/admin/india/boundaries/pending');
}

export function adminVerifyBoundary(boundaryId, { verification_status, verification_notes }) {
  return apiRequest(`/admin/boundaries/${boundaryId}/verify`, {
    method: 'POST',
    json: { verification_status, verification_notes: verification_notes || null },
  });
}

export function adminGetPanIndiaCoverage() {
  return apiRequest('/admin/india/coverage');
}

export function adminImportLgdBatch(formData) {
  return apiRequest('/admin/india/import-lgd-batch', {
    method: 'POST',
    body: formData,
  });
}

export function adminListImportHistory() {
  return apiRequest('/admin/india/import-history');
}

export function listInstitutions() {
  return apiRequest('/institutions');
}

export function getUniversityDashboard() {
  return apiRequest('/university/dashboard');
}

export function adminGetProvisioningMetadata() {
  return apiRequest('/admin/provisioning/metadata');
}

export function adminPreviewOfficialIds({ state_code, district_code, authority_code }) {
  const qs = new URLSearchParams({ state_code, district_code, authority_code }).toString();
  return apiRequest(`/admin/provisioning/preview-ids?${qs}`);
}

export function adminCreateManualBoundary(jurisdictionId, { geojson, source, source_crs }) {
  return apiRequest(`/admin/jurisdictions/${jurisdictionId}/manual-boundary`, {
    method: 'POST',
    json: { geojson, source: source || null, source_crs: source_crs || 'EPSG:4326' },
  });
}

export function adminGetOfficialBoundary(userId) {
  return apiRequest(`/admin/official-accounts/${userId}/boundary`);
}

export function adminSaveOfficialBoundary(userId, { geojson, source_crs }) {
  return apiRequest(`/admin/official-accounts/${userId}/boundary`, {
    method: 'POST',
    json: { geojson, source_crs: source_crs || 'EPSG:4326' },
  });
}

export function adminListLockedBoundaries(excludeJurisdictionId = null) {
  const qs = excludeJurisdictionId
    ? `?exclude_jurisdiction_id=${encodeURIComponent(excludeJurisdictionId)}`
    : '';
  return apiRequest(`/admin/boundaries/locked${qs}`);
}

export function adminParseBoundaryPreview(formData) {
  return apiRequest('/admin/boundaries/parse-preview', {
    method: 'POST',
    body: formData,
  });
}

export function adminDeleteOfficialAccount(userId) {
  return apiRequest(`/admin/official-accounts/${userId}`, {
    method: 'DELETE',
  });
}

export function checkJurisdictionCoverage(latitude, longitude) {
  const qs = new URLSearchParams({
    latitude: String(latitude),
    longitude: String(longitude),
  }).toString();
  return apiRequest(`/jurisdictions/check-coverage?${qs}`);
}

export function listLocationStates() {
  return apiRequest('/locations/states');
}

export function listLocationDistricts(stateCode) {
  return apiRequest(`/locations/districts?state_code=${encodeURIComponent(stateCode)}`);
}
