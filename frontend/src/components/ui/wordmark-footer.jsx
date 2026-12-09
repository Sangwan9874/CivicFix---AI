import * as React from 'react';
import { Plus } from 'lucide-react';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

function cn(...inputs) {
  return twMerge(clsx(inputs));
}

// at least 44 px tall wherever a finger taps it
const tap =
  'max-md:inline-flex max-md:min-h-11 max-md:items-center pointer-coarse:inline-flex pointer-coarse:min-h-11 pointer-coarse:items-center';
const serif = "var(--font-display, var(--font-serif, ui-serif, Georgia, serif))";

/**
 * A footer with a short description, link columns that fold on phones, and the product name set large,
 * fading into the background.
 */
export function WordmarkFooter({
  name,
  legalName,
  year,
  description,
  email,
  status,
  navLabel = 'Footer',
  columns = [],
  credit,
  className,
  ...props
}) {
  return (
    <footer
      className={cn(
        'relative overflow-hidden bg-[#F4EDE0] dark:bg-[#121418] text-navy border-t border-[#E8E0CE] dark:border-[#2B303B] transition-colors',
        className
      )}
      {...props}
    >
      <div className="mx-auto grid w-full max-w-[1200px] gap-12 px-6 pt-16 pb-10 max-md:gap-6 max-md:pt-12 max-md:pb-6 md:grid-cols-12 md:px-10">
        <div className="md:col-span-5">
          <span
            className="block text-[25px] leading-none tracking-[-0.02em] text-navy"
            style={{ fontFamily: serif, fontWeight: 500 }}
          >
            {name}
          </span>
          {description && (
            <p className="mt-4 max-w-[300px] text-[14px] leading-[22px] text-muted">
              {description}
            </p>
          )}
          {status && (
            <p className="mt-6 inline-flex items-center gap-2 text-[13px] text-muted">
              <span className="size-2 rounded-full bg-emerald-500 dark:bg-emerald-400" aria-hidden="true" />
              {status}
            </p>
          )}
        </div>

        <nav
          aria-label={navLabel}
          className="grid grid-cols-2 gap-8 max-md:hidden md:col-span-6 md:col-start-7 lg:grid-cols-3"
        >
          {columns.map((col) => (
            <div key={col.title}>
              <p className="font-mono text-[11px] tracking-[0.14em] text-muted/80 uppercase">
                {col.title}
              </p>
              <ul className="mt-4 grid gap-2.5 pointer-coarse:mt-2 pointer-coarse:gap-0">
                {col.links.map((l) => (
                  <li key={l.label}>
                    <a
                      href={l.href}
                      target={l.external ? '_blank' : undefined}
                      rel={l.external ? 'noreferrer' : undefined}
                      className={cn(
                        'text-[14px] text-muted transition-colors hover:text-navy',
                        tap
                      )}
                    >
                      {l.label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        {/* phones: each column folds away; tap a heading to open it */}
        <nav aria-label={navLabel} className="-mx-4 grid gap-1 md:hidden">
          {columns.map((col) => (
            <details key={col.title} className="group rounded-2xl open:bg-navy/[0.03]">
              <summary className="flex h-14 cursor-pointer list-none items-center justify-between px-4 [&::-webkit-details-marker]:hidden">
                <span className="font-mono text-[12px] tracking-[0.14em] text-muted uppercase">
                  {col.title}
                </span>
                <Plus
                  className="size-4 text-muted/80 transition-transform duration-300 group-open:rotate-45 motion-reduce:transition-none"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              </summary>
              <ul className="px-4 pb-3">
                {col.links.map((l) => (
                  <li key={l.label}>
                    <a
                      href={l.href}
                      target={l.external ? '_blank' : undefined}
                      rel={l.external ? 'noreferrer' : undefined}
                      className="block py-3 text-[15px] text-muted"
                    >
                      {l.label}
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          ))}
        </nav>
      </div>

      <div className="mx-auto flex w-full max-w-[1200px] flex-col gap-2 px-6 pb-6 text-[13px] text-muted/80 sm:flex-row sm:items-center sm:gap-6 md:px-10">
        <p className="font-mono tabular-nums">
          © {year} {legalName ?? name}
        </p>
        {email && (
          <a href={`mailto:${email}`} className={cn('hover:text-navy', tap)}>
            {email}
          </a>
        )}
        {credit && (
          <a href={credit.href} className={cn('hover:text-navy sm:ml-auto', tap)}>
            {credit.label}
          </a>
        )}
      </div>

      {/* the name, set large and fading into the background */}
      <p
        aria-hidden="true"
        className="pointer-events-none -mb-[0.2em] text-center text-[clamp(64px,16vw,260px)] leading-[0.9] tracking-[-0.04em] text-transparent select-none [background-clip:text] [-webkit-background-clip:text] [background-image:linear-gradient(to_bottom,color-mix(in_oklab,var(--color-navy)_22%,transparent),transparent_85%)] max-md:text-[18vw]"
        style={{ fontFamily: serif, fontWeight: 400 }}
      >
        {name}
      </p>
    </footer>
  );
}

export default WordmarkFooter;
