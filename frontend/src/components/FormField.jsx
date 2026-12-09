import React, { useState } from 'react';
import { Eye, EyeOff, AlertCircle, Mail, Lock, Phone } from 'lucide-react';

/**
 * FormField
 * Luxurious capsule input field with notched top label, subtle glass translucency,
 * refined leading icons, and accessible interactions.
 */
export default function FormField({
  id,
  name,
  label,
  type = 'text',
  value,
  onChange,
  onBlur,
  placeholder,
  autoComplete,
  error,
  required = false,
  disabled = false,
  className = '',
  backgroundColor = 'var(--color-surface-canvas)',
  showIcon = true,
}) {
  const [showPassword, setShowPassword] = useState(false);
  const isPassword = type === 'password';
  const inputType = isPassword ? (showPassword ? 'text' : 'password') : type;
  const errorId = error ? `${id}-error` : undefined;

  // Determine appropriate leading civic icon
  let IconComponent = null;
  if (showIcon) {
    if (type === 'email' || (name && name.includes('email'))) {
      IconComponent = Mail;
    } else if (isPassword) {
      IconComponent = Lock;
    } else if (type === 'tel' || (name && name.includes('phone'))) {
      IconComponent = Phone;
    }
  }

  return (
    <div className={`w-full group ${className}`}>
      <div className="relative">
        {/* Notched / Floating Label sitting directly on the pill border */}
        {label && (
          <label
            htmlFor={id}
            style={{ backgroundColor: backgroundColor || 'var(--color-surface-canvas)' }}
            className={`absolute -top-2.5 left-3.5 px-1.5 text-xs font-medium transition-colors duration-200 pointer-events-none z-10 ${
              error
                ? 'text-red-600 dark:text-red-400'
                : 'text-[#5C5549] dark:text-[#A7A196] group-focus-within:text-emerald-700 dark:group-focus-within:text-emerald-400'
            }`}
          >
            {label}
          </label>
        )}

        <div
          className={`relative flex items-center min-h-[48px] sm:min-h-[52px] rounded-xl border transition-colors duration-200 ${
            error
              ? 'border-red-500 bg-red-50/20 dark:bg-red-950/20 ring-2 ring-red-500/10'
              : 'border-border bg-surface hover:border-[#B5A890] dark:hover:border-[#3B4251] focus-within:border-emerald-600 dark:focus-within:border-emerald-500 focus-within:ring-2 focus-within:ring-emerald-600/15 dark:focus-within:ring-emerald-500/20'
          } ${disabled ? 'opacity-60 bg-stone-100 dark:bg-[#171A21] cursor-not-allowed' : ''}`}
        >
          {IconComponent && (
            <div className="pl-3.5 pr-1 flex items-center pointer-events-none text-[#7E7566] dark:text-[#8C877D] group-focus-within:text-emerald-600 dark:group-focus-within:text-emerald-400 transition-colors duration-200">
              <IconComponent className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            </div>
          )}

          <input
            id={id}
            name={name || id}
            type={inputType}
            value={value}
            onChange={onChange}
            onBlur={onBlur}
            placeholder={placeholder}
            autoComplete={autoComplete}
            required={required}
            disabled={disabled}
            aria-invalid={Boolean(error)}
            aria-describedby={errorId}
            className={`w-full bg-transparent border-none outline-none focus:outline-none focus:ring-0 focus-visible:outline-none focus-visible:ring-0 shadow-none py-3 text-base md:text-[15px] font-normal text-navy placeholder:text-muted disabled:cursor-not-allowed ${
              IconComponent ? 'pl-2.5 pr-4' : 'px-4'
            }`}
            style={{ border: 'none', outline: 'none', boxShadow: 'none', background: 'transparent' }}
          />

          {/* Accessible Password Reveal Toggle */}
          {isPassword && (
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              disabled={disabled}
              className="mr-5 p-1.5 text-[#7E7566] dark:text-[#8C877D] hover:text-[#181A20] dark:hover:text-[#ECE9E2] focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 rounded-full transition-colors cursor-pointer"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              tabIndex={0}
            >
              {showPassword ? (
                <EyeOff className="w-5 h-5" aria-hidden="true" />
              ) : (
                <Eye className="w-5 h-5" aria-hidden="true" />
              )}
            </button>
          )}
        </div>
      </div>

      {/* Accessible Inline Validation Error Message */}
      {error && (
        <div
          id={errorId}
          role="alert"
          className="mt-1.5 ml-4 flex items-center gap-1.5 text-xs text-red-600 dark:text-red-400 font-medium animate-fadeIn"
        >
          <AlertCircle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}
    </div>
  );
}
