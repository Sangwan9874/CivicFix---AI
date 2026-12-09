import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout';
import FormField from '../components/FormField';
import { FlowButton } from '../components/ui/flow-button';
import OTPDialog from '../components/ui/otpdialog';
import PasswordStrength from '../components/PasswordStrength';
import {
  validateEmail,
  validateName,
  evaluatePasswordStrength,
} from '../utils/validation';
import { homePathFor } from '../constants/roles';
import {
  getGoogleAuthConfig,
  getGoogleOAuthLoginUrl,
  loginWithGoogle,
  requestRegisterOtp,
  verifyRegisterOtp,
} from '../services/authService';
import { errorText } from '../services/apiClient';
import { useToast } from '../context/ToastContext';
import { AlertCircle, CheckCircle2 } from 'lucide-react';

const VALIDATORS = {
  name: validateName,
  email: validateEmail,
  password: evaluatePasswordStrength,
};

const FIELDS = ['name', 'email', 'password'];
const GOOGLE_GSI_SRC = 'https://accounts.google.com/gsi/client';

function GoogleLogoIcon() {
  return (
    <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-8.97Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

/**
 * SignUpPage
 * Always creates a citizen account with 6-digit email OTP verification.
 */
export default function SignUpPage() {
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [step, setStep] = useState('form'); // 'form' | 'otp'
  const [cooldown, setCooldown] = useState(0);
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    password: '',
    otpCode: '',
  });
  const [errors, setErrors] = useState({});
  const [touched, setTouched] = useState({});
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleClientId, setGoogleClientId] = useState(
    () => import.meta.env.VITE_GOOGLE_CLIENT_ID || null,
  );
  const [googleOAuthEnabled, setGoogleOAuthEnabled] = useState(false);
  const gsiInitializedRef = useRef(false);
  const [apiFeedback, setApiFeedback] = useState(null);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  useEffect(() => {
    let active = true;
    getGoogleAuthConfig().then((res) => {
      if (!active || !res.ok || !res.data) return;
      if (res.data.client_id) {
        setGoogleClientId((prev) => prev || res.data.client_id);
      }
      if (res.data.oauth_enabled) {
        setGoogleOAuthEnabled(true);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  const ensureGoogleScript = () =>
    new Promise((resolve, reject) => {
      if (window.google?.accounts?.id) {
        resolve();
        return;
      }
      const existing = document.querySelector(`script[src="${GOOGLE_GSI_SRC}"]`);
      if (existing) {
        existing.addEventListener('load', () => resolve(), { once: true });
        existing.addEventListener('error', () => reject(new Error('Failed to load Google Sign-In')), {
          once: true,
        });
        return;
      }
      const script = document.createElement('script');
      script.src = GOOGLE_GSI_SRC;
      script.async = true;
      script.defer = true;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error('Failed to load Google Sign-In'));
      document.head.appendChild(script);
    });

  const handleGoogleSignUp = async () => {
    setApiFeedback(null);

    let oauthReady = googleOAuthEnabled;
    let activeClientId = googleClientId;
    if (!oauthReady || !activeClientId) {
      const cfg = await getGoogleAuthConfig();
      if (cfg.ok && cfg.data) {
        oauthReady = Boolean(cfg.data.oauth_enabled);
        activeClientId = activeClientId || cfg.data.client_id || null;
        if (oauthReady) setGoogleOAuthEnabled(true);
        if (activeClientId) setGoogleClientId(activeClientId);
      }
    }

    if (oauthReady) {
      setGoogleLoading(true);
      window.location.assign(getGoogleOAuthLoginUrl());
      return;
    }

    if (!activeClientId) {
      setApiFeedback({
        type: 'error',
        message: 'Google Sign-In is not configured yet. Please create an account with email.',
      });
      return;
    }

    setGoogleLoading(true);
    try {
      await ensureGoogleScript();
      const gsi = window.google?.accounts?.id;
      if (!gsi) {
        throw new Error('Google Identity Services unavailable.');
      }

      if (!gsiInitializedRef.current) {
        gsi.initialize({
          client_id: activeClientId,
          callback: async (response) => {
            if (!response?.credential) {
              setGoogleLoading(false);
              setApiFeedback({
                type: 'error',
                message: 'Google sign-up was cancelled or returned no credential.',
              });
              return;
            }
            const result = await loginWithGoogle({ idToken: response.credential });
            setGoogleLoading(false);
            if (result.ok) {
              showToast({
                type: 'success',
                title: 'Account ready',
                message: `Welcome to CivicFix AI, ${result.user.name}.`,
              });
              navigate(homePathFor(result.user), { replace: true });
            } else {
              setApiFeedback({ type: 'error', message: errorText(result.error) });
            }
          },
        });
        gsiInitializedRef.current = true;
      }

      gsi.prompt((notification) => {
        if (notification?.isNotDisplayed?.() || notification?.isSkippedMoment?.()) {
          setGoogleLoading(false);
          setApiFeedback({
            type: 'error',
            message: 'Google sign-up prompt was closed or blocked by the browser.',
          });
        }
      });
    } catch {
      setGoogleLoading(false);
      setApiFeedback({
        type: 'error',
        message: 'Could not start Google Sign-In. Please check your connection or use email.',
      });
    }
  };

  const validateField = (name, value) => {
    if (!VALIDATORS[name]) return true;
    const res = VALIDATORS[name](value);
    setErrors((prev) => ({ ...prev, [name]: res.error }));
    return res.isValid;
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
    if (touched[name]) {
      if (name === 'otpCode') {
        setErrors((prev) => ({
          ...prev,
          otpCode: /^\d{6}$/.test(value.trim()) ? undefined : 'Enter the 6-digit verification code.',
        }));
      } else {
        validateField(name, value);
      }
    }
  };

  const handleBlur = (e) => {
    const { name, value } = e.target;
    setTouched((prev) => ({ ...prev, [name]: true }));
    validateField(name, value);
  };

  const sendOtp = async () => {
    setLoading(true);
    const result = await requestRegisterOtp({
      name: formData.name,
      email: formData.email,
      password: formData.password,
    });
    setLoading(false);

    if (result.ok) {
      setStep('otp');
      setCooldown(result.data?.cooldown_seconds || 45);
      setApiFeedback({
        type: 'success',
        message: result.data?.message || 'A 6-digit verification code has been sent to your email.',
      });
    } else {
      setApiFeedback({ type: 'error', message: errorText(result.error) });
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setApiFeedback(null);
    setTouched(Object.fromEntries(FIELDS.map((field) => [field, true])));
    const allValid = FIELDS
      .map((field) => validateField(field, formData[field]))
      .every(Boolean);
    if (!allValid) return;

    await sendOtp();
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setApiFeedback(null);

    const code = formData.otpCode.trim();
    if (!/^\d{6}$/.test(code)) {
      setTouched((prev) => ({ ...prev, otpCode: true }));
      setErrors((prev) => ({ ...prev, otpCode: 'Enter the 6-digit verification code.' }));
      return;
    }

    setLoading(true);
    const result = await verifyRegisterOtp({ email: formData.email, code });
    setLoading(false);

    if (result.ok) {
      showToast({
        type: 'success',
        title: 'Account verified',
        message: `Welcome to CivicFix AI, ${result.user.name}.`,
      });
      navigate(homePathFor(result.user), { replace: true });
    } else {
      setApiFeedback({ type: 'error', message: errorText(result.error) });
    }
  };

  return (
    <AuthLayout illustrationSide="left" pageKey="signup">
      <div className="w-full rounded-2xl bg-surface border border-border shadow-xs p-6 sm:p-8 flex flex-col items-center lg:items-start text-center lg:text-left">
        <div className="w-full mb-5 sm:mb-6">
          <h1 className="text-2xl sm:text-[26px] font-semibold text-navy tracking-tight leading-tight mb-1.5">
            {step === 'otp' ? 'Verify your email' : 'Create account'}
          </h1>
          <p className="text-xs sm:text-sm text-muted leading-relaxed">
            {step === 'otp'
              ? `Enter the 6-digit code sent to ${formData.email.trim()}.`
              : 'Create a citizen account to report civic problems and follow what happens to them.'}
          </p>
        </div>

        {apiFeedback && (
          <div
            role="alert"
            className={`w-full mb-5 p-3.5 rounded-2xl text-xs sm:text-sm font-medium flex items-start gap-2.5 border transition-all ${
              apiFeedback.type === 'success'
                ? 'bg-emerald-50/90 border-emerald-300 text-emerald-900 dark:bg-emerald-950/50 dark:border-emerald-800 dark:text-emerald-200'
                : 'bg-rose-50/90 border-rose-300 text-rose-900 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-200'
            }`}
          >
            {apiFeedback.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
            )}
            <div className="flex-1 text-left leading-relaxed">{apiFeedback.message}</div>
          </div>
        )}

        {step === 'form' ? (
          <form onSubmit={handleSubmit} noValidate className="w-full space-y-3.5 sm:space-y-4">
            <FormField
              id="signup-name"
              name="name"
              label="Name"
              type="text"
              value={formData.name}
              onChange={handleChange}
              onBlur={handleBlur}
              placeholder="Your name"
              autoComplete="name"
              error={touched.name ? errors.name : undefined}
              disabled={loading}
              required
            />

            <FormField
              id="signup-email"
              name="email"
              label="Email"
              type="email"
              value={formData.email}
              onChange={handleChange}
              onBlur={handleBlur}
              placeholder="email@gmail.com"
              autoComplete="email"
              error={touched.email ? errors.email : undefined}
              disabled={loading}
              required
            />

            <div>
              <FormField
                id="signup-password"
                name="password"
                label="Password"
                type="password"
                value={formData.password}
                onChange={handleChange}
                onBlur={handleBlur}
                placeholder="At least 8 characters, letters and numbers"
                autoComplete="new-password"
                error={touched.password ? errors.password : undefined}
                disabled={loading}
                required
              />
              <PasswordStrength password={formData.password} />
            </div>

            <div className="pt-1.5">
              <FlowButton
                type="submit"
                text="Create Account"
                size="lg"
                loading={loading}
                disabled={loading || googleLoading}
                className="w-full"
              />
            </div>

            <div className="relative flex items-center justify-center py-0.5">
              <div className="border-t border-border/60 w-full" />
              <span className="px-3 text-xs font-medium text-muted bg-transparent shrink-0">
                or
              </span>
              <div className="border-t border-border/60 w-full" />
            </div>

            <button
              type="button"
              onClick={handleGoogleSignUp}
              disabled={loading || googleLoading}
              className="w-full h-11 rounded-xl border border-border bg-surface hover:bg-surface-canvas text-sm font-medium text-navy flex items-center justify-center gap-2.5 transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
            >
              <GoogleLogoIcon />
              <span>{googleLoading ? 'Connecting to Google...' : 'Continue with Google'}</span>
            </button>

            <div className="pt-2 border-t border-border/60">
              <div className="text-center">
                <span className="text-[13.5px] sm:text-[14px] text-muted font-medium">
                  Already have an account?{' '}
                  <Link
                    to="/login"
                    className="font-extrabold text-emerald-700 dark:text-emerald-400 hover:text-emerald-800 dark:hover:text-emerald-300 hover:underline focus:outline-none focus-visible:ring-1 focus-visible:ring-emerald-600 rounded transition-colors"
                  >
                    Sign in
                  </Link>
                </span>
              </div>
            </div>
          </form>
        ) : (
          <div className="w-full space-y-4">
            <OTPDialog
              open={step === 'otp'}
              onOpenChange={(isOpen) => {
                if (!isOpen) {
                  setStep('form');
                  setApiFeedback(null);
                  setFormData((prev) => ({ ...prev, otpCode: '' }));
                }
              }}
              email={formData.email}
              length={6}
              resendCooldown={cooldown}
              stepLabel="Step 2 of 2: Verify your email"
              busy={loading}
              error={apiFeedback?.type === 'error' ? apiFeedback.message : ''}
              onVerify={async (code) => {
                setApiFeedback(null);
                setLoading(true);
                const result = await verifyRegisterOtp({ email: formData.email, code });
                setLoading(false);
                if (result.ok) {
                  showToast({
                    type: 'success',
                    title: 'Account verified',
                    message: `Welcome to CivicFix AI, ${result.user.name}.`,
                  });
                  navigate(homePathFor(result.user), { replace: true });
                } else {
                  setApiFeedback({ type: 'error', message: errorText(result.error) });
                }
              }}
              onResend={sendOtp}
            />

            <div className="text-center text-xs text-muted space-y-2">
              <p>Verification dialog is open for <strong>{formData.email}</strong>.</p>
              <button
                type="button"
                onClick={() => {
                  setStep('form');
                  setApiFeedback(null);
                  setFormData((prev) => ({ ...prev, otpCode: '' }));
                }}
                className="font-bold text-primary hover:underline cursor-pointer"
              >
                Edit details
              </button>
            </div>

            <div className="pt-2 border-t border-border/60 text-center">
              <span className="text-[13.5px] sm:text-[14px] text-muted font-medium">
                Already have an account?{' '}
                <Link
                  to="/login"
                  className="font-extrabold text-emerald-700 dark:text-emerald-400 hover:text-emerald-800 dark:hover:text-emerald-300 hover:underline focus:outline-none focus-visible:ring-1 focus-visible:ring-emerald-600 rounded transition-colors"
                >
                  Sign in
                </Link>
              </span>
            </div>
          </div>
        )}
      </div>
    </AuthLayout>
  );
}
