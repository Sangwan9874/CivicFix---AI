import React, { useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import CivicHeader from './CivicHeader';
import ThemeToggle from './common/ThemeToggle';
import CivicIllustration from './CivicIllustration';
import { BackgroundGradientAnimation } from './ui/background-gradient-animation';
import { FlowButton } from './ui/flow-button';
import { useMediaQuery } from '../hooks/useMediaQuery';
import { Lock } from 'lucide-react';

/**
 * TiltIllustrationContainer
 * Subtle 3D perspective container tracking mouse movement.
 * Honors prefers-reduced-motion by disabling tilt effect.
 */
function TiltIllustrationContainer({ children, className = '' }) {
  const shouldReduce = useReducedMotion();
  const [rotation, setRotation] = useState({ x: 0, y: 0 });

  const handleMouseMove = (e) => {
    if (shouldReduce) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left - rect.width / 2;
    const y = e.clientY - rect.top - rect.height / 2;
    setRotation({
      x: (-y / (rect.height / 2)) * 3.5,
      y: (x / (rect.width / 2)) * 3.5,
    });
  };

  const handleMouseLeave = () => {
    setRotation({ x: 0, y: 0 });
  };

  return (
    <motion.div
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      animate={{ rotateX: rotation.x, rotateY: rotation.y }}
      transition={{ type: 'spring', damping: 28, stiffness: 120 }}
      style={{ perspective: 1200, transformStyle: 'preserve-3d' }}
      className={`relative w-full flex items-center justify-center ${className}`}
    >
      {children}
    </motion.div>
  );
}

/**
 * AuthLayout
 * Premium, Production-Quality Civic Technology Authentication Layout.
 * 
 * Design Standards:
 * - Soothing eye-protective warm canvas with elevated warm surfaces.
 * - Dignified, restrained animations with strict reduced-motion support.
 * - Genuine civic-impact copy with zero fake or invented statistics.
 * - Tested responsiveness from 320px mobile up to 1920px widescreen.
 */
export default function AuthLayout({
  children,
  illustrationSide = 'right', // 'right' for login, 'left' for signup, 'center' for forgot-password
  pageKey = 'auth',
}) {
  const shouldReduceMotion = useReducedMotion();
  // Render only one layout: hiding the other with CSS would leave a second
  // copy of the form in the page, with the same input IDs.
  const isDesktop = useMediaQuery('(min-width: 1024px)');

  // Dignified, restrained entrance motion (no flash, no jarring effects)
  const pageEntranceVariants = {
    initial: {
      opacity: shouldReduceMotion ? 1 : 0,
      y: shouldReduceMotion ? 0 : 8,
    },
    animate: {
      opacity: 1,
      y: 0,
      transition: {
        duration: shouldReduceMotion ? 0 : 0.28,
        ease: 'easeOut',
      },
    },
    exit: {
      opacity: shouldReduceMotion ? 1 : 0,
      y: shouldReduceMotion ? 0 : -6,
      transition: { duration: shouldReduceMotion ? 0 : 0.16, ease: 'easeIn' },
    },
  };

  const isLeftIllustration = illustrationSide === 'left';
  const isCenter = illustrationSide === 'center';
  const isSignUp = pageKey === 'signup';
  const isLogin = pageKey === 'login';
  const isAuthSplit = isLogin || isSignUp;

  return (
    <motion.div
      key={pageKey}
      variants={pageEntranceVariants}
      initial="initial"
      animate="animate"
      exit="exit"
      className="min-h-screen w-full bg-surface-canvas text-navy flex flex-col justify-between selection:bg-amber-200 selection:text-amber-900 overflow-x-hidden relative transition-colors"
    >
      {/* Desktop Navbar / Theme Switch */}
      {isDesktop && (
        isAuthSplit ? (
          <header className="fixed top-0 inset-x-0 z-50 pt-[env(safe-area-inset-top)] pointer-events-none">
            <div className="w-full max-w-[1440px] mx-auto px-6 sm:px-8 lg:px-12 py-4 flex items-center justify-between gap-3">
              <div className="pointer-events-auto">
                <FlowButton to="/" text="Home" size="sm" direction="left" />
              </div>
              <div className="pointer-events-auto">
                <ThemeToggle />
              </div>
            </div>
          </header>
        ) : (
          <div className="fixed top-6 right-6 z-50 pt-[env(safe-area-inset-top)] pr-[env(safe-area-inset-right)]">
            <ThemeToggle />
          </div>
        )
      )}

      {/* Subtle Architectural Grid for Soft Depth */}
      <div className="fixed inset-0 bg-[radial-gradient(var(--color-border)_1px,transparent_1px)] [background-size:24px_24px] opacity-30 pointer-events-none z-0" />

      {/* ========================================================================= */}
      {/* DESKTOP / TABLET DUAL-AUTHORITY SPLIT LAYOUT (>= 1024px)                  */}
      {/* ========================================================================= */}
      {isDesktop ? (
      <main className={`flex w-full min-h-screen relative z-10 py-8 lg:py-10 px-6 sm:px-8 lg:px-12 mx-auto items-center justify-center ${
        isAuthSplit ? 'max-w-[1320px] xl:max-w-[1440px]' : 'max-w-[1240px] xl:max-w-[1360px]'
      }`}>
        {/* If Forgot Password (Centered Layout) */}
        {isCenter ? (
          <div className="w-full flex flex-col items-center justify-center p-4 max-w-xl mx-auto my-auto">
            <div className="w-full flex justify-center mb-6">
              <CivicHeader />
            </div>
            <div className="w-full p-2 sm:p-4">
              {children}
            </div>
          </div>
        ) : (
          <div className={`w-full grid grid-cols-1 gap-8 xl:gap-12 my-auto ${
            isAuthSplit
              ? 'lg:grid-cols-[minmax(0,1.25fr)_minmax(0,0.95fr)] items-center'
              : 'lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] items-start'
          }`}>
            {/* LEFT COLUMN */}
            <div className="w-full min-w-0 flex flex-col justify-start">
              {isLeftIllustration ? (
                <div className="w-full max-w-[680px] xl:max-w-[760px] mx-auto flex flex-col items-center justify-center relative text-center">
                  {/* Hero Centered 3D Illustration */}
                  <TiltIllustrationContainer className="py-2 xl:py-4">
                    <CivicIllustration _variant="desktop" className="w-full max-w-[660px] xl:max-w-[740px]" />
                  </TiltIllustrationContainer>
                </div>
              ) : (
                // -------------------------------------------------------------
                // LEFT SIDE FORM (When illustration is on right)
                // -------------------------------------------------------------
                <div className="w-full max-w-[450px] xl:max-w-[480px] mx-auto flex flex-col justify-start relative">
                  <div className="h-[44px] flex items-center justify-start mb-4">
                    <CivicHeader />
                  </div>
                  <div>{children}</div>
                </div>
              )}
            </div>

            {/* RIGHT COLUMN */}
            <div className="w-full min-w-0 flex flex-col justify-start">
              {!isLeftIllustration ? (
                // -------------------------------------------------------------
                // RIGHT SIDE ILLUSTRATION (When illustration is on right)
                // -------------------------------------------------------------
                <div className="w-full max-w-[560px] xl:max-w-[620px] mx-auto flex flex-col items-center justify-start relative text-center">
                  {/* Top Badge: Aligned with left branding header */}
                  <div className="w-full h-[44px] flex items-center justify-between border-b border-[#E5DAC4]/60 pb-2 mb-4">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                      <span className="text-[11px] font-mono font-semibold tracking-wider text-stone-600 uppercase">
                        Public Infrastructure Network
                      </span>
                    </div>
                    <span className="text-[11px] font-mono text-emerald-800 font-bold px-2.5 py-0.5 rounded-full bg-emerald-100/70 border border-emerald-300/60">
                      Community Reports
                    </span>
                  </div>

                  {/* Hero Centered 3D Illustration - Enlarged by ~38-40% */}
                  <TiltIllustrationContainer className="my-auto py-2 xl:py-2.5">
                    <CivicIllustration _variant="desktop" className="w-full max-w-[540px] xl:max-w-[590px]" />
                  </TiltIllustrationContainer>

                  {/* Civic Impact Statement */}
                  <div className="w-full pt-3.5 border-t border-[#E5DAC4]/60">
                    <h3 className="text-base sm:text-lg font-bold text-stone-900 tracking-tight">
                      Smart Civic Reporting &amp; Neighbour-Verified Repairs
                    </h3>
                    <p className="text-xs sm:text-sm text-stone-600 mt-1 max-w-md mx-auto leading-relaxed">
                      AI suggestions you approve, a clear status history, and repairs confirmed by the people who live there.
                    </p>
                  </div>
                </div>
              ) : (
                // -------------------------------------------------------------
                // RIGHT SIDE FORM (When illustration is on left)
                // -------------------------------------------------------------
                <div className="w-full max-w-[440px] xl:max-w-[460px] mx-auto flex flex-col justify-center relative">
                  <div>{children}</div>
                </div>
              )}
            </div>
          </div>
        )}
      </main>
      ) : (
      <>
      {/* ========================================================================= */}
      {/* MOBILE & TABLET LAYOUT (< 1024px)                                         */}
      {/* ========================================================================= */}
      <main className="flex flex-col min-h-screen px-4 sm:px-6 pt-2 sm:pt-4 pb-safe max-w-lg mx-auto w-full relative z-10 justify-between">
        {/* Mobile Header Bar */}
        {isAuthSplit ? (
          <div className="w-full mb-4 sm:mb-6 pt-[max(env(safe-area-inset-top),0.75rem)]">
            <header className="w-full flex items-center justify-between gap-2.5">
              <FlowButton to="/" text="Home" size="sm" direction="left" />
              <ThemeToggle />
            </header>
          </div>
        ) : (
          <header className="w-full flex items-center justify-between gap-2.5 mb-4 sm:mb-6 pt-[max(env(safe-area-inset-top),0.75rem)]">
            <CivicHeader size="lg" showBadge={false} showSubtitle={false} />
            <div className="flex items-center gap-2 shrink-0">
              {!isSignUp && (
                <span className="text-[10px] sm:text-[10.5px] font-mono font-bold px-2 sm:px-2.5 py-1 rounded-full border shadow-2xs shrink-0 bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800">
                  Portal
                </span>
              )}
              <ThemeToggle />
            </div>
          </header>
        )}

        {/* Mobile Form Sitting Seamlessly on Background */}
        <div className="w-full p-2 sm:p-6 my-auto">
          {children}
        </div>

        {/* Mobile Civic Illustration below form (hidden below 768px, visible on tablet/desktop) */}
        {!isCenter && (
          <div className="hidden md:flex w-full py-6 flex-col items-center text-center">
            <CivicIllustration _variant="mobile" className={`w-full ${isLogin ? 'max-w-[400px] sm:max-w-[460px]' : 'max-w-[340px]'}`} />
            {!isLogin && (
              <div className="pt-3 px-2">
                <span className="text-xs font-bold text-stone-800">
                  Public Infrastructure Network
                </span>
                <p className="text-[11px] text-stone-600 font-medium mt-0.5">
                  AI-assisted civic reporting, with repairs confirmed by neighbours.
                </p>
              </div>
            )}
          </div>
        )}

        {/* Mobile Footer with Security Seal */}
        <footer className="mt-6 pt-4 pb-2 text-center text-[11px] text-stone-600 font-medium border-t border-[#E5DAC4] flex items-center justify-center gap-1.5">
          <Lock className="w-3 h-3 text-emerald-600" />
          <span>CivicFix AI · community issue reporting</span>
        </footer>
      </main>
      </>
      )}
    </motion.div>
  );
}
