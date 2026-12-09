import React, { useState } from 'react';
import { Eye, EyeOff, CheckCircle2 } from 'lucide-react';
import DashboardLayout from '../../components/layout/DashboardLayout';
import PasswordStrength from '../../components/PasswordStrength';
import HomeLocationCard from '../../components/reports/HomeLocationCard';
import { ErrorBox, NoteBox, btnPrimary, inputClass, labelClass } from '../../components/reports/ui';
import { changePassword, updateProfile } from '../../services/authService';
import { errorText } from '../../services/apiClient';
import { useCurrentUser } from '../../hooks/useCurrentUser';
import { ROLES, ROLE_LABELS } from '../../constants/roles';
import { evaluatePasswordStrength, validateName } from '../../utils/validation';
import { formatDate } from '../../utils/formatters';
import { useToast } from '../../context/ToastContext';
import useDocumentTitle from '../../hooks/useDocumentTitle';

function Icons8Badge({ src, alt = '' }) {
  return (
    <img src={src} alt={alt} loading="lazy" decoding="async" className="w-9 h-9 object-contain shrink-0" />
  );
}

function ProfileCard({ title, subtitle, iconSrc, children }) {
  return (
    <section className="bg-surface rounded-2xl border border-border shadow-2xs p-5 sm:p-6 transition-colors">
      <div className="flex items-start gap-3 mb-5 pb-4 border-b border-border/70">
        <Icons8Badge src={iconSrc} />
        <div className="min-w-0">
          <h2 className="text-sm sm:text-[15px] font-extrabold text-navy tracking-tight">{title}</h2>
          {subtitle && <p className="text-xs text-muted mt-0.5 leading-relaxed">{subtitle}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

/**
 * ProfilePage (/profile)
 * Every account manages its own profile (api-contract.md section 3):
 * change the name (PATCH /auth/me) and the password (PUT /auth/me/password).
 * Officials see their approved department and job title, read-only.
 * Citizens also set their private home location here.
 */
export default function ProfilePage() {
  useDocumentTitle('Profile settings · CivicFix AI');
  const user = useCurrentUser();
  if (!user) return null; // ProtectedRoute has already sent signed-out users to /login

  return (
    <DashboardLayout activeRole={user.role} title="Profile settings" subtitle="Your name, password and account details.">
      <div className="space-y-5">
        <ProfileHeroBanner user={user} />

        <div className="grid gap-5 lg:grid-cols-12 items-start">
          <div className="lg:col-span-6 space-y-5 min-w-0">
            <AccountSection user={user} />
            {user.role === ROLES.OFFICIAL && <OfficialSection user={user} />}
          </div>
          <div className="lg:col-span-6 space-y-5 min-w-0">
            <PasswordSection />
            {user.role === ROLES.CITIZEN && <HomeLocationCard />}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}

function ProfileHeroBanner({ user }) {
  const roleLabel = ROLE_LABELS[user.role] || user.role;
  const roleIconSrc =
    user.role === ROLES.CITIZEN ? '/images/citizens-role-icon.png' : '/images/officials-role-icon.png';
  const initial = user.name ? user.name.trim().charAt(0).toUpperCase() : 'U';

  return (
    <section className="pb-5 border-b border-border/70">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-4 min-w-0">
          <div className="relative shrink-0">
            <div className="w-14 h-14 sm:w-16 sm:h-16 rounded-2xl bg-gradient-to-br from-emerald-600 to-teal-700 text-white font-black text-xl sm:text-2xl flex items-center justify-center shadow-sm shadow-emerald-700/20">
              {initial}
            </div>
            <span
              title={roleLabel}
              className="absolute -bottom-1.5 -right-1.5 w-7 h-7 rounded-full bg-surface border border-border shadow-xs flex items-center justify-center"
            >
              <img src={roleIconSrc} alt="" className="w-4 h-4 object-contain" />
            </span>
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg sm:text-xl font-black text-navy tracking-tight truncate">
                {user.name || 'User'}
              </h2>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 dark:bg-emerald-950/50 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                <img src={roleIconSrc} alt="" className="w-3.5 h-3.5 object-contain" />
                {roleLabel}
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-xs text-muted mt-1 truncate">
              <img src="/images/profile-email-icon.png" alt="" className="w-3.5 h-3.5 object-contain shrink-0" />
              <span className="truncate">{user.email}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 sm:justify-end shrink-0">
          <div className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-surface-canvas border border-border/80 text-xs">
            <img src="/images/profile-calendar-icon.png" alt="" className="w-4 h-4 object-contain shrink-0" />
            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-muted leading-none">Member since</div>
              <div className="font-bold text-navy mt-0.5">{formatDate(user.created_at)}</div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function AccountSection({ user }) {
  const { showToast } = useToast();
  const [name, setName] = useState(user.name);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const changed = name.trim() !== user.name;
  const roleLabel = ROLE_LABELS[user.role] || user.role;
  const roleIconSrc =
    user.role === ROLES.CITIZEN ? '/images/citizens-role-icon.png' : '/images/officials-role-icon.png';

  const save = async (e) => {
    e.preventDefault();
    const check = validateName(name);
    if (!check.isValid) {
      setError(check.error);
      return;
    }
    setSaving(true);
    setError('');
    const res = await updateProfile({ name });
    setSaving(false);
    if (!res.ok) {
      setError(errorText(res.error));
      return;
    }
    setName(res.data.name);
    showToast({ type: 'success', title: 'Name saved', message: res.data.name });
  };

  return (
    <ProfileCard
      title="Account details"
      subtitle="Update your display name and review your sign-in details."
      iconSrc="https://img.icons8.com/?size=100&id=81272&format=png&color=000000"
      iconBg="bg-sky-50 dark:bg-sky-950/40 border-sky-200/80 dark:border-sky-800/70"
    >
      <form onSubmit={save} className="space-y-4" noValidate>
        <div>
          <label htmlFor="profile-name" className={labelClass}>Display name</label>
          <input
            id="profile-name"
            value={name}
            maxLength={100}
            autoComplete="name"
            onChange={(e) => setName(e.target.value)}
            className={inputClass}
            disabled={saving}
          />
          <p className="text-[11px] text-muted mt-1.5">Shown on reports only where you chose to show your name.</p>
        </div>

        <div className="grid gap-2.5 sm:grid-cols-2">
          <div className="flex items-center gap-2.5 p-3 rounded-xl bg-surface-canvas border border-border/80 min-w-0">
            <img src="/images/profile-email-icon.png" alt="" className="w-5 h-5 object-contain shrink-0" />
            <div className="min-w-0">
              <div className="text-[10px] font-bold uppercase tracking-wider text-muted">Email</div>
              <div className="text-xs font-semibold text-navy truncate" title={user.email}>{user.email}</div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 p-3 rounded-xl bg-surface-canvas border border-border/80 min-w-0">
            <img src={roleIconSrc} alt="" className="w-5 h-5 object-contain shrink-0" />
            <div className="min-w-0">
              <div className="text-[10px] font-bold uppercase tracking-wider text-muted">Account role</div>
              <div className="text-xs font-semibold text-navy truncate">{roleLabel}</div>
            </div>
          </div>
        </div>

        <p className="text-[11px] text-muted">Your email is your sign-in ID and cannot be changed yet.</p>
        <ErrorBox>{error}</ErrorBox>

        <div className="flex items-center justify-between gap-3 pt-1">
          <button type="submit" className={btnPrimary} disabled={saving || !changed}>
            <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
            {saving ? 'Saving...' : 'Save name'}
          </button>
          {!changed && <span className="text-[11px] text-muted">Up to date</span>}
        </div>
      </form>
    </ProfileCard>
  );
}

function OfficialSection({ user }) {
  return (
    <ProfileCard
      title="Official assignment"
      subtitle="Department and role verified by your administrator."
      iconSrc="/images/profile-briefcase-icon.png"
      iconBg="bg-amber-50 dark:bg-amber-950/40 border-amber-200/80 dark:border-amber-800/70"
    >
      {user.official_department ? (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2.5 text-xs mb-4 p-3.5 rounded-xl bg-surface-canvas border border-border/80">
          <dt className="font-semibold text-muted">Department</dt>
          <dd className="text-navy font-semibold">{user.official_department}</dd>
          <dt className="font-semibold text-muted">Job title</dt>
          <dd className="text-navy font-semibold">{user.official_job_title}</dd>
          {user.reviewed_at && (
            <>
              <dt className="font-semibold text-muted">Approved</dt>
              <dd className="text-navy">{formatDate(user.reviewed_at)}</dd>
            </>
          )}
          {user.review_note && (
            <>
              <dt className="font-semibold text-muted">Admin's note</dt>
              <dd className="text-navy whitespace-pre-line">{user.review_note}</dd>
            </>
          )}
        </dl>
      ) : (
        <p className="text-xs text-muted mb-3">
          This official account was set up by an administrator, so there are no application details.
        </p>
      )}
      <NoteBox>An admin approved these details, so you can't change them here. Ask an admin if your job changes.</NoteBox>
    </ProfileCard>
  );
}

const EMPTY_PASSWORDS = { current: '', next: '', confirm: '' };

function PasswordSection() {
  const { showToast } = useToast();
  const [form, setForm] = useState(EMPTY_PASSWORDS);
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const [visible, setVisible] = useState({ current: false, next: false, confirm: false });

  const set = (field) => (e) => setForm((prev) => ({ ...prev, [field]: e.target.value }));
  const toggleVisibility = (field) => () => setVisible((prev) => ({ ...prev, [field]: !prev[field] }));

  const save = async (e) => {
    e.preventDefault();
    const found = {};
    if (!form.current) found.current = 'Enter your current password.';
    const strength = evaluatePasswordStrength(form.next);
    if (!strength.isValid) found.next = strength.error;
    else if (form.next === form.current) found.next = 'The new password must be different from the current one.';
    if (form.confirm !== form.next) found.confirm = 'The two new passwords are not the same.';
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSaving(true);
    const res = await changePassword({ currentPassword: form.current, newPassword: form.next });
    setSaving(false);
    if (!res.ok) {
      if (res.error.code === 'CURRENT_PASSWORD_INCORRECT') setErrors({ current: res.error.message });
      else if (res.error.code === 'PASSWORD_UNCHANGED') setErrors({ next: res.error.message });
      else setErrors({ form: errorText(res.error) });
      return;
    }
    setForm(EMPTY_PASSWORDS);
    setVisible({ current: false, next: false, confirm: false });
    showToast({ type: 'success', title: 'Password changed', message: 'Use the new password next time you sign in.' });
  };

  const renderPasswordField = (id, key, label, autoComplete) => {
    const shown = visible[key];
    return (
      <div>
        <label htmlFor={id} className={labelClass}>{label}</label>
        <div className="relative">
          <input
            id={id}
            type={shown ? 'text' : 'password'}
            value={form[key]}
            onChange={set(key)}
            autoComplete={autoComplete}
            maxLength={128}
            className={`${inputClass} pr-10`}
            disabled={saving}
            aria-invalid={Boolean(errors[key])}
            aria-describedby={errors[key] ? `${id}-error` : undefined}
          />
          <button
            type="button"
            onClick={toggleVisibility(key)}
            disabled={saving}
            aria-label={shown ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-lg text-muted hover:text-navy transition-colors cursor-pointer"
          >
            {shown ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
          </button>
        </div>
        {errors[key] && <p id={`${id}-error`} className="text-[11px] text-rose-600 mt-1">{errors[key]}</p>}
      </div>
    );
  };

  return (
    <ProfileCard
      title="Password & security"
      subtitle="Use a strong password that you don't reuse elsewhere."
      iconSrc="https://img.icons8.com/?size=100&id=ZbxdrdGhIR2D&format=png&color=000000"
      iconBg="bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200/80 dark:border-emerald-800/70"
    >
      <form onSubmit={save} className="space-y-4" noValidate>
        {renderPasswordField('profile-current-password', 'current', 'Current password', 'current-password')}
        <div>
          {renderPasswordField('profile-new-password', 'next', 'New password', 'new-password')}
          <PasswordStrength password={form.next} />
        </div>
        {renderPasswordField('profile-confirm-password', 'confirm', 'New password again', 'new-password')}
        <ErrorBox>{errors.form}</ErrorBox>
        <button type="submit" className={btnPrimary} disabled={saving}>
          {saving ? 'Changing...' : 'Change password'}
        </button>
        <p className="text-[11px] text-muted leading-relaxed">
          Other devices where you are signed in stay signed in until their session ends (at most an hour).
        </p>
      </form>
    </ProfileCard>
  );
}
