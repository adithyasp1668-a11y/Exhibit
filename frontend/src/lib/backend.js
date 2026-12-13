import { useSyncExternalStore } from "react";
import { getConfig, IS_MOCK_MODE, whoAmI } from "@/api";
import { getReviewerToken, onReviewerChange, setReviewer } from "./reviewer";

// What the backend is connected to, shared by the navbar and pages.
// status: "loading" | "online" | "offline"; config: GET /api/config
const INITIAL = { status: "loading", config: null };
const POLL_MS = 10000;

let snapshot = INITIAL;
let timer = null;
const listeners = new Set();

let sequence = 0;
let unsubscribe;

async function refresh() {
  const id = ++sequence;
  let next;
  try {
    const config = await getConfig();
    if (id !== sequence) return;
    next = { status: "online", config };
    const token = !IS_MOCK_MODE && getReviewerToken();
    if (token && config.reviewers_configured) {
      try {
        const { reviewer } = await whoAmI(token);
        next.reviewer = reviewer;
      } catch (err) {
        if (id !== sequence) return;
        if (err.status === 401) {
          setReviewer(null);
          return;
        }
        next.unverified = true;
      }
    } else if (token) {
      next.unverified = true;
    }
  } catch {
    next = { status: "offline", config: null };
  }
  if (id !== sequence) return;
  if (JSON.stringify(next) !== JSON.stringify(snapshot)) {
    snapshot = next;
    listeners.forEach((fn) => fn());
  }
}

function subscribe(fn) {
  listeners.add(fn);
  if (listeners.size === 1) {
    unsubscribe = onReviewerChange(session => {
      snapshot = { status: snapshot.status, config: snapshot.config, reviewer: session?.name };
      listeners.forEach(listener => listener());
      refresh();
    });
    refresh();
    timer = setInterval(refresh, POLL_MS);
  }
  return () => {
    listeners.delete(fn);
    if (!listeners.size) {
      clearInterval(timer);
      unsubscribe();
      sequence++;
      snapshot = INITIAL;
    }
  };
}

export function useBackend() {
  return useSyncExternalStore(
    subscribe,
    () => snapshot,
    () => INITIAL
  );
}
