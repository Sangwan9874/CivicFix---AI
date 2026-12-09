import React, { useState, useRef, useEffect } from 'react';
import { Sun, Moon } from 'lucide-react';
import { motion } from 'framer-motion';
import { useTheme } from '../../context/ThemeContext';

/**
 * CinematicThemeSwitcher
 *
 * Skeuomorphic pill theme switch with multi-layer inset shadows, glossy rim,
 * bouncy spring thumb, and grainy particle burst on toggle.
 */
export default function CinematicThemeSwitcher({
  className = '',
  id = 'themeToggleBtn',
  size = 'sm',
}) {
  const { isDark, toggleTheme } = useTheme();
  const [particles, setParticles] = useState([]);
  const [isAnimating, setIsAnimating] = useState(false);
  const toggleRef = useRef(null);
  const timerRef = useRef(null);

  const isSmall = size === 'sm';
  const label = isDark ? 'Switch to light mode' : 'Switch to dark mode';

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const generateParticles = () => {
    const newParticles = [];
    const particleCount = 3;

    for (let i = 0; i < particleCount; i++) {
      newParticles.push({
        id: i,
        delay: i * 0.1,
        duration: 0.6 + i * 0.1,
      });
    }

    setParticles(newParticles);
    setIsAnimating(true);

    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      setIsAnimating(false);
      setParticles([]);
    }, 1000);
  };

  const handleToggle = (e) => {
    generateParticles();
    toggleTheme(e);
  };

  return (
    <div className={`relative inline-flex items-center shrink-0 ${className}`}>
      {/* Pill-shaped track container */}
      <motion.button
        ref={toggleRef}
        id={id}
        type="button"
        onClick={handleToggle}
        className={`relative flex items-center rounded-full transition-all duration-300 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 touch-manipulation ${
          isSmall
            ? 'h-[30px] w-[54px] p-[3px]'
            : 'h-[64px] w-[104px] p-[6px]'
        }`}
        style={{
          background: isDark
            ? 'radial-gradient(ellipse at top left, #1e293b 0%, #0f172a 40%, #020617 100%)'
            : 'radial-gradient(ellipse at top left, #ffffff 0%, #f1f5f9 40%, #cbd5e1 100%)',
          boxShadow: isDark
            ? `
              inset 4px 4px 10px rgba(0, 0, 0, 0.9),
              inset -4px -4px 10px rgba(71, 85, 105, 0.35),
              inset 0 2px 4px rgba(0, 0, 0, 1),
              inset 0 -2px 4px rgba(71, 85, 105, 0.35),
              0 1px 1px rgba(255, 255, 255, 0.05),
              0 4px 12px rgba(0, 0, 0, 0.45)
            `
            : `
              inset 4px 4px 10px rgba(148, 163, 184, 0.5),
              inset -4px -4px 10px rgba(255, 255, 255, 1),
              inset 0 2px 4px rgba(148, 163, 184, 0.4),
              inset 0 -2px 4px rgba(255, 255, 255, 1),
              0 1px 2px rgba(255, 255, 255, 1),
              0 4px 12px rgba(0, 0, 0, 0.08)
            `,
          border: isDark
            ? '1.5px solid rgba(51, 65, 85, 0.7)'
            : '1.5px solid rgba(203, 213, 225, 0.7)',
        }}
        aria-label={label}
        title={label}
        aria-pressed={isDark}
        whileTap={{ scale: 0.96 }}
      >
        {/* Deep inner groove/rim effect */}
        <div
          className="absolute inset-[2px] rounded-full pointer-events-none"
          style={{
            boxShadow: isDark
              ? 'inset 0 2px 5px rgba(0, 0, 0, 0.9), inset 0 -1px 2px rgba(71, 85, 105, 0.3)'
              : 'inset 0 2px 5px rgba(100, 116, 139, 0.35), inset 0 -1px 2px rgba(255, 255, 255, 0.8)',
          }}
        />

        {/* Multi-layer glossy overlay */}
        <div
          className="absolute inset-0 rounded-full pointer-events-none"
          style={{
            background: isDark
              ? `
                radial-gradient(ellipse at top, rgba(71, 85, 105, 0.15) 0%, transparent 50%),
                linear-gradient(to bottom, rgba(71, 85, 105, 0.2) 0%, transparent 30%, transparent 70%, rgba(0, 0, 0, 0.3) 100%)
              `
              : `
                radial-gradient(ellipse at top, rgba(255, 255, 255, 0.8) 0%, transparent 50%),
                linear-gradient(to bottom, rgba(255, 255, 255, 0.7) 0%, transparent 30%, transparent 70%, rgba(148, 163, 184, 0.15) 100%)
              `,
            mixBlendMode: 'overlay',
          }}
        />

        {/* Ambient occlusion effect */}
        <div
          className="absolute inset-0 rounded-full pointer-events-none"
          style={{
            boxShadow: isDark
              ? 'inset 0 0 12px rgba(0, 0, 0, 0.5)'
              : 'inset 0 0 12px rgba(148, 163, 184, 0.2)',
          }}
        />

        {/* Background Icons */}
        <div
          className={`absolute inset-0 flex items-center justify-between pointer-events-none ${
            isSmall ? 'px-2' : 'px-4'
          }`}
        >
          <Sun
            size={isSmall ? 11 : 20}
            className={isDark ? 'text-yellow-100/70' : 'text-amber-600'}
          />
          <Moon
            size={isSmall ? 11 : 20}
            className={isDark ? 'text-yellow-100' : 'text-slate-600/80'}
          />
        </div>

        {/* Circular Thumb with Bouncy Spring Physics */}
        <motion.div
          className={`relative z-10 flex items-center justify-center rounded-full overflow-hidden ${
            isSmall ? 'h-[21px] w-[21px]' : 'h-[44px] w-[44px]'
          }`}
          style={{
            background: isDark
              ? 'linear-gradient(145deg, #64748b 0%, #475569 50%, #334155 100%)'
              : 'linear-gradient(145deg, #ffffff 0%, #fefefe 50%, #f8fafc 100%)',
            boxShadow: isDark
              ? `
                inset 2px 2px 4px rgba(100, 116, 139, 0.4),
                inset -2px -2px 4px rgba(0, 0, 0, 0.8),
                inset 0 1px 1px rgba(255, 255, 255, 0.15),
                0 1px 2px rgba(255, 255, 255, 0.1),
                0 6px 16px rgba(0, 0, 0, 0.6),
                0 2px 6px rgba(0, 0, 0, 0.45)
              `
              : `
                inset 2px 2px 4px rgba(203, 213, 225, 0.3),
                inset -2px -2px 4px rgba(255, 255, 255, 1),
                inset 0 1px 2px rgba(255, 255, 255, 1),
                0 1px 2px rgba(255, 255, 255, 1),
                0 6px 16px rgba(0, 0, 0, 0.18),
                0 2px 6px rgba(0, 0, 0, 0.1)
              `,
            border: isDark
              ? '1.5px solid rgba(148, 163, 184, 0.35)'
              : '1.5px solid rgba(255, 255, 255, 0.95)',
          }}
          initial={false}
          animate={{
            x: isDark ? (isSmall ? 24 : 46) : 0,
          }}
          transition={{
            type: 'spring',
            stiffness: 300,
            damping: 20,
          }}
        >
          {/* Glossy shine overlay on thumb */}
          <div
            className="absolute inset-0 rounded-full pointer-events-none"
            style={{
              background:
                'linear-gradient(to bottom, rgba(255, 255, 255, 0.4) 0%, transparent 40%, rgba(0, 0, 0, 0.1) 100%)',
              mixBlendMode: 'overlay',
            }}
          />

          {/* Particle Layer - expanding circles from center with grainy texture */}
          {isAnimating &&
            particles.map((particle) => (
              <motion.div
                key={particle.id}
                className="absolute inset-0 flex items-center justify-center pointer-events-none"
              >
                <motion.div
                  className="absolute rounded-full"
                  style={{
                    width: isSmall ? '7px' : '10px',
                    height: isSmall ? '7px' : '10px',
                    background: isDark
                      ? 'radial-gradient(circle, rgba(147, 197, 253, 0.5) 0%, rgba(147, 197, 253, 0) 70%)'
                      : 'radial-gradient(circle, rgba(251, 191, 36, 0.7) 0%, rgba(251, 191, 36, 0) 70%)',
                    mixBlendMode: 'normal',
                  }}
                  initial={{ scale: 0, opacity: 0 }}
                  animate={{ scale: isDark ? 6 : 8, opacity: [0, 1, 0] }}
                  transition={{
                    duration: isDark ? 0.5 : particle.duration,
                    delay: particle.delay,
                    ease: 'easeOut',
                  }}
                >
                  {/* Grainy texture overlay */}
                  <div
                    className="absolute inset-0 rounded-full opacity-40"
                    style={{
                      backgroundImage: `url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noiseFilter'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noiseFilter)'/%3E%3C/svg%3E")`,
                      mixBlendMode: 'overlay',
                    }}
                  />
                </motion.div>
              </motion.div>
            ))}

          {/* Active Thumb Icon */}
          <div className="relative z-10">
            {isDark ? (
              <Moon size={isSmall ? 11 : 20} className="text-yellow-200" />
            ) : (
              <Sun size={isSmall ? 11 : 20} className="text-amber-500" />
            )}
          </div>
        </motion.div>
      </motion.button>
    </div>
  );
}
