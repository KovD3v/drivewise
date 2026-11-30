import { BadgeEuro, Ruler, Sparkles, type LucideIcon } from "lucide-react";

export type Tint = "primary" | "accent";

export type StepThemeId = "facts" | "garage" | "budget";

export type StepTheme = {
  eyebrow: string;
  icon: LucideIcon;
  tint: Tint;
  /** Motivo grafico di sfondo, discreto. */
  motif: "grid" | "rings" | "bars";
  hint: string;
};

export const stepThemes: Record<StepThemeId, StepTheme> = {
  facts: {
    eyebrow: "Comprensione",
    icon: Sparkles,
    tint: "accent",
    motif: "rings",
    hint: "Le tue risposte",
  },
  garage: {
    eyebrow: "Vincoli fisici",
    icon: Ruler,
    tint: "primary",
    motif: "grid",
    hint: "Serve per verificare le misure",
  },
  budget: {
    eyebrow: "Sostenibilità economica",
    icon: BadgeEuro,
    tint: "accent",
    motif: "bars",
    hint: "Costo d'acquisto e di possesso",
  },
};

export const tintClasses: Record<Tint, { ring: string; soft: string; text: string; dot: string }> = {
  primary: {
    ring: "border-primary/30",
    soft: "bg-primary/10",
    text: "text-foreground",
    dot: "bg-primary",
  },
  accent: {
    ring: "border-accent/25",
    soft: "bg-accent/10",
    text: "text-foreground",
    dot: "bg-accent",
  },
};

/** Frasi di progressione: cambiano in base al completamento del profilo. */
export function progressNarrative(completion: number, remainingCount = 1): string {
  if (remainingCount === 0) return "Profilo decisionale completo: procedo con l'analisi.";
  completion = Math.min(99, completion);
  if (completion < 25) return "Sto leggendo la tua richiesta e isolo i parametri utili…";
  if (completion < 50) return "Stiamo comprendendo il tuo stile di utilizzo…";
  if (completion < 70) return "Sto pesando le tue priorità sul Decision Score…";
  if (completion < 90) return "Abbiamo quasi completato il tuo profilo decisionale…";
  if (completion < 100) return "Le ultime informazioni ci permettono di individuare il veicolo ideale.";
  return "Profilo decisionale completo: procedo con l'analisi.";
}
