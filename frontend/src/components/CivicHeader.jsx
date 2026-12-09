import React from 'react';
import { Link } from 'react-router-dom';
import CivicLogo3D from './CivicLogo3D';

/**
 * CivicHeader
 * Institutional municipal authority branding with shield emblem and state infrastructure badge.
 */
export default function CivicHeader({
  className = '',
  variant = 'dark',
  size = 'md',
  showBadge = true,
  showSubtitle = true,
}) {
  const isLight = variant === 'light';
  const isLarge = size === 'lg';
  const isHero = size === 'hero';

  return (
    <header className={`flex items-center min-w-0 ${className}`}>
      <Link
        to="/"
        className={`inline-flex items-center group focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 rounded-xl px-1 sm:px-2 py-1 transition-all min-w-0 ${
          isHero ? 'gap-3 sm:gap-4' : isLarge ? 'gap-3 sm:gap-3.5' : 'gap-2.5 sm:gap-3'
        }`}
        aria-label="CivicFix AI home"
      >
        {/* 3D Distinctive Brand Mark Emblem */}
        <CivicLogo3D
          size={isHero ? 'lg' : isLarge ? 'lg' : 'md'}
          animated={true}
          interactive={true}
          className={`cf-brand-mark group-hover:scale-105 transition-[transform,width,height] duration-300 shrink-0 ${
            isHero
              ? '!w-12 !h-12 sm:!w-[62px] sm:!h-[62px] lg:!w-[70px] lg:!h-[70px]'
              : isLarge
                ? '!w-11 !h-11 sm:!w-[56px] sm:!h-[56px]'
                : '!w-9 !h-9 sm:!w-[42px] sm:!h-[42px]'
          }`}
        />

        {/* Brand Name & Authority Designation */}
        <div className="flex flex-col justify-center text-left min-w-0">
          <div className={`flex items-center min-w-0 ${isHero || isLarge ? 'gap-2 sm:gap-2.5' : 'gap-1.5 sm:gap-2'}`}>
            <span className={`font-black tracking-tight transition-[font-size,color] duration-300 truncate leading-none ${
              isHero
                ? 'text-[22px] min-[360px]:text-[24px] sm:text-[28px] lg:text-[32px]'
                : isLarge
                  ? 'text-[24px] min-[360px]:text-[26px] sm:text-[28px] lg:text-[30px]'
                  : 'text-[17px] min-[360px]:text-[18px] sm:text-[20px]'
            } ${
              isLight
                ? 'text-white group-hover:text-emerald-300'
                : 'text-navy dark:text-white group-hover:text-emerald-700 dark:group-hover:text-emerald-400'
            }`}>
              CivicFix AI
            </span>
            {showBadge && (
              <span className={`font-bold uppercase tracking-wider rounded-full border shadow-2xs shrink-0 hidden min-[370px]:inline-block ${
                isLarge
                  ? 'text-[9px] sm:text-[10px] px-2 sm:px-2.5 py-0.5'
                  : 'text-[8.5px] sm:text-[9.5px] px-1.5 sm:px-2 py-0.5'
              } ${
                isLight
                  ? 'bg-white/15 text-white border-white/20'
                  : 'bg-emerald-100 text-emerald-800 border-emerald-300/70 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800'
              }`}>
                Platform
              </span>
            )}
          </div>
          {showSubtitle && (
            <span className={`font-medium tracking-tight truncate ${
              isLarge ? 'text-[11px] sm:text-[12.5px]' : 'text-[10px] sm:text-[11.5px]'
            } ${
              isLight ? 'text-slate-300' : 'text-muted'
            }`}>
              Civic issue reporting
            </span>
          )}
        </div>
      </Link>
    </header>
  );
}
