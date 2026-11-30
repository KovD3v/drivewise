import { safeLocal } from "@/lib/safe-storage";
import { userStorageKey } from "./mock-account";

export type Profile = {
  id: string;
  displayName: string | null;
  privacyConsentAt: string | null;
  marketingEmailsOptIn: boolean;
  marketingConsentAt: string | null;
};

export async function getMyProfile(userId: string): Promise<Profile> {
  return safeLocal.getJson(userStorageKey('profile', userId), (value) => value as Profile | null)
    ?? { id: userId, displayName: null, privacyConsentAt: null, marketingEmailsOptIn: false, marketingConsentAt: null };
}
async function update(userId: string, patch: Partial<Profile>): Promise<Profile> {
  const profile = { ...await getMyProfile(userId), ...patch };
  localStorage.setItem(userStorageKey('profile', userId), JSON.stringify(profile));
  return profile;
}
export async function completeOnboarding(userId: string, displayName: string) {
  return update(userId, { displayName: displayName.trim(), privacyConsentAt: new Date().toISOString() });
}
export async function setMarketingOptIn(userId: string, optIn: boolean) {
  return update(userId, { marketingEmailsOptIn: optIn, marketingConsentAt: new Date().toISOString() });
}
