// The reviewer token lives in sessionStorage only: it is typed in by the
// reviewer, sent as a Bearer token, and forgotten when the tab closes.
// It is never baked into the build (no NEXT_PUBLIC_ variable).

const KEY = "exhibit.reviewer";
const listeners = new Set();

function read() {
  if (typeof window === "undefined") return null;
  try {
    return JSON.parse(window.sessionStorage.getItem(KEY) || "null");
  } catch {
    return null;
  }
}

export function getReviewer() {
  return read(); // { name, token } | null
}

export function getReviewerToken() {
  return read()?.token || null;
}

export function setReviewer(value) {
  if (value) window.sessionStorage.setItem(KEY, JSON.stringify(value));
  else window.sessionStorage.removeItem(KEY);
  listeners.forEach((fn) => fn(value));
}

export function onReviewerChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
