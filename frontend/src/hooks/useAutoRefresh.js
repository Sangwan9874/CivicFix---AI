import { useEffect, useRef } from 'react';

/**
 * useAutoRefresh
 * Refreshes data automatically when the tab regains focus (visibilitychange)
 * or when network connectivity returns (online), throttled by minIntervalMs.
 */
export function useAutoRefresh(onRefresh, { minIntervalMs = 10000, enabled = true } = {}) {
  const lastRunRef = useRef(0);
  const callbackRef = useRef(onRefresh);

  useEffect(() => {
    callbackRef.current = onRefresh;
  }, [onRefresh]);

  useEffect(() => {
    if (!enabled) return undefined;

    const triggerRefresh = () => {
      const now = Date.now();
      if (now - lastRunRef.current < minIntervalMs) return;
      lastRunRef.current = now;
      callbackRef.current?.();
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        triggerRefresh();
      }
    };

    const handleOnline = () => {
      triggerRefresh();
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    window.addEventListener('online', handleOnline);

    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('online', handleOnline);
    };
  }, [minIntervalMs, enabled]);
}
