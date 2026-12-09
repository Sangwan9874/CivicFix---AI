import { useEffect } from 'react';

const FORM_CONTROL_SELECTOR = 'input, textarea, select';

/**
 * Keeps mobile/iOS WKWebView scroll bounds clean after virtual keyboard dismissal
 * without hijacking normal scrolling or forcing jumps to the top.
 */
export function useMobileKeyboardStability() {
  useEffect(() => {
    if (typeof window === 'undefined' || !window.visualViewport) return undefined;
    const isTouchOrSmall =
      window.matchMedia('(max-width: 767px), (hover: none) and (pointer: coarse)').matches;
    if (!isTouchOrSmall) return undefined;

    let settleTimer = null;

    const clampOverscroll = () => {
      const active = document.activeElement;
      if (active && active.matches?.(FORM_CONTROL_SELECTOR)) return;

      const maxScrollY = Math.max(
        0,
        document.documentElement.scrollHeight - window.innerHeight,
      );
      if (window.scrollY > maxScrollY) {
        window.scrollTo({ top: maxScrollY, behavior: 'auto' });
      }
    };

    const handleFocusOut = (event) => {
      if (!event.target?.matches?.(FORM_CONTROL_SELECTOR)) return;
      if (settleTimer) window.clearTimeout(settleTimer);
      settleTimer = window.setTimeout(clampOverscroll, 140);
    };

    const handleViewportResize = () => {
      if (settleTimer) window.clearTimeout(settleTimer);
      settleTimer = window.setTimeout(clampOverscroll, 100);
    };

    document.addEventListener('focusout', handleFocusOut, true);
    window.visualViewport.addEventListener('resize', handleViewportResize);

    return () => {
      if (settleTimer) window.clearTimeout(settleTimer);
      document.removeEventListener('focusout', handleFocusOut, true);
      window.visualViewport?.removeEventListener('resize', handleViewportResize);
    };
  }, []);
}
