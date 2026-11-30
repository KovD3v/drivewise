// Browser storage can be missing (SSR), disabled (privacy mode) or full; every reader and
// writer here treats that as "nothing stored" instead of crashing the page.
function safe(area: () => Storage) {
  return {
    get(key: string): string | null {
      try {
        return area().getItem(key);
      } catch {
        return null;
      }
    },
    /** `parse` runs inside the guard, so corrupted JSON or an unexpected shape reads as null. */
    getJson<T>(key: string, parse: (value: unknown) => T): T | null {
      try {
        const raw = area().getItem(key);
        return raw === null ? null : parse(JSON.parse(raw));
      } catch {
        return null;
      }
    },
    set(key: string, value: string) {
      try {
        area().setItem(key, value);
      } catch {
        /* the value is simply not remembered */
      }
    },
    remove(key: string) {
      try {
        area().removeItem(key);
      } catch {
        /* nothing to remove */
      }
    },
  };
}

export const safeLocal = safe(() => localStorage);
export const safeSession = safe(() => sessionStorage);
