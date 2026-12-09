import React, { useEffect, useRef } from 'react';
import { useReducedMotion } from 'framer-motion';

/**
 * BackgroundGradientAnimation
 * Smooth, ambient mesh-gradient background tailored to CivicFix AI's
 * warm-cream / deep-slate surfaces with emerald, teal, and amber accents.
 * Subtly shifts a wide radial wash toward the cursor on pointer devices.
 */
export function BackgroundGradientAnimation({
  children,
  className = '',
  containerClassName = '',
  interactive = true,
}) {
  const containerRef = useRef(null);
  const shouldReduceMotion = useReducedMotion();

  const currentPos = useRef({ x: 50, y: 50 });
  const targetPos = useRef({ x: 50, y: 50 });

  useEffect(() => {
    if (!interactive || shouldReduceMotion) return;

    let rafId = null;

    const handleMouseMove = (event) => {
      const width = window.innerWidth || 1;
      const height = window.innerHeight || 1;
      targetPos.current = {
        x: (event.clientX / width) * 100,
        y: (event.clientY / height) * 100,
      };
    };

    const tick = () => {
      currentPos.current.x += (targetPos.current.x - currentPos.current.x) * 0.06;
      currentPos.current.y += (targetPos.current.y - currentPos.current.y) * 0.06;

      if (containerRef.current) {
        containerRef.current.style.setProperty('--cursor-x', `${currentPos.current.x.toFixed(2)}%`);
        containerRef.current.style.setProperty('--cursor-y', `${currentPos.current.y.toFixed(2)}%`);
      }

      rafId = requestAnimationFrame(tick);
    };

    window.addEventListener('mousemove', handleMouseMove, { passive: true });
    rafId = requestAnimationFrame(tick);

    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [interactive, shouldReduceMotion]);

  return (
    <div
      ref={containerRef}
      style={{
        '--cursor-x': '50%',
        '--cursor-y': '50%',
      }}
      className={`overflow-hidden bg-[linear-gradient(135deg,var(--bg-grad-start),var(--bg-grad-end))] ${
        containerClassName || 'relative h-screen w-screen'
      }`}
    >
      <div className="gradients-container relative h-full w-full pointer-events-none">
        {/* Top-right emerald ambient wash */}
        <div
          className="absolute -top-[20%] -right-[10%] h-[65vmax] w-[65vmax] rounded-full blur-[110px] animate-first
            bg-[radial-gradient(circle_at_center,rgba(16,185,129,0.22)_0%,rgba(16,185,129,0)_68%)]
            dark:bg-[radial-gradient(circle_at_center,rgba(16,185,129,0.18)_0%,rgba(16,185,129,0)_68%)]"
        />

        {/* Bottom-left teal ambient wash */}
        <div
          className="absolute -bottom-[25%] -left-[10%] h-[60vmax] w-[60vmax] rounded-full blur-[110px] animate-second
            bg-[radial-gradient(circle_at_center,rgba(20,184,166,0.20)_0%,rgba(20,184,166,0)_68%)]
            dark:bg-[radial-gradient(circle_at_center,rgba(20,184,166,0.16)_0%,rgba(20,184,166,0)_68%)]"
        />

        {/* Warm amber civic accent wash */}
        <div
          className="absolute top-[20%] left-[25%] h-[50vmax] w-[50vmax] rounded-full blur-[120px] animate-third
            bg-[radial-gradient(circle_at_center,rgba(245,158,11,0.14)_0%,rgba(245,158,11,0)_70%)]
            dark:bg-[radial-gradient(circle_at_center,rgba(13,148,136,0.14)_0%,rgba(13,148,136,0)_70%)]"
        />

        {/* Wide cursor-reactive gradient wash (no sharp dot) */}
        {interactive && !shouldReduceMotion && (
          <div
            className="absolute inset-0 transition-opacity duration-500
              bg-[radial-gradient(45vmax_circle_at_var(--cursor-x)_var(--cursor-y),rgba(16,185,129,0.14)_0%,rgba(20,184,166,0.06)_40%,transparent_75%)]
              dark:bg-[radial-gradient(45vmax_circle_at_var(--cursor-x)_var(--cursor-y),rgba(16,185,129,0.16)_0%,rgba(20,184,166,0.07)_40%,transparent_75%)]"
          />
        )}
      </div>

      {children ? <div className={className}>{children}</div> : null}
    </div>
  );
}

export default BackgroundGradientAnimation;
