import React from 'react';
import { TrendingUp, TrendingDown } from 'lucide-react';
import Card from './Card';

/**
 * StatCard
 * Professional metric summary card with icon, number, label, optional trend, and supporting context.
 * Utilizes the reusable Card component with 3D tilt and tabular figures for numbers.
 */
export default function StatCard({
  title,
  value,
  subtext,
  icon: Icon,
  iconSrc,
  accentColor = 'emerald', // 'emerald' | 'teal' | 'blue' | 'amber' | 'purple' | 'rose'
  badge,
  trend, // Optional: { value: string, direction?: 'up' | 'down', isGood?: boolean, label?: string }
  onClick,
}) {
  const colorMap = {
    emerald: {
      bg: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20',
      pill: 'bg-emerald-100 text-emerald-800',
    },
    teal: {
      bg: 'bg-teal-500/10 text-teal-600 dark:text-teal-400 border-teal-500/20',
      pill: 'bg-teal-100 text-teal-800',
    },
    blue: {
      bg: 'bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/20',
      pill: 'bg-blue-100 text-blue-800',
    },
    amber: {
      bg: 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20',
      pill: 'bg-amber-100 text-amber-800',
    },
    purple: {
      bg: 'bg-violet-500/10 text-violet-600 dark:text-violet-400 border-violet-500/20',
      pill: 'bg-purple-100 text-purple-800',
    },
    rose: {
      bg: 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20',
      pill: 'bg-rose-100 text-rose-800',
    },
  };

  const scheme = colorMap[accentColor] || colorMap.emerald;

  return (
    <Card
      variant="flat"
      tilt={false}
      onClick={onClick}
      className={`p-4 sm:p-5 h-full flex items-center gap-3.5 transition-colors ${
        onClick ? 'cursor-pointer hover:border-border-strong hover:bg-surface-raised/50' : ''
      }`}
    >
      {iconSrc ? (
        <img
          src={iconSrc}
          alt=""
          loading="lazy"
          decoding="async"
          className="w-11 h-11 sm:w-12 sm:h-12 object-contain shrink-0"
        />
      ) : (
        Icon && (
          <div
            className={`w-11 h-11 rounded-xl flex items-center justify-center shrink-0 border ${scheme.bg}`}
          >
            <Icon className="w-5 h-5" strokeWidth={1.9} />
          </div>
        )
      )}

      <div className="min-w-0 flex-1">
        <span className="block text-xs font-medium text-muted leading-tight truncate">
          {title}
        </span>

        <div className="flex items-baseline gap-2 mt-1">
          <span className="text-2xl font-bold text-navy tracking-tight tabular-nums leading-none">
            {value}
          </span>
          {badge && (
            <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${scheme.pill}`}>
              {badge}
            </span>
          )}
        </div>

        {trend && (
          <div className="flex items-center gap-1.5 mt-1.5 text-[11px] font-semibold">
            {trend.direction === 'down' ? (
              <TrendingDown
                className={`w-3.5 h-3.5 ${trend.isGood ? 'text-emerald-600' : 'text-rose-600'}`}
              />
            ) : (
              <TrendingUp
                className={`w-3.5 h-3.5 ${trend.isGood ? 'text-emerald-600' : 'text-rose-600'}`}
              />
            )}
            <span className={trend.isGood ? 'text-emerald-700' : 'text-rose-700'}>
              {trend.value}
            </span>
            {trend.label && (
              <span className="text-muted font-normal">{trend.label}</span>
            )}
          </div>
        )}

        {subtext && (
          <p className="text-[11.5px] text-muted mt-1 line-clamp-1">
            {subtext}
          </p>
        )}
      </div>
    </Card>
  );
}
