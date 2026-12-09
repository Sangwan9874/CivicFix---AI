import React, { useRef } from 'react';
import { motion, useInView, useReducedMotion } from 'framer-motion';

/**
 * Highlighter
 * Magic UI-inspired animated text highlighter supporting `underline` and `highlight`
 * actions, with automatic viewport trigger and reduced-motion support.
 */
export function Highlighter({
  children,
  action = 'highlight',
  color = '#ffd1dc',
  strokeWidth = 2.2,
  animationDuration = 0.65,
  isView = true,
  className = '',
}) {
  const ref = useRef(null);
  const isInView = useInView(ref, { once: true, margin: '-10%' });
  const shouldReduceMotion = useReducedMotion();
  const shouldAnimate = !isView || isInView;

  if (action === 'underline') {
    return (
      <span ref={ref} className={`relative inline-block whitespace-nowrap ${className}`}>
        <span className="relative z-10">{children}</span>
        <svg
          aria-hidden="true"
          viewBox="0 0 120 10"
          preserveAspectRatio="none"
          className="pointer-events-none absolute -bottom-1 left-0 h-[7px] w-full overflow-visible"
        >
          <motion.path
            d="M 2 6 Q 60 2 118 6"
            fill="none"
            stroke={color}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            initial={{ pathLength: shouldReduceMotion ? 1 : 0, opacity: shouldReduceMotion ? 1 : 0 }}
            animate={
              shouldAnimate
                ? { pathLength: 1, opacity: 1 }
                : { pathLength: 0, opacity: 0 }
            }
            transition={{
              duration: shouldReduceMotion ? 0 : animationDuration,
              ease: [0.22, 1, 0.36, 1],
              delay: shouldReduceMotion ? 0 : 0.25,
            }}
          />
        </svg>
      </span>
    );
  }

  return (
    <span ref={ref} className={`relative inline-block px-1 -mx-0.5 ${className}`}>
      <motion.span
        aria-hidden="true"
        style={{ backgroundColor: color }}
        className="pointer-events-none absolute inset-0 rounded-md origin-left"
        initial={{ scaleX: shouldReduceMotion ? 1 : 0 }}
        animate={shouldAnimate ? { scaleX: 1 } : { scaleX: 0 }}
        transition={{
          duration: shouldReduceMotion ? 0 : animationDuration,
          ease: [0.22, 1, 0.36, 1],
          delay: shouldReduceMotion ? 0 : 0.4,
        }}
      />
      <span className="relative z-10">{children}</span>
    </span>
  );
}

export default Highlighter;
