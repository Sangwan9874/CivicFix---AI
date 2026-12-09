import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { ThemeProvider } from './ThemeProvider';
import { useTheme } from './ThemeContext';

function TestConsumer() {
  const { theme, isDark, toggleTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme-value">{theme}</span>
      <span data-testid="is-dark">{String(isDark)}</span>
      <button id="themeToggleBtn" type="button" onClick={toggleTheme}>
        Toggle
      </button>
    </div>
  );
}

describe('ThemeProvider View Transitions & Fallbacks', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.className = '';
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('initializes from localStorage theme_pref and toggles without startViewTransition fallback', () => {
    localStorage.setItem('theme_pref', 'light');

    render(
      <ThemeProvider>
        <TestConsumer />
      </ThemeProvider>,
    );

    expect(screen.getByTestId('theme-value').textContent).toBe('light');
    expect(screen.getByTestId('is-dark').textContent).toBe('false');
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');

    // Click toggle button
    fireEvent.click(screen.getByRole('button', { name: 'Toggle' }));

    expect(screen.getByTestId('theme-value').textContent).toBe('dark');
    expect(screen.getByTestId('is-dark').textContent).toBe('true');
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(localStorage.getItem('theme_pref')).toBe('dark');
  });

  it('runs circular ripple wave animation when document.startViewTransition is supported', async () => {
    let transitionCallback;
    const startViewTransition = vi.fn().mockImplementation((cb) => {
      transitionCallback = cb;
      return {
        ready: Promise.resolve(),
      };
    });
    document.startViewTransition = startViewTransition;

    const mockAnimation = {
      addEventListener: vi.fn((event, handler) => {
        if (event === 'finish') {
          setTimeout(handler, 10);
        }
      }),
    };

    const animateMock = vi.fn().mockReturnValue(mockAnimation);
    document.documentElement.animate = animateMock;

    render(
      <ThemeProvider>
        <TestConsumer />
      </ThemeProvider>,
    );

    const btn = screen.getByRole('button', { name: 'Toggle' });
    fireEvent.click(btn, { clientX: 200, clientY: 150 });

    expect(startViewTransition).toHaveBeenCalled();
    expect(document.documentElement.classList.contains('is-theme-switching')).toBe(true);

    // Run transition callback
    act(() => {
      transitionCallback();
    });

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 25));
    });

    expect(document.documentElement.classList.contains('is-theme-switching')).toBe(false);

    expect(animateMock).toHaveBeenCalledWith(
      expect.objectContaining({
        clipPath: expect.arrayContaining([
          expect.stringContaining('circle(0px at 200px 150px)'),
        ]),
      }),
      expect.objectContaining({
        duration: 650,
        easing: 'cubic-bezier(0.25, 1, 0.35, 1)',
        pseudoElement: '::view-transition-new(root)',
      }),
    );
  });
});
