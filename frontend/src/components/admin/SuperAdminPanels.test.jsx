import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { OfficialAccountsPanel } from './SuperAdminPanels';
import * as jurisdictionService from '../../services/jurisdictionService';

vi.mock('../ui/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('./ManualBoundaryMap', () => ({
  default: ({ officialUserId }) => (
    <div data-testid="mock-boundary-editor">Editing boundary for {officialUserId}</div>
  ),
}));

vi.mock('../../services/jurisdictionService', () => ({
  adminListOfficialAccounts: vi.fn(),
  adminListJurisdictions: vi.fn(),
  adminGetProvisioningMetadata: vi.fn(),
  listLocationStates: vi.fn(),
  listLocationDistricts: vi.fn(),
  adminPreviewOfficialIds: vi.fn(),
  adminCreateOfficialAccount: vi.fn(),
  adminDeleteOfficialAccount: vi.fn(),
  adminSetOfficialAssignments: vi.fn(),
  adminResetOfficialPassword: vi.fn(),
  adminSetOfficialStatus: vi.fn(),
  adminListAuditLogs: vi.fn(),
  adminGetAnalytics: vi.fn(),
  adminListReports: vi.fn(),
  adminRouteReport: vi.fn(),
  adminUpdateJurisdiction: vi.fn(),
  listBoundaryMapFeatures: vi.fn(),
}));

const MOCK_JURISDICTIONS = [
  {
    id: 'chd-id',
    name: 'Chandigarh Municipal Corporation (DEMO)',
    code: 'DEMO-CH-CHD-276386',
    authority_type: 'municipal_corporation',
    is_active: true,
  },
  {
    id: 'chit-id',
    name: 'Chitkara University, Punjab (DEMO Campus)',
    code: 'DEMO-INST-CHITKARA',
    authority_type: 'institution',
    is_active: true,
  },
];

describe('OfficialAccountsPanel — Unassigned Provisioning, No Transfer, Assign Authority & Edit Boundary', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    jurisdictionService.adminListJurisdictions.mockResolvedValue({
      ok: true,
      data: MOCK_JURISDICTIONS,
    });
    jurisdictionService.adminGetProvisioningMetadata.mockResolvedValue({
      ok: true,
      data: { states: [], districts: [], designations: [{ name: 'Campus Grievance Officer' }] },
    });
    jurisdictionService.listLocationStates.mockResolvedValue({
      ok: true,
      data: [],
    });
    jurisdictionService.adminListOfficialAccounts.mockResolvedValue({
      ok: true,
      data: [
        {
          user_id: 'u-unassigned',
          name: 'Unassigned Officer',
          email: 'unassigned@chitkara.edu.in',
          official_login_id: 'official.pb.pat.unassigned.001',
          employee_id: 'PB-PAT-EMP-0001',
          designation: 'Campus Grievance Officer',
          is_active: true,
          must_change_password: true,
          primary_jurisdiction_id: null,
          assigned_jurisdictions: [],
        },
        {
          user_id: 'u-chitkara',
          name: 'Chitkara Officer',
          email: 'chitkara@chitkara.edu.in',
          official_login_id: 'official.pb.pat.chitkara.001',
          employee_id: 'PB-PAT-EMP-0002',
          designation: 'Campus Grievance Officer',
          is_active: true,
          must_change_password: false,
          primary_jurisdiction_id: 'chit-id',
          assigned_jurisdictions: [
            {
              id: 'chit-id',
              name: 'Chitkara University, Punjab (DEMO Campus)',
              code: 'DEMO-INST-CHITKARA',
              authority_type: 'institution',
            },
          ],
        },
      ],
    });
  });

  it('removes Transfer UI, creates official without jurisdiction, and separates Assign Authority & Edit Boundary', async () => {
    jurisdictionService.adminCreateOfficialAccount.mockResolvedValue({
      ok: true,
      data: {
        official: {
          user_id: 'u-new',
          name: 'New Official',
          email: 'new.official@chitkara.edu.in',
          official_login_id: 'official.pb.gen.unassigned.001',
          employee_id: 'PB-GEN-EMP-0001',
          designation: 'Municipal Officer',
          role: 'official',
          must_change_password: true,
          assigned_jurisdictions: [],
        },
        temporary_password: 'TempPass!123',
      },
    });

    render(<OfficialAccountsPanel />);

    // Wait for accounts to load
    await screen.findByText('Unassigned Officer');

    // Transfer dropdown & button must NOT exist
    expect(screen.queryByText('Transfer to...')).toBeNull();
    expect(screen.queryByRole('button', { name: /^Transfer$/i })).toBeNull();

    // Submitting without boundary configuration must be blocked
    fireEvent.change(screen.getByPlaceholderText('Full Name'), { target: { value: 'New Official' } });
    fireEvent.change(screen.getByPlaceholderText('Official Email Address'), {
      target: { value: 'new.official@chitkara.edu.in' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Create Official Account/i }));

    expect(
      await screen.findByText(/Validate the drawn, uploaded, or entered boundary geometry before saving\./i),
    ).toBeTruthy();
    expect(jurisdictionService.adminCreateOfficialAccount).not.toHaveBeenCalled();

    // Clicking Edit Boundary on unassigned official warns that authority must be assigned first
    const editButtons = screen.getAllByRole('button', { name: /Edit Boundary/i });
    fireEvent.click(editButtons[0]);
    expect(await screen.findByText(/No authority is assigned/i)).toBeTruthy();

    // Clicking Edit Boundary on assigned Chitkara official opens the boundary editor for that official
    fireEvent.click(editButtons[1]);
    expect(await screen.findByText('Editing boundary for u-chitkara')).toBeTruthy();
  });

  it('allows Super Admin to separately assign an Institution authority to an unassigned official', async () => {
    jurisdictionService.adminSetOfficialAssignments.mockResolvedValue({
      ok: true,
      data: { user_id: 'u-unassigned', primary_jurisdiction_id: 'chit-id' },
    });

    render(<OfficialAccountsPanel />);
    await screen.findByText('Unassigned Officer');

    fireEvent.click(screen.getByRole('button', { name: /Assign Authority/i }));

    const selects = screen.getAllByRole('combobox');
    // Authority Type select & Assigned Authority select (last two comboboxes in card)
    const authTypeSelect = selects[selects.length - 2];
    const authoritySelect = selects[selects.length - 1];
    fireEvent.change(authTypeSelect, { target: { value: 'institution' } });
    // Assigned Authority select (must only include institution, not Chandigarh)
    expect(screen.queryByText(/Chandigarh Municipal Corporation/i)).toBeNull();
    fireEvent.change(authoritySelect, { target: { value: 'chit-id' } });

    fireEvent.click(screen.getByRole('button', { name: /Save Authority/i }));

    await waitFor(() => {
      expect(jurisdictionService.adminSetOfficialAssignments).toHaveBeenCalledWith('u-unassigned', {
        jurisdiction_ids: ['chit-id'],
        primary_jurisdiction_id: 'chit-id',
        expected_authority_type: 'institution',
        include_children: false,
      });
    });
  });

  it('renders Jurisdiction Boundary Configuration permanently with Draw, Upload LGD/GIS, and Manual Coordinates inside provisioning form', async () => {
    render(<OfficialAccountsPanel />);
    await screen.findByText('Unassigned Officer');

    expect(screen.queryByRole('checkbox', { name: /Configure Jurisdiction Boundary Now/i })).toBeNull();
    expect(await screen.findByRole('button', { name: /A\. Draw Boundary on Map/i })).toBeTruthy();
    expect(screen.getByRole('button', { name: /B\. Upload LGD \/ GIS Data/i })).toBeTruthy();
    expect(screen.getByRole('button', { name: /C\. Enter Coordinates Manually/i })).toBeTruthy();
    expect(screen.queryByPlaceholderText('Department (optional)')).toBeNull();
    expect(screen.queryByPlaceholderText('External Govt Employee ID (optional)')).toBeNull();
  });

  it('allows Super Admin to permanently delete an official account after confirmation', async () => {
    jurisdictionService.adminDeleteOfficialAccount.mockResolvedValue({
      ok: true,
      data: { deleted: true, user_id: 'u-unassigned' },
    });

    render(<OfficialAccountsPanel />);
    await screen.findByText('Unassigned Officer');

    const deleteButtons = screen.getAllByRole('button', { name: /^Delete$/i });
    fireEvent.click(deleteButtons[0]);
    fireEvent.click(await screen.findByRole('button', { name: /Confirm Delete/i }));

    await waitFor(() => {
      expect(jurisdictionService.adminDeleteOfficialAccount).toHaveBeenCalledWith('u-unassigned');
    });
  });
});
