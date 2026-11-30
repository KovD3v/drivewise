/** Persistenza locale della sessione di Scelta Guidata. */
import type { DecisionProfile } from "./decision-profile";
import { safeLocal } from "./safe-storage";

/** Older payloads carry more fields; loadState ignores them. */
export type PersistedState = {
  profile: DecisionProfile;
  decisionConfidence: number;
  /** Solo id: i dati restano nella Guided Decision API. */
  rankingIds: string[];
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
