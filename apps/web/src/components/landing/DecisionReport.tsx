import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ArrowRight, Check, Minus } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { PastelCar } from "./PastelVehicles";
import { homeExample as showcase } from "@/lib/home-example";

const alternatives = [
  { rank: 2, name: "SUV compatto ibrido", score: 84, note: "più alto, bagagliaio più piccolo" },
  { rank: 3, name: "Monovolume", score: 81, note: "più spazio, costi d'uso più alti" },
];

/**
 * Which analysis step (1-based, see `analysis` in Demo.tsx) completes each part of the report.
 * The report is built in this order while the example conversation runs.
 */
export const REPORT_STEPS = {
  vehicle: 1, // Analizzo il tuo utilizzo
  strengths: 2, // Confronto i costi
  confidence: 3, // Verifico l'affidabilità
  tradeoffs: 4, // Valuto sicurezza e manutenzione
  alternatives: 5, // Confronto le alternative
  score: 6, // Calcolo il Decision Score
} as const;
export const REPORT_STEP_COUNT = 6;

/**
 * A part of the report: a soft placeholder until its analysis step completes, then the content fades in.
 * Hidden parts are inert, so their text and links stay out of focus and the accessibility tree.
 */
function Part({ on, children, className = "" }: { on: boolean; children: ReactNode; className?: string }) {
  return (
    <div className={`relative ${className}`} inert={!on}>
      <div
        className={`transition-[opacity,translate,filter] duration-500 ease-out ${
          on ? "translate-y-0 opacity-100 blur-0" : "translate-y-1.5 opacity-0 blur-[2px]"
        }`}
      >
        {children}
      </div>
      <div
        aria-hidden
        className={`pointer-events-none absolute inset-0 rounded-xl bg-muted transition-opacity duration-300 ${
          on ? "opacity-0" : "dw-pulse-soft opacity-70"
        }`}
      />
    </div>
  );
}

/** `stage` is the number of completed analysis steps; the default shows the finished report. */
export function DecisionReport({ stage = REPORT_STEP_COUNT }: { stage?: number }) {
  const on = (step: number) => stage >= step;
  return (
    <article className="relative overflow-hidden rounded-[2rem] border border-border/70 bg-card p-6 shadow-[var(--shadow-object)] sm:p-8">
      <div
        aria-hidden
        className="pointer-events-none absolute -top-24 -right-16 size-56 rounded-full bg-primary/12 blur-3xl"
      />

      <div className="relative grid items-center gap-6 sm:grid-cols-[minmax(0,1fr)_auto]">
        <Part on={on(REPORT_STEPS.vehicle)} className="min-w-0">
          <p className="text-xs tracking-[0.2em] text-muted-foreground uppercase">La tua decisione</p>
          <p className="font-heading mt-2 text-2xl font-semibold tracking-[-0.02em] sm:text-[1.75rem]">
            {showcase.name}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            {showcase.category} · circa {showcase.price.toLocaleString("it-IT")} €
          </p>
        </Part>
        <Part on={on(REPORT_STEPS.score)}>
          <div className="flex items-baseline gap-2 sm:flex-col sm:items-end sm:gap-0">
            <p
              className={`font-heading text-6xl leading-none font-extrabold tracking-[-0.05em] tabular-nums transition-transform duration-500 ${
                on(REPORT_STEPS.score) ? "scale-100" : "scale-125"
              }`}
            >
              {showcase.score}
            </p>
            <p className="text-[0.7rem] tracking-[0.18em] text-muted-foreground uppercase sm:mt-2">
              Decision Score
            </p>
          </div>
        </Part>
      </div>

      <Part on={on(REPORT_STEPS.vehicle)} className="mt-6">
        <div className="overflow-hidden rounded-2xl border border-border/70 bg-background">
          <div
            role="img"
            aria-label="Illustrazione della station wagon ibrida, vista laterale"
            className="flex aspect-[16/5] w-full items-center px-10"
          >
            <PastelCar />
          </div>
        </div>
      </Part>

      <Part on={on(REPORT_STEPS.confidence)} className="mt-5">
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">Affidabilità della scelta</span>
          <span className="font-semibold tabular-nums">{showcase.confidence}%</span>
        </div>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
          <div
            className="h-full rounded-full bg-primary transition-[width] delay-200 duration-700 ease-out"
            style={{ width: on(REPORT_STEPS.confidence) ? `${showcase.confidence}%` : "0%" }}
          />
        </div>
        <p className="mt-1.5 text-xs text-muted-foreground">Cresce con la completezza del tuo profilo.</p>
      </Part>

      <div className="relative mt-6 grid gap-6 border-t border-border/70 pt-6 sm:grid-cols-2">
        <Part on={on(REPORT_STEPS.strengths)}>
          <p className="text-sm font-semibold">Perché te la consigliamo</p>
          <ul className="mt-3 space-y-2">
            {showcase.strengths.map((s) => (
              <li key={s} className="flex gap-2.5 text-sm text-muted-foreground">
                <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                {s}
              </li>
            ))}
          </ul>
        </Part>
        <Part on={on(REPORT_STEPS.tradeoffs)}>
          <p className="text-sm font-semibold">Compromessi</p>
          <ul className="mt-3 space-y-2">
            {showcase.tradeoffs.map((s) => (
              <li key={s} className="flex gap-2.5 text-sm text-muted-foreground">
                <Minus className="mt-0.5 size-4 shrink-0 text-accent" />
                {s}
              </li>
            ))}
          </ul>
        </Part>
      </div>

      <div className="relative mt-6 border-t border-border/70 pt-6">
        <Part on={on(REPORT_STEPS.alternatives)}>
          <p className="text-sm font-semibold">Alternative valutate</p>
          <ul className="mt-3 space-y-2">
            {alternatives.map((a) => (
              <li key={a.rank} className="flex items-center gap-3 text-sm">
                <span className="w-6 shrink-0 text-muted-foreground tabular-nums">{a.rank}ª</span>
                <span className="min-w-0 flex-1">
                  <span className="font-medium">{a.name}</span>
                  <span className="text-muted-foreground"> · {a.note}</span>
                </span>
                <span className="shrink-0 rounded-full border border-border/70 bg-background px-2.5 py-0.5 text-xs font-semibold tabular-nums">
                  {a.score}
                </span>
              </li>
            ))}
          </ul>
        </Part>
      </div>

      <Part on={on(REPORT_STEPS.score)} className="mt-7">
        <Button
          asChild
          className="h-auto min-h-12 w-full gap-3 rounded-full px-6 py-3 text-[0.95rem] font-semibold"
        >
          <Link to="/app/start">
            Prova con il tuo profilo
            <ArrowRight className="size-4 shrink-0" aria-hidden />
          </Link>
        </Button>
      </Part>
    </article>
  );
}
