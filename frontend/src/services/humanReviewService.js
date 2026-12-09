import { apiFetchObjectUrl, apiRequest } from './apiClient';

const base = '/human-review/reports';
const itemUrl = (reportId) => `${base}/${encodeURIComponent(reportId)}`;

export function listHumanReviewReports({
  status = 'PENDING',
  category,
  search,
  page = 1,
  pageSize = 50,
} = {}) {
  const query = new URLSearchParams({
    status,
    page: String(page),
    page_size: String(pageSize),
  });
  if (category && category !== 'all') query.set('category', category);
  if (search && search.trim()) query.set('search', search.trim());
  return apiRequest(`${base}?${query}`);
}

export function getHumanReviewDetail(reportId) {
  return apiRequest(itemUrl(reportId));
}

export function approveHumanReview(reportId, note) {
  const json = note && note.trim() ? { note: note.trim() } : {};
  return apiRequest(`${itemUrl(reportId)}/approve`, {
    method: 'POST',
    json,
  });
}

export function rejectHumanReview(reportId, rejectionReason, note) {
  const json = { rejection_reason: rejectionReason.trim() };
  if (note && note.trim()) json.note = note.trim();
  return apiRequest(`${itemUrl(reportId)}/reject`, {
    method: 'POST',
    json,
  });
}

export function addHumanReviewNote(reportId, note) {
  return apiRequest(`${itemUrl(reportId)}/notes`, {
    method: 'POST',
    json: { note: note.trim() },
  });
}

export function getHumanReviewHistory(reportId) {
  return apiRequest(`${itemUrl(reportId)}/history`);
}

export function fetchHumanReviewEvidenceFile(reportId, evidenceId) {
  return apiFetchObjectUrl(
    `${itemUrl(reportId)}/evidence/${encodeURIComponent(evidenceId)}/file`
  );
}
