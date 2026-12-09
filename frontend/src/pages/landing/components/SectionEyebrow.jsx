import React from 'react';

/**
 * SectionEyebrow
 * Numbered monospace eyebrow with an extending 1px hairline.
 */
export default function SectionEyebrow({ index, total = '03', label, align = 'center', className = '' }) {
  return (
    <div
      className={`flex items-center gap-3 text-[11px] font-mono font-medium tracking-[0.16em] uppercase text-[#059669] dark:text-[#10B981] mb-4 ${
        align === 'center' ? 'justify-center max-w-md mx-auto' : 'justify-start'
      } ${className}`}
    >
      <span className="shrink-0">
        {index} / {total} · {label}
      </span>
      <span
        className="h-px flex-1 bg-gradient-to-r from-[#059669]/45 via-[#E8E0CE] to-transparent dark:from-[#10B981]/45 dark:via-[#282E3A] dark:to-transparent"
        aria-hidden="true"
      />
    </div>
  );
}
