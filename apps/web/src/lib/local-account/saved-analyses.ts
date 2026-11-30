import { safeLocal } from "@/lib/safe-storage";
import type { DecisionProfile } from "@/lib/decision-profile";
import { userStorageKey } from "./mock-account";

export type AnalysisDraft = {
  sessionId?: string | undefined;
  vehicleId: string;
  brand: string;
  model: string;
  category?: string | undefined;
  vehicleType?: string | undefined;
  score: number;
  confidence: number;
  tags: string[];
  profile: DecisionProfile;
};

export type SavedAnalysis = AnalysisDraft & { id: string; createdAt: string };

const PENDING_KEY = "drivewise_pending_analysis";

export function setPendingAnalysis(draft: AnalysisDraft) {
  safeLocal.set(PENDING_KEY, JSON.stringify(draft));
}

export function getPendingAnalysis(): AnalysisDraft | null {
  return safeLocal.getJson(PENDING_KEY, (value) => value as AnalysisDraft | null);
}

export function clearPendingAnalysis() {
  safeLocal.remove(PENDING_KEY);
}

// ponytail: saved reports stay in this browser until a user library API exists.
function readSaved(userId: string): SavedAnalysis[] {
  // Corrupted or unavailable storage reads as an empty library instead of crashing the page.
  return safeLocal.getJson(userStorageKey("analyses", userId), (value) => (Array.isArray(value) ? (value as SavedAnalysis[]) : [])) ?? [];
}

export async function saveAnalysis(userId: string, draft: AnalysisDraft) {
  const rows = readSaved(userId);
  rows.unshift({ ...draft, id: crypto.randomUUID(), createdAt: new Date().toISOString() });
  // A failed write throws on purpose: SaveAnalysisPrompt shows its error state instead of "saved".
  localStorage.setItem(userStorageKey("analyses", userId), JSON.stringify(rows));
}

export async function listSavedAnalyses(userId: string): Promise<SavedAnalysis[]> {
  return readSaved(userId);
}
