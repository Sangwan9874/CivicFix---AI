import React from 'react';
import SectionEyebrow from '../components/SectionEyebrow';
import { Highlighter } from '../../../components/ui/highlighter';
import { ExpandingCards } from '../../../components/ui/expanding-cards';

const FEATURES = [
  {
    id: 'ai-vision',
    title: 'AI suggestions you check',
    description:
      'AI suggests the category, matching authority, and complaint draft—nothing is applied until you approve.',
    imgSrc: '/images/road-hazard-pothole.jpg',
    icon: <img src="/images/ai-atom-icon.png" alt="" loading="lazy" decoding="async" className="w-10 h-10 object-contain" />,
    linkHref: '#how-it-works',
  },
  {
    id: 'approval',
    title: 'You approve the exact text',
    description:
      'Edit the draft as often as you like; each edit is a new version. Only the version you approve can be sent.',
    imgSrc: '/images/feature-streetlight.jpg',
    icon: <img src="/images/approved-stamp-icon.png" alt="" loading="lazy" decoding="async" className="w-10 h-10 object-contain" />,
    linkHref: '#how-it-works',
  },
  {
    id: 'photo-evidence',
    title: 'Private photo evidence',
    description:
      'Attach up to 5 photos. Location data is stripped from each file, and photos stay private to you, officials, and neighbours.',
    imgSrc: '/images/urban-civic-hazard.jpg',
    icon: <img src="/images/private-photo-icon.png" alt="" loading="lazy" decoding="async" className="w-10 h-10 object-contain" />,
    linkHref: '#how-it-works',
  },
  {
    id: 'verification',
    title: 'Neighbours confirm repairs',
    description:
      'When an official claims a repair, residents within 2 km check it in person and vote. Only those votes mark it resolved.',
    imgSrc: '/images/feature-community.jpg',
    icon: <img src="/images/neighbours-confirm-icon.png" alt="" loading="lazy" decoding="async" className="w-10 h-10 object-contain" />,
    linkHref: '#how-it-works',
  },
  {
    id: 'officials',
    title: 'A clear workflow for officials',
    description:
      'Officials review every report, record progress with notes, and upload after-repair photos along the allowed steps.',
    imgSrc: '/images/feature-repairs.jpg',
    icon: <img src="/images/officials-workflow-icon.png" alt="" loading="lazy" decoding="async" className="w-10 h-10 object-contain" />,
    linkHref: '#how-it-works',
  },
  {
    id: 'history',
    title: 'Every step recorded',
    description:
      'Each change, approval, photo, and vote is added to the report history so you can see what happened and when.',
    imgSrc: '/images/satellite-ward-telemetry.jpg',
    icon: <img src="/images/history-rec-icon.png" alt="" loading="lazy" decoding="async" className="w-10 h-10 object-contain" />,
    linkHref: '#how-it-works',
  },
];

/**
 * FeaturesSection
 * Interactive ExpandingCards showcase for the "Built for Neighbourhoods" section.
 */
export default function FeaturesSection() {
  return (
    <section
      id="features"
      className="relative pt-10 sm:pt-12 pb-24 sm:pb-28 bg-[#FFFDF8] dark:bg-[#090D16] text-[#181A20] dark:text-[#E8EEF7] border-b border-[#E8E0CE] dark:border-[#1F2B3E] overflow-hidden"
      aria-label="CivicFix Platform Features"
    >
      {/* Background Ambience */}
      <div className="absolute top-1/4 -left-32 w-96 h-96 bg-emerald-500/5 rounded-full blur-[140px] pointer-events-none" />
      <div className="absolute bottom-1/4 -right-32 w-96 h-96 bg-amber-500/5 dark:bg-teal-500/5 rounded-full blur-[140px] pointer-events-none" />

      <div className="max-w-[1536px] mx-auto px-4 sm:px-8 lg:px-12 xl:px-16 2xl:px-24 relative z-10">
        {/* Section Header */}
        <div className="text-center max-w-3xl mx-auto mb-10 sm:mb-14">
          <SectionEyebrow index="03" total="03" label="CORE ARCHITECTURE" />
          <h2 className="font-display text-3xl sm:text-5xl font-black text-[#181A20] dark:text-[#ECE9E2] tracking-tight mb-4">
            Built for Neighbourhoods
          </h2>
          <p className="text-sm sm:text-base text-[#5C5549] dark:text-[#A9A398] leading-relaxed font-sans">
            AI help that stays a suggestion,{' '}
            <Highlighter action="underline" color="#10b981">
              your approval
            </Highlighter>{' '}
            of every word, and repairs{' '}
            <Highlighter action="highlight" color="rgba(245, 158, 11, 0.22)">
              confirmed by the people
            </Highlighter>{' '}
            who live there.
          </p>
        </div>

        {/* Expanding Cards */}
        <ExpandingCards items={FEATURES} defaultActiveIndex={0} />
      </div>
    </section>
  );
}
