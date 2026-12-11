/**
 * Composizione dinamica delle sezioni del report per tipo veicolo.
 * Regola: solo dati restituiti dall'API, nessuna sezione se il dato è assente
 * (mai card vuote) e nessun indice o costo calcolato nel sito.
 */
import { decimal, declaredConsumption, factLabels, fuelLabel } from "@/lib/vehicle-format";
import type { Vehicle } from "@/services/vehicleService";

export type ReportSectionId =
  | "boot"
  | "seats"
  | "consumption"
  | "seat_height"
  | "wet_weight"
  | "fuel_tank"
  | "underseat";

export type ReportSection = {
  id: ReportSectionId;
  label: string;
  value: string;
  detail?: string | undefined;
  icon: string;
};

const withFuel = (v: Vehicle, text: string) => (v.powertrain.fuel ? `${fuelLabel(v.powertrain.fuel)} · ${text}` : text);

export function buildReportSections(v: Vehicle): ReportSection[] {
  const out: ReportSection[] = [];
  const num = (x: unknown): x is number => typeof x === "number";

  if (v.vehicle_type === "car") {
    const d = v.dimensions;
    if (num(d.boot_liters)) out.push({ id: "boot", label: factLabels.boot, value: `${d.boot_liters} litri`, icon: "boot" });
    if (num(v.seats)) out.push({ id: "seats", label: factLabels.seats, value: String(v.seats), icon: "family" });
  }

  const consumption = declaredConsumption(v);
  if (consumption)
    out.push({
      id: "consumption",
      label: factLabels.consumption,
      value: consumption.value,
      detail: withFuel(v, consumption.basis),
      icon: "cost",
    });

  const t = v.two_wheel;
  if (v.vehicle_type !== "car" && t) {
    if (num(t.seat_height_mm))
      out.push({ id: "seat_height", label: factLabels.seat_height, value: `${t.seat_height_mm} mm`, icon: "seat" });
    if (num(t.wet_weight_kg))
      out.push({ id: "wet_weight", label: factLabels.wet_weight, value: `${t.wet_weight_kg} kg`, icon: "weight" });
    if (num(t.underseat_storage_liters))
      out.push({ id: "underseat", label: factLabels.underseat, value: `${t.underseat_storage_liters} litri`, icon: "underseat" });
    if (num(t.fuel_tank_capacity_liters))
      out.push({ id: "fuel_tank", label: factLabels.fuel_tank, value: `${decimal(t.fuel_tank_capacity_liters)} litri`, icon: "tank" });
  }

  return out;
}
