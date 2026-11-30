import { useEffect, useRef, useState } from "react";
import { motion, useInView, useReducedMotion } from "framer-motion";
import { useCountUp } from "@/lib/use-count-up";
import { cn } from "@/lib/utils";
import { Card } from "@/components/vehicle/primitives";
import { mm2cm, vehicleName } from "@/lib/vehicle-format";
import type { Vehicle } from "@/services/vehicleService";
import type { GarageCompatibility } from "@/api/drivewise";

type Tone = "green" | "yellow" | "red";

const toneText: Record<Tone, string> = {
  green: "text-primary",
  yellow: "text-accent",
  red: "text-destructive",
};
const toneBorder: Record<Tone, string> = {
  green: "border-primary/40",
  yellow: "border-accent/40",
  red: "border-destructive/40",
};
const toneBg: Record<Tone, string> = {
  green: "bg-primary",
  yellow: "bg-accent",
  red: "bg-destructive",
};
const cm = (mm: number) => `${Math.round(mm / 10)} cm`;

function PreviewBadge() {
  const reduce = useReducedMotion();
  return (
    <span className="relative inline-flex items-center overflow-hidden rounded-full border border-border/70 bg-background px-2.5 py-1 text-[0.65rem] font-medium tracking-[0.14em] text-muted-foreground uppercase shadow-[0_0_0_1px_color-mix(in_oklab,var(--primary)_10%,transparent)]">
      Preview MVP
      {!reduce && (
        <motion.span
          aria-hidden
          className="pointer-events-none absolute inset-y-0 w-1/3 bg-linear-to-r from-transparent via-primary/25 to-transparent"
          initial={{ x: "-140%" }}
          animate={{ x: "340%" }}
          transition={{ duration: 1.6, repeat: Infinity, repeatDelay: 3.4, ease: "easeInOut" }}
        />
      )}
    </span>
  );
}

/** Numero che conta da 0 al valore, quando entra in viewport. */
function CountNumber({ value, delay = 0 }: { value: number; delay?: number }) {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const [start, setStart] = useState(false);
  useEffect(() => {
    if (!inView || start) return;
    const t = window.setTimeout(() => setStart(true), delay);
    return () => window.clearTimeout(t);
  }, [inView, start, delay]);
  const n = useCountUp(reduce || start ? value : 0, 900, Boolean(reduce));
  return (
    <span ref={ref} className="tabular-nums">
      {n}
    </span>
  );
}

/** Anima ogni numero contenuto in una stringa tipo "240 x 200 cm". */
function AnimatedMeasure({ value, delay = 0 }: { value: string; delay?: number }) {
  const parts = value.split(/(\d+)/);
  return (
    <>
      {parts.map((part, i) =>
        /^\d+$/.test(part) ? (
          <CountNumber key={i} value={Number(part)} delay={delay} />
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}

function DimRow({ label: l, value, delay = 0 }: { label: string; value: string; delay?: number }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border/60 py-2.5 last:border-0">
      <span className="text-[0.85rem] text-muted-foreground">{l}</span>
      <span className="text-[0.9rem] font-medium tabular-nums text-foreground">
        <AnimatedMeasure value={value} delay={delay} />
      </span>
    </div>
  );
}

const evaluationLabel: Record<GarageCompatibility["status"], string> = {
  comfortable: "Entra comodamente",
  tight: "Entra ma con poco margine",
  incompatible: "Non entra nel tuo garage",
  insufficient_data: "Misure insufficienti per la verifica",
};
const evaluationTone: Record<GarageCompatibility["status"], Tone | null> = {
  comfortable: "green",
  tight: "yellow",
  incompatible: "red",
  insufficient_data: null,
};
const marginLabels: [keyof NonNullable<GarageCompatibility["margins"]>, string][] = [
  ["lengthMm", "Lunghezza"],
  ["widthMm", "Larghezza"],
  ["heightMm", "Altezza"],
  ["doorWidthMm", "Larghezza della porta"],
  ["doorHeightMm", "Altezza della porta"],
];
const missingLabels: Record<string, string> = {
  "garage.useful_length_mm": "lunghezza utile del garage",
  "garage.useful_width_mm": "larghezza utile del garage",
  "garage.useful_height_mm": "altezza utile del garage",
  "garage.door_width_mm": "larghezza della porta del garage",
  "garage.door_height_mm": "altezza della porta del garage",
  "vehicle.length_mm": "lunghezza del veicolo",
  "vehicle.body_width_mm": "larghezza del veicolo",
  "vehicle.height_mm": "altezza del veicolo",
  "vehicle.entry_width_mm": "larghezza d'ingresso del veicolo",
};
const signedMargin = (mm: number) => (mm < 0 ? `mancano ${cm(-mm)}` : `${cm(mm)} di margine`);

/** The Guided Decision API's own garage check for this version: verdict, margins and missing measures, never recomputed here. */
function GarageEvaluation({ vehicle, evaluation }: { vehicle: Vehicle; evaluation: GarageCompatibility }) {
  const tone = evaluationTone[evaluation.status];
  const margins = marginLabels.flatMap(([key, l]) => {
    const value = evaluation.margins?.[key];
    return typeof value === "number" ? [{ key, label: l, value }] : [];
  });
  const missing = [...new Set(evaluation.missingData.map((key) => missingLabels[key] ?? key))];
  return (
    <Card className={cn(tone && toneBorder[tone])}>
      <div className="flex items-center gap-2">
        <span className={cn("size-2.5 rounded-full", tone ? toneBg[tone] : "bg-muted-foreground")} aria-hidden />
        <span className="text-[0.72rem] tracking-[0.14em] text-muted-foreground uppercase">
          Verifica sul tuo garage
        </span>
      </div>
      <p className={cn("font-heading mt-4 text-[1.2rem] font-semibold tracking-[-0.02em]", tone && toneText[tone])}>
        {evaluationLabel[evaluation.status]}
      </p>
      <p className="mt-2 max-w-2xl text-[0.95rem] leading-relaxed text-foreground/85">
        {vehicleName(vehicle)}: {evaluation.message}
      </p>
      {margins.length > 0 && (
        <dl className="mt-6">
          {margins.map((m) => (
            <div key={m.key} className="flex items-baseline justify-between gap-4 border-b border-border/60 py-2.5 last:border-0">
              <dt className="text-[0.85rem] text-muted-foreground">{m.label}</dt>
              <dd className={cn("text-[0.9rem] font-medium tabular-nums", m.value < 0 ? "text-destructive" : "text-foreground")}>
                {signedMargin(m.value)}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {missing.length > 0 && (
        <p className="mt-5 text-[0.85rem] text-muted-foreground">
          Mancano: {missing.join(", ")}.
        </p>
      )}
    </Card>
  );
}

export function GarageFit({
  vehicle,
  evaluation,
}: {
  vehicle: Vehicle;
  /** The Guided Decision API's check for this vehicle version. */
  evaluation?: GarageCompatibility | undefined;
}) {
  if (evaluation) return <GarageEvaluation vehicle={vehicle} evaluation={evaluation} />;
  const d = vehicle.dimensions ?? {};
  const vehicleRows = [
    d.length_mm ? { label: "Lunghezza", value: mm2cm(d.length_mm)! } : null,
    d.height_mm ? { label: "Altezza", value: mm2cm(d.height_mm)! } : null,
  ].filter((r): r is { label: string; value: string } => Boolean(r));
  return (
    <Card>
      <div className="flex items-start justify-between gap-4">
        <p className="max-w-md text-[0.9rem] text-muted-foreground">
          Indica le dimensioni del tuo garage nella Scelta Guidata per vedere la compatibilità.
        </p>
        <PreviewBadge />
      </div>
      <div className="mt-6">
        {vehicleRows.map((r) => (
          <DimRow key={r.label} label={r.label} value={r.value} />
        ))}
      </div>
    </Card>
  );
}
