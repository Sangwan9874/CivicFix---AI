import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-react';

const TOAST_VARIANTS = {
  success: {
    Icon: CheckCircle2,
    badgeClass:
      'bg-emerald-500/12 text-emerald-700 ring-emerald-500/25 dark:bg-emerald-400/15 dark:text-emerald-300 dark:ring-emerald-400/25',
    borderClass: 'border-emerald-200/90 dark:border-emerald-800/70',
    barClass: 'bg-emerald-500 dark:bg-emerald-400',
  },
  error: {
    Icon: AlertCircle,
    badgeClass:
      'bg-rose-500/12 text-rose-700 ring-rose-500/25 dark:bg-rose-400/15 dark:text-rose-300 dark:ring-rose-400/25',
    borderClass: 'border-rose-200/90 dark:border-rose-800/70',
    barClass: 'bg-rose-500 dark:bg-rose-400',
  },
  warning: {
    Icon: AlertTriangle,
    badgeClass:
      'bg-amber-500/12 text-amber-700 ring-amber-500/25 dark:bg-amber-400/15 dark:text-amber-300 dark:ring-amber-400/25',
    borderClass: 'border-amber-200/90 dark:border-amber-800/70',
    barClass: 'bg-amber-500 dark:bg-amber-400',
  },
  info: {
    Icon: Info,
    badgeClass:
      'bg-teal-500/12 text-teal-700 ring-teal-500/25 dark:bg-teal-400/15 dark:text-teal-300 dark:ring-teal-400/25',
    borderClass: 'border-border dark:border-border',
    barClass: 'bg-teal-500 dark:bg-teal-400',
  },
};

function ToastIconBadge({ variant }) {
  const { Icon, badgeClass } = variant;
  return (
    <div
      className={`w-8 h-8 rounded-xl ring-1 flex items-center justify-center shrink-0 ${badgeClass}`}
      aria-hidden="true"
    >
      <Icon className="w-4 h-4" strokeWidth={2.2} />
    </div>
  );
}

function ToastProgressBar({ durationMs, barClass }) {
  return (
    <motion.div
      initial={{ scaleX: 1 }}
      animate={{ scaleX: 0 }}
      transition={{ duration: durationMs / 1000, ease: 'linear' }}
      className={`absolute bottom-0 left-0 right-0 h-[2.5px] origin-left ${barClass} opacity-75`}
      aria-hidden="true"
    />
  );
}

/**
 * ToastCard
 * Modular, frosted-surface toast notification with icon badge, typography hierarchy,
 * dismiss action, and compositor-driven countdown bar.
 */
export default function ToastCard({ toast, onDismiss }) {
  const shouldReduceMotion = useReducedMotion();
  const variant = TOAST_VARIANTS[toast.type] || TOAST_VARIANTS.info;
  const durationMs = typeof toast.duration === 'number' ? toast.duration : 4000;

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: shouldReduceMotion ? 0 : 16, scale: shouldReduceMotion ? 1 : 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: shouldReduceMotion ? 0 : 12, scale: shouldReduceMotion ? 1 : 0.95 }}
      transition={
        shouldReduceMotion
          ? { duration: 0.01 }
          : { type: 'spring', stiffness: 420, damping: 32, mass: 0.85 }
      }
      className={`relative w-[calc(100vw-2rem)] sm:w-[376px] max-w-md rounded-2xl border ${variant.borderClass} bg-surface/95 dark:bg-surface/90 backdrop-blur-xl shadow-[0_14px_34px_-10px_rgba(24,26,32,0.16)] dark:shadow-[0_16px_38px_rgba(0,0,0,0.55)] p-3.5 overflow-hidden flex items-center gap-3 pointer-events-auto`}
      role="alert"
    >
      <ToastIconBadge variant={variant} />

      <div className="flex-1 min-w-0 pr-1">
        {toast.title && (
          <div className="text-[13px] font-bold text-navy leading-snug tracking-tight">
            {toast.title}
          </div>
        )}
        {toast.message && (
          <div className="text-xs text-muted leading-relaxed mt-0.5">{toast.message}</div>
        )}
      </div>

      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        className="p-1.5 rounded-xl text-muted hover:text-navy hover:bg-surface-canvas dark:hover:bg-surface-raised transition-colors cursor-pointer shrink-0 focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none"
        aria-label="Dismiss notification"
      >
        <X className="w-3.5 h-3.5" />
      </button>

      {!shouldReduceMotion && durationMs > 0 && (
        <ToastProgressBar durationMs={durationMs} barClass={variant.barClass} />
      )}
    </motion.div>
  );
}
