import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Menu, X, ArrowRight } from 'lucide-react';
import CivicHeader from '../../../components/CivicHeader';
import ThemeToggle from '../../../components/common/ThemeToggle';
import Demo2SignInButton from './Demo2SignInButton';

const NAV_LINKS = [
  { label: 'How It Works', href: '#how-it-works', id: 'how-it-works' },
  { label: 'Preview', href: '#product-showcase', id: 'product-showcase' },
  { label: 'Features', href: '#features', id: 'features' },
];

/**
 * Demo2Navbar
 * Clone of Navbar for /demolanding2 featuring the unslopped animated Demo2SignInButton.
 */
export default function Demo2Navbar() {
  const [isScrolled, setIsScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeSection, setActiveSection] = useState('');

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

  useEffect(() => {
    document.body.style.overflow = mobileMenuOpen ? 'hidden' : '';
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
        <CivicHeader
          variant="dark"
          size={isScrolled ? 'md' : 'hero'}
          showBadge={false}
          showSubtitle={false}
          className="shrink-0"
        />

        <nav
          className="hidden lg:flex items-center gap-1 lg:gap-1.5 shrink-0"
          aria-label="Primary"
        >
          {NAV_LINKS.map((link) => {
            const isActive = activeSection === link.id;
            return (
              <a
                key={link.id}
                href={link.href}
                onClick={(e) => handleSmoothScroll(e, link.href)}
                className={`relative whitespace-nowrap px-3.5 py-1.5 rounded-full text-xs font-semibold tracking-wide transition-colors ${
                  isActive
                    ? 'text-emerald-900 dark:text-emerald-300 font-bold'
                    : 'text-[#5C5549] dark:text-[#A7A196] hover:text-[#181A20] dark:hover:text-[#ECE9E2] hover:bg-[#E8E0CE]/50 dark:hover:bg-[#1E293B]/60'
                }`}
              >
                {isActive && (
                  <motion.span
                    layoutId="activeDemo2Nav"
                    className="absolute inset-0 rounded-full bg-white dark:bg-[#162032] border border-[#D5C9B3] dark:border-[#263348] shadow-2xs -z-10"
                    transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                  />
                )}
                {link.label}
              </a>
            );
          })}
        </nav>

        <div className="hidden lg:flex items-center gap-3 shrink-0">
          <ThemeToggle />
          <Demo2SignInButton to="/login" label="Sign in" />
        </div>

        <div className="flex items-center gap-2 lg:hidden ml-auto">
          <ThemeToggle />
          <button
            type="button"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="p-2 min-w-[38px] min-h-[38px] rounded-full border border-border bg-surface text-navy hover:bg-surface-canvas transition-colors focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none flex items-center justify-center shrink-0 touch-manipulation shadow-2xs"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileMenuOpen && (
          <motion.div
            initial={{ opacity: 0, y: -16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -16 }}
            transition={{ duration: 0.25, ease: 'easeOut' }}
            className="fixed inset-0 top-[calc(72px+env(safe-area-inset-top))] z-50 bg-[#FAF6EE]/98 dark:bg-[#0F1115]/98 backdrop-blur-2xl border-t border-[#E8E0CE] dark:border-[#2B303B] flex flex-col justify-between p-6 lg:hidden shadow-xl"
          >
            <div className="space-y-2 pt-4">
              {NAV_LINKS.map((link, idx) => (
                <motion.a
                  key={link.id}
                  href={link.href}
                  onClick={(e) => handleSmoothScroll(e, link.href)}
                  initial={{ opacity: 0, x: -16 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.05 * idx, duration: 0.25 }}
                  className="block px-4 py-3 rounded-2xl text-base font-bold text-[#3E382E] dark:text-[#ECE9E2] hover:text-emerald-700 dark:hover:text-emerald-400 hover:bg-white/80 dark:hover:bg-[#1E222B]/80 transition-colors"
                >
                  {link.label}
                </motion.a>
              ))}
            </div>

            <div className="pt-6 border-t border-[#E8E0CE] dark:border-[#2B303B] space-y-3 pb-8">
              <Link
                to="/signup"
                onClick={() => setMobileMenuOpen(false)}
                className="w-full py-3.5 rounded-2xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-sm text-center flex items-center justify-center gap-2 shadow-lg shadow-emerald-600/20 transition-colors"
              >
                <span>Report an issue</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
              <Demo2SignInButton
                to="/login"
                label="Sign in"
                className="w-full !h-11"
                onClick={() => setMobileMenuOpen(false)}
              />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
