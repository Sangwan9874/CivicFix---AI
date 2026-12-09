import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import {
  CheckCircle2,
  Clock,
} from 'lucide-react';
import AIReportCard from '../components/AIReportCard';
import UrgencyBreakdownCard from '../components/UrgencyBreakdownCard';
import ZonalTelemetryMap from '../components/ZonalTelemetryMap';
import SectionEyebrow from '../components/SectionEyebrow';
import { Highlighter } from '../../../components/ui/highlighter';
import { TracingBeam } from '../../../components/ui/tracing-beam';

function CameraPinIcon() {
  return (
    <img
      src="https://img.icons8.com/?size=100&id=XPh0hm15Lkuj&format=png&color=000000"
      alt=""
      loading="lazy"
      decoding="async"
      className="w-14 h-14 object-contain scale-110"
    />
  );
}

function AIScannerIcon() {
  return (
    <img
      src="https://img.icons8.com/?size=100&id=oFh5ELkLowJ5&format=png&color=000000"
      alt=""
      loading="lazy"
      decoding="async"
      className="w-[42px] h-[42px] object-contain"
    />
  );
}

function PinProgressIcon() {
  return (
    <img
      src="https://img.icons8.com/?size=100&id=114410&format=png&color=000000"
      alt=""
      loading="lazy"
      decoding="async"
      className="w-[63px] h-[63px] object-contain"
    />
  );
}

function StepHeader({ step, title, description, Icon }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
      <div className="flex items-start sm:items-center gap-3.5">
        <div className="w-[52px] h-[52px] rounded-xl bg-[#FFFDF8] dark:bg-[#0F1623] border border-[#E8E0CE] dark:border-[#1F2B3E] border-l-4 border-l-emerald-600 dark:border-l-emerald-500 shadow-xs flex flex-col items-center justify-center shrink-0">
          <span className="text-[8.5px] font-sans font-semibold tracking-[0.12em] uppercase text-[#7E7566] dark:text-[#64748B] leading-none">
            STEP
          </span>
          <span className="font-mono font-bold text-[17px] tracking-tight text-[#181A20] dark:text-[#E8EEF7] leading-tight mt-0.5 tabular-nums">
            {step}
          </span>
        </div>
        <div>
          <h3 className="font-display text-[26px] sm:text-3xl lg:text-[36px] font-black text-[#181A20] dark:text-[#E8EEF7] tracking-tight leading-tight">
            {title}
          </h3>
          <p className="text-xs sm:text-sm text-[#5C5549] dark:text-[#94A3B8] mt-1 max-w-2xl leading-relaxed">
            {description}
          </p>
        </div>
      </div>
      <div className="hidden sm:flex w-16 h-16 items-center justify-center rounded-2xl bg-[#FFFDF8] dark:bg-[#0F1623] border border-[#E8E0CE] dark:border-[#1F2B3E] text-emerald-700 dark:text-emerald-300 shrink-0 overflow-hidden">
        <Icon className="w-7 h-7" />
      </div>
    </div>
  );
}

/**
 * HowItWorksSection
 * All 3 steps rendered sequentially on scroll along the TracingBeam.
 */
export default function HowItWorksSection() {
  const shouldReduceMotion = useReducedMotion();

  return (
    <section
      id="how-it-works"
      className="relative bg-[#FAF6EE] dark:bg-[#090D16] text-[#181A20] dark:text-[#E8EEF7] py-24 sm:py-32 border-b border-[#E8E0CE] dark:border-[#1F2B3E] overflow-hidden"
      aria-label="How CivicFix AI Works"
    >
      <div className="max-w-[1536px] mx-auto px-4 sm:px-8 lg:px-12 xl:px-16 2xl:px-24 relative z-10">
        {/* Section Header */}
        <div className="text-center max-w-3xl mx-auto mb-16 sm:mb-20">
          <SectionEyebrow index="01" total="03" label="HOW CIVICFIX AI WORKS" />
          <h2 className="font-display text-3xl sm:text-5xl lg:text-6xl font-black text-[#181A20] dark:text-[#E8EEF7] tracking-tight leading-[1.12] mb-4">
            From Street-Level Problems to Real Progress
          </h2>
          <p className="text-base sm:text-lg text-[#5C5549] dark:text-[#94A3B8] leading-relaxed font-sans">
            Three simple steps to{' '}
            <Highlighter action="underline" color="#10b981">
              report civic issues
            </Highlighter>
            , help teams prioritize what matters, and{' '}
            <Highlighter action="highlight" color="rgba(20, 184, 166, 0.18)">
              follow progress
            </Highlighter>{' '}
            toward resolution.
          </p>
        </div>

        {/* All 3 Steps Sequential on Scroll along TracingBeam */}
        <TracingBeam>
          <div className="space-y-16 sm:space-y-24">
            {/* STEP 01 */}
            <motion.div
              id="step-01"
              initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.15 }}
              transition={{ duration: 0.45, ease: 'easeOut' }}
            >
              <StepHeader
                step="01"
                title="Capture the Issue"
                description="Snap up to 5 photos, describe the problem, and attach its location. EXIF/GPS metadata is stripped on upload."
                Icon={CameraPinIcon}
              />
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 items-stretch">
                <div className="flex flex-col h-full">
                  <AIReportCard className="h-full flex flex-col justify-between" />
                </div>
                <div className="flex flex-col h-full">
                  <ZonalTelemetryMap className="h-full flex flex-col justify-between" />
                </div>
              </div>
            </motion.div>

            {/* STEP 02 */}
            <motion.div
              id="step-02"
              initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.15 }}
              transition={{ duration: 0.45, ease: 'easeOut' }}
            >
              <StepHeader
                step="02"
                title="Let AI Assist"
                description="AI drafts the category and complaint—you review, edit, and approve before sending."
                Icon={AIScannerIcon}
              />
              <div className="py-2 space-y-6">
                <div className="flex items-center justify-between pb-4 border-b border-[#E8E0CE] dark:border-[#1F2B3E]">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-teal-50 dark:bg-teal-950/60 border border-teal-200 dark:border-teal-800 flex items-center justify-center shrink-0">
                      <img
                        src="/images/ai-atom-icon.png"
                        alt=""
                        loading="lazy"
                        decoding="async"
                        className="w-6 h-6 object-contain dark:invert"
                      />
                    </div>
                    <div>
                      <h4 className="font-display font-black text-base sm:text-lg text-[#181A20] dark:text-[#E8EEF7]">
                        AI Multi-Modal Triage &amp; Prioritization
                      </h4>
                      <p className="text-xs text-[#5C5549] dark:text-[#94A3B8]">
                        Model CF-v4 · Multi-Factor Urgency Evaluation
                      </p>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono font-bold px-2.5 py-1 rounded-full bg-teal-50 dark:bg-teal-950/60 text-teal-800 dark:text-teal-300 border border-teal-200 dark:border-teal-800">
                    EXAMPLE
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="p-4 rounded-2xl bg-[#FAF6EE] dark:bg-[#161F30] border border-[#E8E0CE] dark:border-[#1F2B3E] space-y-1">
                    <span className="text-[11px] font-mono text-[#7E7566] dark:text-[#64748B] uppercase">Detected Domain</span>
                    <div className="font-display font-bold text-sm text-[#181A20] dark:text-[#E8EEF7]">Road Infrastructure</div>
                    <div className="text-[11px] text-emerald-700 dark:text-emerald-400 font-medium">Asphalt cavity / Pothole</div>
                  </div>

                  <div className="p-4 rounded-2xl bg-[#FAF6EE] dark:bg-[#161F30] border border-[#E8E0CE] dark:border-[#1F2B3E] space-y-1">
                    <span className="text-[11px] font-mono text-[#7E7566] dark:text-[#64748B] uppercase">Assessed Urgency</span>
                    <div className="font-display font-bold text-sm text-amber-700 dark:text-amber-300 flex items-center gap-1.5">
                      <img
                        src="/images/alert-priority-icon.png"
                        alt=""
                        loading="lazy"
                        decoding="async"
                        className="w-4 h-4 object-contain shrink-0"
                      />
                      <span>Priority Tier 1 (High)</span>
                    </div>
                    <div className="text-[11px] text-[#5C5549] dark:text-[#94A3B8] font-medium">Traffic flow impeded</div>
                  </div>

                  <div className="p-4 rounded-2xl bg-[#FAF6EE] dark:bg-[#161F30] border border-[#E8E0CE] dark:border-[#1F2B3E] space-y-1">
                    <span className="text-[11px] font-mono text-[#7E7566] dark:text-[#64748B] uppercase">Jurisdiction Match</span>
                    <div className="font-display font-bold text-sm text-teal-800 dark:text-teal-300">Ward 150 Bureau</div>
                    <div className="text-[11px] text-[#5C5549] dark:text-[#94A3B8] font-medium">Service Lane ORR Corridor</div>
                  </div>
                </div>

                <UrgencyBreakdownCard />
              </div>
            </motion.div>

            {/* STEP 03 */}
            <motion.div
              id="step-03"
              initial={shouldReduceMotion ? false : { opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.15 }}
              transition={{ duration: 0.45, ease: 'easeOut' }}
            >
              <StepHeader
                step="03"
                title="Track the Resolution"
                description="Officials record progress. When they claim a repair, you and nearby residents within 2 km check it and vote before it counts as resolved."
                Icon={PinProgressIcon}
              />
              <div className="py-2 space-y-6">
                <div className="flex items-center justify-between pb-4 border-b border-[#E8E0CE] dark:border-[#1F2B3E]">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 flex items-center justify-center shrink-0">
                      <img
                        src="/images/timeline-header-icon.png"
                        alt=""
                        loading="lazy"
                        decoding="async"
                        className="w-6 h-6 object-contain"
                      />
                    </div>
                    <div>
                      <h4 className="font-display font-black text-base sm:text-lg text-[#181A20] dark:text-[#E8EEF7]">
                        Example report timeline
                      </h4>
                      <p className="text-xs text-[#5C5549] dark:text-[#94A3B8]">
                        Made-up example · every status change is kept
                      </p>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono font-bold px-2.5 py-1 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                    IN PROGRESS
                  </span>
                </div>

                <div className="space-y-0">
                  {[
                    {
                      title: 'Report created',
                      time: 'Oct 14, 09:15 AM',
                      detail: 'Photos added and pinned on the map',
                      done: true,
                    },
                    {
                      title: 'AI suggestion checked by the citizen',
                      time: 'Oct 14, 09:20 AM',
                      detail: 'Category and complaint draft approved by the citizen',
                      done: true,
                    },
                    {
                      title: 'Under review',
                      time: 'Oct 14, 11:30 AM',
                      detail: 'An official looked at the report',
                      done: true,
                    },
                    {
                      title: 'In progress',
                      time: 'Oct 15, 08:00 AM',
                      detail: "Repair started. Neighbours will confirm when it's fixed",
                      done: false,
                    },
                  ].map((item, idx, arr) => {
                    const isLast = idx === arr.length - 1;
                    return (
                      <div key={item.title} className="relative flex gap-4">
                        {/* Node + Connector Track */}
                        <div className="flex flex-col items-center shrink-0">
                          <div
                            className={`w-7 h-7 rounded-full flex items-center justify-center z-10 ${
                              item.done
                                ? 'bg-emerald-600 text-white ring-4 ring-emerald-50 dark:ring-emerald-950/60 shadow-xs'
                                : 'bg-amber-500 text-white ring-4 ring-amber-100 dark:ring-amber-950/60 shadow-xs animate-pulse'
                            }`}
                          >
                            {item.done ? (
                              <CheckCircle2 className="w-4 h-4" strokeWidth={2.25} />
                            ) : (
                              <Clock className="w-4 h-4" strokeWidth={2.25} />
                            )}
                          </div>
                          {!isLast && (
                            <div
                              className={`w-0.5 flex-1 my-1 rounded-full ${
                                arr[idx + 1]?.done
                                  ? 'bg-emerald-300 dark:bg-emerald-800'
                                  : 'bg-gradient-to-b from-emerald-300 to-amber-300 dark:from-emerald-800 dark:to-amber-700'
                              }`}
                              aria-hidden="true"
                            />
                          )}
                        </div>

                        {/* Content Block */}
                        <div className={`flex-1 min-w-0 ${isLast ? 'pb-0' : 'pb-6 border-b border-[#E8E0CE]/60 dark:border-[#1F2B3E]/70 mb-5'}`}>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span
                              className={`font-display font-bold text-sm ${
                                item.done
                                  ? 'text-[#181A20] dark:text-[#E8EEF7]'
                                  : 'text-amber-800 dark:text-amber-300'
                              }`}
                            >
                              {item.title}
                            </span>
                            <span
                              className={`text-[11px] font-mono font-semibold tabular-nums ${
                                item.done
                                  ? 'text-[#665F52] dark:text-[#94A3B8]'
                                  : 'text-amber-700 dark:text-amber-300'
                              }`}
                            >
                              {item.time}
                            </span>
                          </div>
                          <p
                            className={`text-xs mt-1 leading-relaxed ${
                              item.done
                                ? 'text-[#5C5549] dark:text-[#94A3B8]'
                                : 'text-amber-800/90 dark:text-amber-200/90 font-medium'
                            }`}
                          >
                            {item.detail}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </motion.div>
          </div>
        </TracingBeam>
      </div>
    </section>
  );
}
