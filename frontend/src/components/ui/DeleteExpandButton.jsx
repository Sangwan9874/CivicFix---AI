/*
 * From Uiverse.io by vinodjangid07 - https://uiverse.io/vinodjangid07/smart-emu-83
 * MIT License, Copyright (c) vinodjangid07 (Vinod Jangid)
 */
import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowUp } from 'lucide-react';
import './DeleteExpandButton.css';

export default function DeleteExpandButton({
  label = 'Delete',
  to,
  onClick,
  disabled = false,
  type = 'button',
  variant = 'danger',
  className = '',
}) {
  const isBack = variant === 'back';
  const isTop = variant === 'top';
  const variantClass = isBack
    ? 'civic-delete-expand-btn--back'
    : isTop
      ? 'civic-delete-expand-btn--top'
      : '';
  const classes = `civic-delete-expand-btn ${variantClass} ${className}`;

  const icon = isBack ? (
    <ArrowLeft className="civic-delete-expand-btn__icon" strokeWidth={2.5} aria-hidden="true" />
  ) : isTop ? (
    <ArrowUp className="civic-delete-expand-btn__icon" strokeWidth={2.5} aria-hidden="true" />
  ) : (
    <svg viewBox="0 0 448 512" className="civic-delete-expand-btn__icon" aria-hidden="true">
      <path d="M135.2 17.7L128 32H32C14.3 32 0 46.3 0 64S14.3 96 32 96H416c17.7 0 32-14.3 32-32s-14.3-32-32-32H320l-7.2-14.3C307.4 6.8 296.3 0 284.2 0H163.8c-12.1 0-23.2 6.8-28.6 17.7zM416 128H32L53.2 467c1.6 25.3 22.6 45 47.9 45H346.9c25.3 0 46.3-19.7 47.9-45L416 128z" />
    </svg>
  );

  if (to) {
    return (
      <Link
        to={to}
        onClick={onClick}
        data-label={label}
        aria-label={label}
        title={label}
        className={classes}
      >
        {icon}
      </Link>
    );
  }

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      data-label={label}
      aria-label={label}
      title={label}
      className={classes}
    >
      {icon}
    </button>
  );
}
