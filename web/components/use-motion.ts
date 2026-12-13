'use client';

import { useEffect, useState } from 'react';

const QUERY = '(prefers-reduced-motion: reduce)';

/** True when the visitor asked for less motion; steps then happen with no animation. */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() => typeof window !== 'undefined' && window.matchMedia(QUERY).matches);
  useEffect(() => {
    const media = window.matchMedia(QUERY);
    setReduced(media.matches);
    const listen = () => setReduced(media.matches);
    media.addEventListener?.('change', listen);
    return () => media.removeEventListener?.('change', listen);
  }, []);
  return reduced;
}

/** Width of an element in pixels, kept current while it resizes; `fallback` until the first measure. */
export function useWidth(ref: React.RefObject<HTMLElement | null>, fallback: number): number {
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setWidth(el.clientWidth || fallback);
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [ref, fallback]);
  return width;
}
