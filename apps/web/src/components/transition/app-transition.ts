import { useSyncExternalStore } from "react";

export type TransitionOrigin = { x: number; y: number } | null;

/** The overlay's status lines for each kind of jump; every preset ends on `READY_STEP`. */
export const transitionSteps = {
  enterApp: ["Analisi in corso...", "Preparazione profilo..."],
  openDashboard: ["Accesso al tuo profilo...", "Caricamento dashboard..."],
  openPreview: ["Apertura anteprima...", "Preparazione contenuti..."],
  backToDashboard: ["Ritorno a My DriveWise...", "Caricamento dashboard..."],
} as const;

export type TransitionSteps = keyof typeof transitionSteps;

export const READY_STEP = "Pronto.";

/** The overlay plays only on the way into the app's routes. */
export function entersApp(to: string) {
  return to.startsWith("/app");
}

type State = { active: boolean; origin: TransitionOrigin; id: number; steps: TransitionSteps };

type TransitionStore = {
  state: State;
  listeners: Set<() => void>;
};

const STORE_KEY = "__drivewiseAppTransitionStore";

const idle: State = { active: false, origin: null, id: 0, steps: "enterApp" };

function getStore(): TransitionStore {
  const root = globalThis as typeof globalThis & {
    [STORE_KEY]?: TransitionStore;
  };
  root[STORE_KEY] ??= { state: idle, listeners: new Set() };
  return root[STORE_KEY];
}

function emit() {
  getStore().listeners.forEach((l) => l());
}

/** Avvia l'overlay di transizione. Non blocca né ritarda la navigazione. */
export function startAppTransition(origin: TransitionOrigin, steps: TransitionSteps) {
  const store = getStore();
  store.state = { active: true, origin, id: store.state.id + 1, steps };
  emit();
}

export function endAppTransition() {
  const store = getStore();
  if (!store.state.active) return;
  store.state = { ...store.state, active: false };
  emit();
}

function subscribe(l: () => void) {
  const listeners = getStore().listeners;
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useAppTransition() {
  return useSyncExternalStore(
    subscribe,
    () => getStore().state,
    () => idle,
  );
}
