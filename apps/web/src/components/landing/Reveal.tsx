import type { ReactNode } from "react";
import { useScrollReveal } from "@/hooks/use-scroll-reveal";

export function Reveal({ children, className = "" }: { children: ReactNode; className?: string }) {
  const { ref } = useScrollReveal<HTMLDivElement>();
  return <div ref={ref} className={`dw-scroll-reveal ${className}`}>{children}</div>;
}
export function RevealItem({ children, className = "", as: Comp = "div" }: {
  children: ReactNode; className?: string; as?: "div" | "li" | "span" | "p";
}) {
  const { ref } = useScrollReveal<HTMLElement>();
  return <Comp ref={(el: HTMLElement | null) => { ref.current = el; }} className={`dw-scroll-reveal ${className}`}>{children}</Comp>;
}
