import React, { StrictMode } from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import LoginPage from './LoginPage';
import SignUpPage from './SignUpPage';
import { ThemeProvider } from '../context/ThemeProvider';
import ToastProvider from '../components/feedback/ToastProvider';

vi.mock('../services/authService', async () => {
  const actual = await vi.importActual('../services/authService');
  return {
    ...actual,
    getGoogleAuthConfig: vi.fn().mockResolvedValue({ ok: true, data: { enabled: false, client_id: null } }),
    completeGoogleOAuthToken: vi.fn().mockResolvedValue({
      ok: true,
      user: { id: 'u1', name: 'Google Citizen', email: 'g@example.com', role: 'citizen', approval_status: 'approved' },
    }),
    requestRegisterOtp: vi.fn().mockResolvedValue({
      ok: true,
      data: { message: 'A 6-digit verification code has been sent to your email.', cooldown_seconds: 45 },
    }),
  };
});

function renderPage(ui) {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        <ToastProvider>{ui}</ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

describe('LoginPage & SignUpPage upgraded UI', () => {
  beforeEach(() => {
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
  });

  it('renders LoginPage without role selector or CivicFix logo above card, and includes Google + Email OTP + Forgot password', () => {
    renderPage(<LoginPage />);

    expect(screen.getByText('Sign in')).toBeDefined();
    expect(screen.queryByText('Sign in as')).toBeNull();
    expect(screen.queryByText('Citizen')).toBeNull();
    expect(screen.queryByText('Official')).toBeNull();
    expect(screen.queryByText('CivicFix AI')).toBeNull();

    expect(screen.getByRole('button', { name: /continue with google/i })).toBeDefined();
    expect(screen.getByRole('button', { name: /verify with email otp/i })).toBeDefined();
    expect(screen.getByRole('button', { name: /forgot password/i })).toBeDefined();
    expect(screen.getByLabelText(/remember me/i)).toBeDefined();
  });

  it('displays Google OAuth cancellation error from URL fragment on LoginPage', () => {
    window.history.replaceState(null, '', '/login#google_error=Google+sign-in+was+cancelled.');
    renderPage(<LoginPage />);
    expect(screen.getByText('Google sign-in was cancelled.')).toBeDefined();
    window.history.replaceState(null, '', '/');
  });

  it('completes Google OAuth callback in React StrictMode and redirects citizen to Citizen Dashboard', async () => {
    window.history.replaceState(null, '', '/login#google_token=mock-google-jwt');
    render(
      <StrictMode>
        <MemoryRouter initialEntries={['/login']}>
          <ThemeProvider>
            <ToastProvider>
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route path="/citizen/dashboard" element={<div>Citizen Dashboard</div>} />
              </Routes>
            </ToastProvider>
          </ThemeProvider>
        </MemoryRouter>
      </StrictMode>
    );

    await waitFor(() => {
      expect(screen.getByText('Citizen Dashboard')).toBeDefined();
    });
    window.history.replaceState(null, '', '/');
  });

  it('renders SignUpPage without role selector or CivicFix logo above card, and transitions to 6-digit OTP verification', async () => {
    renderPage(<SignUpPage />);

    expect(screen.getByRole('heading', { name: 'Create account' })).toBeDefined();
    expect(screen.queryByText('I am a')).toBeNull();
    expect(screen.queryByText('Official')).toBeNull();
    expect(screen.queryByText('CivicFix AI')).toBeNull();

    fireEvent.change(screen.getByLabelText(/^name$/i), { target: { value: 'Asha Citizen' } });
    fireEvent.change(screen.getByLabelText(/^email$/i), { target: { value: 'asha@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password$/i), { target: { value: 'StrongPass123' } });

    fireEvent.click(screen.getByRole('button', { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'OTP Verification' })).toBeDefined();
    });
    expect(screen.getByRole('dialog')).toBeDefined();
    expect(document.getElementById('otp-dialog-0')).toBeTruthy();
    expect(document.getElementById('otp-dialog-5')).toBeTruthy();
  });

  it('hides the 3D illustration section below 768px on mobile Login and SignUp', () => {
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));

    const { container: loginContainer } = renderPage(<LoginPage />);
    const loginIllusWrapper = loginContainer.querySelector('.hidden.md\\:flex');
    expect(loginIllusWrapper).toBeTruthy();

    const { container: signupContainer } = renderPage(<SignUpPage />);
    const signupIllusWrapper = signupContainer.querySelector('.hidden.md\\:flex');
    expect(signupIllusWrapper).toBeTruthy();
  });
});
