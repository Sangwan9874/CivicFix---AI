import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Loader2 } from 'lucide-react';

const VARIANT_CLASSES = {
  primary: {
    base: 'border-emerald-600/55 dark:border-emerald-400/50 bg-transparent text-emerald-800 dark:text-emerald-300 hover:text-white dark:hover:text-stone-950 focus-visible:ring-emerald-600 dark:focus-visible:ring-emerald-400',
    circle: 'bg-gradient-to-r from-emerald-600 to-teal-700 dark:from-emerald-400 dark:to-teal-400',
    arrow: 'stroke-emerald-700 dark:stroke-emerald-300 group-hover:stroke-white dark:group-hover:stroke-stone-950',
  },
  inverse: {
    base: 'border-emerald-300/60 bg-white/10 text-white hover:text-emerald-950 focus-visible:ring-white',
    circle: 'bg-white',
    arrow: 'stroke-emerald-200 group-hover:stroke-emerald-950',
  },
};

const SIZE_CLASSES = {
  sm: {
    button: 'px-7 py-2 text-[13.5px] min-h-[40px]',
    leftIn: 'left-[-25%] group-hover:left-3.5',
    rightOut: 'right-3.5 group-hover:right-[-25%]',
    leftOut: 'left-3.5 group-hover:left-[-25%]',
    rightIn: 'right-[-25%] group-hover:right-3.5',
    textRight: '-translate-x-2.5 group-hover:translate-x-2.5',
    textLeft: 'translate-x-2.5 group-hover:-translate-x-2.5',
    circle: 'group-hover:w-[220px] group-hover:h-[220px]',
  },
  md: {
    button: 'px-9 py-3.5 text-sm sm:text-[15px] min-h-[48px]',
    leftIn: 'left-[-25%] group-hover:left-4',
    rightOut: 'right-4 group-hover:right-[-25%]',
    leftOut: 'left-4 group-hover:left-[-25%]',
    rightIn: 'right-[-25%] group-hover:right-4',
    textRight: '-translate-x-3 group-hover:translate-x-3',
    textLeft: 'translate-x-3 group-hover:-translate-x-3',
    circle: 'group-hover:w-[320px] group-hover:h-[320px]',
  },
  lg: {
    button: 'px-9 py-3.5 text-[15px] sm:text-base min-h-[54px]',
    leftIn: 'left-[-25%] group-hover:left-5',
    rightOut: 'right-5 group-hover:right-[-25%]',
    leftOut: 'left-5 group-hover:left-[-25%]',
    rightIn: 'right-[-25%] group-hover:right-5',
    textRight: '-translate-x-3 group-hover:translate-x-3',
    textLeft: 'translate-x-3 group-hover:-translate-x-3',
    circle: 'group-hover:w-[540px] group-hover:h-[540px]',
  },
};

/**
 * FlowButton
 * Pill button with a flowing circular fill, morphing radius, and dual-arrow slide on hover,
 * styled in CivicFix AI's emerald/teal palette. Renders a React Router Link when `to` is passed.
 */
export function FlowButton({
  text = 'Sign in',
  children,
  to,
  type = 'button',
  onClick,
  disabled = false,
  loading = false,
  variant = 'primary',
  size = 'md',
  direction = 'right',
  className = '',
}) {
  const label = children ?? text;
  const isDisabled = disabled || loading;
  const isBack = direction === 'left';
  const ArrowIcon = isBack ? ArrowLeft : ArrowRight;
  const palette = VARIANT_CLASSES[variant] || VARIANT_CLASSES.primary;
  const sizing = SIZE_CLASSES[size] || SIZE_CLASSES.md;

  const sharedClassName = `group relative inline-flex items-center justify-center gap-1 overflow-hidden rounded-[100px] border-[1.5px] font-semibold cursor-pointer transition-all duration-[600ms] ease-[cubic-bezier(0.23,1,0.32,1)] hover:border-transparent hover:rounded-[12px] active:scale-[0.95] focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:opacity-60 disabled:cursor-not-allowed disabled:active:scale-100 ${palette.base} ${sizing.button} ${className}`;

  const content = loading ? (
    <span className="relative z-[2] inline-flex items-center gap-2">
      <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
      <span>Processing request...</span>
    </span>
  ) : (
    <>
      <ArrowIcon
        aria-hidden="true"
        className={`absolute w-4 h-4 fill-none z-[9] transition-all duration-[800ms] ease-[cubic-bezier(0.34,1.56,0.64,1)] ${palette.arrow} ${isBack ? sizing.leftOut : sizing.leftIn}`}
      />
      <span
        className={`relative z-[1] transition-all duration-[800ms] ease-out ${isBack ? sizing.textLeft : sizing.textRight}`}
      >
        {label}
      </span>
      <span
        aria-hidden="true"
        className={`absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-4 h-4 rounded-[50%] opacity-0 group-hover:opacity-100 transition-all duration-[800ms] ease-[cubic-bezier(0.19,1,0.22,1)] ${palette.circle} ${sizing.circle}`}
      />
      <ArrowIcon
        aria-hidden="true"
        className={`absolute w-4 h-4 fill-none z-[9] transition-all duration-[800ms] ease-[cubic-bezier(0.34,1.56,0.64,1)] ${palette.arrow} ${isBack ? sizing.rightIn : sizing.rightOut}`}
      />
    </>
  );

  if (to) {
    return (
      <Link to={to} onClick={onClick} className={sharedClassName}>
        {content}
      </Link>
    );
  }

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={isDisabled}
      aria-busy={loading}
      className={sharedClassName}
    >
      {content}
    </button>
  );
}

export default FlowButton;
