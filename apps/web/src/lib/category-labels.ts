import type { BodyStyle } from "@/api/drivewise";

const bodyStyleLabels: Record<BodyStyle, string> = {
  city_car: "Auto da città", small_hatchback: "Utilitaria", hatchback: "Berlina compatta",
  sedan: "Berlina", wagon: "Familiare", mpv: "Monovolume", suv: "SUV", crossover: "Crossover", van: "Furgone",
};

// The catalogue's body_style is a plain string: motorcycles and scooters carry these values outside the car enum.
const labels: Record<string, string> = {
  ...bodyStyleLabels,
  naked: "Naked", touring: "Turismo", scooter: "Scooter",
};

/** Translate presentation only: canonical dataset category values stay untouched. */
export function categoryLabel(value: string): string {
  return labels[value] ?? value;
}

export function categoryText(value: string): string {
  return Object.keys(labels).sort((a, b) => b.length - a.length)
    .reduce((text, key) => text.replaceAll(key, categoryLabel(key)), value);
}