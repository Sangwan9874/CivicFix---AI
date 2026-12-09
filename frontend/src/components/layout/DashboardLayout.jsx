import React, { useEffect, useState } from 'react';
import Sidebar from './Sidebar';
import Topbar from './Topbar';
import Breadcrumbs from './Breadcrumbs';
import { getActiveRole } from '../../services/authService';

/**
 * DashboardLayout
 * Unifying layout shell for Citizen, Committee, and Administrator dashboards.
 * Adheres to 8px spacing scale, 1200px max-width container, and responsive gutters.
 */
export default function DashboardLayout({
  children,
  title,
  subtitle,
  primaryAction,
  breadcrumbs,
  activeRole: propRole,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const activeRole = propRole || getActiveRole();

  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setMobileMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [mobileMenuOpen]);

  return (
    <div className="min-h-screen bg-surface-canvas text-navy flex flex-col antialiased transition-colors">
      <div className="flex flex-1 min-h-screen">
        {/* Desktop Persistent Sidebar */}
        <div className="hidden lg:block shrink-0 sticky top-0 h-screen z-20 p-3 pr-0">
          <Sidebar activeRole={activeRole} />
        </div>

        {/* Mobile Drawer Backdrop & Sidebar */}
        {mobileMenuOpen && (
          <div
            className="fixed inset-0 z-50 lg:hidden flex"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation drawer"
          >
            <div
              className="fixed inset-0 bg-black/45 dark:bg-black/70 backdrop-blur-xs transition-opacity"
              onClick={() => setMobileMenuOpen(false)}
            />
            <div className="relative w-72 max-w-[85vw] h-full z-10 animate-fadeIn">
              <Sidebar activeRole={activeRole} onCloseMobile={() => setMobileMenuOpen(false)} />
            </div>
          </div>
        )}

        {/* Main Content Area */}
        <div className="flex-1 flex flex-col min-w-0">
          <Topbar
            activeRole={activeRole}
            onToggleMobileMenu={() => setMobileMenuOpen(!mobileMenuOpen)}
          />

          {/* 1200px max-width container with 8px-scale gutters: 16px mobile, 24px tablet, 32px desktop */}
          <main className="flex-1 px-4 sm:px-6 lg:px-8 pt-2 sm:pt-3 pb-6 sm:pb-8 max-w-[1200px] mx-auto w-full">
            {/* Breadcrumbs */}
            <Breadcrumbs customCrumbs={breadcrumbs} />

            {/* Page Header */}
            {(title || primaryAction) && (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6 pb-4 border-b border-border/60">
                <div className="min-w-0">
                  <h1 className="text-2xl sm:text-[26px] font-semibold text-navy tracking-tight break-words">
                    {title}
                  </h1>
                  {subtitle && (
                    <p className="text-xs sm:text-sm text-muted mt-1">{subtitle}</p>
                  )}
                </div>
                {primaryAction && <div className="shrink-0">{primaryAction}</div>}
              </div>
            )}

            {/* Body Slot */}
            {children}
          </main>

          {/* Institutional Footer */}
          <footer className="py-4 pb-[max(env(safe-area-inset-bottom),1rem)] px-6 border-t border-border/60 text-center text-xs text-muted font-medium bg-surface-canvas/80">
            &copy; 2026 CivicFix AI &bull; Civic issue reporting
          </footer>
        </div>
      </div>
    </div>
  );
}
