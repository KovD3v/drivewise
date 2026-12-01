import type { ReactNode } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { EASE, viewportOnce } from "@/lib/motion";
import { cn } from "@/lib/utils";

export function VSection({
  id,
  title,
  intro,
  children,
  className,
}: {
  id?: string;
  title: string;
  intro?: string;
  children: ReactNode;
  className?: string;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.section
      id={id}
      initial={reduce ? { opacity: 1 } : { opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={viewportOnce}
      transition={{ duration: 0.6, ease: EASE }}
      className={cn("scroll-mt-24", className)}
    >
      <h2 className="font-heading text-[1.35rem] font-bold tracking-[-0.02em] sm:text-[1.6rem]">
        {title}
      </h2>
      {intro && <p className="mt-2 max-w-2xl text-[0.9rem] text-muted-foreground">{intro}</p>}
      <div className="mt-6">{children}</div>
    </motion.section>
  );
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        "rounded-3xl border border-border/70 bg-card p-6 shadow-[var(--shadow-soft)]",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function KeyValue({ rows, columns = 2 }: { rows: { label: string; value: string }[]; columns?: 1 | 2 }) {
  return (
    <dl className={cn("grid gap-x-8 gap-y-4", columns === 2 && "sm:grid-cols-2")}>
      {rows.map((r) => (
        <div key={r.label} className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-3">
          <dt className="text-[0.85rem] text-muted-foreground">{r.label}</dt>
          <dd className="text-right text-[0.9rem] font-medium text-foreground">{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}
