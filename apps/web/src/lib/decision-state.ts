import { safeLocal } from "./safe-storage";

/** The browser keeps only ids; the decision itself stays in the Guided Decision API. */
export type PersistedState = {
  decisionId: string;
  decisionConfidence: number;
  rankingIds: string[];
};

const DECISION_STATE_KEY = "drivewise_decision_state";

export function saveState(state: PersistedState) {
  safeLocal.set(DECISION_STATE_KEY, JSON.stringify(state));
}

export function loadState(): PersistedState | null {
  return safeLocal.getJson(DECISION_STATE_KEY, (value) => {
    // Payloads saved before this shape keep the id inside a copy of the profile.
    const parsed = value as (Omit<PersistedState, "decisionId"> & { decisionId?: string; profile?: { decisionId?: string } }) | null;
    const decisionId = parsed?.decisionId ?? parsed?.profile?.decisionId;
    return parsed && decisionId ? { decisionId, decisionConfidence: parsed.decisionConfidence, rankingIds: parsed.rankingIds } : null;
  });
}

export function clearState() {
  safeLocal.remove(DECISION_STATE_KEY);
}
