import { useEffect, useRef, type RefObject } from "react";

/**
 * Pauses the CSS animations inside `ref` while it is off-screen: toggles `.dw-offscreen`, which
 * styles.css pauses together with MotionPause's `.dw-user-paused`. Visible means at least
 * `minRatio` of the element shows. Returns the live visibility for JavaScript clocks.
 */
export function usePauseOffscreen(
  ref: RefObject<HTMLElement | null>,
  { minRatio = 0, onChange }: { minRatio?: number; onChange?: (visible: boolean) => void } = {},
) {
  const visible = useRef(false);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e) return;
        visible.current = e.isIntersecting && e.intersectionRatio >= minRatio;
        el.classList.toggle("dw-offscreen", !visible.current);
        onChangeRef.current?.(visible.current);
      },
      { threshold: minRatio },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [ref, minRatio]);
  return visible;
}
