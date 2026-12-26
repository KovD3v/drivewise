import { useEffect, type RefObject } from "react";

/** Calls `update` now and at most once per animation frame on scroll and resize; returns the cleanup. */
export function onScrollFrame(update: () => void) {
  let raf = 0;
  const frame = () => {
    raf = 0;
    update();
  };
  const onScroll = () => {
    if (!raf) raf = requestAnimationFrame(frame);
  };
  update();
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  return () => {
    cancelAnimationFrame(raf);
    window.removeEventListener("scroll", onScroll);
    window.removeEventListener("resize", onScroll);
  };
}

/**
 * Scrive su `el.style` la variabile CSS `--sp` (0 → 1) in base a quanto l'elemento è entrato nello schermo.
 * - `start`: frazione dell'altezza della finestra in cui inizia (1 = bordo inferiore).
 * - `end`:   frazione in cui arriva a 1 (es. 0.45 = quando il bordo superiore è al 45% dello schermo).
 * Con "riduci movimento" resta a 1.
 */
export function useScrollProgress(ref: RefObject<HTMLElement | null>, start = 1, end = 0.45) {
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => {
      if (reduce.matches) {
        el.style.setProperty("--sp", "1");
        return;
      }
      const vh = window.innerHeight;
      const top = el.getBoundingClientRect().top;
      const p = (vh * start - top) / (vh * (start - end));
      el.style.setProperty("--sp", Math.min(1, Math.max(0, p)).toFixed(4));
    };
    const stop = onScrollFrame(update);
    reduce.addEventListener("change", update);
    return () => {
      stop();
      reduce.removeEventListener("change", update);
    };
  }, [ref, start, end]);
}
