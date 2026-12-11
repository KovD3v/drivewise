import { expect, test } from "vitest";
import carDetail from "@/test/fixtures/car-detail.synthetic.json";
import type { VehicleDetail } from "@/api/drivewise";
import { fromApiVehicle } from "@/services/vehicleService";
import { fuelLabel, listPriceRows, NA } from "./vehicle-format";

test("fuel codes the catalogue sends read in Italian; an unknown value shows as sent", () => {
  expect(fuelLabel("hybrid_petrol")).toBe("Ibrido benzina");
  expect(fuelLabel("petrol_lpg")).toBe("GPL");
  expect(fuelLabel("hydrogen")).toBe("hydrogen");
  expect(fuelLabel(null)).toBe(NA);
});

test("shows cents only when a list price has them", () => {
  const price = fromApiVehicle(carDetail as VehicleDetail).list_price!;
  const shown = (price_eur: number) => listPriceRows({ ...price, price_eur })[0]!.value.replace(/\s/g, " ");
  expect(shown(12200.01)).toBe("12.200,01 €");
  expect(shown(12200.5)).toBe("12.200,50 €");
  expect(shown(30500)).toBe("30.500 €");
});
