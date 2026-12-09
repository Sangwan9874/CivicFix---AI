import React, { useEffect, useState } from 'react';

const SECTIONS = [
  { id: 'hero', label: 'Hero' },
  { id: 'how-it-works', label: 'How It Works' },
  { id: 'product-showcase', label: 'Preview' },
  { id: 'features', label: 'Features' },
  { id: 'get-started', label: 'Get Started' },
];

/**
 * ScrollProgressRail
 * Slim right-edge scroll progress rail with hairline ticks tracking landing sections.
 */
export default function ScrollProgressRail() {
  const [activeId, setActiveId] = useState('hero');

  useEffect(() => {
    const updateActive = () => {
      const threshold = window.innerHeight * 0.4;
      let current = SECTIONS[0].id;
      for (const { id } of SECTIONS) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= threshold) {
          current = id;
        }
      }
      setActiveId(current);
    };

    window.addEventListener('scroll', updateActive, { passive: true });
    updateActive();
    return () => window.removeEventListener('scroll', updateActive);
  }, []);

  const scrollTo = (id) => {
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <nav
      aria-label="Page section progress"
      className="hidden lg:grid fixed right-4 xl:right-6 top-1/2 -translate-y-1/2 z-30 gap-3 pointer-events-auto"
    >
      {SECTIONS.map((sec) => {
        const isActive = activeId === sec.id;
        return (
          <button
            key={sec.id}
            type="button"
            onClick={() => scrollTo(sec.id)}
            aria-label={`Jump to ${sec.label}`}
            aria-current={isActive ? 'location' : undefined}
            className="group flex items-center justify-end gap-2.5 py-0.5 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 rounded"
          >
            <span
              className={`text-[10px] font-mono uppercase tracking-wider transition-all duration-200 ${
                isActive
                  ? 'opacity-100 text-emerald-700 dark:text-emerald-400 font-semibold'
                  : 'opacity-0 group-hover:opacity-100 text-[#7E7566] dark:text-[#A9A398]'
              }`}
            >
              {sec.label}
            </span>
            <span
              className={`block h-[1.5px] rounded-full transition-all duration-300 ${
                isActive
                  ? 'w-[38px] bg-emerald-600 dark:bg-emerald-400'
                  : 'w-[18px] bg-[#D5C9B3] dark:bg-[#3A4254] group-hover:w-[26px] group-hover:bg-emerald-500/70'
              }`}
            />
          </button>
        );
      })}
    </nav>
  );
}
