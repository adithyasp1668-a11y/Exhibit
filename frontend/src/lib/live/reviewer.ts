"use client";
import { useSyncExternalStore } from "react";
import type { Role } from "@/types/contracts";

/**
 * Who is signed in. The sign-in itself is a cookie that scripts cannot read;
 * this only holds the name, the roles and the token that every change must carry.
 * It lives in memory and is asked for again when the page loads.
 */
export interface Reviewer {
  name: string;
  roles: Role[];
  csrf: string;
}
const listeners = new Set<() => void>();
let current: Reviewer | null = null;

export function getReviewer() {
  return current;
}

export function setReviewer(value: Reviewer | null) {
  if (value === current) return;
  current = value;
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
