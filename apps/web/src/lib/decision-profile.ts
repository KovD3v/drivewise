/** Profilo decisionale dell'utente: unica struttura condivisa da wizard, report e scheda veicolo. */
import type { VehicleTypeKey } from "@/services/vehicleService";

export type DecisionProfile = {
  vehicleType: VehicleTypeKey;
  decisionId?: string;
  category?: string | undefined;
  budgetMax?: number | undefined;
  /** Chiavi di vehicle_dna + "theft_risk". */
  priorities?: string[] | undefined;
  usage?: string[] | undefined;
};

export const vehicleTypeLabels: Record<VehicleTypeKey, string> = {
  car: "Auto",
  motorcycle: "Moto",
  scooter: "Scooter",
};

export const dnaLabels: Record<string, string> = {
  reliability: "Affidabilità",
  comfort: "Comfort",
  technology: "Tecnologia",
  city: "Città",
  travel: "Viaggi",
  running_cost: "Costo di gestione",
  price: "Prezzo",
  space: "Spazio",
  efficiency_range: "Autonomia",
  safety: "Sicurezza",
  family: "Famiglia",
  sport: "Sportività",
  theft_risk: "Rischio furto",
};

export const usageLabels: Record<string, string> = {
  city: "Città",
  commute: "Casa-lavoro",
  travel: "Viaggi lunghi",
  touring: "Turismo",
  ring_road: "Tangenziale / extraurbano",
  family: "Famiglia",
};

export type MissingItem = { id: string; label: string };
