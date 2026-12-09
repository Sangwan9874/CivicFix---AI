import React from 'react';
import CinematicThemeSwitcher from '../ui/cinematic-theme-switcher';

/**
 * ThemeToggle
 * Switches between light and dark mode with id="themeToggleBtn",
 * cinematic skeuomorphic pill design, and View Transitions circular wave support.
 */
export default function ThemeToggle({
  className = '',
  id = 'themeToggleBtn',
  size = 'sm',
}) {
  return <CinematicThemeSwitcher id={id} className={className} size={size} />;
}
