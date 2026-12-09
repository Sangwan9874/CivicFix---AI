import React from 'react';
import { MacbookScroll } from '../../../components/ui/macbook-scroll';
import SectionEyebrow from '../components/SectionEyebrow';
import { Highlighter } from '../../../components/ui/highlighter';

/**
 * ProductShowcaseSection
 *
 * Aceternity UI MacBook Scroll showcase section displaying the real CivicFix AI
 * Citizen Grievance Portal dashboard inside an animated 3D laptop chassis.
 */
export default function ProductShowcaseSection() {
  return (
    <section
      id="product-showcase"
      className="relative w-full overflow-hidden bg-[#FAF6EE] dark:bg-[#090D16] border-b border-[#E8E0CE] dark:border-[#1F2B3E]"
      aria-label="CivicFix AI Product Dashboard Showcase"
    >
      <MacbookScroll
        src="/images/dashboard-preview.webp"
        badge={<SectionEyebrow index="02" total="03" label="CITIZEN PORTAL PREVIEW" />}
        title={
          <div className="space-y-3">
            <h2 className="font-display text-3xl sm:text-5xl lg:text-6xl font-black text-[#181A20] dark:text-[#ECE9E2] tracking-tight leading-[1.12]">
              <span>Commanding City-Scale Progress. </span>
              <span className="block mt-1 sm:mt-2 bg-gradient-to-r from-emerald-600 via-teal-600 to-emerald-700 dark:from-emerald-400 dark:via-teal-300 dark:to-emerald-500 bg-clip-text text-transparent">
                Built for Real Communities.
              </span>
            </h2>
            <p className="text-sm sm:text-base lg:text-lg text-[#5C5549] dark:text-[#A9A398] max-w-2xl mx-auto font-sans leading-relaxed">
              A preview of the citizen dashboard: your reports, their status, and the repairs{' '}
              <Highlighter action="highlight" color="rgba(16, 185, 129, 0.18)">
                waiting for your check
              </Highlighter>
              .
            </p>
          </div>
        }
      />
    </section>
  );
}
