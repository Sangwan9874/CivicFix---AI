import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout';
import FormField from '../components/FormField';
import PasswordStrength from '../components/PasswordStrength';
import { FlowButton } from '../components/ui/flow-button';
import { OTPVerification } from '../components/ui/otp-verify';
import OTPDialog from '../components/ui/otpdialog';
import {
  evaluatePasswordStrength,
  validateEmail,
  validateLoginPassword,
} from '../utils/validation';
import {
  completeGoogleOAuthToken,
  confirmPasswordReset,
  getGoogleAuthConfig,
  getGoogleOAuthLoginUrl,
  loginUser,
  loginWithGoogle,
  requestEmailOtp,
  verifyLoginOtp,
} from '../services/authService';
import { consumeAuthReturnPath, errorText } from '../services/apiClient';
import { homePathFor } from '../constants/roles';
import { AlertCircle, ArrowLeft, CheckCircle2, Mail } from 'lucide-react';
import { useToast } from '../context/ToastContext';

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

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { showToast } = useToast();

  // 'password' | 'otp-login' | 'forgot-password'
  const [mode, setMode] = useState('password');
  const [otpSent, setOtpSent] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  const [formData, setFormData] = useState(() => {
    const rememberedEmail = localStorage.getItem('civicfix_remembered_email') || '';
    return {
      email: location.state?.registeredEmail || rememberedEmail,
      password: '',
      rememberMe: Boolean(rememberedEmail),
      otpCode: '',
      newPassword: '',
    };
  });

  const [errors, setErrors] = useState({});
  const [touched, setTouched] = useState({});
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleClientId, setGoogleClientId] = useState(
    () => (import.meta.env.VITE_GOOGLE_CLIENT_ID || '').trim() || null
  );
  const [googleOAuthEnabled, setGoogleOAuthEnabled] = useState(false);
  const gsiInitializedRef = useRef(false);

  const [apiFeedback, setApiFeedback] = useState(() => {
    if (location.state?.registeredEmail) {
      return { type: 'success', message: 'Account created. Please sign in with your password.' };
    }
    if (location.state?.message) {
      return { type: 'error', message: location.state.message };
    }
    const searchParams = new URLSearchParams(window.location.search);
    if (searchParams.get('expired') === 'true') {
      return { type: 'error', message: 'Session expired, please sign in again' };
    }
    return null;
  });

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

  const finishAuthenticatedRedirect = (user, toastTitle = 'Signed in') => {
    showToast({ type: 'success', title: toastTitle, message: `Welcome back, ${user.name}.` });
    setApiFeedback({ type: 'success', message: 'Signed in. Opening your dashboard...' });
    const from = location.state?.from?.pathname || consumeAuthReturnPath();
    const home = homePathFor(user);
    const homePrefix = home.split('/')[1];
    navigate(from && from.startsWith(`/${homePrefix}/`) ? from : home, { replace: true });
  };

  useEffect(() => {
    const rawHash = window.location.hash;
    if (!rawHash || rawHash.length < 2) return;
    const hashParams = new URLSearchParams(rawHash.slice(1));
    const googleToken = hashParams.get('google_token');
    const googleError = hashParams.get('google_error');
    if (!googleToken && !googleError) return;

    window.history.replaceState(null, '', window.location.pathname + window.location.search);

    if (googleError) {
      setApiFeedback({ type: 'error', message: googleError });
      return;
    }

    if (googleToken) {
      setGoogleLoading(true);
      completeGoogleOAuthToken(googleToken).then((result) => {
        setGoogleLoading(false);
        if (result.ok) {
          finishAuthenticatedRedirect(result.user);
        } else {
          setApiFeedback({ type: 'error', message: errorText(result.error) });
        }
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;
    const fieldValue = type === 'checkbox' ? checked : value;
    setFormData((prev) => ({ ...prev, [name]: fieldValue }));

    if (touched[name]) {
      if (name === 'email') {
        setErrors((prev) => ({ ...prev, email: validateEmail(value).error }));
      } else if (name === 'password') {
        setErrors((prev) => ({ ...prev, password: validateLoginPassword(value).error }));
      } else if (name === 'newPassword') {
        setErrors((prev) => ({ ...prev, newPassword: evaluatePasswordStrength(value).error }));
      } else if (name === 'otpCode') {
        setErrors((prev) => ({
          ...prev,
          otpCode: /^\d{6}$/.test(value.trim()) ? undefined : 'Enter the 6-digit verification code.',
        }));
      }
    }
  };

  const handleBlur = (e) => {
    const { name, value } = e.target;
    setTouched((prev) => ({ ...prev, [name]: true }));

    if (name === 'email') {
      setErrors((prev) => ({ ...prev, email: validateEmail(value).error }));
    } else if (name === 'password') {
      setErrors((prev) => ({ ...prev, password: validateLoginPassword(value).error }));
    } else if (name === 'newPassword') {
      setErrors((prev) => ({ ...prev, newPassword: evaluatePasswordStrength(value).error }));
    }
  };

  const handlePasswordSubmit = async (e) => {
    e.preventDefault();
    setApiFeedback(null);

    const emailValidation = validateEmail(formData.email);
    const passwordValidation = validateLoginPassword(formData.password);

    const validationErrors = {};
    if (!emailValidation.isValid) validationErrors.email = emailValidation.error;
    if (!passwordValidation.isValid) validationErrors.password = passwordValidation.error;

    setErrors(validationErrors);
    setTouched({ email: true, password: true });
    if (Object.keys(validationErrors).length > 0) return;

    if (formData.rememberMe) {
      localStorage.setItem('civicfix_remembered_email', formData.email.trim());
    } else {
      localStorage.removeItem('civicfix_remembered_email');
    }
    localStorage.removeItem('civicfix_remembered_account_type');

    setLoading(true);
    const result = await loginUser({
      email: formData.email,
      password: formData.password,
    });
    setLoading(false);

    if (result.ok) {
      finishAuthenticatedRedirect(result.user);
    } else {
      setApiFeedback({ type: 'error', message: errorText(result.error) });
    }
  };

  const handleRequestOtp = async (purpose) => {
    setApiFeedback(null);
    const emailValidation = validateEmail(formData.email);
    if (!emailValidation.isValid) {
      setTouched((prev) => ({ ...prev, email: true }));
      setErrors((prev) => ({ ...prev, email: emailValidation.error }));
      return;
    }

    setLoading(true);
    const res = await requestEmailOtp({ email: formData.email, purpose });
    setLoading(false);

    if (res.ok) {
      setOtpSent(true);
      setCooldown(res.data?.cooldown_seconds || 45);
      setApiFeedback({
        type: 'success',
        message: res.data?.message || 'A 6-digit verification code has been sent to your email.',
      });
    } else {
      setApiFeedback({ type: 'error', message: errorText(res.error) });
    }
  };

  const handleOtpLoginSubmit = async (e) => {
    e.preventDefault();
    if (!otpSent) {
      await handleRequestOtp('login');
      return;
    }

    setApiFeedback(null);
    const code = formData.otpCode.trim();
    if (!/^\d{6}$/.test(code)) {
      setTouched((prev) => ({ ...prev, otpCode: true }));
      setErrors((prev) => ({ ...prev, otpCode: 'Enter the 6-digit verification code.' }));
      return;
    }

    setLoading(true);
    const result = await verifyLoginOtp({ email: formData.email, code });
    setLoading(false);

    if (result.ok) {
      finishAuthenticatedRedirect(result.user);
    } else {
      setApiFeedback({ type: 'error', message: errorText(result.error) });
    }
  };

  const handlePasswordResetSubmit = async (e) => {
    e.preventDefault();
    if (!otpSent) {
      await handleRequestOtp('reset');
      return;
    }

    setApiFeedback(null);
    const code = formData.otpCode.trim();
    const passCheck = evaluatePasswordStrength(formData.newPassword);
    const nextErrors = {};
    if (!/^\d{6}$/.test(code)) nextErrors.otpCode = 'Enter the 6-digit verification code.';
    if (!passCheck.isValid) nextErrors.newPassword = passCheck.error;

    setTouched((prev) => ({ ...prev, otpCode: true, newPassword: true }));
    setErrors((prev) => ({ ...prev, ...nextErrors }));
    if (Object.keys(nextErrors).length > 0) return;

    setLoading(true);
    const res = await confirmPasswordReset({
      email: formData.email,
      code,
      newPassword: formData.newPassword,
    });
    setLoading(false);

    if (res.ok) {
      setMode('password');
      setOtpSent(false);
      setFormData((prev) => ({ ...prev, password: '', otpCode: '', newPassword: '' }));
      setApiFeedback({
        type: 'success',
        message: 'Password updated. Sign in with your new password.',
      });
    } else {
      setApiFeedback({ type: 'error', message: errorText(res.error) });
    }
  };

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

  const handleGoogleLogin = async () => {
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
        message: 'Google Sign-In is not configured yet. Use email and password or Email OTP.',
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
                message: 'Google sign-in was cancelled or returned no credential.',
              });
              return;
            }
            const result = await loginWithGoogle({ idToken: response.credential });
            setGoogleLoading(false);
            if (result.ok) {
              finishAuthenticatedRedirect(result.user);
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
            message: 'Google sign-in prompt was closed or blocked by the browser.',
          });
        }
      });
    } catch {
      setGoogleLoading(false);
      setApiFeedback({
        type: 'error',
        message: 'Could not start Google Sign-In. Please check your connection or try Email OTP.',
      });
    }
  };

  const switchMode = (nextMode) => {
    setMode(nextMode);
    setOtpSent(false);
    setErrors({});
    setTouched({});
    setApiFeedback(null);
    setFormData((prev) => ({ ...prev, otpCode: '', newPassword: '' }));
  };

  const heading =
    mode === 'otp-login'
      ? 'Sign in with Email OTP'
      : mode === 'forgot-password'
        ? 'Reset password'
        : 'Sign in';

  return (
    <AuthLayout illustrationSide="left" pageKey="login">
      <div className="w-full rounded-2xl bg-surface border border-border shadow-xs p-6 sm:p-8 flex flex-col items-center lg:items-start text-center lg:text-left">
        {/* Main Heading */}
        <h1 className="text-2xl sm:text-[26px] font-semibold text-navy tracking-tight leading-tight mb-5 sm:mb-6">
          {heading}
        </h1>

        {/* Global Feedback Banner */}
        {apiFeedback && (
          <div
            role="alert"
            className={`w-full mb-6 p-4 rounded-2xl text-xs sm:text-sm font-medium flex items-start gap-2.5 transition-all animate-fadeIn ${
              apiFeedback.type === 'success'
                ? 'bg-emerald-50 border border-emerald-300 text-emerald-900'
                : 'bg-red-50 border border-red-300 text-red-900'
            }`}
          >
            {apiFeedback.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
            )}
            <div className="flex-1 text-left leading-relaxed">{apiFeedback.message}</div>
          </div>
        )}

        {mode === 'password' && (
          <form onSubmit={handlePasswordSubmit} noValidate className="w-full space-y-5">
            <FormField
              id="email"
              name="email"
              label="Email"
              type="email"
              value={formData.email}
              onChange={handleChange}
              onBlur={handleBlur}
              placeholder="email@gmail.com"
              autoComplete="email"
              error={touched.email ? errors.email : undefined}
              disabled={loading || googleLoading}
              required
            />

            <div>
              <FormField
                id="password"
                name="password"
                label="Password"
                type="password"
                value={formData.password}
                onChange={handleChange}
                onBlur={handleBlur}
                placeholder="Enter your password"
                autoComplete="current-password"
                error={touched.password ? errors.password : undefined}
                disabled={loading || googleLoading}
                required
              />

              <div className="w-full flex items-center justify-between mt-3 px-1 text-xs sm:text-sm">
                <label
                  htmlFor="remember-me"
                  className="inline-flex items-center gap-2 cursor-pointer select-none text-[#5C5549] dark:text-[#A7A196] hover:text-[#181A20] dark:hover:text-[#ECE9E2]"
                >
                  <input
                    id="remember-me"
                    type="checkbox"
                    name="rememberMe"
                    checked={formData.rememberMe}
                    onChange={handleChange}
                    className="w-4 h-4 rounded border-border text-emerald-600 focus:ring-emerald-500 cursor-pointer"
                  />
                  <span className="font-semibold text-[#181A20] dark:text-[#ECE9E2]">Remember me</span>
                </label>

                <button
                  type="button"
                  onClick={() => switchMode('forgot-password')}
                  className="font-semibold text-emerald-700 dark:text-emerald-400 hover:text-emerald-800 dark:hover:text-emerald-300 hover:underline focus:outline-none focus-visible:ring-1 focus-visible:ring-emerald-600 rounded transition-colors cursor-pointer"
                >
                  Forgot password?
                </button>
              </div>
            </div>

            <div className="pt-1">
              <FlowButton
                type="submit"
                text="Login"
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

            <div className="space-y-2.5">
              <button
                type="button"
                onClick={handleGoogleLogin}
                disabled={loading || googleLoading}
                className="w-full h-11 rounded-xl border border-border bg-surface hover:bg-surface-canvas text-sm font-medium text-navy flex items-center justify-center gap-2.5 transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <GoogleLogoIcon />
                <span>{googleLoading ? 'Connecting to Google...' : 'Continue with Google'}</span>
              </button>

              <button
                type="button"
                onClick={() => switchMode('otp-login')}
                disabled={loading || googleLoading}
                className="w-full h-11 rounded-xl border border-emerald-700/20 dark:border-emerald-400/25 bg-emerald-50/40 dark:bg-emerald-950/30 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 text-sm font-medium text-emerald-800 dark:text-emerald-300 flex items-center justify-center gap-2 transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <Mail className="w-4 h-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
                <span>Verify with Email OTP</span>
              </button>
            </div>

            <div className="pt-3 border-t border-border/60 text-center">
              <span className="text-[13.5px] sm:text-[14px] text-muted font-medium">
                Don&apos;t have an account?{' '}
                <Link
                  to="/signup"
                  className="font-extrabold text-emerald-700 dark:text-emerald-400 hover:text-emerald-800 dark:hover:text-emerald-300 hover:underline focus:outline-none focus-visible:ring-1 focus-visible:ring-emerald-600 rounded transition-colors"
                >
                  Sign up
                </Link>
              </span>
            </div>
          </form>
        )}

        {mode === 'otp-login' && (
          <form onSubmit={handleOtpLoginSubmit} noValidate className="w-full space-y-5">
            <FormField
              id="otp-login-email"
              name="email"
              label="Email"
              type="email"
              value={formData.email}
              onChange={handleChange}
              onBlur={handleBlur}
              placeholder="email@gmail.com"
              autoComplete="email"
              error={touched.email ? errors.email : undefined}
              disabled={loading || otpSent}
              required
            />

            {otpSent && (
              <OTPDialog
                open={mode === 'otp-login' && otpSent}
                onOpenChange={(isOpen) => {
                  if (!isOpen) {
                    setOtpSent(false);
                    setApiFeedback(null);
                    setFormData((prev) => ({ ...prev, otpCode: '' }));
                  }
                }}
                email={formData.email}
                length={6}
                resendCooldown={cooldown}
                stepLabel="Sign in with Email OTP"
                busy={loading}
                error={apiFeedback?.type === 'error' ? apiFeedback.message : ''}
                onVerify={async (code) => {
                  setApiFeedback(null);
                  setLoading(true);
                  const res = await verifyLoginOtp({ email: formData.email, code });
                  setLoading(false);
                  if (res.ok) {
                    finishAuthenticatedRedirect(res.user);
                  } else {
                    setApiFeedback({ type: 'error', message: errorText(res.error) });
                  }
                }}
                onResend={() => handleRequestOtp('login')}
              />
            )}

            {!otpSent && (
              <div className="pt-1">
                <FlowButton
                  type="submit"
                  text="Send Verification Code"
                  size="lg"
                  loading={loading}
                  disabled={loading}
                  className="w-full"
                />
              </div>
            )}

            <div className="pt-3 border-t border-border/60 text-center">
              <button
                type="button"
                onClick={() => switchMode('password')}
                className="inline-flex items-center gap-1.5 text-[13.5px] font-bold text-emerald-700 dark:text-emerald-400 hover:underline cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
                Back to password login
              </button>
            </div>
          </form>
        )}

        {mode === 'forgot-password' && (
          <form onSubmit={handlePasswordResetSubmit} noValidate className="w-full space-y-4">
            <FormField
              id="reset-email"
              name="email"
              label="Email"
              type="email"
              value={formData.email}
              onChange={handleChange}
              onBlur={handleBlur}
              placeholder="email@gmail.com"
              autoComplete="email"
              error={touched.email ? errors.email : undefined}
              disabled={loading || otpSent}
              required
            />

            {otpSent && (
              <>
                <OTPVerification
                  idPrefix="reset-otp-digit"
                  value={formData.otpCode}
                  onChange={(code) => {
                    setFormData((prev) => ({ ...prev, otpCode: code }));
                    if (touched.otpCode) {
                      setErrors((prev) => ({
                        ...prev,
                        otpCode: /^\d{6}$/.test(code) ? undefined : 'Enter the 6-digit verification code.',
                      }));
                    }
                  }}
                  error={touched.otpCode ? errors.otpCode : undefined}
                  disabled={loading}
                  cooldown={cooldown}
                  onResend={() => handleRequestOtp('reset')}
                />

                <div>
                  <FormField
                    id="reset-new-password"
                    name="newPassword"
                    label="New Password"
                    type="password"
                    value={formData.newPassword}
                    onChange={handleChange}
                    onBlur={handleBlur}
                    placeholder="At least 8 characters, letters and numbers"
                    autoComplete="new-password"
                    error={touched.newPassword ? errors.newPassword : undefined}
                    disabled={loading}
                    required
                  />
                  <PasswordStrength password={formData.newPassword} />
                </div>
              </>
            )}

            <div className="pt-1">
              <FlowButton
                type="submit"
                text={otpSent ? 'Reset Password' : 'Send Reset Code'}
                size="lg"
                loading={loading}
                disabled={loading}
                className="w-full"
              />
            </div>

            <div className="pt-3 border-t border-border/60 text-center">
              <button
                type="button"
                onClick={() => switchMode('password')}
                className="inline-flex items-center gap-1.5 text-[13.5px] font-bold text-emerald-700 dark:text-emerald-400 hover:underline cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
                Back to sign in
              </button>
            </div>
          </form>
        )}
      </div>
    </AuthLayout>
  );
}
