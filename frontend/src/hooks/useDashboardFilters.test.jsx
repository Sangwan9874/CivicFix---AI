import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { usePersistedViewMode, useUrlFilterState } from './useDashboardFilters';
import {
  saveReportRecoveryDraft,
  loadReportRecoveryDraft,
  clearReportRecoveryDraft,
} from '../utils/authenticity';

function TestFilterHarness() {
  const location = useLocation();
  const { getParam, getPage, updateParams, resetAll } = useUrlFilterState({
    q: '',
    status: 'open',
    category: 'all',
    sort: 'newest',
  });
  const [viewMode, setViewMode] = usePersistedViewMode(
    'test_view_mode',
    'grid',
    ['grid', 'table', 'map'],
  );

  return (
    <div>
      <span data-testid="search">{location.search}</span>
      <span data-testid="status">{getParam('status')}</span>
      <span data-testid="page">{getPage()}</span>
      <span data-testid="view">{viewMode}</span>
      <button type="button" onClick={() => updateParams({ status: 'resolved', q: 'road' })}>
        Filter
      </button>
      <button type="button" onClick={() => updateParams({ page: 3 }, { resetPage: false })}>
        Page3
      </button>
      <button type="button" onClick={resetAll}>
        Reset
      </button>
      <button type="button" onClick={() => setViewMode('map')}>
        MapMode
      </button>
    </div>
  );
}

describe('useDashboardFilters & offline draft persistence', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  it('syncs filter params with URL and persists viewMode in localStorage', () => {
    render(
      <MemoryRouter initialEntries={['/citizen/dashboard?status=in_progress&page=2']}>
        <TestFilterHarness />
      </MemoryRouter>,
    );

    expect(screen.getByTestId('status').textContent).toBe('in_progress');
    expect(screen.getByTestId('page').textContent).toBe('2');
    expect(screen.getByTestId('view').textContent).toBe('grid');

    fireEvent.click(screen.getByRole('button', { name: 'Page3' }));
    expect(screen.getByTestId('page').textContent).toBe('3');
    expect(screen.getByTestId('search').textContent).toContain('page=3');

    fireEvent.click(screen.getByRole('button', { name: 'Filter' }));
    expect(screen.getByTestId('status').textContent).toBe('resolved');
    expect(screen.getByTestId('page').textContent).toBe('1');
    expect(screen.getByTestId('search').textContent).toContain('status=resolved');
    expect(screen.getByTestId('search').textContent).toContain('q=road');

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }));
    expect(screen.getByTestId('status').textContent).toBe('open');
    expect(screen.getByTestId('search').textContent).toBe('');

    fireEvent.click(screen.getByRole('button', { name: 'MapMode' }));
    expect(screen.getByTestId('view').textContent).toBe('map');
    expect(localStorage.getItem('test_view_mode')).toBe('map');
  });

  it('persists offline report drafts in localStorage across sessionStorage clears', () => {
    saveReportRecoveryDraft({
      title: 'Broken streetlight on 5th Ave',
      description: 'Light has been out for 3 nights',
    });

    // Simulate mobile app restart where sessionStorage is cleared but localStorage persists
    sessionStorage.clear();
    const restored = loadReportRecoveryDraft();
    expect(restored).not.toBeNull();
    expect(restored.title).toBe('Broken streetlight on 5th Ave');
    expect(restored.description).toBe('Light has been out for 3 nights');

    clearReportRecoveryDraft();
    expect(loadReportRecoveryDraft()).toBeNull();
  });
});
