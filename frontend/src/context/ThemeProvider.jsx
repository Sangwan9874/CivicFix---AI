import React, { useCallback, useEffect, useState } from 'react';
import { ThemeContext } from './ThemeContext';

const STORAGE_KEY = 'theme_pref';
const LEGACY_STORAGE_KEY = 'civicfix_theme';

let isThemeTransitioning = false;

// Saved choice first; otherwise follow the operating system setting.
function initialTheme() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY) || localStorage.getItem(LEGACY_STORAGE_KEY);
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // Storage blocked: fall through to the system setting.
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function updateThemeDomAndStorage(targetTheme) {
  document.documentElement.setAttribute('data-theme', targetTheme);
  try {
    localStorage.setItem(STORAGE_KEY, targetTheme);
    localStorage.setItem(LEGACY_STORAGE_KEY, targetTheme);
  } catch {
    // Storage blocked
  }
}

/**
 * ThemeProvider
 * Premium, zero-jank theme engine supporting the native Document View Transitions API
 * with a circular ripple wave effect originating from the click coordinates or toggle button.
 */
export function ThemeProvider({ children }) {
  const [theme, setThemeState] = useState(initialTheme);

  useEffect(() => {
    updateThemeDomAndStorage(theme);
  }, [theme]);

  const applyThemeChange = useCallback((nextTheme) => {
    setThemeState(nextTheme);
    updateThemeDomAndStorage(nextTheme);
  }, []);

  const toggleTheme = useCallback(
    (event) => {
      if (isThemeTransitioning) return;

      const currentTheme =
        document.documentElement.getAttribute('data-theme') || theme;
      const targetDarkMode = currentTheme !== 'dark';
      const nextTheme = targetDarkMode ? 'dark' : 'light';

      // Fallback for unsupported browsers or prefers-reduced-motion
      if (
        typeof document === 'undefined' ||
        !document.startViewTransition ||
        (typeof window !== 'undefined' &&
          window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches)
      ) {
        applyThemeChange(nextTheme);
        return;
      }

      isThemeTransitioning = true;
      document.documentElement.classList.add('is-theme-switching');

      let x = typeof window !== 'undefined' ? window.innerWidth - 100 : 0;
      let y = 40;

      const btn =
        (event?.currentTarget instanceof HTMLElement && event.currentTarget) ||
        document.getElementById('themeToggleBtn');

      if (
        event &&
        typeof event.clientX === 'number' &&
        (event.clientX !== 0 || event.clientY !== 0)
      ) {
        x = event.clientX;
        y = event.clientY;
      } else if (btn) {
        const rect = btn.getBoundingClientRect();
        x = rect.left + rect.width / 2;
        y = rect.top + rect.height / 2;
      }

      const viewportWidth = typeof window !== 'undefined' ? window.innerWidth : 1000;
      const viewportHeight = typeof window !== 'undefined' ? window.innerHeight : 1000;

      const endRadius =
        Math.ceil(
          Math.hypot(
            Math.max(x, viewportWidth - x),
            Math.max(y, viewportHeight - y),
          ),
        ) + 25;

      const cleanup = () => {
        isThemeTransitioning = false;
        if (typeof document !== 'undefined') {
          document.documentElement.classList.remove('is-theme-switching');
        }
      };

      try {
        const transition = document.startViewTransition(() => {
          applyThemeChange(nextTheme);
        });

        if (transition?.ready) {
          transition.ready
            .then(() => {
              if (
                typeof document.documentElement.animate !== 'function'
              ) {
                cleanup();
                return;
              }

              const animation = document.documentElement.animate(
                {
                  clipPath: [
                    `circle(0px at ${x}px ${y}px)`,
                    `circle(${endRadius}px at ${x}px ${y}px)`,
                  ],
                },
                {
                  duration: 650,
                  easing: 'cubic-bezier(0.25, 1, 0.35, 1)',
                  pseudoElement: '::view-transition-new(root)',
                },
              );

              animation.addEventListener('finish', cleanup);
              animation.addEventListener('cancel', cleanup);
            })
            .catch(cleanup);
        } else {
          cleanup();
        }
      } catch {
        applyThemeChange(nextTheme);
        cleanup();
      }
    },
    [theme, applyThemeChange],
  );

  const value = {
    theme,
    isDark: theme === 'dark',
    setTheme: applyThemeChange,
    toggleTheme,
  };

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export default ThemeProvider;
