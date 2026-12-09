import React, { useRef } from 'react';
import { motion, useInView, useReducedMotion } from 'framer-motion';

/**
 * WordReveal
 * Masked word-by-word reveal for editorial display headlines.
 * Honors prefers-reduced-motion by rendering immediately without transform.
 */
export default function WordReveal({ text, className = '', delay = 0, stagger = 0.028, immediate = false }) {
  const shouldReduceMotion = useReducedMotion();
  const ref = useRef(null);
  const isInView = useInView(ref, { once: true, amount: 0.1 });
  const words = String(text).split(' ');

  if (shouldReduceMotion) {
    return <span className={className}>{text}</span>;
  }

  const shouldAnimate = immediate || isInView;

  return (
    <span ref={ref} className={className}>
      {words.map((word, idx) => (
        <span key={`${word}-${idx}`} className="inline-block overflow-hidden align-bottom pb-[0.06em] -mb-[0.06em]">
          <motion.span
            initial={{ y: '108%', opacity: 0 }}
            animate={shouldAnimate ? { y: '0%', opacity: 1 } : { y: '108%', opacity: 0 }}
            transition={{
              duration: 0.48,
              delay: delay + idx * stagger,
              ease: [0.16, 1, 0.3, 1],
            }}
            className="inline-block"
          >
            {word}
          </motion.span>
          {idx < words.length - 1 ? '\u00A0' : ''}
        </span>
      ))}
    </span>
  );
}
