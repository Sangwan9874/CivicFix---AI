import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Menu } from 'lucide-react';
import { ROLES, ROLE_LABELS } from '../../constants/roles';
import { useCurrentUser } from '../../hooks/useCurrentUser';
import ThemeToggle from '../common/ThemeToggle';

/**
 * Topbar
 * Upper bar for the dashboards: mobile menu button, the signed-in user's
 * role (from GET /auth/me, not switchable), and their name.
 * (The teammate's role switcher and sample notifications were removed: the
 * role comes from the backend, and there are no notifications yet.)
 */
export default function Topbar({ onToggleMobileMenu, activeRole }) {
  const [isScrolled, setIsScrolled] = useState(false);
  const user = useCurrentUser() || {};

  // Show a border once the page scrolls a little.
  useEffect(() => {
    const handleScroll = () => setIsScrolled(window.scrollY > 8);
    window.addEventListener('scroll', handleScroll, { passive: true });
    handleScroll();
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  return (
    <header
      className={`px-4 sm:px-6 flex items-center justify-between sticky top-0 z-30 transition-all duration-300 pt-[env(safe-area-inset-top)] min-h-[calc(4rem+env(safe-area-inset-top))] h-[calc(4rem+env(safe-area-inset-top))] ${
        isScrolled
          ? 'bg-gradient-to-b from-surface-canvas via-surface-canvas/85 to-transparent'
          : 'bg-gradient-to-b from-surface-canvas via-surface-canvas/70 to-transparent'
      }`}
    >
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute inset-0 -z-10 backdrop-blur-md [mask-image:linear-gradient(to_bottom,black_50%,transparent_100%)] transition-opacity duration-300 ${
          isScrolled ? 'opacity-100' : 'opacity-0'
        }`}
      />
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onToggleMobileMenu}
          className="lg:hidden p-2 rounded-xl border border-border bg-surface-canvas text-navy hover:bg-border/30 focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none transition-colors"
          aria-label="Toggle navigation menu"
        >
          <Menu className="w-5 h-5" />
        </button>
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        <ThemeToggle />
        <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-emerald-300/60 bg-emerald-50/70 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-800 text-xs font-bold text-emerald-900 shadow-2xs shrink-0">
          <img
            src={activeRole === ROLES.CITIZEN ? '/images/citizens-role-icon.png' : '/images/officials-role-icon.png'}
            alt=""
            loading="lazy"
            decoding="async"
            className="w-4 h-4 object-contain shrink-0"
          />
          <span className="hidden sm:inline">Role:</span>
          <span>{ROLE_LABELS[activeRole] || activeRole}</span>
        </div>

        <Link
          to="/profile"
          aria-label="Open profile"
          className="flex items-center justify-center lg:justify-start gap-2 pl-2 min-h-[44px] min-w-[44px] border-l border-border hover:opacity-85 active:opacity-75 transition-opacity focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none rounded-lg"
        >
          <div className="w-8 h-8 rounded-full bg-primary text-white font-bold text-xs flex items-center justify-center shadow-2xs">
            {user.name ? user.name.charAt(0).toUpperCase() : 'U'}
          </div>
          <div className="hidden lg:block text-left leading-tight">
            <div className="text-xs font-bold text-navy truncate max-w-[160px]">{user.name || 'User'}</div>
          </div>
        </Link>
      </div>
    </header>
  );
}
