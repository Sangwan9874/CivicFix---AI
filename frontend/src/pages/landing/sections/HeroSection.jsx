import React, { useRef } from 'react';
import { Capacitor } from '@capacitor/core';
import { motion, useScroll, useTransform, useReducedMotion } from 'framer-motion';
import { ArrowRight, ChevronDown } from 'lucide-react';
import CivicLogo3DShowcase from '../../../components/CivicLogo3DShowcase';
import MagneticButton from '../components/MagneticButton';
import WordReveal from '../components/WordReveal';
import { BackgroundBeams } from '../../../components/ui/background-beams';
import RefreshButton from '../../../components/ui/RefreshButton';
import { Highlighter } from '../../../components/ui/highlighter';

/**
 * HeroSection
 *
 * Cinematic wide-canvas hero utilizing edge-to-edge space with Aceternity-inspired
 * Background Beams, 3D CivicLogo3D brand mark, and 3D Pin AI Intake Console.
 */
export default function HeroSection() {
  const heroRef = useRef(null);
  const shouldReduceMotion = useReducedMotion();
  const isNativeApp = Capacitor.isNativePlatform();

  // Scroll parallax for background gradient orbs
  const { scrollYProgress } = useScroll({
    target: heroRef,
    offset: ['start start', 'end start'],
  });

  const orb1Y = useTransform(scrollYProgress, [0, 1], [0, shouldReduceMotion ? 0 : -120]);
  const orb2Y = useTransform(scrollYProgress, [0, 1], [0, shouldReduceMotion ? 0 : 80]);
  const orb3Y = useTransform(scrollYProgress, [0, 1], [0, shouldReduceMotion ? 0 : -60]);

  const handleScrollToHowItWorks = (e) => {
    e.preventDefault();
    const target = document.querySelector('#how-it-works');
    if (target) {
      target.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <section
      id="hero"
      ref={heroRef}
      className="cf-hero-section relative min-h-screen w-full flex flex-col justify-center pt-[calc(6.5rem+env(safe-area-inset-top))] pb-16 overflow-hidden bg-gradient-to-b from-[#FFFDF8] via-[#FAF6EE] to-[#F4EDE0] dark:from-[#090D16] dark:via-[#090D16] dark:to-[#0F1623] text-[#181A20] dark:text-[#E8EEF7]"
      aria-label="CivicFix AI Overview"
    >
      {/* Background Beams filling left and right margins */}
      <BackgroundBeams />

      {/* Background Layer 1: Inline SVG Noise Grain Filter */}
      <div
        className="absolute inset-0 pointer-events-none opacity-[0.035] mix-blend-multiply z-0"
        aria-hidden="true"
      >
        <svg className="w-full h-full" xmlns="http://www.w3.org/2000/svg">
          <filter id="heroNoise">
            <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" stitchTiles="stitch" />
            <feColorMatrix type="saturate" values="0" />
          </filter>
          <rect width="100%" height="100%" filter="url(#heroNoise)" />
        </svg>
      </div>

      {/* Background Layer 2: Parallax Gradient Orbs */}
      <motion.div
        style={{ y: orb1Y }}
        className="absolute -top-40 -left-20 w-[600px] h-[600px] rounded-full bg-emerald-500/10 blur-[150px] pointer-events-none -z-10"
        aria-hidden="true"
      />
      <motion.div
        style={{ y: orb2Y }}
        className="absolute top-1/3 -right-24 w-[550px] h-[550px] rounded-full bg-teal-400/10 blur-[140px] pointer-events-none -z-10"
        aria-hidden="true"
      />
      <motion.div
        style={{ y: orb3Y }}
        className="absolute -bottom-32 left-1/3 w-[500px] h-[500px] rounded-full bg-amber-400/15 blur-[140px] pointer-events-none -z-10"
        aria-hidden="true"
      />

      {/* Main Content Wide Grid (max-w-[1536px] for expansive edge-to-edge breathing room) */}
      <div className="cf-hero-grid max-w-[1536px] mx-auto w-full px-4 sm:px-8 lg:px-12 xl:px-16 2xl:px-24 grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-12 items-center z-10 my-auto">
        {/* Left Column: Headlines & Actions */}
        <div className="lg:col-span-7 flex flex-col items-start text-left space-y-5">
          {/* Large Headline with Controlled Line Breaks & Masked Word Reveal */}
          <h1 className="font-display text-4xl sm:text-5xl lg:text-[58px] xl:text-[66px] 2xl:text-[72px] font-black tracking-tight leading-[1.06] text-[#181A20] dark:text-[#ECE9E2]">
            {isNativeApp ? (
              <>
                <span className="block cf-hero-line-1">
                  <WordReveal text="Your Neighbourhood." delay={0} immediate />
                </span>
                <span className="block cf-hero-line-2">
                  <WordReveal text="Your Voice." delay={0.14} immediate />
                </span>
                <span className="block cf-hero-line-3 text-[#059669] dark:text-[#34d399]">
                  <WordReveal text="Real Progress." delay={0.22} immediate />
                </span>
              </>
            ) : (
              <>
                <span className="block">
                  <WordReveal text="Your Neighborhood." delay={0} immediate />
                </span>
                <span className="block mt-1">
                  <WordReveal text="Your Voice." delay={0.14} immediate />{' '}
                  <span className="bg-gradient-to-r from-emerald-600 via-teal-600 to-emerald-700 dark:from-emerald-400 dark:via-teal-300 dark:to-emerald-500 bg-clip-text text-transparent">
                    <WordReveal text="Real" delay={0.22} immediate />
                  </span>
                </span>
                <span className="block mt-1 bg-gradient-to-r from-emerald-600 via-teal-600 to-emerald-700 dark:from-emerald-400 dark:via-teal-300 dark:to-emerald-500 bg-clip-text text-transparent">
                  <WordReveal text="Progress." delay={0.28} immediate />
                </span>
              </>
            )}
          </h1>

          {/* Supporting Description */}
          <motion.p
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: shouldReduceMotion ? 0 : 0.5, delay: shouldReduceMotion ? 0 : 0.28, ease: 'easeOut' }}
            className="text-base sm:text-[17px] lg:text-[18px] text-[#5C5549] dark:text-[#A9A398] max-w-[560px] leading-[1.6] font-sans font-normal"
          >
            Report{' '}
            <Highlighter action="underline" color="#10b981">
              civic issues
            </Highlighter>
            ,{' '}
            <Highlighter action="highlight" color="rgba(245, 158, 11, 0.25)">
              track progress
            </Highlighter>
            , and work together to make your neighborhood better.
          </motion.p>

          {/* Action CTAs */}
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: shouldReduceMotion ? 0 : 0.5, delay: shouldReduceMotion ? 0 : 0.38, ease: 'easeOut' }}
            className="cf-hero-ctas pt-3 flex flex-wrap items-center gap-4"
          >
            {/* Primary CTA */}
            <MagneticButton>
              <RefreshButton
                to="/signup"
                label="Report an Issue"
                variant="hero"
                icon={<ArrowRight className="w-4 h-4 shrink-0" strokeWidth={2.5} />}
              />
            </MagneticButton>

            {/* Secondary CTA */}
            <RefreshButton
              href="#how-it-works"
              onClick={handleScrollToHowItWorks}
              label="Explore How It Works"
              variant="hero-secondary"
              icon={<ChevronDown className="w-4 h-4 shrink-0" strokeWidth={2.5} />}
            />
          </motion.div>
        </div>

        {/* Right Column: 3D Animating CivicFix AI Brand Emblem Showcase */}
        <div className="cf-hero-shield-col lg:col-span-5 flex items-center justify-center relative">
          <CivicLogo3DShowcase />
        </div>
      </div>

      {/* Gentle Scroll Indicator at Bottom */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.8, duration: 0.5 }}
        className="cf-hero-scroll absolute bottom-6 left-1/2 -translate-x-1/2 flex flex-col items-center gap-1.5 pointer-events-none"
        aria-hidden="true"
      >
        <span className="text-[10px] font-mono font-bold tracking-widest text-[#7E7566] uppercase">
          Scroll to explore
        </span>
        <motion.div
          animate={
            shouldReduceMotion
              ? {}
              : {
                  y: [0, 6, 0],
                }
          }
          transition={{
            duration: 1.8,
            ease: 'easeInOut',
            repeat: Infinity,
          }}
          className="w-5 h-9 rounded-full border border-[#E8E0CE] flex items-start justify-center p-1 bg-white/70 shadow-2xs"
        >
          <div className="w-1 h-2 rounded-full bg-emerald-600" />
        </motion.div>
      </motion.div>
    </section>
  );
}
