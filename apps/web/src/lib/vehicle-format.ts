import type { FuelType, VehicleType } from "@/api/drivewise";
import type { Vehicle } from "@/services/vehicleService";

export const NA = "Informazione non disponibile";

export const euro = (n: number) => `€ ${Math.round(n).toLocaleString("it-IT")}`;

export const mm2cm = (mm?: number | null) => (typeof mm === "number" ? `${Math.round(mm / 10)} cm` : null);

export const vehicleName = (v: Vehicle) => `${v.brand} ${v.model}`;

export const vehicleTypeLabels: Record<VehicleType, string> = {
  car: "Auto",
  motorcycle: "Moto",
  scooter: "Scooter",
};

const fuelLabels: Record<FuelType, string> = {
  diesel: "Diesel",
  electric: "Elettrico",
  full_hybrid_petrol: "Full hybrid benzina",
  hybrid_petrol: "Ibrido benzina",
  mild_hybrid_petrol: "Mild hybrid benzina",
  petrol: "Benzina",
  petrol_lpg: "GPL",
  plug_in_hybrid_petrol: "Plug-in hybrid benzina",
};

/** The catalogue types `fuel_type` as a plain string, so an unknown value shows as sent. */
export const fuelLabel = (f?: string | null): string => (f ? (fuelLabels[f as FuelType] ?? f) : NA);

