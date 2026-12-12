import { useSyncExternalStore } from "react";
import { getConfig } from "@/api";

// What the backend is connected to, shared by the navbar and pages.
// status: "loading" | "online" | "offline"; config: GET /api/config
const INITIAL = { status: "loading", config: null };
const POLL_MS = 10000;

let snapshot = INITIAL;
let timer = null;
const listeners = new Set();

async function refresh() {
  let next;
  try {
    next = { status: "online", config: await getConfig() };
  } catch {
    next = { status: "offline", config: null };
  }
  if (JSON.stringify(next) !== JSON.stringify(snapshot)) {
    snapshot = next;
    listeners.forEach((fn) => fn());
  }
}

function subscribe(fn) {
  listeners.add(fn);
  if (listeners.size === 1) {
    refresh();
    timer = setInterval(refresh, POLL_MS);
  }
  return () => {
    listeners.delete(fn);
    if (!listeners.size) clearInterval(timer);
  };
}

export function useBackend() {
  return useSyncExternalStore(
    subscribe,
    () => snapshot,
    () => INITIAL
  );
}
