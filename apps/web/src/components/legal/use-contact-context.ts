import { useEffect, useState } from "react";
import { safeContactSource } from "./contact-intelligence";
import { loadState } from "@/lib/decision-state";
import { vehicleIdFromPath } from "@/lib/decision-search";
import { readMockUser } from "@/lib/local-account/mock-account";
import { listSavedAnalyses } from "@/lib/local-account/saved-analyses";
import { safeSession } from "@/lib/safe-storage";
import { getVehicleById } from "@/services/vehicleService";
import { vehicleTypeLabels } from "@/lib/vehicle-format";
import type { AnalysisAttachment } from "./contact-validation";

const CONTACT_SOURCE_KEY = "drivewise_contact_source";

/** Remembers the last page before /contact, so the form can say where the visitor came from. */
export function useRememberContactSource(path: string) {
  useEffect(() => {
    if (path !== "/contact") safeSession.set(CONTACT_SOURCE_KEY, path);
  }, [path]);
}

export function useContactContext(from: string, analysisId: string) {
  const [context, setContext] = useState<{ source: string; analysis: AnalysisAttachment | null; technical: { browser: string; device: string; page: string } }>({ source: "", analysis: null, technical: { browser: "", device: "", page: "" } });
  useEffect(() => {
    let active = true;
    let source = safeContactSource(from);
    if (!source) source = safeContactSource(safeSession.get(CONTACT_SOURCE_KEY));
    if (!source && document.referrer) {
      const referrer = new URL(document.referrer);
      if (referrer.origin === window.location.origin) source = safeContactSource(referrer.pathname);
    }
    const technical = { browser: navigator.userAgent.slice(0, 500), device: window.matchMedia("(max-width: 767px)").matches ? "Mobile" : "Computer o tablet", page: window.location.pathname };
    setContext({ source, analysis: null, technical });
    void (async () => {
      let analysis: AnalysisAttachment | null = null;
      const vehicleId = vehicleIdFromPath(source);
      if (analysisId || vehicleId !== undefined) {
        const user = readMockUser();
        const saved = user ? await listSavedAnalyses(user.id) : [];
        const row = analysisId ? saved.find((item) => item.id === analysisId) : saved.find((item) => item.vehicleId === vehicleId);
        if (row) analysis = { vehicleId: row.vehicleId, vehicleName: `${row.brand} ${row.model}`, score: row.score, confidence: row.confidence };
      } else if (source === "/app/start" || source === "/app/report") {
        const state = loadState();
        const id = state?.rankingIds[0];
        const vehicle = id ? await getVehicleById(id) : null;
        if (state) analysis = { vehicleId: vehicle?.id ?? "", vehicleName: vehicle ? `${vehicle.brand} ${vehicle.model}` : `${vehicleTypeLabels[state.profile.vehicleType]} · scelta in corso`, confidence: state.decisionConfidence };
      }
      if (active) setContext({ source, analysis, technical });
    })().catch(() => { /* attachments are optional; the form remains usable */ });
    return () => { active = false; };
  }, [from, analysisId]);
  return context;
}