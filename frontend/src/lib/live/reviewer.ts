"use client";
import { useSyncExternalStore } from "react";

/**
 * The reviewer's token stays in this tab's session storage: typed in by them,
 * sent as a bearer token, forgotten when the tab closes.
 */
export interface Reviewer {
  name: string;
  token: string;
}
const KEY = "exibit.reviewer";
const listeners = new Set<() => void>();
let raw: string | null = null;
let current: Reviewer | null = null;

function read(): Reviewer | null {
  let next: string | null = null;
  try {
    next = window.sessionStorage.getItem(KEY);
  } catch {
    return current;
  }
  if (next !== raw) {
    raw = next;
    try {
      current = next ? (JSON.parse(next) as Reviewer) : null;
    } catch {
      current = null;
    }
  }
  return current;
}

export function getReviewer() {
  return typeof window === "undefined" ? null : read();
}

export function setReviewer(value: Reviewer | null) {
  try {
    if (value) window.sessionStorage.setItem(KEY, JSON.stringify(value));
    else window.sessionStorage.removeItem(KEY);
  } catch {
    // Without session storage the sign-in lasts until this page is reloaded.
    current = value;
  }
  listeners.forEach((listener) => listener());
}

export function useReviewer() {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getReviewer,
    () => null,
  );
}
