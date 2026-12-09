import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import CivicHeader from '../../../components/CivicHeader';
import ThemeToggle from '../../../components/common/ThemeToggle';
import { FlowButton } from '../../../components/ui/flow-button';

const NAV_LINKS = [
  { label: 'How It Works', href: '#how-it-works', id: 'how-it-works' },
  { label: 'Preview', href: '#product-showcase', id: 'product-showcase' },
  { label: 'Features', href: '#features', id: 'features' },
];

/**
 * Navbar
 * Cinematic fixed top bar for the CivicFix AI landing page.
 * - Transparent at scroll top; converts into a blurred glass bar (backdrop-blur-xl, border) after 16px.
 * - IntersectionObserver active section highlighting.
 * - Responsive full-screen mobile menu with staggered motion links.
 */
export default function Navbar() {
  const [isScrolled, setIsScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeSection, setActiveSection] = useState('');

  // Passive scroll listener with hysteresis for smooth, jitter-free pill transition
  useEffect(() => {
    let rafId = null;
    const updateScroll = () => {
      rafId = null;
      const y = window.scrollY;
      setIsScrolled((prev) => (prev ? y > 12 : y > 28));
    };
    const handleScroll = () => {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(updateScroll);
      }
    };
    window.addEventListener('scroll', handleScroll, { passive: true });
    updateScroll();
    return () => {
      window.removeEventListener('scroll', handleScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, []);

  // IntersectionObserver for active section link indicator
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setActiveSection(entry.target.id);
          }
        });
      },
      { rootMargin: '-20% 0px -60% 0px', threshold: 0 }
    );

    NAV_LINKS.forEach((link) => {
      const el = document.getElementById(link.id);
      if (el) observer.observe(el);
    });

    return () => observer.disconnect();
  }, []);

  // Prevent background scroll when mobile menu is open
  useEffect(() => {
    if (mobileMenuOpen) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = '';
    }
    return () => {
      document.body.style.overflow = '';
    };
  }, [mobileMenuOpen]);

  const handleSmoothScroll = (e, href) => {
    e.preventDefault();
    setMobileMenuOpen(false);
    const target = document.querySelector(href);
    if (target) {
      target.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <header
      className={`fixed top-0 left-0 right-0 z-40 transition-[padding] duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] ${
        isScrolled
          ? 'px-3 sm:px-6 pt-[max(env(safe-area-inset-top),0.75rem)]'
          : 'px-0 pt-[env(safe-area-inset-top)]'
      }`}
    >
      <div
        className={`mx-auto flex items-center justify-between transition-[max-width,padding,border-radius,background-color,border-color,box-shadow] duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] will-change-[max-width] ${
          isScrolled
            ? 'max-w-5xl rounded-[40px] bg-[#FAF6EE]/85 dark:bg-[#0B111E]/85 backdrop-blur-xl border border-[#E8E0CE]/90 dark:border-[#1E293B]/85 shadow-[0_12px_36px_-10px_rgba(24,26,32,0.14)] dark:shadow-[0_14px_36px_rgba(0,0,0,0.55)] px-3 sm:px-5 py-2'
            : 'max-w-[1536px] rounded-none bg-transparent border border-transparent shadow-none px-4 sm:px-8 lg:px-12 xl:px-16 2xl:px-24 py-3 sm:py-5'
        }`}
      >
        {/* Left: CivicHeader with Crest & Wordmark */}
        <CivicHeader
          variant="dark"
          size={isScrolled ? 'md' : 'hero'}
          showBadge={false}
          showSubtitle={false}
          className="shrink-0 cf-navbar-brand"
        />

        {/* Center: Anchor Navigation Links */}
        <nav
          className="hidden lg:flex items-center gap-1 lg:gap-1.5 shrink-0"
          aria-label="Landing Page Navigation"
        >
          {NAV_LINKS.map((link) => {
            const isActive = activeSection === link.id;
            return (
              <a
                key={link.id}
                href={link.href}
                onClick={(e) => handleSmoothScroll(e, link.href)}
                className={`relative whitespace-nowrap px-3.5 py-1.5 rounded-full text-xs font-semibold tracking-wide transition-all ${
                  isActive
                    ? 'text-emerald-900 dark:text-emerald-300 font-bold'
                    : 'text-[#5C5549] dark:text-[#A7A196] hover:text-[#181A20] dark:hover:text-[#ECE9E2] hover:bg-[#E8E0CE]/50 dark:hover:bg-[#1E293B]/60'
                }`}
              >
                {isActive && (
                  <motion.span
                    layoutId="activeLandingNav"
                    className="absolute inset-0 rounded-full bg-white dark:bg-[#162032] border border-[#D5C9B3] dark:border-[#263348] shadow-2xs -z-10"
                    transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                  />
                )}
                {link.label}
              </a>
            );
          })}
        </nav>

        {/* Right: Action Buttons */}
        <div className="hidden lg:flex items-center gap-3 shrink-0">
          <ThemeToggle />
          <FlowButton to="/login" text="Sign in" size="sm" />
        </div>

        {/* Mobile & Tablet: theme toggle + Sign in */}
        <div className="flex items-center gap-2 lg:hidden ml-auto">
          <ThemeToggle />
          <FlowButton to="/login" text="Sign in" size="sm" />
        </div>
      </div>
    </header>
  );
}
