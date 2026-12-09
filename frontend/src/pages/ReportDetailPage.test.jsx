import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import ReportDetailPage from './ReportDetailPage';
import * as authService from '../services/authService';
import * as reportService from '../services/reportService';
import * as visionService from '../services/visionService';

vi.mock('../context/ToastContext', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../components/layout/DashboardLayout', () => ({
  default: ({ title, children }) => (
    <div data-testid="dashboard-layout">
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

vi.mock('../services/authService', () => ({
  getActiveRole: vi.fn(),
  getCurrentUser: vi.fn(() => ({ id: 'u1', name: 'Citizen User', role: 'citizen' })),
  signOutUser: vi.fn(),
}));

vi.mock('../services/reportService', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    getReport: vi.fn(),
    listReportEvents: vi.fn(),
    listEvidence: vi.fn(),
    listDrafts: vi.fn(),
    getLatestAnalysis: vi.fn(),
    listAuthorities: vi.fn(),
    fetchEvidenceFile: vi.fn(),
  };
});

vi.mock('../services/visionService', () => ({
  getReportAuthenticityHistory: vi.fn(),
}));

const SAMPLE_REPORT = {
  id: 'rep-123',
  title: 'Pothole near Sector 17 market',
  description: 'Large waterlogged pothole on the main road.',
  category: 'road_damage',
  status: 'reported',
  location_text: 'Sector 17, Chandigarh',
  latitude: 30.7333,
  longitude: 76.7794,
  submission_status: 'not_submitted',
  shared_at: '2026-12-01T10:00:00Z',
  show_name: false,
  human_review_status: 'NOT_REQUIRED',
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const SAMPLE_AUTH_HISTORY = [
  {
    id: 'auth-1',
    report_id: 'rep-123',
    evidence_id: 'ev-1',
    image_sha256: 'abc123',
    provenance_status: 'NOT_CONFIGURED',
    dda_status: 'NO_AI_GENERATION_SIGNAL',
    dda_ai_score: 0.165,
    dda_real_score: 0.835,
    dda_calibrated: false,
    fusion_decision: 'NO_AI_SIGNAL_DETECTED',
    manual_review_required: true,
    verification_timestamp: '2026-12-01T10:00:00Z',
  },
];

describe('ReportDetailPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    reportService.getReport.mockResolvedValue({ ok: true, data: SAMPLE_REPORT });
    reportService.listReportEvents.mockResolvedValue({ ok: true, data: { items: [] } });
    reportService.listEvidence.mockResolvedValue({ ok: true, data: { items: [] } });
    reportService.listDrafts.mockResolvedValue({ ok: true, data: { items: [] } });
    reportService.getLatestAnalysis.mockResolvedValue({ ok: false, error: { code: 'ANALYSIS_NOT_FOUND' } });
    reportService.listAuthorities.mockResolvedValue({ ok: true, data: { items: [] } });
    visionService.getReportAuthenticityHistory.mockResolvedValue({
      ok: true,
      data: SAMPLE_AUTH_HISTORY,
    });
  });

  it('displays full report details for citizens without Image Authenticity Verification section', async () => {
    authService.getActiveRole.mockReturnValue('citizen');

    render(
      <MemoryRouter initialEntries={['/citizen/reports/rep-123']}>
        <Routes>
          <Route path="/citizen/reports/:id" element={<ReportDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Pothole near Sector 17 market')).toBeTruthy();
    });
    expect(screen.getByTestId('citizen-unified-report')).toBeTruthy();
    expect(screen.getByText('Report Details')).toBeTruthy();
    expect(screen.getByText('Photos')).toBeTruthy();
    expect(screen.getByText('Sharing with neighbours')).toBeTruthy();
    expect(screen.getByText('Report History')).toBeTruthy();
    expect(screen.getByText('Large waterlogged pothole on the main road.')).toBeTruthy();
    expect(screen.getByText('Sector 17, Chandigarh')).toBeTruthy();
    expect(screen.getByText(/30\.7333, 76\.7794/)).toBeTruthy();
    expect(visionService.getReportAuthenticityHistory).not.toHaveBeenCalled();
    expect(screen.queryByText('Image Authenticity Verification')).toBeNull();
    expect(screen.queryByText(/AI suggestion/i)).toBeNull();
    expect(screen.queryByText(/Complaint draft/i)).toBeNull();
  });

  it('keeps Image Authenticity Verification section visible for officials', async () => {
    authService.getActiveRole.mockReturnValue('official');

    render(
      <MemoryRouter initialEntries={['/official/reports/rep-123']}>
        <Routes>
          <Route path="/official/reports/:id" element={<ReportDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Image Authenticity Verification')).toBeTruthy();
    });
    expect(visionService.getReportAuthenticityHistory).toHaveBeenCalledWith('rep-123');
  });
});
