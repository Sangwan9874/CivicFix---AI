import React, { useState } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { OTPVerification } from './otp-verify';

function ControlledOtpWrapper({ onVerify, onVerified, onError, onResend, onBack }) {
  const [code, setCode] = useState('');
  const [err, setErr] = useState('');
  return (
    <OTPVerification
      email="citizen@example.com"
      value={code}
      onChange={(next) => {
        setCode(next);
        if (next) setErr('');
      }}
      onVerify={onVerify}
      onVerified={onVerified}
      onError={(e) => {
        setErr(e?.message || 'Invalid code');
        onError?.(e);
      }}
      error={err}
      onResend={onResend}
      onBack={onBack}
    />
  );
}

describe('OTPVerification auto-verify & animation', () => {
  beforeEach(() => {
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: query.includes('prefers-reduced-motion'),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
  });

  it('does not verify on digits 1-5, auto-verifies once on digit 6, and shows Email Verified Successfully', async () => {
    const onVerify = vi.fn().mockResolvedValue({ ok: true, user: { role: 'citizen' } });
    const onVerified = vi.fn();

    render(<ControlledOtpWrapper onVerify={onVerify} onVerified={onVerified} />);

    for (let i = 1; i <= 5; i += 1) {
      fireEvent.change(screen.getByLabelText(`Digit ${i} of 6`), { target: { value: String(i) } });
    }
    expect(onVerify).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText('Digit 6 of 6'), { target: { value: '6' } });

    expect(onVerify).toHaveBeenCalledTimes(1);
    expect(onVerify).toHaveBeenCalledWith('123456');

    await waitFor(() => {
      expect(screen.getByText('Email Verified Successfully')).toBeDefined();
    });
    await waitFor(() => {
      expect(onVerified).toHaveBeenCalledTimes(1);
    });
  });

  it('clears OTP, focuses first input, shows error, and allows retry on invalid OTP', async () => {
    const onVerify = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, error: { message: 'Verification code is invalid or has expired.' } })
      .mockResolvedValueOnce({ ok: true, user: { role: 'citizen' } });
    const onVerified = vi.fn();

    render(<ControlledOtpWrapper onVerify={onVerify} onVerified={onVerified} />);

    // Paste a 6-digit wrong OTP
    const firstInput = screen.getByLabelText('Digit 1 of 6');
    fireEvent.paste(firstInput, {
      clipboardData: { getData: () => '000000' },
    });

    await waitFor(() => {
      expect(screen.getByText('Verification code is invalid or has expired.')).toBeDefined();
    });
    expect(screen.getByLabelText('Digit 1 of 6').value).toBe('');
    expect(document.activeElement).toBe(screen.getByLabelText('Digit 1 of 6'));

    // Retry with valid OTP
    fireEvent.paste(screen.getByLabelText('Digit 1 of 6'), {
      clipboardData: { getData: () => '654321' },
    });

    await waitFor(() => {
      expect(onVerified).toHaveBeenCalledTimes(1);
    });
    expect(onVerify).toHaveBeenCalledTimes(2);
  });
});
