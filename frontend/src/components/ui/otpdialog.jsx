import React, { useEffect, useState } from 'react';
import { Button } from './button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from './dialog';
import { Input } from './input';

export default function OTPDialog({
  open,
  onOpenChange,
  email = 'example@email.com',
  length = 6,
  resendCooldown = 60,
  stepLabel = 'Step 1 of 1: Verify your account',
  triggerLabel = 'Verify OTP',
  onVerify,
  onResend,
  busy = false,
  error = '',
}) {
  const [otp, setOtp] = useState(() => Array(length).fill(''));
  const [message, setMessage] = useState('');
  const [timeLeft, setTimeLeft] = useState(resendCooldown);
  const [canResend, setCanResend] = useState(false);

  useEffect(() => {
    setOtp(Array(length).fill(''));
    setMessage('');
  }, [length, open]);

  useEffect(() => {
    setTimeLeft(resendCooldown);
    setCanResend(resendCooldown <= 0);
  }, [resendCooldown, open]);

  useEffect(() => {
    if (timeLeft <= 0) {
      setCanResend(true);
      return undefined;
    }
    const timer = setTimeout(() => setTimeLeft((t) => t - 1), 1000);
    return () => clearTimeout(timer);
  }, [timeLeft]);

  const handleChange = (value, index) => {
    if (/^\d?$/.test(value)) {
      const updated = [...otp];
      updated[index] = value;
      setOtp(updated);
      if (value && index < otp.length - 1) {
        document.getElementById(`otp-dialog-${index + 1}`)?.focus();
      }
    }
  };

  const handleKeyDown = (e, index) => {
    if (e.key === 'Backspace' && !otp[index] && index > 0) {
      document.getElementById(`otp-dialog-${index - 1}`)?.focus();
    }
  };

  const handleVerify = async () => {
    if (!otp.every((d) => d !== '')) {
      setMessage(`Please enter the complete ${length}-digit OTP.`);
      return;
    }
    const code = otp.join('');
    if (onVerify) {
      await onVerify(code);
    } else {
      setMessage('OTP verified successfully! You can now continue.');
    }
  };

  const handleResend = async () => {
    if (onResend) {
      await onResend();
    } else {
      setMessage('OTP has been resent to your email.');
    }
    setOtp(Array(length).fill(''));
    setTimeLeft(resendCooldown);
    setCanResend(false);
    document.getElementById('otp-dialog-0')?.focus();
  };

  const formatTime = (seconds) => {
    const m = Math.floor(seconds / 60)
      .toString()
      .padStart(2, '0');
    const s = (seconds % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  };

  const dialogProps = open !== undefined ? { open, onOpenChange } : {};

  return (
    <Dialog {...dialogProps}>
      {open === undefined && (
        <DialogTrigger asChild>
          <Button variant="outline">{triggerLabel}</Button>
        </DialogTrigger>
      )}
      <DialogContent className="sm:max-w-sm !rounded-xl p-6">
        <DialogHeader className="text-center mb-4">
          <DialogTitle className="text-lg font-semibold">OTP Verification</DialogTitle>
          <DialogDescription className="text-sm text-muted mt-1">
            Enter the {length}-digit code sent to <strong>{email}</strong>.
          </DialogDescription>
        </DialogHeader>

        {stepLabel && (
          <p className="text-center text-xs text-muted mb-4">{stepLabel}</p>
        )}

        <div className="flex justify-center gap-2 mb-4">
          {otp.map((digit, idx) => (
            <Input
              key={idx}
              id={`otp-dialog-${idx}`}
              inputMode="numeric"
              value={digit}
              onChange={(e) => handleChange(e.target.value, idx)}
              onKeyDown={(e) => handleKeyDown(e, idx)}
              className="w-11 h-12 text-center text-lg font-medium rounded-md border border-border focus:border-primary focus:ring-1 focus:ring-primary"
              maxLength={1}
              disabled={busy}
            />
          ))}
        </div>

        {!canResend && (
          <p className="text-center text-xs text-muted mb-2">
            You can resend OTP in <strong>{formatTime(timeLeft)}</strong>
          </p>
        )}

        <div className="flex flex-col gap-2">
          <Button className="w-full" onClick={handleVerify} disabled={busy}>
            {busy ? 'Verifying...' : 'Verify OTP'}
          </Button>

          <Button
            variant="outline"
            className="w-full flex justify-between items-center"
            onClick={handleResend}
            disabled={!canResend || busy}
          >
            {canResend ? 'Send Again' : 'Resend OTP'}
            {!canResend && (
              <span className="text-xs text-muted">{formatTime(timeLeft)}</span>
            )}
          </Button>
        </div>

        {(error || message) && (
          <p
            role={error ? 'alert' : undefined}
            className={`mt-3 text-center text-sm ${error ? 'text-rose-600 font-medium' : 'text-muted'}`}
          >
            {error || message}
          </p>
        )}
      </DialogContent>
    </Dialog>
  );
}
