import React, { useEffect, useRef, useState } from 'react';
import { motion, useInView, useReducedMotion } from 'framer-motion';
import { Layers } from 'lucide-react';

export const DEFAULT_URGENCY_METRICS = [
  {
    id: 'road-depth',
    label: 'Road Depth & Cavity Hazard',
    score: 94,
    tone: 'emerald',
  },
  {
    id: 'traffic-density',
    label: 'Traffic Density Impact (Outer Ring Road)',
    score: 88,
    tone: 'amber',
  },
  {
    id: 'weather-factor',
    label: 'Weather & Rain Deterioration Factor',
    score: 76,
    tone: 'teal',
  },
];

const TONE_STYLES = {
  emerald: {
    bar: 'bg-gradient-to-r from-emerald-500 to-emerald-600',
    glowActive: 'shadow-[0_0_12px_rgba(16,185,129,0.45)]',
    glowHover: 'group-hover/row:shadow-[0_0_14px_rgba(16,185,129,0.55)]',
  },
  amber: {
    bar: 'bg-gradient-to-r from-amber-400 to-amber-500',
    glowActive: 'shadow-[0_0_12px_rgba(245,158,11,0.45)]',
    glowHover: 'group-hover/row:shadow-[0_0_14px_rgba(245,158,11,0.55)]',
  },
  teal: {
    bar: 'bg-gradient-to-r from-teal-400 to-teal-600',
    glowActive: 'shadow-[0_0_12px_rgba(20,184,166,0.45)]',
    glowHover: 'group-hover/row:shadow-[0_0_14px_rgba(20,184,166,0.55)]',
  },
};

function AnimatedScore({ target, active, delayMs, durationMs = 850, reduceMotion }) {
  const [value, setValue] = useState(reduceMotion ? target : 0);

  useEffect(() => {
    if (reduceMotion) {
      setValue(target);
      return undefined;
    }
    if (!active) return undefined;

    let rafId = 0;
    let startTime = null;
    const timer = window.setTimeout(() => {
      const tick = (now) => {
        if (startTime === null) startTime = now;
        const progress = Math.min(1, (now - startTime) / durationMs);
        const eased = 1 - Math.pow(1 - progress, 3);
        setValue(Math.round(eased * target));
        if (progress < 1) {
          rafId = window.requestAnimationFrame(tick);
        } else {
          setValue(target);
        }
      };
      rafId = window.requestAnimationFrame(tick);
    }, delayMs);

    return () => {
      window.clearTimeout(timer);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [active, delayMs, durationMs, reduceMotion, target]);

  return <span data-testid="urgency-score">{value}</span>;
}

function MetricRow({ metric, index, inView, reduceMotion }) {
  const styles = TONE_STYLES[metric.tone] || TONE_STYLES.teal;
  const delaySec = index * 0.16;
  const durationSec = 0.85;
  const [isFilling, setIsFilling] = useState(false);

  useEffect(() => {
    if (reduceMotion || !inView) return undefined;
    const startTimer = window.setTimeout(() => setIsFilling(true), delaySec * 1000);
    const endTimer = window.setTimeout(
      () => setIsFilling(false),
      (delaySec + durationSec) * 1000 + 60
    );
    return () => {
      window.clearTimeout(startTimer);
      window.clearTimeout(endTimer);
    };
  }, [delaySec, durationSec, inView, reduceMotion]);

  const clampedScore = Math.max(0, Math.min(100, Number(metric.score) || 0));

  return (
    <motion.div
      initial={reduceMotion ? false : { opacity: 0, y: 8 }}
      animate={inView || reduceMotion ? { opacity: 1, y: 0 } : { opacity: 0, y: 8 }}
      transition={{ duration: 0.35, delay: reduceMotion ? 0 : delaySec * 0.7, ease: 'easeOut' }}
      className="group/row rounded-xl px-2.5 py-1.5 -mx-2.5 transition-colors duration-200 hover:bg-[#F3EDE0]/85 dark:hover:bg-[#1C273B]/80"
    >
      <div className="flex justify-between items-center text-xs text-[#5C5549] dark:text-[#94A3B8] mb-1.5 gap-2">
        <span className="font-medium transition-colors duration-200 group-hover/row:text-[#181A20] dark:group-hover/row:text-white">
          {metric.label}
        </span>
        <span className="font-mono font-bold text-[#181A20] dark:text-[#E8EEF7] tabular-nums shrink-0">
          <AnimatedScore
            target={clampedScore}
            active={inView}
            delayMs={delaySec * 1000}
            durationMs={durationSec * 1000}
            reduceMotion={reduceMotion}
          />{' '}
          / 100
        </span>
      </div>

      <div className="w-full h-2.5 rounded-full bg-[#E8E0CE] dark:bg-[#1F2B3E] overflow-hidden">
        <motion.div
          data-testid="urgency-bar"
          initial={reduceMotion ? { width: `${clampedScore}%` } : { width: '0%' }}
          animate={
            inView || reduceMotion
              ? { width: `${clampedScore}%` }
              : { width: '0%' }
          }
          transition={
            reduceMotion
              ? { duration: 0 }
              : {
                  duration: durationSec,
                  delay: delaySec,
                  ease: [0.22, 1, 0.36, 1],
                }
          }
          className={`relative h-full rounded-full transition-shadow duration-300 ${styles.bar} ${
            isFilling ? styles.glowActive : ''
          } ${styles.glowHover}`}
        >
          {isFilling && !reduceMotion && (
            <motion.span
              aria-hidden="true"
              initial={{ x: '-100%' }}
              animate={{ x: '200%' }}
              transition={{ duration: 0.75, ease: 'easeInOut' }}
              className="pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-white/45 to-transparent rounded-full"
            />
          )}
        </motion.div>
      </div>
    </motion.div>
  );
}

/**
 * UrgencyBreakdownCard
 * Scroll-triggered animated Multi-Factor Urgency Breakdown panel.
 */
export default function UrgencyBreakdownCard({ metrics = DEFAULT_URGENCY_METRICS }) {
  const containerRef = useRef(null);
  const reduceMotion = useReducedMotion();
  const inView = useInView(containerRef, { once: true, amount: 0.35 });

  return (
    <div
      ref={containerRef}
      className="p-4 sm:p-5 rounded-2xl bg-[#FAF6EE] dark:bg-[#161F30] border border-[#E8E0CE] dark:border-[#1F2B3E] shadow-2xs space-y-3"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold text-[#181A20] dark:text-[#E8EEF7] flex items-center gap-2">
          <motion.span
            initial={reduceMotion ? false : { scale: 0.85, opacity: 0.6 }}
            animate={inView || reduceMotion ? { scale: 1, opacity: 1 } : { scale: 0.85, opacity: 0.6 }}
            transition={{ duration: 0.4, ease: 'easeOut' }}
            className="inline-flex"
          >
            <Layers className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
          </motion.span>
          <span>Multi-Factor Urgency Breakdown</span>
        </span>
      </div>

      <div className="space-y-1.5">
        {metrics.map((metric, idx) => (
          <MetricRow
            key={metric.id || metric.label}
            metric={metric}
            index={idx}
            inView={inView}
            reduceMotion={Boolean(reduceMotion)}
          />
        ))}
      </div>
    </div>
  );
}
