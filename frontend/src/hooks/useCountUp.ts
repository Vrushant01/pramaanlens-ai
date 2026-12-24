import { useEffect, useRef, useState } from 'react';

/**
 * Lightweight requestAnimationFrame numeric transition hook.
 * Respects `prefers-reduced-motion: reduce` by snapping immediately.
 */
export function useCountUp(target: number, durationMs = 420, decimals = 0): number {
  const [display, setDisplay] = useState<number>(target);
  const prevRef = useRef<number>(target);

  useEffect(() => {
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    if (reduced || durationMs <= 0) {
      prevRef.current = target;
      setDisplay(target);
      return;
    }

    const from = prevRef.current;
    if (from === target) {
      setDisplay(target);
      return;
    }

    let rafId = 0;
    const start = performance.now();
    const factor = 10 ** decimals;

    const tick = (now: number) => {
      const elapsed = now - start;
      const t = Math.min(1, elapsed / durationMs);
      // Cubic ease-out
      const eased = 1 - (1 - t) ** 3;
      const value = from + (target - from) * eased;
      setDisplay(Math.round(value * factor) / factor);
      if (t < 1) {
        rafId = requestAnimationFrame(tick);
      } else {
        prevRef.current = target;
        setDisplay(target);
      }
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [target, durationMs, decimals]);

  return display;
}
