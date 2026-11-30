import { useEffect, useRef, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { track } from "@/lib/analytics";
import { saveInitialQuery } from "@/lib/initial-query";
import { DecisionBarShell } from "@/components/decision-bar/DecisionBarShell";
import { HOME_SECTION } from "@/components/site/home-sections";

const suggestions = [
  "Cerco un SUV per la famiglia",
  "Vorrei una moto per iniziare",
  "Cerco un'auto affidabile sotto i 30.000 €",
  "Quanto costa davvero mantenere un'auto elettrica?",
];

export function DecisionBar() {
  const [value, setValue] = useState("");
  const [handoff, setHandoff] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  const timers = useRef<number[]>([]);
  const navigate = useNavigate();

  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  const runSubmit = () => {
    if (handoff) return;
    const text = value.trim();
    if (text) {
      saveInitialQuery(text);
      track("landing_decision_bar_submit", { length: text.length });
    } else {
      track("landing_start_cta_click", { source: "decision_bar_empty" });
    }
    // Handoff: la barra resta identica, riceve solo un focus leggerissimo.
    setHandoff(true);
    // La navigazione parte subito: nessun handler può "mangiare" il primo click.
    void navigate({ to: "/app/start", search: text ? { q: text } : {} });
  };

  const pickSuggestion = (s: string) => {
    setValue(s);
    setFlash(s);
    timers.current.push(window.setTimeout(() => setFlash(null), 500));
  };

  return (
    <DecisionBarShell
      size="lg"
      id={HOME_SECTION.decisionBar}
      className="scroll-mt-28"
      value={value}
      onValueChange={setValue}
      onSubmit={runSubmit}
      placeholder="Raccontami cosa stai cercando..."
      held={handoff}
      suggestions={suggestions}
      suggestionsAlign="center"
      onSuggestion={pickSuggestion}
      highlightedSuggestion={flash}
    />
  );
}
