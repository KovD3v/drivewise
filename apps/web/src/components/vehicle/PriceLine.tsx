import { priceText } from "@/lib/vehicle-format";
import type { Vehicle } from "@/services/vehicleService";

export function PriceLine({ vehicle, className = "mt-3 text-[0.95rem] text-muted-foreground" }: { vehicle: Vehicle; className?: string }) {
  const text = priceText(vehicle);
  return text ? <p className={className}>{text}</p> : null;
}
