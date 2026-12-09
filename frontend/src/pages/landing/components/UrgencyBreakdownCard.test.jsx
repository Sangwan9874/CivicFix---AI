import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import UrgencyBreakdownCard from './UrgencyBreakdownCard';

vi.mock('framer-motion', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    useReducedMotion: () => true,
    useInView: () => true,
  };
});

describe('UrgencyBreakdownCard', () => {
  it('renders default urgency factors with exact final scores and bar widths', () => {
    render(<UrgencyBreakdownCard />);

    expect(screen.getByText('Multi-Factor Urgency Breakdown')).toBeTruthy();
    expect(screen.getByText('Road Depth & Cavity Hazard')).toBeTruthy();
    expect(screen.getByText('Traffic Density Impact (Outer Ring Road)')).toBeTruthy();
    expect(screen.getByText('Weather & Rain Deterioration Factor')).toBeTruthy();

    const scores = screen.getAllByTestId('urgency-score').map((el) => el.textContent);
    expect(scores).toEqual(['94', '88', '76']);

    const bars = screen.getAllByTestId('urgency-bar');
    expect(bars.map((b) => b.style.width)).toEqual(['94%', '88%', '76%']);
  });

  it('supports dynamic metrics and clamps out-of-range values cleanly', () => {
    render(
      <UrgencyBreakdownCard
        metrics={[
          { id: 'm1', label: 'Dynamic Factor A', score: 62, tone: 'emerald' },
          { id: 'm2', label: 'Dynamic Factor B', score: 120, tone: 'amber' },
        ]}
      />
    );

    const scores = screen.getAllByTestId('urgency-score').map((el) => el.textContent);
    expect(scores).toEqual(['62', '100']);

    const bars = screen.getAllByTestId('urgency-bar');
    expect(bars.map((b) => b.style.width)).toEqual(['62%', '100%']);
  });
});
