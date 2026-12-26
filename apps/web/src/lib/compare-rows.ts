/** Rows for the side-by-side comparison: the same labels for both vehicles, NA when the catalogue has no value. */
import { decimal, declaredConsumption, factLabels, fuelLabel, mm2cm, NA } from "@/lib/vehicle-format";
import type { Vehicle } from "@/services/vehicleService";

const maybe = (value: number | null | undefined, unit: string) => (typeof value === "number" ? `${decimal(value)} ${unit}` : NA);

function consumptionText(v: Vehicle): string {
  const c = declaredConsumption(v);
  return c ? `${c.value} (${c.basis})` : NA;
}

export function compareRows(v: Vehicle): { label: string; value: string }[] {
  const rows = [
    { label: factLabels.fuel, value: fuelLabel(v.powertrain.fuel) },
    { label: factLabels.consumption, value: consumptionText(v) },
  ];
  if (v.vehicle_type === "car")
    return [
      ...rows,
      { label: factLabels.seats, value: v.seats ? String(v.seats) : NA },
      { label: factLabels.boot, value: maybe(v.dimensions.boot_liters, "l") },
      { label: factLabels.length, value: mm2cm(v.dimensions.length_mm) ?? NA },
      { label: factLabels.height, value: mm2cm(v.dimensions.height_mm) ?? NA },
    ];
  const t = v.two_wheel;
  return [
    ...rows,
    { label: factLabels.seat_height, value: maybe(t?.seat_height_mm, "mm") },
    { label: factLabels.wet_weight, value: maybe(t?.wet_weight_kg, "kg") },
    { label: factLabels.fuel_tank, value: maybe(t?.fuel_tank_capacity_liters, "l") },
    { label: factLabels.underseat, value: maybe(t?.underseat_storage_liters, "l") },
  ];
}
