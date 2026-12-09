import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AuthLayout from './AuthLayout';
import { ThemeProvider } from '../context/ThemeProvider';

function renderWithProviders(ui) {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        {ui}
      </ThemeProvider>
    </MemoryRouter>
  );
}

describe('AuthLayout Responsive Header & Layout Tests', () => {
  beforeEach(() => {
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
  });

  it('renders mobile split auth layout with Home button and ThemeToggle, without CivicFix AI logo above the card', () => {
    renderWithProviders(
      <AuthLayout illustrationSide="left" pageKey="login">
        <div>Login Form Body</div>
      </AuthLayout>
    );

    const homeLink = screen.getByRole('link', { name: /home/i });
    expect(homeLink).toBeDefined();

    const themeButton = screen.getByRole('button', { name: /switch to dark mode|switch to light mode/i });
    expect(themeButton).toBeDefined();

    expect(screen.queryByText('CivicFix AI')).toBeNull();
    expect(screen.getByText('Login Form Body')).toBeDefined();
  });

  it('omits CivicFix AI logo, Enrollment, Platform, and subtitle badges on signup page', () => {
    renderWithProviders(
      <AuthLayout illustrationSide="left" pageKey="signup">
        <div>Signup Form Body</div>
      </AuthLayout>
    );

    expect(screen.queryByText('Enrollment')).toBeNull();
    expect(screen.queryByText('Platform')).toBeNull();
    expect(screen.queryByText('Civic issue reporting')).toBeNull();
    expect(screen.queryByText('CivicFix AI')).toBeNull();
  });

  it('renders desktop split layout without CivicFix AI logo above the card', () => {
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: query.includes('min-width: 1024px'),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));

    renderWithProviders(
      <AuthLayout illustrationSide="left" pageKey="login">
        <div>Desktop Form Body</div>
      </AuthLayout>
    );

    expect(screen.getByText('Desktop Form Body')).toBeDefined();
    expect(screen.queryByText('CivicFix AI')).toBeNull();
  });
});
