import React, { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { ShieldCheck } from 'lucide-react';

const STAGE1_CONNECT_MS = 420;
const STAGE2_COLLAPSE_MS = 520;
const SUCCESS_HOLD_MS = 650;

/**
 * OTPVerification
 * Six connected circular OTP nodes that illuminate sequentially, collapse and
 * stack at the center, and transform into a green checkmark badge on backend
 * verification.
 */
export function OTPVerification({
  length = 6,
  value = '',
  onChange,
  onVerify,
  onVerified,
  onError,
  disabled = false,
  error,
  email,
  cooldown = 0,
  onResend,
  onBack,
  backLabel = 'Change email',
  idPrefix = 'otp-digit',
  className = '',
}) {
  const inputRefs = useRef([]);
  const verifyingRef = useRef(false);
  const reduceMotion = useReducedMotion();

  // 'idle' | 'connecting' | 'collapsing' | 'success'
  const [phase, setPhase] = useState('idle');
  const [shakeKey, setShakeKey] = useState(0);
  const [submittedDigits, setSubmittedDigits] = useState([]);

  const digits = Array.from({ length }, (_, idx) => value[idx] || '');
  const isLocked = disabled || phase !== 'idle';

  useEffect(() => {
    if (phase === 'idle' && shakeKey > 0) {
      inputRefs.current[0]?.focus();
    }
  }, [phase, shakeKey]);

  const triggerAutoVerify = async (code, nextDigits) => {
    if (!onVerify || verifyingRef.current) return;
    verifyingRef.current = true;
    setSubmittedDigits(nextDigits);

    // Start backend verification immediately while animations play
    const verifyPromise = (async () => {
      try {
        return await onVerify(code);
      } catch (err) {
        return { ok: false, error: err };
      }
    })();

    if (!reduceMotion) {
      // Stage 1: Connected Circles illuminate sequentially
      setPhase('connecting');
      await new Promise((resolve) => setTimeout(resolve, STAGE1_CONNECT_MS));

      // Stage 2: Collapse & Stack into center
      setPhase('collapsing');
      const [result] = await Promise.all([
        verifyPromise,
        new Promise((resolve) => setTimeout(resolve, STAGE2_COLLAPSE_MS)),
      ]);

      if (result?.ok) {
        // Stage 3: Success Transformation
        setPhase('success');
        await new Promise((resolve) => setTimeout(resolve, SUCCESS_HOLD_MS));
        verifyingRef.current = false;
        onVerified?.(result);
      } else {
        verifyingRef.current = false;
        setPhase('idle');
        onChange?.('');
        setShakeKey((k) => k + 1);
        onError?.(result?.error);
      }
      return;
    }

    // Reduced-motion path: skip spatial collapse, still show clear status
    setPhase('collapsing');
    const result = await verifyPromise;
    if (result?.ok) {
      setPhase('success');
      await new Promise((resolve) => setTimeout(resolve, 150));
      verifyingRef.current = false;
      onVerified?.(result);
    } else {
      verifyingRef.current = false;
      setPhase('idle');
      onChange?.('');
      setShakeKey((k) => k + 1);
      onError?.(result?.error);
    }
  };

  const updateValue = (nextDigits) => {
    const joined = nextDigits.join('').slice(0, length);
    onChange?.(joined);
    if (joined.length === length && onVerify && !verifyingRef.current) {
      triggerAutoVerify(joined, nextDigits);
    }
  };

  const handleChange = (index, raw) => {
    if (isLocked) return;
    const cleaned = raw.replace(/\D/g, '');
    if (!cleaned) {
      const next = [...digits];
      next[index] = '';
      updateValue(next);
      return;
    }

    if (cleaned.length > 1) {
      const next = [...digits];
      for (let offset = 0; offset < cleaned.length && index + offset < length; offset += 1) {
        next[index + offset] = cleaned[offset];
      }
      const focusIdx = Math.min(index + cleaned.length, length - 1);
      if (next.join('').length < length) {
        inputRefs.current[focusIdx]?.focus();
      }
      updateValue(next);
      return;
    }

    const next = [...digits];
    next[index] = cleaned;
    if (index < length - 1) {
      inputRefs.current[index + 1]?.focus();
    }
    updateValue(next);
  };

  const handleKeyDown = (index, e) => {
    if (isLocked) return;
    if (e.key === 'Backspace') {
      if (digits[index]) {
        const next = [...digits];
        next[index] = '';
        updateValue(next);
      } else if (index > 0) {
        inputRefs.current[index - 1]?.focus();
      }
    } else if (e.key === 'ArrowLeft' && index > 0) {
      inputRefs.current[index - 1]?.focus();
    } else if (e.key === 'ArrowRight' && index < length - 1) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handlePaste = (e) => {
    if (isLocked) return;
    const pasted = e.clipboardData?.getData('text')?.replace(/\D/g, '') || '';
    if (!pasted) return;
    e.preventDefault();
    const next = Array.from({ length }, (_, i) => pasted[i] || '');
    const focusIdx = Math.min(pasted.length, length - 1);
    if (next.join('').length < length) {
      inputRefs.current[focusIdx]?.focus();
    }
    updateValue(next);
  };

  const isConnectingOrCollapsing = phase === 'connecting' || phase === 'collapsing';

  return (
    <div className={`w-full space-y-3 ${className}`}>
      {email && (
        <div className="flex items-center gap-2 text-xs text-muted px-1">
          <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" aria-hidden="true" />
          <span>
            Enter the {length}-digit code sent to{' '}
            <span className="font-semibold text-navy">{email}</span>
          </span>
        </div>
      )}

      {/* Idle: 6 circular OTP nodes connected by thin lines */}
      {phase === 'idle' && (
        <motion.div
          key={shakeKey}
          animate={
            shakeKey > 0 && !reduceMotion
              ? { x: [0, -7, 7, -5, 5, -2, 2, 0] }
              : { x: 0 }
          }
          transition={{ duration: 0.36, ease: 'easeInOut' }}
          className="flex items-center w-full py-1"
          role="group"
          aria-label={`${length}-digit verification code`}
        >
          {digits.map((digit, index) => {
            const isFilled = Boolean(digit);
            const nextFilled = Boolean(digits[index + 1]);
            return (
              <React.Fragment key={index}>
                <input
                  id={`${idPrefix}-${index}`}
                  ref={(el) => {
                    inputRefs.current[index] = el;
                  }}
                  type="text"
                  inputMode="numeric"
                  autoComplete={index === 0 ? 'one-time-code' : 'off'}
                  aria-label={`Digit ${index + 1} of ${length}`}
                  maxLength={length}
                  value={digit}
                  disabled={isLocked}
                  onChange={(e) => handleChange(index, e.target.value)}
                  onKeyDown={(e) => handleKeyDown(index, e)}
                  onPaste={handlePaste}
                  className={`w-10 h-10 sm:w-12 sm:h-12 shrink-0 rounded-full text-center text-base sm:text-lg font-bold border transition-all duration-150 focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-600 dark:focus:border-emerald-400 disabled:opacity-60 ${
                    error
                      ? 'border-red-400 dark:border-red-500 bg-white/85 dark:bg-[#131C2B]/85 text-navy'
                      : isFilled
                        ? 'border-emerald-500 bg-emerald-50/90 dark:bg-emerald-950/50 text-emerald-900 dark:text-emerald-100 shadow-[0_0_12px_rgba(16,185,129,0.18)]'
                        : 'border-border bg-white/80 dark:bg-[#131C2B]/80 text-navy hover:border-emerald-500/50'
                  }`}
                />
                {index < length - 1 && (
                  <div
                    aria-hidden="true"
                    className={`h-[2px] flex-1 mx-1 rounded-full transition-colors duration-200 ${
                      isFilled && nextFilled
                        ? 'bg-emerald-500/70'
                        : 'bg-border/70'
                    }`}
                  />
                )}
              </React.Fragment>
            );
          })}
        </motion.div>
      )}

      {/* Stage 1 (Connected Circles) -> Stage 2 (Collapse & Stack at Center) */}
      {isConnectingOrCollapsing && (
        <div
          className="flex flex-col items-center justify-center py-2 space-y-2.5"
          role="status"
          aria-live="polite"
        >
          <div className="relative flex items-center w-full py-1">
            {submittedDigits.map((digit, index) => {
              // Distance in node-steps toward the center (2.5 for 6 nodes)
              const centerOffset = (length - 1) / 2 - index;
              const isCollapsing = phase === 'collapsing';

              return (
                <React.Fragment key={index}>
                  <motion.div
                    initial={{
                      x: 0,
                      scale: 1,
                      opacity: 1,
                    }}
                    animate={
                      isCollapsing && !reduceMotion
                        ? {
                            x: `${centerOffset * 138}%`,
                            scale: index === length - 1 ? 1.08 : 0.96,
                            opacity: index === length - 1 ? 1 : 0.72,
                          }
                        : {
                            x: 0,
                            scale: 1.08,
                            opacity: 1,
                          }
                    }
                    transition={
                      isCollapsing
                        ? {
                            type: 'spring',
                            stiffness: 200,
                            damping: 22,
                            delay: index * 0.03,
                          }
                        : {
                            duration: 0.28,
                            delay: index * 0.055,
                            ease: 'easeOut',
                          }
                    }
                    style={{ zIndex: index + 1 }}
                    className="w-10 h-10 sm:w-12 sm:h-12 shrink-0 rounded-full border-2 border-emerald-500 bg-emerald-50 dark:bg-emerald-950/90 text-emerald-800 dark:text-emerald-200 text-base sm:text-lg font-extrabold flex items-center justify-center shadow-[0_0_18px_rgba(16,185,129,0.28)]"
                  >
                    {digit}
                  </motion.div>

                  {index < length - 1 && (
                    <div className="relative h-[2px] flex-1 mx-1 rounded-full bg-border/40 overflow-hidden">
                      <motion.div
                        aria-hidden="true"
                        initial={{ scaleX: 0, opacity: 1 }}
                        animate={
                          isCollapsing
                            ? { scaleX: 1, opacity: 0 }
                            : { scaleX: 1, opacity: 1 }
                        }
                        transition={{
                          duration: isCollapsing ? 0.18 : 0.22,
                          delay: isCollapsing ? 0 : index * 0.055,
                          ease: 'easeOut',
                        }}
                        style={{ originX: 0 }}
                        className="h-full w-full bg-gradient-to-r from-emerald-500 to-teal-500"
                      />
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>

          <span className="text-xs font-semibold text-emerald-800 dark:text-emerald-300 tracking-wide">
            Verifying code...
          </span>
        </div>
      )}

      {/* Stage 3: Single Green Circular Success Badge with White Tick */}
      {phase === 'success' && (
        <motion.div
          initial={reduceMotion ? false : { opacity: 0, scale: 0.85 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: reduceMotion ? 0 : 0.25, ease: 'easeOut' }}
          className="flex flex-col items-center justify-center py-2 space-y-2.5"
          role="status"
          aria-live="polite"
        >
          <div className="relative flex items-center justify-center">
            {!reduceMotion && (
              <motion.span
                aria-hidden="true"
                initial={{ scale: 0.9, opacity: 0.55 }}
                animate={{ scale: 1.45, opacity: 0 }}
                transition={{ duration: 0.75, ease: 'easeOut' }}
                className="absolute w-14 h-14 rounded-full bg-emerald-500/40"
              />
            )}
            <motion.div
              initial={reduceMotion ? false : { scale: 0.7 }}
              animate={{ scale: 1 }}
              transition={
                reduceMotion ? { duration: 0 } : { type: 'spring', stiffness: 260, damping: 18 }
              }
              className="w-14 h-14 rounded-full bg-gradient-to-br from-emerald-500 to-emerald-700 flex items-center justify-center shadow-[0_0_26px_rgba(16,185,129,0.4)]"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                className="w-7 h-7 text-white"
                aria-hidden="true"
              >
                <motion.path
                  d="M5 13l4 4L19 7"
                  stroke="currentColor"
                  strokeWidth={3}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  initial={reduceMotion ? { pathLength: 1 } : { pathLength: 0 }}
                  animate={{ pathLength: 1 }}
                  transition={{ duration: reduceMotion ? 0 : 0.35, delay: 0.08, ease: 'easeOut' }}
                />
              </svg>
            </motion.div>
          </div>
          <p className="text-sm font-bold text-emerald-800 dark:text-emerald-300">
            Email Verified Successfully
          </p>
        </motion.div>
      )}

      {error && phase === 'idle' && (
        <p role="alert" className="text-xs font-medium text-red-600 dark:text-red-400 px-1 text-left">
          {error}
        </p>
      )}

      {(onBack || onResend) && phase === 'idle' && (
        <div className="flex items-center justify-between px-1 text-xs pt-0.5">
          {onBack ? (
            <button
              type="button"
              onClick={onBack}
              className="font-medium text-muted hover:text-navy cursor-pointer"
            >
              {backLabel}
            </button>
          ) : (
            <span />
          )}
          {onResend && (
            <button
              type="button"
              disabled={isLocked || cooldown > 0}
              onClick={onResend}
              className="font-semibold text-emerald-700 dark:text-emerald-400 hover:underline disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend code'}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
