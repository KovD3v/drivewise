// The landing DecisionBar hands its text to /app/start through this tab's session storage.
import { safeSession } from "./safe-storage";

const INITIAL_QUERY_KEY = "drivewise_initial_query";

export function saveInitialQuery(text: string) {
  safeSession.set(INITIAL_QUERY_KEY, text);
}

export function takeInitialQuery(): string | null {
  const v = safeSession.get(INITIAL_QUERY_KEY);
  if (v) safeSession.remove(INITIAL_QUERY_KEY);
  return v && v.trim() ? v : null;
}
