import { useEffect, useState, type ComponentPropsWithoutRef, type MouseEvent } from "react";
import { Link, useRouter, useRouterState, type LinkProps } from "@tanstack/react-router";
import { useReducedMotion } from "framer-motion";
import { Loader2 } from "lucide-react";
import { entersApp, startAppTransition, type TransitionSteps } from "./app-transition";

type Props = Omit<ComponentPropsWithoutRef<"a">, "href"> & {
  to: NonNullable<LinkProps["to"]>;
  params?: Record<string, string>;
  steps?: TransitionSteps;
  /** Runs on a plain left click, after `onClick`, when the link is about to navigate. */
  onNavigate?: () => void;
  /** Shows a spinner while a slow navigation started by this link is still loading. */
  showPending?: boolean;
};

/**
 * Link verso una route dell'app: precarica la route al mount, mostra l'overlay
 * di transizione e, se richiesto, uno spinner mentre la navigazione è lenta.
 *
 * REGOLA ARCHITETTURALE — la navigazione non viene MAI intercettata:
 * l'overlay è puramente decorativo e parte in parallelo, mentre <Link>
 * esegue la navigazione al primo click. Nessun preventDefault, nessun
 * setTimeout, nessun flag "pronto a navigare".
 */
export function AppTransitionLink({
  to,
  params,
  steps = "enterApp",
  onNavigate,
  showPending = false,
  onClick,
  children,
  ...anchor
}: Props) {
  const router = useRouter();
  const reduce = useReducedMotion();
  const [pending, setPending] = useState(false);
  const isLoading = useRouterState({ select: (s) => s.isLoading || s.status === "pending" });

  useEffect(() => {
    // Preloading is best-effort: a failed preload leaves the click to load and report the route.
    void router.preloadRoute({ to, ...(params ? { params } : {}) } as never).catch(() => {});
  }, [router, to, params]);

  useEffect(() => {
    if (!pending || isLoading) return;
    const t = window.setTimeout(() => setPending(false), 800);
    return () => window.clearTimeout(t);
  }, [pending, isLoading]);

  const handleClick = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e);
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    onNavigate?.();
    if (reduce || !entersApp(String(to))) return;
    setPending(true);
    startAppTransition({ x: e.clientX, y: e.clientY }, steps);
  };

  return (
    <Link
      to={to}
      {...(params ? ({ params } as never) : {})}
      preload="intent"
      {...anchor}
      onClick={handleClick}
    >
      {showPending && pending && isLoading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </Link>
  );
}
