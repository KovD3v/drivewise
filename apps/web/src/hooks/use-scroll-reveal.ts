import { useEffect, useRef, useState } from "react";
import { REVEAL_DURATION_MS, REVEAL_OBSERVER_OPTIONS, revealImmediately } from "@/lib/reveal-policy";

/** Visible SSR baseline; only unseen, below-fold elements are armed after mount. */
export function useScrollReveal<T extends HTMLElement>({ playOnTarget = false } = {}) {
  const ref = useRef<T>(null);
  const [reveal, setReveal] = useState<"ssr" | "waiting" | "animate" | "instant">("ssr");
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    document.documentElement.classList.add("js-reveal");
    el.style.setProperty("--dw-reveal-duration", `${REVEAL_DURATION_MS}ms`);
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    let finished = false;
    const isDestination = (hash: string) => {
      if (!hash) return false;
      let id: string;
      try { id = decodeURIComponent(hash.slice(1)); } catch { return false; }
      const target = document.getElementById(id);
      const section = target?.closest("section") ?? target;
      return Boolean(section && (section.contains(el) || el.contains(section)));
    };
    const show = (immediate: boolean) => {
      if (finished && !immediate) return;
      finished = true;
      el.classList.toggle("dw-reveal-instant", immediate);
      el.classList.remove("dw-reveal-pending");
      el.classList.add("is-in");
      setReveal(immediate ? "instant" : "animate");
      observer.disconnect();
    };
    const observer = new IntersectionObserver(([entry]) => {
      if (entry?.isIntersecting) show(entry.boundingClientRect.top < 0);
    }, REVEAL_OBSERVER_OPTIONS);
    const checkAbove = () => {
      if (!finished && el.getBoundingClientRect().top < 0) show(true);
    };
    const waitForEntry = () => {
      finished = false;
      el.classList.remove("dw-reveal-instant", "is-in");
      el.classList.add("dw-reveal-pending");
      observer.observe(el);
      setReveal("waiting");
    };
    // Only the directly linked demo replays. A link to its parent section still reveals it immediately.
    const playTarget = (hash: string) => playOnTarget && !mq.matches && hash === `#${el.id}`;
    const onDestination = (hash: string) => {
      if (playTarget(hash)) waitForEntry();
      else if (isDestination(hash)) show(true);
    };
    const onHash = () => onDestination(window.location.hash);
    const onClick = (event: MouseEvent) => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const anchor = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!anchor) return;
      const url = new URL(anchor.getAttribute("href") ?? "", window.location.href);
      if (url.origin === window.location.origin && url.pathname === window.location.pathname) onDestination(url.hash);
    };
    const onPreference = () => { if (mq.matches) show(true); };
    const top = el.getBoundingClientRect().top;
    const hash = window.location.hash;
    if (revealImmediately(top, isDestination(hash) && !playTarget(hash), mq.matches)) show(true);
    else waitForEntry();
    document.addEventListener("click", onClick, true);
    window.addEventListener("hashchange", onHash);
    window.addEventListener("scroll", checkAbove, { passive: true });
    mq.addEventListener("change", onPreference);
    return () => {
      observer.disconnect();
      document.removeEventListener("click", onClick, true);
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("scroll", checkAbove);
      mq.removeEventListener("change", onPreference);
    };
  }, [playOnTarget]);
  return { ref, reveal };
}
