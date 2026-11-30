// ponytail: browser-only demo account; replace this folder with real auth when the backend supports accounts.
import { safeLocal } from "@/lib/safe-storage";

export type MockUser = { id: string; user_metadata: Record<string, unknown> };
const KEY = 'drivewise_mock_account';
export function readMockUser(): MockUser | null {
  return safeLocal.getJson(KEY, (value) => value as MockUser | null);
}
export function signInMock() {
  const user: MockUser = { id: 'demo-local', user_metadata: {} };
  localStorage.setItem(KEY, JSON.stringify(user));
  window.dispatchEvent(new Event(KEY));
}
export const MOCK_ACCOUNT_EVENT = KEY;

/** Per-user storage key, e.g. `drivewise_mock_profile_demo-local`. */
export function userStorageKey(kind: 'profile' | 'analyses', userId: string) {
  return `drivewise_mock_${kind}_${userId}`;
}
