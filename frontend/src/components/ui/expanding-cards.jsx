import * as React from 'react';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

function cn(...inputs) {
  return twMerge(clsx(inputs));
}

export const ExpandingCards = React.forwardRef(
  ({ className, items, defaultActiveIndex = 0, ...props }, ref) => {
    const [activeIndex, setActiveIndex] = React.useState(defaultActiveIndex);
    const [isDesktop, setIsDesktop] = React.useState(false);

    React.useEffect(() => {
      const handleResize = () => {
        setIsDesktop(window.innerWidth >= 768);
      };
      handleResize();
      window.addEventListener('resize', handleResize);
      return () => window.removeEventListener('resize', handleResize);
    }, []);

    const gridStyle = React.useMemo(() => {
      if (activeIndex === null) return {};

      if (isDesktop) {
        const columns = items
          .map((_, index) => (index === activeIndex ? '5fr' : '1fr'))
          .join(' ');
        return { gridTemplateColumns: columns };
      }
      const rows = items
        .map((_, index) => (index === activeIndex ? '5fr' : '1fr'))
        .join(' ');
      return { gridTemplateRows: rows };
    }, [activeIndex, items, isDesktop]);

    const handleInteraction = (index) => {
      setActiveIndex(index);
    };

    return (
      <ul
        className={cn(
          'w-full max-w-[1400px] mx-auto gap-3 grid h-[720px] md:h-[600px] lg:h-[640px]',
          'transition-[grid-template-columns,grid-template-rows] duration-500 ease-out',
          className
        )}
        style={{
          ...gridStyle,
          ...(isDesktop
            ? { gridTemplateRows: '1fr' }
            : { gridTemplateColumns: '1fr' }),
        }}
        ref={ref}
        {...props}
      >
        {items.map((item, index) => (
          <li
            key={item.id}
            className={cn(
              'group relative cursor-pointer overflow-hidden rounded-2xl border border-[#E8E0CE] dark:border-[#1F2B3E] bg-surface shadow-sm',
              'md:min-w-[80px] min-h-0 min-w-0',
              'focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500'
            )}
            onMouseEnter={() => handleInteraction(index)}
            onFocus={() => handleInteraction(index)}
            onClick={() => handleInteraction(index)}
            tabIndex={0}
            data-active={activeIndex === index}
          >
            <img
              src={item.imgSrc}
              alt={item.title}
              loading="lazy"
              decoding="async"
              className="absolute inset-0 h-full w-full object-cover transition-all duration-300 ease-out group-data-[active=true]:scale-100 group-data-[active=true]:grayscale-0 scale-110 grayscale"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/45 to-black/15" />

            <article className="absolute inset-0 flex flex-col justify-end gap-3 p-6 sm:p-8">
              <h3 className="hidden origin-left rotate-90 text-base font-semibold uppercase tracking-wider text-white/90 opacity-100 transition-all duration-300 ease-out md:block group-data-[active=true]:opacity-0 whitespace-nowrap">
                {item.title}
              </h3>

              <div className="w-14 h-14 rounded-2xl bg-white/95 backdrop-blur-md shadow-md flex items-center justify-center p-2.5 opacity-0 transition-all duration-300 delay-75 ease-out group-data-[active=true]:opacity-100 shrink-0">
                {item.icon}
              </div>

              <h3 className="text-2xl sm:text-3xl font-bold text-white opacity-0 transition-all duration-300 delay-150 ease-out group-data-[active=true]:opacity-100 leading-tight">
                {item.title}
              </h3>

              <p className="w-full max-w-md text-base sm:text-lg text-white/90 opacity-0 transition-all duration-300 delay-200 ease-out group-data-[active=true]:opacity-100 leading-relaxed">
                {item.description}
              </p>
            </article>
          </li>
        ))}
      </ul>
    );
  }
);

ExpandingCards.displayName = 'ExpandingCards';

export default ExpandingCards;
