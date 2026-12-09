import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import FilterBar from './FilterBar';

describe('FilterBar', () => {
  const defaultFilters = [
    {
      id: 'status',
      label: 'Filter by status',
      menuTitle: 'Report status',
      value: 'open',
      onChange: vi.fn(),
      options: [
        { value: 'open', label: 'Open reports', count: 24 },
        { value: 'all', label: 'All statuses', count: 156 },
        { value: 'reported', label: 'Reported', count: 42 },
      ],
    },
    {
      id: 'category',
      label: 'Filter by category',
      menuTitle: 'Category',
      value: 'all',
      onChange: vi.fn(),
      options: [
        { value: 'all', label: 'All categories', count: 156 },
        { value: 'road_damage', label: 'Road damage', count: 12 },
      ],
    },
    {
      id: 'sort',
      label: 'Sort by date',
      menuTitle: 'Sort order',
      value: 'newest',
      onChange: vi.fn(),
      options: [
        { value: 'newest', label: 'Newest first' },
        { value: 'oldest', label: 'Oldest first' },
      ],
    },
  ];

  it('renders search input, dropdown triggers, reset button, and results count', () => {
    const onSearchChange = vi.fn();
    const onReset = vi.fn();

    render(
      <FilterBar
        searchQuery=""
        onSearchChange={onSearchChange}
        searchPlaceholder="Search by title, description or place..."
        filters={defaultFilters}
        onReset={onReset}
        totalResults={5}
      />,
    );

    expect(screen.getByRole('search', { name: 'Filter reports' })).toBeTruthy();

    const searchInput = screen.getByPlaceholderText(
      'Search by title, description or place...',
    );
    expect(searchInput).toBeTruthy();

    const statusTrigger = screen.getByRole('button', { name: 'Filter by status' });
    expect(statusTrigger.textContent).toContain('Open reports');
    expect(statusTrigger.getAttribute('aria-expanded')).toBe('false');

    const categoryTrigger = screen.getByRole('button', { name: 'Filter by category' });
    expect(categoryTrigger.textContent).toContain('All categories');

    const sortTrigger = screen.getByRole('button', { name: 'Sort by date' });
    expect(sortTrigger.textContent).toContain('Newest first');

    expect(screen.getByRole('button', { name: 'Reset' })).toBeTruthy();
    expect(screen.getByText('5 matches')).toBeTruthy();
  });

  it('opens rich listbox menu with header and option counts, and selects via click or keyboard', () => {
    const onSearchChange = vi.fn();
    const onReset = vi.fn();
    const onStatusChange = vi.fn();
    const filters = [
      { ...defaultFilters[0], onChange: onStatusChange },
      defaultFilters[1],
      defaultFilters[2],
    ];

    render(
      <FilterBar
        searchQuery="pothole"
        onSearchChange={onSearchChange}
        searchPlaceholder="Search by title, description or place..."
        filters={filters}
        onReset={onReset}
        totalResults={1}
      />,
    );

    expect(screen.getByText('1 match')).toBeTruthy();

    const statusTrigger = screen.getByRole('button', { name: 'Filter by status' });
    fireEvent.click(statusTrigger);

    expect(statusTrigger.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByText('Report status')).toBeTruthy();
    expect(screen.getByRole('listbox', { name: 'Filter by status' })).toBeTruthy();
    expect(screen.getByText('24')).toBeTruthy();
    expect(screen.getByText('156')).toBeTruthy();
    expect(screen.getByText('42')).toBeTruthy();

    const reportedOption = screen.getByRole('option', { name: /Reported/i });
    fireEvent.click(reportedOption);
    expect(onStatusChange).toHaveBeenCalledWith('reported');
    expect(statusTrigger.getAttribute('aria-expanded')).toBe('false');

    fireEvent.change(
      screen.getByPlaceholderText('Search by title, description or place...'),
      { target: { value: 'streetlight' } },
    );
    expect(onSearchChange).toHaveBeenCalledWith('streetlight');

    fireEvent.click(screen.getByRole('button', { name: 'Clear search query' }));
    expect(onSearchChange).toHaveBeenCalledWith('');

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }));
    expect(onReset).toHaveBeenCalledTimes(1);
  });

  it('hides Reset and matches badge when search is empty and filters are at defaultValue', () => {
    const filtersWithDefaults = [
      { ...defaultFilters[0], defaultValue: 'open' },
      { ...defaultFilters[1], defaultValue: 'all' },
      { ...defaultFilters[2], defaultValue: 'newest' },
    ];

    render(
      <FilterBar
        searchQuery=""
        onSearchChange={vi.fn()}
        filters={filtersWithDefaults}
        onReset={vi.fn()}
        totalResults={5}
      />,
    );

    expect(screen.queryByRole('button', { name: 'Reset' })).toBeNull();
    expect(screen.queryByText('5 matches')).toBeNull();
  });
});
