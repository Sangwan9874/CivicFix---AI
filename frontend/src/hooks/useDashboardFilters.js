import { useCallback, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

/**
 * usePersistedViewMode
 * Persists the user's selected dashboard view mode ('grid' | 'table' | 'map')
 * in localStorage with safe fallback.
 */
export function usePersistedViewMode(storageKey, defaultMode, allowedModes) {
  const [viewMode, setViewModeState] = useState(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      if (saved && allowedModes.includes(saved)) return saved;
    } catch {
      // Ignore storage restrictions
    }
    return defaultMode;
  });

  const setViewMode = useCallback(
    (next) => {
      if (!allowedModes.includes(next)) return;
      setViewModeState(next);
      try {
        localStorage.setItem(storageKey, next);
      } catch {
        // Ignore storage restrictions
      }
    },
    [storageKey, allowedModes],
  );

  return [viewMode, setViewMode];
}

/**
 * useUrlFilterState
 * Syncs filter values and pagination page number with URL search params.
 * Non-default values are stored in the URL for bookmarking and refresh persistence.
 */
export function useUrlFilterState(defaults) {
  const [searchParams, setSearchParams] = useSearchParams();

  const getParam = (key) => {
    const val = searchParams.get(key);
    return val !== null ? val : defaults[key];
  };

  const getPage = () => {
    const raw = Number(searchParams.get('page'));
    return Number.isInteger(raw) && raw >= 1 ? raw : 1;
  };

  const updateParams = useCallback(
    (updates, { resetPage = true } = {}) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          Object.entries(updates).forEach(([key, value]) => {
            if (key === 'page') {
              if (!value || Number(value) <= 1) next.delete('page');
              else next.set('page', String(value));
              return;
            }
            const defaultVal = defaults[key];
            if (value === undefined || value === null || value === '' || value === defaultVal) {
              next.delete(key);
            } else {
              next.set(key, String(value));
            }
          });
          if (resetPage && !('page' in updates)) {
            next.delete('page');
          }
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams, defaults],
  );

  const resetAll = useCallback(() => {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        Object.keys(defaults).forEach((key) => next.delete(key));
        next.delete('page');
        return next;
      },
      { replace: true },
    );
  }, [setSearchParams, defaults]);

  return {
    getParam,
    getPage,
    updateParams,
    resetAll,
  };
}
