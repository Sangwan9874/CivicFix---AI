import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import IndiaJurisdictionPanel from './IndiaJurisdictionPanel';
import ToastProvider from '../feedback/ToastProvider';

vi.mock('../../services/jurisdictionService', () => ({
  adminGetPanIndiaCoverage: vi.fn().mockResolvedValue({
    ok: true,
    data: {
      total_states: 36,
      states_with_verified_boundaries: 1,
      total_districts: 2,
      total_authorities: 3,
      authorities_with_verified_boundaries: 1,
      authorities_missing_boundaries: 1,
      pending_boundary_verifications: 1,
      coverage_percentage: 33.33,
      coverage_denominator_note: 'Verified / Total active authorities.',
      by_state: [],
    },
  }),
  adminListIndiaStates: vi.fn().mockResolvedValue({
    ok: true,
    data: [
      {
        id: 'st-1',
        name: 'Punjab',
        state_type: 'state',
        lgd_code: '03',
        iso_code: 'IN-PB',
        is_active: true,
        district_count: 1,
        authority_count: 1,
        verified_authority_count: 1,
      },
    ],
  }),
  adminListDataSources: vi.fn().mockResolvedValue({
    ok: true,
    data: [
      {
        id: 'ds-1',
        name: 'Local Government Directory (LGD)',
        source_type: 'official_government',
        url: 'https://lgdirectory.gov.in/',
        license_terms: 'Gov Open Data',
        coverage_notes: 'Official LGD registry',
        requires_manual_verification: true,
        is_active: true,
      },
    ],
  }),
  adminListPendingBoundaries: vi.fn().mockResolvedValue({
    ok: true,
    data: [
      {
        id: 'bnd-1',
        jurisdiction_id: 'jur-1',
        jurisdiction_name: 'Municipal Council Banur',
        jurisdiction_code: 'PB-BANUR',
        state: 'Punjab',
        district: 'SAS Nagar',
        version: 1,
        source: 'LGD',
        source_crs: 'EPSG:4326',
        license_terms: null,
        verification_status: 'PENDING',
        has_overlap: false,
      },
    ],
  }),
  adminListImportHistory: vi.fn().mockResolvedValue({
    ok: true,
    data: [],
  }),
}));

describe('IndiaJurisdictionPanel', () => {
  it('renders Pan-India coverage KPIs, States/UTs, pending boundaries, and data source registry', async () => {
    render(
      <ToastProvider>
        <IndiaJurisdictionPanel />
      </ToastProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('33.33%')).toBeDefined();
    });
    expect(screen.getByText('Punjab')).toBeDefined();
    expect(screen.getByText(/Municipal Council Banur/i)).toBeDefined();
    expect(screen.getByText('Local Government Directory (LGD)')).toBeDefined();
  });
});
