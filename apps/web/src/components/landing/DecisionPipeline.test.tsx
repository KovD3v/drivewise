import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DecisionPipeline } from "./DecisionPipeline";

beforeEach(() => {
  vi.stubGlobal("IntersectionObserver", class {
    observe() {}
    disconnect() {}
  });
});

afterEach(() => vi.unstubAllGlobals());

test("the hero labels sample data and only shows a Decision Score for cars", () => {
  render(<DecisionPipeline />);
  const graphic = screen.getByRole("img", { name: /esempio/i });
  expect(graphic).toHaveAccessibleName(/moto e scooter.*catalogo/i);
  expect(within(graphic).getByText("Dati di esempio")).toBeVisible();
  expect(graphic).not.toHaveTextContent(/120\+? parametri/i);
  expect(within(graphic).getAllByText("Decision Score")).toHaveLength(1);
  expect(within(graphic).getAllByText("Scheda catalogo")).toHaveLength(2);
});
