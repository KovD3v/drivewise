import { expect, test } from "vitest";
import { fuelLabel, NA } from "./vehicle-format";

test("fuel codes the catalogue sends read in Italian; an unknown value shows as sent", () => {
  expect(fuelLabel("hybrid_petrol")).toBe("Ibrido benzina");
  expect(fuelLabel("petrol_lpg")).toBe("GPL");
  expect(fuelLabel("hydrogen")).toBe("hydrogen");
  expect(fuelLabel(null)).toBe(NA);
});
