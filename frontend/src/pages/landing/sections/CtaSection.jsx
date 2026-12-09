import React from 'react';
import { useReducedMotion } from 'framer-motion';
import { ArrowRight } from 'lucide-react';
import MagneticButton from '../components/MagneticButton';
import WordReveal from '../components/WordReveal';
import { Highlighter } from '../../../components/ui/highlighter';
import RefreshButton from '../../../components/ui/RefreshButton';
import { FlowButton } from '../../../components/ui/flow-button';

const MARQUEE_ITEMS = [
  'CAPTURE',
  'AI SUGGESTS',
  'YOU APPROVE',
  'TRACK',
  'NEIGHBOURS VERIFY',
];

const ROLES_SUMMARY = [
  {
    step: '01',
    badge: 'Report & Approve',
    title: 'Citizens',
    imageSrc: '/images/citizens-role-icon.png',
    detail: 'Report street issues with up to 5 photos, check AI suggestions, and approve the exact complaint draft.',
  },
  {
    step: '02',
    badge: 'Review & Repair',
    title: 'Officials',
    imageSrc: '/images/officials-role-icon.png',
    detail: 'Review reports, update status with notes along allowed steps, and upload after-repair photos.',
  },
  {
    step: '03',
    badge: 'Verify Within 2 km',
    title: 'Neighbours',
    imageSrc: '/images/neighbours-confirm-icon.png',
    detail: 'Residents living within 2 km verify claimed repairs in person before a report is marked resolved.',
  },
];

/**
 * CtaSection
 * Includes:
 * - Hollow-stroked workflow marquee band (static centered fallback for reduced motion)
 * - 3-column glassmorphic role summary grid
 * - Prominent civic closing call to action with WordReveal headline
 */
export default function CtaSection() {
  const shouldReduceMotion = useReducedMotion();

  return (
    <section
      id="get-started"
      className="relative py-16 sm:py-24 px-4 sm:px-8 lg:px-12 xl:px-16 2xl:px-24 bg-[#FAF6EE] dark:bg-[#090D16] overflow-hidden space-y-14 sm:space-y-20"
      aria-label="CivicFix Call to Action"
    >
      {/* Hollow-Stroked Workflow Marquee Band */}
      <div className="w-full overflow-hidden border-y border-[#E8E0CE] dark:border-[#282E3A] py-5 sm:py-6 select-none">
        {shouldReduceMotion ? (
          <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-lg sm:text-2xl font-display font-black tracking-tight">
            {MARQUEE_ITEMS.map((item, idx) => (
              <React.Fragment key={item}>
                <span className="landing-stroked-text uppercase">{item}</span>
                {idx < MARQUEE_ITEMS.length - 1 && (
                  <span className="w-2 h-2 rounded-full bg-emerald-600 dark:bg-emerald-400 inline-block" aria-hidden="true" />
                )}
              </React.Fragment>
            ))}
          </div>
        ) : (
          <div className="flex w-max animate-[marquee_28s_linear_infinite]">
            {[0, 1, 2].map((copy) => (
              <div key={copy} className="flex items-center gap-6 pr-6 text-2xl sm:text-4xl font-display font-black tracking-tight shrink-0">
                {MARQUEE_ITEMS.map((item) => (
                  <React.Fragment key={`${copy}-${item}`}>
                    <span className="landing-stroked-text uppercase">{item}</span>
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-600 dark:bg-emerald-400 inline-block shrink-0" aria-hidden="true" />
                  </React.Fragment>
                ))}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 3-Column Editorial Role Cards (inspired by FeaturedCitiesCarousel) */}
      <div className="cf-role-cards-grid max-w-[1200px] mx-auto grid grid-cols-1 md:grid-cols-3 gap-5 sm:gap-6">
        {ROLES_SUMMARY.map((role) => (
          <article
            key={role.title}
            className="cf-role-card group relative flex flex-col justify-between min-h-[340px] sm:min-h-[370px] rounded-xl bg-[#F3EDE0] dark:bg-[#141B26] border border-[#E6DEC8] dark:border-[#1F2B3E] px-6 pt-6 pb-4 overflow-hidden transition-all duration-500 ease-[cubic-bezier(.2,.75,.15,1)] hover:-translate-y-2 hover:border-emerald-500/50 hover:shadow-[0_22px_34px_-22px_rgba(16,185,129,0.28)]"
          >
            <div>
              <div className="flex items-center justify-between gap-2 mb-4">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-800 dark:text-emerald-300 text-[11px] font-semibold">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 dark:bg-emerald-400" aria-hidden="true" />
                  {role.badge}
                </span>
                <span className="font-mono text-[11px] font-semibold text-[#5C5549]/70 dark:text-[#A9A398]/70 tabular-nums">
                  {role.step}
                </span>
              </div>

              <h3 className="font-display font-bold text-2xl sm:text-[28px] leading-tight tracking-tight text-[#181A20] dark:text-[#ECE9E2]">
                {role.title}
              </h3>

              <p className="mt-3 text-[15px] text-[#5C5549] dark:text-[#A9A398] leading-relaxed">
                {role.detail}
              </p>
            </div>

            <div className="cf-role-card-media relative mt-6 flex items-end justify-center pt-4" aria-hidden="true">
              <div className="pointer-events-none absolute inset-x-[12%] bottom-1 h-16 rounded-full bg-emerald-500/15 blur-xl opacity-0 transition-opacity duration-500 group-hover:opacity-100" />
              <img
                src={role.imageSrc}
                alt=""
                loading="lazy"
                decoding="async"
                className="cf-role-card-img relative w-28 h-28 sm:w-32 sm:h-32 object-contain transition-transform duration-500 ease-[cubic-bezier(.2,.75,.15,1)] group-hover:-translate-y-1.5 select-none"
              />
            </div>
          </article>
        ))}
      </div>

      {/* Closing CTA Banner */}
      <div className="max-w-[1536px] mx-auto relative rounded-3xl bg-gradient-to-br from-emerald-700 via-emerald-800 to-teal-900 p-8 sm:p-16 lg:p-20 text-center text-white shadow-2xl shadow-emerald-900/20 overflow-hidden">
        <div
          className="absolute -top-32 -right-32 w-96 h-96 bg-emerald-400/20 rounded-full blur-3xl pointer-events-none"
          aria-hidden="true"
        />
        <div
          className="absolute -bottom-32 -left-32 w-96 h-96 bg-teal-400/20 rounded-full blur-3xl pointer-events-none"
          aria-hidden="true"
        />

        <div className="max-w-3xl mx-auto relative z-10 space-y-6 sm:space-y-8">
          <h2 className="font-display text-3xl sm:text-5xl lg:text-6xl font-black text-white tracking-tight leading-[1.12]">
            <span className="block">
              <WordReveal text="Seen a problem on your street?" delay={0} />
            </span>
            <span className="block mt-1 bg-gradient-to-r from-emerald-200 via-teal-100 to-teal-50 bg-clip-text text-transparent">
              <WordReveal text="Report it in a few minutes." delay={0.14} />
            </span>
          </h2>

          <p className="text-sm sm:text-base lg:text-lg text-emerald-100/90 max-w-2xl mx-auto leading-relaxed font-sans font-normal">
            Create a free account, describe the issue, add photos, and follow it until{' '}
            <Highlighter action="underline" color="#6ee7b7">
              residents confirm
            </Highlighter>{' '}
            it is fixed.
          </p>

          <div className="pt-2 flex flex-wrap items-center justify-center gap-4">
            <MagneticButton>
              <RefreshButton
                to="/signup"
                label="Report an Issue"
                variant="hero"
                icon={<ArrowRight className="w-4 h-4 shrink-0" strokeWidth={2.5} />}
              />
            </MagneticButton>

            <FlowButton
              to="/login"
              text="Sign In to Platform"
              variant="inverse"
              size="md"
            />
          </div>
        </div>
      </div>
    </section>
  );
}
