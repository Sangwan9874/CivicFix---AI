import React, { useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import {
  Sparkles,
  ShieldAlert,
} from 'lucide-react';
import CategoryIcon from '../../../components/icons3d/CategoryIcon';

const CATEGORY_PRESETS = [
  {
    id: 'road',
    pill: 'Road',
    categoryName: 'Road Infrastructure',
    title: 'Road damage detected',
    draft: 'Deep asphalt cavity near service lane turnoff creating a vehicle hazard.',
    location: 'Outer Ring Road · Service Lane',
    ward: 'Bengaluru, Karnataka · Ward 150',
    coords: '12.9352° N, 77.6245° E',
    priority: 'HIGH',
    tier: 'Priority Tier 1',
    advisory: 'Traffic affected · Review recommended by ward inspection team',
    refCode: '#CF-ORR-150',
    detectionChip: 'Pothole detected · EXAMPLE',
    areaChip: 'Est. Area: 1.2m²',
  },
  {
    id: 'streetlight',
    pill: 'Streetlight',
    categoryName: 'Streetlights & Safety',
    title: 'Corridor dark spot (4 fixtures)',
    draft: 'Four consecutive streetlamps unlit along the pedestrian crossing after dusk.',
    location: '100ft Road · Indiranagar',
    ward: 'Bengaluru, Karnataka · Ward 112',
    coords: '12.9341° N, 77.6255° E',
    priority: 'MEDIUM',
    tier: 'Priority Tier 2',
    advisory: 'Pedestrian visibility reduced · Evening safety check suggested',
    refCode: '#CF-IND-112',
    detectionChip: 'Unlit fixtures · EXAMPLE',
    areaChip: '4 poles affected',
  },
  {
    id: 'garbage',
    pill: 'Waste',
    categoryName: 'Waste Management',
    title: 'Overflowing bin & spillover',
    draft: 'Public waste container overflowing onto sidewalk; stray waste spreading.',
    location: 'Green Glen Layout · Main Cross',
    ward: 'Bengaluru, Karnataka · Ward 150',
    coords: '12.9276° N, 77.6698° E',
    priority: 'MEDIUM',
    tier: 'Priority Tier 2',
    advisory: 'Sanitation pickup delayed · Footpath clearance needed',
    refCode: '#CF-GGL-150',
    detectionChip: 'Overflowing bin · EXAMPLE',
    areaChip: 'Footpath blocked',
  },
  {
    id: 'water',
    pill: 'Water',
    categoryName: 'Water Supply',
    title: 'Main pipeline valve leak',
    draft: 'Pressurized clean water leaking continuously from street valve junction.',
    location: 'Koramangala 4th Block · 80ft Rd',
    ward: 'Bengaluru, Karnataka · Ward 85',
    coords: '12.9312° N, 77.6189° E',
    priority: 'HIGH',
    tier: 'Priority Tier 1',
    advisory: 'Active water loss · Road surface pooling reported',
    refCode: '#CF-KRM-085',
    detectionChip: 'Valve leak · EXAMPLE',
    areaChip: 'Flow: Continuous',
  },
  {
    id: 'drainage',
    pill: 'Drainage',
    categoryName: 'Stormwater Drainage',
    title: 'Blocked culvert grate',
    draft: 'Stormwater grate clogged with silt and debris; water backing up on kerb.',
    location: 'HSR Sector 2 · 27th Main',
    ward: 'Bengaluru, Karnataka · Ward 174',
    coords: '12.9115° N, 77.6433° E',
    priority: 'HIGH',
    tier: 'Priority Tier 1',
    advisory: 'Standing water risk during rain · Desilting recommended',
    refCode: '#CF-HSR-174',
    detectionChip: 'Clogged drain · EXAMPLE',
    areaChip: 'Grate: 90% blocked',
  },
];

/**
 * AIReportCard (Stable card with Interactive Category Pill Switcher)
 *
 * Demonstrates:
 * - Interactive category pill switcher updating category, title, location, priority & draft live
 * - Explicit DEMO REPORT / EXAMPLE disclosures
 * - Stable surface (no hover tilt/shape shift) with dark bluish-blackish glass styling
 */
export default function AIReportCard({ className = '', _variant = 'full' }) {
  const shouldReduceMotion = useReducedMotion();
  const [imgError, setImgError] = useState(false);
  const [activeId, setActiveId] = useState('road');

  const preset = CATEGORY_PRESETS.find((c) => c.id === activeId) || CATEGORY_PRESETS[0];

  return (
    <div className={`w-full h-full ${className}`}>
      <div className="cf-ai-preview-card relative w-full h-full rounded-3xl bg-[#FFFDF8] dark:bg-[#0F1623]/90 dark:backdrop-blur-md border border-[#E8E0CE] dark:border-[#1F2B3E] shadow-xl dark:shadow-[inset_0_1px_0_0_rgba(255,255,255,0.05),0_20px_50px_rgba(0,0,0,0.5)] transition-colors duration-300 p-0 overflow-hidden flex flex-col justify-between">
        {/* 1. TOP HEADER STRIP & DEMO BADGES */}
        <div className="cf-ai-preview-header w-full px-4 sm:px-5 py-3 bg-gradient-to-r from-[#FAF6EE] to-[#F2ECE0] dark:from-[#161F30] dark:to-[#0F1623] border-b border-[#E8E0CE] dark:border-[#1F2B3E] flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <img
              src="/images/ai-report-preview-icon.png"
              alt=""
              loading="lazy"
              decoding="async"
              className="w-7 h-7 object-contain shrink-0"
            />
            <span className="text-[11px] font-mono font-bold tracking-widest text-[#065F46] dark:text-emerald-300 uppercase">
              AI REPORT PREVIEW
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full bg-amber-500/10 border border-amber-300 dark:border-amber-700/60 text-amber-800 dark:text-amber-300 text-[10px] font-mono font-bold uppercase tracking-wider">
              DEMO REPORT
            </span>
          </div>
        </div>

        {/* 1b. INTERACTIVE CATEGORY PILL SWITCHER */}
        <div className="cf-ai-preview-cats px-4 sm:px-5 py-2.5 bg-[#FAF6EE]/70 dark:bg-[#090D16]/70 border-b border-[#E8E0CE] dark:border-[#1F2B3E] flex items-center gap-1.5 overflow-x-auto no-scrollbar">
          {CATEGORY_PRESETS.map((cat) => {
            const isSelected = cat.id === activeId;
            return (
              <button
                key={cat.id}
                type="button"
                aria-pressed={isSelected}
                onClick={() => setActiveId(cat.id)}
                className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-[11px] font-semibold shrink-0 transition-all cursor-pointer focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none ${
                  isSelected
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'bg-white dark:bg-[#161F30] text-[#5C5549] dark:text-[#CBD5E1] border border-[#E8E0CE] dark:border-[#1F2B3E] hover:border-emerald-400 hover:text-[#181A20] dark:hover:text-white'
                }`}
              >
                <CategoryIcon category={cat.id} size={22} />
                <span>{cat.pill}</span>
              </button>
            );
          })}
        </div>

        {/* 2. LARGE CIVIC PHOTOGRAPH */}
        <div className="cf-ai-preview-photo relative w-full h-44 sm:h-52 bg-slate-900 overflow-hidden select-none">
          {!imgError ? (
            <img
              src="/images/urban-civic-hazard.jpg"
              alt="Civic infrastructure hazard example detected by AI Vision"
              className="w-full h-full object-cover object-center"
              onError={() => setImgError(true)}
              loading="lazy"
            />
          ) : (
            <div className="w-full h-full bg-gradient-to-b from-slate-800 to-slate-950 flex flex-col items-center justify-center p-6 text-center text-slate-300">
              <ShieldAlert className="w-10 h-10 text-emerald-400 mb-2" />
              <span className="text-xs font-bold text-white">{preset.title}</span>
              <span className="text-[11px] text-slate-400 font-mono mt-1">{preset.location}</span>
            </div>
          )}

          <div className="absolute inset-0 bg-gradient-to-t from-slate-950/85 via-transparent to-slate-950/30 pointer-events-none" />

          {!shouldReduceMotion && (
            <motion.div
              animate={{
                y: ['0%', '200%', '0%'],
                opacity: [0.3, 0.85, 0.3],
              }}
              transition={{
                duration: 4.5,
                repeat: Infinity,
                ease: 'easeInOut',
              }}
              className="absolute -top-1 left-0 right-0 h-1 bg-gradient-to-r from-transparent via-emerald-400 to-transparent shadow-[0_0_12px_#34D399] pointer-events-none z-10"
              aria-hidden="true"
            />
          )}

          <div
            className="absolute top-[26%] left-[20%] w-[60%] h-[50%] rounded-xl border border-emerald-400/80 bg-emerald-500/10 backdrop-blur-[1px] pointer-events-none z-10 shadow-[0_0_20px_rgba(16,185,129,0.25)]"
            aria-hidden="true"
          >
            <span className="absolute -top-1 -left-1 w-3 h-3 border-t-2 border-l-2 border-emerald-300" />
            <span className="absolute -top-1 -right-1 w-3 h-3 border-t-2 border-r-2 border-emerald-300" />
            <span className="absolute -bottom-1 -left-1 w-3 h-3 border-b-2 border-l-2 border-emerald-300" />
            <span className="absolute -bottom-1 -right-1 w-3 h-3 border-b-2 border-r-2 border-emerald-300" />

            <div className="absolute -top-3.5 left-2 px-2 py-0.5 rounded bg-emerald-900/90 border border-emerald-400/90 text-white text-[10px] font-mono font-bold flex items-center gap-1 shadow-md">
              <Sparkles className="w-2.5 h-2.5 text-emerald-300" />
              <span>{preset.detectionChip}</span>
            </div>

            <div className="absolute -bottom-3 right-2 px-2 py-0.5 rounded bg-slate-900/85 border border-slate-700 text-slate-200 text-[9.5px] font-mono">
              {preset.areaChip}
            </div>
          </div>

          <div className="absolute bottom-3 left-3 z-10 flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-black/65 backdrop-blur-md border border-white/15 text-white text-xs font-semibold">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            <span>{preset.categoryName}</span>
          </div>

          <div className="absolute bottom-3 right-3 z-10 px-2.5 py-1 rounded-lg bg-black/65 backdrop-blur-md border border-white/15 text-slate-300 text-[10.5px] font-mono">
            {preset.refCode}
          </div>
        </div>

        {/* 3. REPORT DETAILS */}
        <div className="cf-ai-preview-body p-5 sm:p-6 space-y-3.5 flex-1 flex flex-col justify-between">
          <div className="w-full flex items-start justify-between gap-3">
            <div>
              <h3 className="text-lg sm:text-xl font-display font-black text-[#181A20] dark:text-[#E8EEF7] tracking-tight leading-snug">
                {preset.title}
              </h3>
              <p className="text-xs text-[#5C5549] dark:text-[#94A3B8] mt-0.5 font-medium leading-relaxed">
                Draft: “{preset.draft}”
              </p>
            </div>

            <div className="shrink-0 flex flex-col items-end">
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-500/10 border border-amber-300 dark:border-amber-700/60 text-amber-800 dark:text-amber-300 text-xs font-bold shadow-2xs">
                <img
                  src="/images/alert-priority-icon.png"
                  alt=""
                  loading="lazy"
                  decoding="async"
                  className="w-4 h-4 object-contain shrink-0"
                />
                <span>{preset.priority}</span>
              </div>
              <span className="text-[10px] text-[#7E7566] dark:text-[#64748B] font-mono mt-0.5">{preset.tier}</span>
            </div>
          </div>

          <div className="cf-ai-preview-advisory w-full p-3 rounded-2xl bg-amber-500/5 border border-amber-200/80 dark:border-amber-700/40 flex items-center gap-2.5 text-xs text-amber-900 dark:text-amber-200 font-medium">
            <div className="w-2 h-2 rounded-full bg-amber-500 shrink-0" />
            <span>{preset.advisory}</span>
          </div>

          <div className="cf-ai-preview-loc w-full p-3.5 rounded-2xl bg-[#FAF6EE] dark:bg-[#161F30] border border-[#E8E0CE] dark:border-[#1F2B3E] flex items-center justify-between gap-3">
            <div className="space-y-1 min-w-0">
              <div className="flex items-center gap-1.5 text-xs font-bold text-[#181A20] dark:text-[#E8EEF7]">
                <img
                  src="/images/location-pin-icon.png"
                  alt=""
                  loading="lazy"
                  decoding="async"
                  className="w-5 h-5 object-contain shrink-0"
                />
                <span className="truncate">{preset.location}</span>
              </div>
              <div className="text-[11.5px] text-[#5C5549] dark:text-[#94A3B8] pl-5.5 font-medium truncate">
                {preset.ward}
              </div>
              <div className="text-[10.5px] font-mono text-[#7E7566] dark:text-[#64748B] pl-5.5">
                {preset.coords}
              </div>
            </div>
            <span className="text-[10px] font-mono font-bold px-2 py-1 rounded-md bg-white dark:bg-[#0F1623] border border-[#E8E0CE] dark:border-[#1F2B3E] text-[#5C5549] dark:text-[#94A3B8] shrink-0">
              EXAMPLE
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
