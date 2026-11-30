/** Persistenza locale della sessione di Scelta Guidata. */
import type { DecisionProfile } from "./decision-profile";
import { safeLocal } from "./safe-storage";

export type FlowStatus = "collecting" | "analysing" | "ready";

export type PersistedState = {
  sessionId: string;
  status: FlowStatus;
  currentStep: string;
  profile: DecisionProfile;
  /** Answers live in the Guided Decision API; kept for stored sessions. */
  answers: Record<string, unknown>;
  profileCompletion: number;
  decisionConfidence: number;
  /** Solo id: i dati restano nella Guided Decision API. */
  rankingIds: string[];
  updatedAt: number;
};

export const DECISION_STATE_KEY = "drivewise_decision_state";

export function saveState(state: PersistedState) {
  safeLocal.set(DECISION_STATE_KEY, JSON.stringify(state));
}

export function loadState(): PersistedState | null {
  return safeLocal.getJson(DECISION_STATE_KEY, (value) => {
    const parsed = value as PersistedState | null;
    return parsed?.profile?.vehicleType ? parsed : null;
  });
}

export function clearState() {
  safeLocal.remove(DECISION_STATE_KEY);
}
