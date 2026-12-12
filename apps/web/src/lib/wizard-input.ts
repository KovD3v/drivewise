import type { VehicleType } from "@/api/drivewise";

/** Infer only explicit information; ambiguous requests keep the type question. */
export function vehicleTypeFromText(text: string): VehicleType | null {
  const types: VehicleType[] = [];
  if (/\b(auto|automobile|vettura|suv|station wagon|monovolume)\b/i.test(text)) types.push("car");
  if (/\b(moto|motocicletta)\b/i.test(text)) types.push("motorcycle");
  if (/\bscooter\b/i.test(text)) types.push("scooter");
  return types.length === 1 ? types[0] ?? null : null;
}
