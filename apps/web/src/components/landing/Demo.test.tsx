import { act, fireEvent, render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Demo } from "./Demo";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ to, children, ...rest }: { to: string; children: React.ReactNode }) => <a href={to} {...rest}>{children}</a>,
}));

type Observer = { callback: IntersectionObserverCallback; targets: Set<Element> };
let observers: Observer[] = [];
let reduced = false;

/** Scroll every watched element into view, as the IntersectionObserver would. */
function enterViewport() {
  act(() => {
    for (const o of observers) {
      for (const target of [...o.targets]) {
        const entry = { isIntersecting: true, target, boundingClientRect: { top: 100 } } as unknown as IntersectionObserverEntry;
        o.callback([entry], {} as IntersectionObserver);
      }
    }
  });
}

const advance = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });
const tryLink = () => screen.getByText("Prova con il tuo profilo").closest("a")!;
const hidden = (text: string) => Boolean(screen.getByText(text).closest("[inert]"));
const page = () => (
  <>
    <a href="#come-funziona">Come funziona</a>
    <a href="#demo">Guarda un esempio</a>
    <Demo />
  </>
);

beforeEach(() => {
  vi.useFakeTimers();
  observers = [];
  reduced = false;
  window.history.replaceState(null, "", "/");
  vi.stubGlobal("IntersectionObserver", class {
    o: Observer;
    constructor(callback: IntersectionObserverCallback) {
      this.o = { callback, targets: new Set() };
      observers.push(this.o);
    }
    observe(el: Element) { this.o.targets.add(el); }
    unobserve(el: Element) { this.o.targets.delete(el); }
    disconnect() { this.o.targets.clear(); }
    takeRecords() { return []; }
  });
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("reduce") ? reduced : false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
    addListener() {},
    removeListener() {},
  }));
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("SSR and no-JS render the complete story with a working link", () => {
  const html = renderToString(<Demo />);
  expect(html).toContain("Affidabilità e costi.");
  expect(html).toContain("Ecco la tua decisione.");
  expect(html).toContain('href="/app/start"');
  expect(html).not.toContain("inert");
});

test("«Guarda un esempio» waits for the viewport, then reveals each result in order", () => {
  render(page());
  fireEvent.click(screen.getByText("Guarda un esempio"));

  advance(10_000);
  expect(screen.queryByText("Affidabilità e costi.")).toBeNull();
  expect(hidden("Station wagon ibrida")).toBe(true);
  expect(hidden("Prova con il tuo profilo")).toBe(true);

  enterViewport();
  advance(2_000);
  expect(screen.getByText("Affidabilità e costi.")).toBeInTheDocument();
  advance(600); // first analysis step starts
  for (const result of [
    "Station wagon ibrida",
    "Perché te la consigliamo",
    "Affidabilità della scelta",
    "Compromessi",
    "Alternative valutate",
    "88",
  ]) {
    expect(hidden(result)).toBe(true);
    expect(hidden("Prova con il tuo profilo")).toBe(true);
    advance(600);
    expect(hidden(result)).toBe(false);
  }
  expect(tryLink().closest("[inert]")).toBeNull();
  expect(tryLink()).toHaveAttribute("href", "/app/start");
  expect(screen.getByText("Ecco la tua decisione.")).toBeInTheDocument();

  fireEvent.click(screen.getByText("Guarda un esempio"));
  expect(hidden("Prova con il tuo profilo")).toBe(true);
  enterViewport();
  advance(7_000);
  expect(hidden("Prova con il tuo profilo")).toBe(false);
});

test("arriving with #demo in the address plays the demo instead of skipping it", () => {
  window.history.replaceState(null, "", "/#demo");
  render(page());
  expect(hidden("Prova con il tuo profilo")).toBe(true);
  enterViewport();
  advance(7_000);
  expect(hidden("Prova con il tuo profilo")).toBe(false);
});

test("the other reveals of the destination section still show at once", () => {
  render(page());
  fireEvent.click(screen.getByText("Guarda un esempio"));
  const heading = screen.getByText("Esempio").closest(".dw-scroll-reveal")!;
  expect(heading).toHaveClass("is-in", "dw-reveal-instant");
  fireEvent.click(screen.getByText("Come funziona"));
  expect(hidden("Prova con il tuo profilo")).toBe(false);
});

test("an ordinary scroll arrival still plays the story", () => {
  render(page());
  expect(hidden("Prova con il tuo profilo")).toBe(true);
  enterViewport();
  advance(2_000);
  expect(hidden("Station wagon ibrida")).toBe(true);
  advance(5_000);
  expect(hidden("Prova con il tuo profilo")).toBe(false);
});

test("reduced motion shows the finished report even from the link", () => {
  reduced = true;
  render(page());
  fireEvent.click(screen.getByText("Guarda un esempio"));
  expect(screen.getByText("Ecco la tua decisione.")).toBeInTheDocument();
  expect(tryLink().closest("[inert]")).toBeNull();
});
