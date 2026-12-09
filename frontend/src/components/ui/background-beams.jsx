import React from 'react';

/**
 * BackgroundBeams (Aceternity UI inspired)
 *
 * Full-bleed animated SVG light rays and glowing collision paths that stretch across the left
 * and right margins of the viewport, eliminating empty dead space and creating depth.
 */
export function BackgroundBeams({ className = '' }) {

  return (
    <div
      className={`absolute inset-0 overflow-hidden pointer-events-none z-0 ${className}`}
      aria-hidden="true"
    >
      <svg
        className="absolute w-full h-full"
        viewBox="0 0 1440 900"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        preserveAspectRatio="xMidYMid slice"
      >
        <defs>
          <linearGradient id="beamGrad1" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#10B981" stopOpacity="0.3" />
            <stop offset="50%" stopColor="#059669" stopOpacity="0.1" />
            <stop offset="100%" stopColor="#14B8A6" stopOpacity="0" />
          </linearGradient>

          <linearGradient id="beamGrad2" x1="100%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#34D399" stopOpacity="0.25" />
            <stop offset="60%" stopColor="#0D9488" stopOpacity="0.08" />
            <stop offset="100%" stopColor="#059669" stopOpacity="0" />
          </linearGradient>

          <radialGradient id="centerGlow" cx="50%" cy="40%" r="50%">
            <stop offset="0%" stopColor="#10B981" stopOpacity="0.12" />
            <stop offset="100%" stopColor="#10B981" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Ambient Center Glow */}
        <rect width="1440" height="900" fill="url(#centerGlow)" />
      </svg>
    </div>
  );
}
