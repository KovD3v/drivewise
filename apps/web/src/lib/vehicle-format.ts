import type { FuelType, ListPrice, ScalarBasis, VehicleType } from "@/api/drivewise";
import type { Vehicle } from "@/services/vehicleService";

export const NA = "Informazione non disponibile";

export const euro = (n: number) => `€ ${Math.round(n).toLocaleString("it-IT")}`;

export const mm2cm = (mm?: number | null) => (typeof mm === "number" ? `${Math.round(mm / 10)} cm` : null);

export const decimal = (n: number) => n.toLocaleString("it-IT", { maximumFractionDigits: 1 });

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

/** Labels of the catalogue facts the compare table, the report sections and the vehicle page show. */
export const factLabels = {
  fuel: "Alimentazione",
  consumption: "Consumo dichiarato",
  seats: "Posti",
  boot: "Bagagliaio",
  length: "Lunghezza",
  height: "Altezza",
  seat_height: "Altezza sella",
  wet_weight: "Peso in ordine di marcia",
  fuel_tank: "Serbatoio",
  underseat: "Sottosella",
};

const UPPER_VALUE_NOTE = "valore più alto dichiarato";

function basisLabel(basis: ScalarBasis) {
  if (basis === "exact") return "valore dichiarato dalla fonte";
  if (basis === "interval_upper") return `${UPPER_VALUE_NOTE}: la fonte indica un intervallo`;
  return "base del valore non indicata";
}

/** The declared consumption and how the catalogue obtained it; null when the catalogue has none. */
export function declaredConsumption(v: Vehicle): { value: string; basis: string } | null {
  const c = v.consumption;
  if (typeof c.liquid_l_100km === "number") return { value: `${decimal(c.liquid_l_100km)} l/100 km`, basis: basisLabel(c.liquid_basis) };
  if (typeof c.energy_kwh_100km === "number") return { value: `${decimal(c.energy_kwh_100km)} kWh/100 km`, basis: basisLabel(c.energy_basis) };
  return null;
}

// A price taken from a public price list instead of a seller's offer (ADR-013).

const wholeEurFormatter = new Intl.NumberFormat("it-IT", { currency: "EUR", maximumFractionDigits: 0, style: "currency" });
const centsEurFormatter = new Intl.NumberFormat("it-IT", { currency: "EUR", minimumFractionDigits: 2, style: "currency" });

/** "12.200 €" for a whole amount, "12.200,01 €" when the price list has cents. */
function formatListEur(value: number) {
  return (Number.isInteger(value) ? wholeEurFormatter : centsEurFormatter).format(value);
}

const dateFormatter = new Intl.DateTimeFormat("it-IT", { day: "2-digit", month: "short", timeZone: "UTC", year: "numeric" });

function formatListDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}

/** The plain notes a list price needs: never an offer, and how it was obtained. */
export function listPriceNotes(price: ListPrice): string[] {
  const notes = ["È il prezzo del listino ufficiale, non un'offerta di un venditore."];
  if (price.derivation === "computed_from_excl_vat") {
    notes.push(
      price.vat_rate_percent != null
        ? `Il listino indica il prezzo senza IVA: abbiamo aggiunto l'IVA al ${price.vat_rate_percent}%.`
        : "Il listino indica il prezzo senza IVA: abbiamo aggiunto l'IVA.",
    );
  }
  if (price.derivation === "computed_from_turnkey") {
    notes.push(
      `Il listino indica il prezzo chiavi in mano (${formatListEur(price.printed_amount_eur)}): abbiamo tolto i costi di messa su strada.`,
    );
  }
  if (price.substitute_note) {
    notes.push("Questa versione non è più in listino. Il prezzo è quello della versione attuale più simile.");
  }
  return notes;
}

export function listPriceRows(price: ListPrice) {
  return [
    { label: "Prezzo di listino", value: formatListEur(price.price_eur) },
    { label: "Versione in listino", value: price.trim_label },
    { label: "Listino valido dal", value: formatListDate(price.price_list_valid_from) },
  ];
}

/** A list price is labelled as such; a base price without a list stays an indication. */
export function priceText(vehicle: Vehicle): string | null {
  const price = vehicle.list_price;
  if (price)
    return `Prezzo di listino ${formatListEur(price.price_eur)} · listino valido dal ${formatListDate(price.price_list_valid_from)}`;
  if (vehicle.pricing.new_price_estimate) return `Prezzo indicativo del nuovo ${euro(vehicle.pricing.new_price_estimate)}`;
  return null;
}
