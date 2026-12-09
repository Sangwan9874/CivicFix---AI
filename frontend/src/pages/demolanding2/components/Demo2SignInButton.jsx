import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';

/**
 * Demo2SignInButton
 *
 * Animated Sign in button refined with unslop principles:
 * - 36px height (h-9), 16px horizontal padding (px-4), 8px radius (rounded-lg)
 * - Quiet hairline border and neutral surface step on hover (no glows or gradients)
 * - Weight 500 sentence-case label + 16px 1.5-stroke Lucide icon
 * - Compositor-only transform/opacity arrow-swap on hover with cubic-bezier(0.22, 1, 0.36, 1)
 * - Press scale 0.98 and prefers-reduced-motion support
 */
export default function Demo2SignInButton({
  to = '/login',
  label = 'Sign in',
  className = '',
  onClick,
}) {
  return (
    <Link
      to={to}
      onClick={onClick}
      className={`group relative inline-flex items-center justify-center gap-2 h-9 px-4 rounded-lg text-sm font-medium text-[#181A20] dark:text-[#ECE9E2] bg-[#FFFDF8] dark:bg-[#161F30] border border-[#181A20]/10 dark:border-[#ECE9E2]/12 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:shadow-none hover:bg-[#F3EDE0] dark:hover:bg-[#1E2A40] active:scale-[0.98] transition-[background-color,border-color,transform] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] focus-visible:outline-2 focus-visible:outline-emerald-600 focus-visible:outline-offset-2 whitespace-nowrap ${className}`.trim()}
    >
      <span>{label}</span>
      <span
        className="relative w-4 h-4 overflow-hidden inline-flex items-center justify-center text-[#5C5549] dark:text-[#9CA3AF] group-hover:text-[#181A20] dark:group-hover:text-[#ECE9E2] transition-colors duration-150"
        aria-hidden="true"
      >
        <ArrowRight
          className="w-4 h-4 transition-[transform,opacity] duration-180 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:translate-x-4 group-hover:opacity-0 motion-reduce:transition-none motion-reduce:group-hover:translate-x-0 motion-reduce:group-hover:opacity-100"
          strokeWidth={1.5}
        />
        <ArrowRight
          className="w-4 h-4 absolute -translate-x-4 opacity-0 transition-[transform,opacity] duration-180 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:translate-x-0 group-hover:opacity-100 motion-reduce:hidden"
          strokeWidth={1.5}
        />
      </span>
    </Link>
  );
}
