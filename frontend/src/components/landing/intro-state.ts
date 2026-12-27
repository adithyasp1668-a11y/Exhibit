import { useSyncExternalStore } from "react";

/** Set once the intro has played or been skipped, so it runs once per browser session. */
export const INTRO_KEY = "exibit.intro-seen";

const listeners = new Set<() => void>();
let seenHere = false; // covers browsers that block sessionStorage

export function introSeen() {
  if (seenHere) return true;
  try {
    return window.sessionStorage.getItem(INTRO_KEY) === "1";
  } catch {
    return false;
  }
}

export function markIntroSeen() {
  seenHere = true;
  try {
    window.sessionStorage.setItem(INTRO_KEY, "1");
  } catch {
    // The in-memory flag still holds until the page reloads.
  }
  listeners.forEach((notify) => notify());
}

export function subscribeToIntro(notify: () => void) {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}

export function useIntroSeen() {
  return useSyncExternalStore(subscribeToIntro, introSeen, () => false);
}
