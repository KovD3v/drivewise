/** Profilo decisionale dell'utente: unica struttura condivisa da wizard, report e scheda veicolo. */
import type { BodyStyle, PrimaryUse, Priority, VehicleType } from "@/api/drivewise";

export type DecisionProfile = {
  vehicleType: VehicleType;
  decisionId?: string;
  category?: BodyStyle | undefined;
  budgetMax?: number | undefined;
  priorities?: Priority[] | undefined;
  usage?: PrimaryUse[] | undefined;
};

export const priorityLabels: Record<Priority, string> = {
  price: "Prezzo",
  budget: "Budget",
  efficiency_range: "Autonomia",
  space: "Spazio",
  running_cost: "Costo di gestione",
  family: "Famiglia",
  reliability: "Affidabilità",
  safety: "Sicurezza",
  comfort: "Comfort",
  performance: "Prestazioni",
  technology: "Tecnologia",
  powertrain_fit: "Adattamento dell'alimentazione",
};

export const primaryUseLabels: Record<PrimaryUse, string> = {
  city: "Città",
  highway: "Autostrada ed extraurbano",
  family: "Famiglia",
  work: "Lavoro",
  new_driver: "Neopatentato",
};

export type MissingItem = { id: string; label: string };
