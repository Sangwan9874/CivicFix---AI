import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import AuthLayout from '../../components/AuthLayout';
import FormField from '../../components/FormField';
import PasswordStrength from '../../components/PasswordStrength';
import { FlowButton } from '../../components/ui/flow-button';
import { changePassword, fetchCurrentUser, signOutUser } from '../../services/authService';
import { errorText } from '../../services/apiClient';
import { evaluatePasswordStrength } from '../../utils/validation';
import { homePathFor } from '../../constants/roles';
import { useToast } from '../../context/ToastContext';
import { AlertCircle, KeyRound } from 'lucide-react';

export default function ForcePasswordChangePage() {
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!currentPassword) {
      setError('Enter the temporary password provided by your administrator.');
      return;
    }
    const strength = evaluatePasswordStrength(newPassword);
    if (!strength.isValid) {
      setError(strength.error);
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }

    setLoading(true);
    const res = await changePassword({ currentPassword, newPassword });
    if (!res.ok) {
      setLoading(false);
      setError(errorText(res.error));
      return;
    }

    const me = await fetchCurrentUser();
    setLoading(false);
    if (!me.ok) {
      setError(errorText(me.error));
      return;
    }

    showToast({
      type: 'success',
      title: 'Password updated',
      message: 'Your new password is active.',
    });
    navigate(homePathFor(me.data), { replace: true });
  };

  return (
    <AuthLayout illustrationSide="center" pageKey="force-password-change">
      <div className="w-full rounded-3xl bg-white/60 dark:bg-[#0F1623]/60 backdrop-blur-md border border-border shadow-md p-6 sm:p-8 space-y-5">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-2xl bg-emerald-100 dark:bg-emerald-950/60 border border-emerald-300/60 flex items-center justify-center shrink-0">
            <KeyRound className="w-5 h-5 text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-black text-navy tracking-tight">Change Temporary Password</h1>
            <p className="text-xs sm:text-sm text-muted mt-1 leading-relaxed">
              For security, you must set a personal password before accessing your assigned municipal dashboard.
            </p>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="p-3.5 rounded-2xl bg-red-50 border border-red-300 text-red-900 text-xs sm:text-sm font-medium flex items-start gap-2.5"
          >
            <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <FormField
            id="temp-password"
            name="currentPassword"
            label="Temporary Password"
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            placeholder="Enter temporary password"
            autoComplete="current-password"
            disabled={loading}
            required
          />

          <div>
            <FormField
              id="new-password"
              name="newPassword"
              label="New Password"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="At least 8 characters, letters and numbers"
              autoComplete="new-password"
              disabled={loading}
              required
            />
            <PasswordStrength password={newPassword} />
          </div>

          <FormField
            id="confirm-new-password"
            name="confirmPassword"
            label="Confirm New Password"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            placeholder="Re-enter new password"
            autoComplete="new-password"
            disabled={loading}
            required
          />

          <FlowButton
            type="submit"
            text="Save Password & Continue"
            size="lg"
            loading={loading}
            disabled={loading}
            className="w-full"
          />
        </form>

        <div className="pt-2 border-t border-border/60 text-center">
          <button
            type="button"
            onClick={() => {
              signOutUser();
              navigate('/login', { replace: true });
            }}
            className="text-xs font-semibold text-muted hover:text-navy cursor-pointer"
          >
            Sign out
          </button>
        </div>
      </div>
    </AuthLayout>
  );
}
