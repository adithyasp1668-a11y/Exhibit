"use client";
import { useSyncExternalStore } from "react";

/**
 * Until somebody signs in, every page is filled from one saved file and the backend is not asked.
 * The top bar always says so, and nothing can be changed. Signing in switches to live data.
 */
const LIVE = "exhibit-live";
const FILE = "/sample-data.json";
const READ_ONLY = "This is sample data, so nothing can be changed. Sign in to work with live incidents.";

type Answers = Record<string, unknown>;
let saved: Promise<Answers> | undefined;

export function isSample() {
  try {
    return typeof window !== "undefined" && localStorage.getItem(LIVE) !== "1";
  } catch {
    return false;
  }
}

const never = () => () => undefined;
/** False while the server draws the page, because only the browser knows. */
export const useSample = () => useSyncExternalStore(never, isSample, () => false);

export function setLive(on: boolean) {
  if (on) localStorage.setItem(LIVE, "1");
  else localStorage.removeItem(LIVE);
}

/** The saved answer to a request: the exact address first, then the same page without its filters. */
export function findAnswer(answers: Answers, method: string, path: string) {
  const plain = path.split("?")[0];
  if (method === "GET") return answers[path] ?? answers[plain];
  return answers[`${method} ${plain}`];
}

function load() {
  if (!saved) {
    saved = fetch(FILE).then((file) => {
      if (!file.ok) throw new Error("The sample data could not be loaded.");
      return file.json() as Promise<Answers>;
    });
    saved.catch(() => (saved = undefined));
  }
  return saved;
}

export async function sampleAnswer(path: string, method: string): Promise<Response> {
  const body = findAnswer(await load(), method, path);
  if (body !== undefined) return Response.json(body);
  return method === "GET"
    ? Response.json({ detail: "The sample data does not include this." }, { status: 404 })
    : Response.json({ detail: READ_ONLY }, { status: 409 });
}
