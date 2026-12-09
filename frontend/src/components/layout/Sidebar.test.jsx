import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Sidebar from './Sidebar';
import { ROLES } from '../../constants/roles';

vi.mock('../../hooks/useCurrentUser', () => ({
  useCurrentUser: () => ({ id: 'u1', name: 'Citizen User', email: 'c@example.com', role: 'citizen' }),
}));

vi.mock('../../context/ToastContext', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../CivicLogo3D', () => ({
  default: () => <div data-testid="logo" />,
}));

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Sidebar activeRole={ROLES.CITIZEN} />
    </MemoryRouter>
  );
}

describe('Sidebar citizen active navigation state', () => {
  it.each([
    ['/citizen/dashboard', 'My reports'],
    ['/citizen/reports/rep-123', 'My reports'],
    ['/citizen/nearby', 'Nearby issues'],
    ['/citizen/verifications', 'Verify repairs'],
    ['/citizen/report', 'Report new issue'],
  ])('highlights "%s" -> %s', (path, expectedActive) => {
    renderAt(path);

    const allLabels = ['My reports', 'Nearby issues', 'Verify repairs', 'Report new issue'];
    for (const label of allLabels) {
      const link = screen.getByText(label).closest('a');
      expect(link).toBeTruthy();
      if (label === expectedActive) {
        expect(link.className).toContain('text-white font-bold');
      } else {
        expect(link.className).not.toContain('text-white font-bold');
      }
    }
  });
});
