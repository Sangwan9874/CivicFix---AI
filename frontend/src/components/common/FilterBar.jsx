import React, { useState, useRef, useEffect, useId } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  X,
  Filter,
  Tag,
  ArrowUpDown,
  ChevronDown,
  RotateCcw,
  CircleDot,
  BarChart2,
  CheckCircle2,
  Clock,
  PlayCircle,
  Hourglass,
  XCircle,
  Construction,
  Trash2,
  Lightbulb,
  HelpCircle,
  ArrowDownWideNarrow,
  ArrowUpNarrowWide,
  Layers,
} from 'lucide-react';

const DEFAULT_FILTER_ICONS = {
  sort: ArrowUpDown,
};

const DEFAULT_FILTER_ICON_SRCS = {
  status: 'https://img.icons8.com/?size=100&id=68254&format=png&color=000000',
  category: 'https://img.icons8.com/?size=100&id=jEZ2ezZ4p1xp&format=png&color=000000',
  'review-category': 'https://img.icons8.com/?size=100&id=jEZ2ezZ4p1xp&format=png&color=000000',
};

const DEFAULT_HEADER_LABELS = {
  status: 'REPORT STATUS',
  category: 'CATEGORY',
  'review-category': 'CATEGORY',
  sort: 'SORT ORDER',
  'human-review': 'HUMAN REVIEW',
  'review-status': 'REVIEW STATUS',
};

const OPTION_ICON_MAP = {
  open: { Icon: CircleDot, colorClass: 'text-indigo-400' },
  reported: { Icon: CheckCircle2, colorClass: 'text-violet-400' },
  under_review: { Icon: Clock, colorClass: 'text-amber-400' },
  in_progress: { Icon: PlayCircle, colorClass: 'text-sky-400' },
  awaiting_verification: { Icon: Hourglass, colorClass: 'text-emerald-400' },
  resolved: { Icon: CheckCircle2, colorClass: 'text-emerald-500' },
  closed: { Icon: XCircle, colorClass: 'text-rose-400' },
  road_damage: { Icon: Construction, colorClass: 'text-amber-400' },
  garbage: { Icon: Trash2, colorClass: 'text-emerald-400' },
  streetlight: { Icon: Lightbulb, colorClass: 'text-yellow-400' },
  other: { Icon: Tag, colorClass: 'text-sky-400' },
  none: { Icon: HelpCircle, colorClass: 'text-muted' },
  newest: { Icon: ArrowDownWideNarrow, colorClass: 'text-violet-400' },
  oldest: { Icon: ArrowUpNarrowWide, colorClass: 'text-sky-400' },
  PENDING: { Icon: Clock, colorClass: 'text-amber-400' },
  APPROVED: { Icon: CheckCircle2, colorClass: 'text-emerald-400' },
  REJECTED: { Icon: XCircle, colorClass: 'text-rose-400' },
};

function getOptionVisual(filterId, opt) {
  if (opt.icon) {
    return { Icon: opt.icon, colorClass: opt.iconClass || 'text-muted' };
  }
  if (opt.value === 'all') {
    if (filterId === 'status') {
      return { Icon: BarChart2, colorClass: 'text-sky-400' };
    }
    return { Icon: Layers, colorClass: 'text-sky-400' };
  }
  return (
    OPTION_ICON_MAP[opt.value] || {
      Icon: DEFAULT_FILTER_ICONS[filterId] || Filter,
      colorClass: 'text-muted',
    }
  );
}

function FilterDropdown({ filter, idx }) {
  const [isOpen, setIsOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(-1);
  const containerRef = useRef(null);
  const triggerRef = useRef(null);
  const generatedId = useId();

  const selectId = `filter-${filter.id || idx}`;
  const listboxId = `${selectId}-listbox-${generatedId}`;
  const leadingIconSrc = filter.iconSrc || DEFAULT_FILTER_ICON_SRCS[filter.id];
  const LeadingIcon = filter.icon || DEFAULT_FILTER_ICONS[filter.id] || Filter;
  const headerLabel =
    filter.menuTitle ||
    DEFAULT_HEADER_LABELS[filter.id] ||
    (filter.label || 'Options').toUpperCase();

  const selectedIndex = Math.max(
    0,
    filter.options.findIndex((opt) => opt.value === filter.value),
  );
  const selectedOption = filter.options[selectedIndex] || filter.options[0];

  useEffect(() => {
    if (!isOpen) return undefined;

    const handlePointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };

    document.addEventListener('pointerdown', handlePointerDown);
    return () => document.removeEventListener('pointerdown', handlePointerDown);
  }, [isOpen]);

  const openMenu = (initialIndex = selectedIndex) => {
    setHighlightedIndex(initialIndex);
    setIsOpen(true);
  };

  const closeMenu = (restoreFocus = false) => {
    setIsOpen(false);
    if (restoreFocus) {
      triggerRef.current?.focus();
    }
  };

  const selectOption = (opt) => {
    filter.onChange(opt.value);
    closeMenu(true);
  };

  const handleKeyDown = (event) => {
    const count = filter.options.length;
    if (!count) return;

    if (!isOpen) {
      if (
        event.key === 'ArrowDown' ||
        event.key === 'ArrowUp' ||
        event.key === 'Enter' ||
        event.key === ' '
      ) {
        event.preventDefault();
        openMenu(selectedIndex);
      }
      return;
    }

    switch (event.key) {
      case 'Escape':
        event.preventDefault();
        closeMenu(true);
        break;
      case 'ArrowDown':
        event.preventDefault();
        setHighlightedIndex((prev) => (prev + 1) % count);
        break;
      case 'ArrowUp':
        event.preventDefault();
        setHighlightedIndex((prev) => (prev - 1 + count) % count);
        break;
      case 'Home':
        event.preventDefault();
        setHighlightedIndex(0);
        break;
      case 'End':
        event.preventDefault();
        setHighlightedIndex(count - 1);
        break;
      case 'Enter':
      case ' ':
        event.preventDefault();
        if (highlightedIndex >= 0 && filter.options[highlightedIndex]) {
          selectOption(filter.options[highlightedIndex]);
        }
        break;
      case 'Tab':
        setIsOpen(false);
        break;
      default:
        break;
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative flex-1 sm:flex-initial min-w-[165px]"
      onKeyDown={handleKeyDown}
    >
      <button
        ref={triggerRef}
        id={selectId}
        type="button"
        aria-label={filter.label}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-controls={isOpen ? listboxId : undefined}
        onClick={() => (isOpen ? closeMenu(false) : openMenu(selectedIndex))}
        className={`group w-full h-[46px] inline-flex items-center justify-between gap-2.5 pl-4 pr-3.5 rounded-full border text-base md:text-sm font-medium transition-all cursor-pointer focus-visible:outline-none ${
          isOpen
            ? 'bg-surface-raised border-violet-500 ring-2 ring-violet-500/30 text-navy shadow-[0_0_0_1px_rgba(139,92,246,0.25)]'
            : 'bg-surface border-border text-navy hover:border-border-strong hover:bg-surface-raised focus-visible:border-violet-500 focus-visible:ring-2 focus-visible:ring-violet-500/30'
        }`}
      >
        <span className="inline-flex items-center gap-2.5 min-w-0">
          {leadingIconSrc ? (
            <img
              src={leadingIconSrc}
              alt=""
              loading="lazy"
              decoding="async"
              className="w-[18px] h-[18px] object-contain shrink-0"
            />
          ) : (
            <LeadingIcon
              className={`w-4 h-4 shrink-0 transition-colors ${
                isOpen ? 'text-navy' : 'text-muted group-hover:text-navy'
              }`}
              aria-hidden="true"
            />
          )}
          <span className="truncate">{selectedOption?.label}</span>
        </span>
        <ChevronDown
          className={`w-4 h-4 shrink-0 transition-transform duration-200 ${
            isOpen ? 'rotate-180 text-navy' : 'text-muted group-hover:text-navy'
          }`}
          aria-hidden="true"
        />
      </button>

      {isOpen && (
        <div
          id={listboxId}
          role="listbox"
          aria-label={filter.label}
          className="absolute left-0 top-full mt-2 z-50 w-full sm:w-[272px] rounded-2xl bg-surface border border-border-strong shadow-2xl overflow-hidden backdrop-blur-md"
        >
          <div className="px-4 py-2.5 border-b border-border/80">
            <span className="text-[11px] font-semibold tracking-[0.08em] uppercase text-muted">
              {headerLabel}
            </span>
          </div>

          <div className="p-1.5 space-y-0.5 max-h-[min(320px,55vh)] overflow-y-auto overscroll-contain">
            {filter.options.map((opt, optIdx) => {
              const isSelected = opt.value === filter.value;
              const isHighlighted = optIdx === highlightedIndex;
              const { Icon: OptionIcon, colorClass } = getOptionVisual(
                filter.id,
                opt,
              );

              return (
                <button
                  key={opt.value}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onMouseEnter={() => setHighlightedIndex(optIdx)}
                  onClick={() => selectOption(opt)}
                  className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all cursor-pointer text-left ${
                    isSelected
                      ? 'bg-violet-500/18 border border-violet-500/45 text-navy shadow-2xs'
                      : isHighlighted
                        ? 'bg-surface-raised border border-transparent text-navy'
                        : 'border border-transparent text-navy-muted hover:bg-surface-raised hover:text-navy'
                  }`}
                >
                  <span className="inline-flex items-center gap-2.5 min-w-0">
                    <OptionIcon
                      className={`w-4 h-4 shrink-0 ${colorClass}`}
                      aria-hidden="true"
                    />
                    <span className="truncate">{opt.label}</span>
                  </span>

                  {typeof opt.count === 'number' && (
                    <span
                      className={`inline-flex items-center justify-center min-w-[26px] h-5 px-2 rounded-full text-[11px] font-semibold tabular-nums shrink-0 ${
                        isSelected
                          ? 'bg-violet-500 text-white'
                          : 'bg-surface-raised text-muted border border-border/70'
                      }`}
                    >
                      {opt.count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

function SortTogglePill({ filter }) {
  const shouldReduceMotion = useReducedMotion();
  const options = filter.options || [];
  const currentOption = options.find((opt) => opt.value === filter.value) || options[0];
  const nextOption = options.find((opt) => opt.value !== filter.value) || options[0];
  const { Icon: CurrentIcon, colorClass } = getOptionVisual(filter.id, currentOption || {});

  const handleToggle = () => {
    if (nextOption) {
      filter.onChange(nextOption.value);
    }
  };

  return (
    <button
      type="button"
      onClick={handleToggle}
      aria-label={`${filter.label}: ${currentOption?.label || ''}. Click to switch to ${nextOption?.label || ''}`}
      title={`Switch to ${nextOption?.label || ''}`}
      className="group flex-1 sm:flex-initial min-w-[165px] h-[46px] inline-flex items-center justify-center gap-2.5 px-4 rounded-full border border-border bg-surface text-base md:text-sm font-medium text-navy hover:border-border-strong hover:bg-surface-raised active:scale-[0.98] focus-visible:outline-none focus-visible:border-violet-500 focus-visible:ring-2 focus-visible:ring-violet-500/30 transition-all cursor-pointer overflow-hidden"
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={currentOption?.value}
          initial={shouldReduceMotion ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={shouldReduceMotion ? undefined : { opacity: 0, y: -8 }}
          transition={{ duration: 0.18, ease: 'easeOut' }}
          className="inline-flex items-center gap-2.5 min-w-0"
        >
          <CurrentIcon
            className={`w-4 h-4 shrink-0 ${colorClass}`}
            aria-hidden="true"
          />
          <span className="truncate">{currentOption?.label}</span>
        </motion.span>
      </AnimatePresence>
    </button>
  );
}

/**
 * FilterBar
 * Responsive pill-style filter controls with rich dropdown menus.
 * Supports text search, icon + count dropdowns, reset action, and results count.
 */
export default function FilterBar({
  searchQuery,
  search,
  onSearchChange,
  searchPlaceholder = 'Search by title, description or place...',
  filters = [], // Array of { id, label, menuTitle?, value, icon?, options: [{ value, label, count?, icon?, iconClass? }], onChange }
  onReset,
  totalResults,
}) {
  const query = searchQuery ?? search ?? '';
  const hasActiveFilters =
    Boolean(query.trim()) ||
    filters.some((f) => f.id !== 'sort' && f.value && f.value !== (f.defaultValue ?? 'all'));

  return (
    <div role="search" aria-label="Filter reports" className="mb-5">
      <div className="flex flex-col lg:flex-row items-stretch lg:items-center gap-3">
        {/* Search Input Pill */}
        <div className="relative flex-1 min-w-0 lg:min-w-[260px] group">
          <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
            <img
              src="https://img.icons8.com/?size=100&id=12773&format=png&color=000000"
              alt=""
              loading="lazy"
              decoding="async"
              className="w-[18px] h-[18px] object-contain"
            />
          </div>
          <input
            id="filter-search-input"
            name="search"
            aria-label={searchPlaceholder}
            type="text"
            value={query}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={searchPlaceholder}
            autoCorrect="off"
            autoCapitalize="none"
            spellCheck={false}
            className="w-full h-[46px] pl-11 pr-10 rounded-full bg-surface border border-border text-base md:text-sm text-navy placeholder:text-muted hover:border-border-strong hover:bg-surface-raised/60 focus:bg-surface-raised focus:outline-none focus:border-violet-500 focus:ring-2 focus:ring-violet-500/25 transition-all"
          />
          {query && (
            <button
              type="button"
              onClick={() => onSearchChange('')}
              className="absolute inset-y-0 right-2.5 my-auto h-7 w-7 flex items-center justify-center rounded-full text-muted hover:text-navy hover:bg-surface-raised focus-visible:ring-2 focus-visible:ring-violet-500 focus-visible:outline-none transition-colors cursor-pointer"
              aria-label="Clear search query"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          )}
        </div>

        {/* Filter Dropdown Pills, Reset & Results */}
        <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
          {filters.map((filter, idx) =>
            filter.id === 'sort' && (filter.options?.length || 0) === 2 ? (
              <SortTogglePill
                key={filter.id || filter.label || idx}
                filter={filter}
              />
            ) : (
              <FilterDropdown
                key={filter.id || filter.label || idx}
                filter={filter}
                idx={idx}
              />
            ),
          )}
        </div>
      </div>

      {/* Active Filter Actions (Reset & Results Count) */}
      {hasActiveFilters && (onReset || typeof totalResults === 'number') && (
        <div className="flex flex-wrap items-center gap-2 mt-2.5">
          {onReset && (
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center justify-center gap-1.5 h-[36px] px-3.5 rounded-full border border-border bg-surface hover:bg-surface-raised hover:border-border-strong text-xs font-medium text-muted hover:text-navy focus-visible:ring-2 focus-visible:ring-violet-500/40 focus-visible:outline-none transition-all cursor-pointer shrink-0"
            >
              <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Reset</span>
            </button>
          )}

          {typeof totalResults === 'number' && (
            <span className="inline-flex items-center justify-center h-[36px] px-3.5 rounded-full border border-border/80 bg-surface-raised/60 text-xs font-semibold text-muted tabular-nums whitespace-nowrap shrink-0">
              {totalResults} {totalResults === 1 ? 'match' : 'matches'}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
