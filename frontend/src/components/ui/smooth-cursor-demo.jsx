import React from 'react';
import { SmoothCursor } from './smooth-cursor';

export function SmoothCursorDemo() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-surface-canvas text-navy p-6 select-none">
      <div className="text-center space-y-2">
        <span className="hidden md:block text-xl font-semibold">
          Move your mouse around
        </span>
        <span className="block md:hidden text-base text-muted">
          SmoothCursor is disabled on touch devices
        </span>
      </div>
      <SmoothCursor />
    </div>
  );
}

export default SmoothCursorDemo;
