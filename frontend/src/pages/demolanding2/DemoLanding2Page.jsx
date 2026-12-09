import React, { useEffect, lazy, Suspense } from 'react';
import Lenis from 'lenis';
import 'lenis/dist/lenis.css';

import useDocumentTitle from '../../hooks/useDocumentTitle';
import Demo2Navbar from './components/Demo2Navbar';
import ScrollProgressRail from '../landing/components/ScrollProgressRail';
import HeroSection from '../landing/sections/HeroSection';

const HowItWorksSection = lazy(() => import('../landing/sections/HowItWorksSection'));
const ProductShowcaseSection = lazy(() => import('../landing/sections/ProductShowcaseSection'));
const FeaturesSection = lazy(() => import('../landing/sections/FeaturesSection'));
const CtaSection = lazy(() => import('../landing/sections/CtaSection'));
const FooterSection = lazy(() => import('../landing/sections/FooterSection'));

/**
 * Lightweight placeholder for below-the-fold sections while lazy chunks load
 */
function SectionFallback({ minHeight = 'min-h-[280px]' }) {
  return (
    <div
      className={`w-full ${minHeight} bg-[#FAF6EE] flex items-center justify-center py-12`}
      aria-busy="true"
      aria-label="Loading section content..."
    >
      <div className="flex flex-col items-center gap-3">
        <div className="w-7 h-7 rounded-full border-2 border-emerald-500/30 border-t-emerald-600 animate-spin" />
        <span className="text-xs text-[#7E7566] font-mono tracking-wider uppercase font-semibold">
          Loading CivicFix AI...
        </span>
      </div>
    </div>
  );
}

/**
 * DemoLanding2Page
 *
 * Pure clone of LandingPage (/) mounted at /demolanding2 for testing.
 */
export default function DemoLanding2Page() {
  useDocumentTitle(
    'CivicFix AI — Report civic issues and follow them to a fix',
    'Report potholes, garbage and broken streetlights. AI suggests a complaint draft you approve, officials record progress, and nearby residents confirm repairs.'
  );

  useEffect(() => {
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) {
      return;
    }

    let lenisInstance = null;
    let rafId = null;

    try {
      lenisInstance = new Lenis({
        duration: 1.15,
        easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
        orientation: 'vertical',
        gestureOrientation: 'vertical',
        smoothWheel: true,
        wheelMultiplier: 0.9,
        touchMultiplier: 1.2,
      });

      window.__lenis = lenisInstance;

      function raf(time) {
        lenisInstance.raf(time);
        rafId = requestAnimationFrame(raf);
      }
      rafId = requestAnimationFrame(raf);
    } catch (err) {
      console.warn('Lenis smooth scroll initialization skipped:', err);
    }

    return () => {
      if (rafId) {
        cancelAnimationFrame(rafId);
      }
      if (lenisInstance) {
        lenisInstance.destroy();
        delete window.__lenis;
      }
    };
  }, []);

  return (
    <div className="min-h-screen bg-[#FAF6EE] text-[#181A20] selection:bg-emerald-600 selection:text-white font-sans antialiased overflow-x-hidden relative">
      {/* Accessible Skip Link */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 z-[999] px-4 py-2.5 rounded-lg bg-emerald-600 text-white font-semibold shadow-xl ring-2 ring-emerald-300 transition"
      >
        Skip to main content
      </a>

      {/* Global Navigation Bar */}
      <Demo2Navbar />

      {/* Right-Edge Section Progress Rail */}
      <ScrollProgressRail />

      {/* Main Content Area */}
      <main id="main-content" className="relative z-10 focus:outline-none">
        {/* Hero Section */}
        <HeroSection />

        {/* Below-the-fold sections lazy-loaded in sequence with content-visibility */}
        <div className="[content-visibility:auto] [contain-intrinsic-size:1px_400px]">
          <Suspense fallback={<SectionFallback minHeight="min-h-[400px]" />}>
            <HowItWorksSection />
          </Suspense>
        </div>

        <div className="[content-visibility:auto] [contain-intrinsic-size:1px_500px]">
          <Suspense fallback={<SectionFallback minHeight="min-h-[500px]" />}>
            <ProductShowcaseSection />
          </Suspense>
        </div>

        <div className="[content-visibility:auto] [contain-intrinsic-size:1px_400px]">
          <Suspense fallback={<SectionFallback minHeight="min-h-[400px]" />}>
            <FeaturesSection />
          </Suspense>
        </div>

        <div className="[content-visibility:auto] [contain-intrinsic-size:1px_300px]">
          <Suspense fallback={<SectionFallback minHeight="min-h-[300px]" />}>
            <CtaSection />
          </Suspense>
        </div>
      </main>

      {/* Footer */}
      <Suspense fallback={<div className="h-32 bg-[#F4EDE0]" />}>
        <FooterSection />
      </Suspense>
    </div>
  );
}
