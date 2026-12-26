import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { DemoNotice } from "./DemoNotice";

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

test("only the public build variable set to true shows the notice that the catalogue is invented", () => {
  vi.stubEnv("VITE_SYNTHETIC_DATA", "true");
  render(<DemoNotice />);
  expect(screen.getByRole("note")).toHaveTextContent(/inventati/);
  cleanup();

  vi.stubEnv("VITE_SYNTHETIC_DATA", "false");
  const { container } = render(<DemoNotice />);
  expect(container).toBeEmptyDOMElement();
});
