// One place for every backend call (README: API reference).
// With NEXT_PUBLIC_MOCK=1 the same functions run against an in-browser mock,
// so the UI can be demoed without the FastAPI backend or a cluster.

import * as mock from "@/mock/server";
import { getReviewerToken } from "@/lib/reviewer";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const IS_MOCK_MODE = process.env.NEXT_PUBLIC_MOCK === "1";

export class ApiError extends Error {
  constructor(message, { status, unreachable = false } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.unreachable = unreachable;
  }
}

async function request(path, options = {}) {
  let res;
  const token = getReviewerToken();
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new ApiError(
      `Can't reach the Exhibit backend at ${API_BASE}. Start it with "uvicorn app.main:app --port 8000", or run the UI on sample data with NEXT_PUBLIC_MOCK=1.`,
      { unreachable: true }
    );
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      detail = await res.text().catch(() => "");
    }
    throw new ApiError(detail || `${options.method || "GET"} ${path} failed with HTTP ${res.status}.`, {
      status: res.status,
    });
  }
  return res.status === 204 ? null : res.json();
}

const post = (path, body) =>
  request(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export function listIncidents() {
  return IS_MOCK_MODE ? mock.listIncidents() : request("/api/incidents");
}

export function getIncident(id) {
  return IS_MOCK_MODE ? mock.getIncident(id) : request(`/api/incidents/${encodeURIComponent(id)}`);
}

export function submitAlert(payload) {
  return IS_MOCK_MODE ? mock.submitAlert(payload) : post("/api/alerts", payload);
}

export function startInvestigation(id) {
  return IS_MOCK_MODE ? mock.startInvestigation(id) : post(`/api/incidents/${encodeURIComponent(id)}/investigate`);
}

/**
 * Follow an investigation live. Events: tool_call, attempt, retry, complete, error.
 * Returns a function that stops listening.
 */
export function streamInvestigation(id, onEvent, onError) {
  if (IS_MOCK_MODE) return mock.subscribe(id, onEvent);

  const es = new EventSource(`${API_BASE}/api/incidents/${encodeURIComponent(id)}/stream`);
  es.onmessage = (e) => {
    let evt;
    try {
      evt = JSON.parse(e.data);
    } catch {
      return; // keepalive or malformed line
    }
    onEvent(evt);
    if (evt.type === "complete" || evt.type === "error") es.close();
  };
  es.onerror = () => {
    es.close();
    onError?.(new ApiError("Lost the live connection to the investigation. Reload to see its latest state."));
  };
  return () => es.close();
}

export function getExhibit(exhibitId) {
  return IS_MOCK_MODE ? mock.getExhibit(exhibitId) : request(`/api/exhibits/${encodeURIComponent(exhibitId)}`);
}

export function submitReview(id, payload) {
  return IS_MOCK_MODE ? mock.submitReview(id, payload) : post(`/api/incidents/${encodeURIComponent(id)}/review`, payload);
}

export function dryRunAction(id, actionId) {
  return IS_MOCK_MODE
    ? mock.dryRunAction(id, actionId)
    : post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/dry-run`);
}

export function approveAction(id, actionId) {
  return IS_MOCK_MODE
    ? mock.approveAction(id, actionId)
    : post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/approve`);
}

export function blockAction(id, actionId, reason) {
  return IS_MOCK_MODE
    ? mock.blockAction(id, actionId, reason)
    : post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/block`, { reason });
}

export function getLatestEvaluation() {
  return IS_MOCK_MODE ? mock.getLatestEvaluation() : request("/api/eval/latest");
}

export async function askIncident(id, question) {
  if (IS_MOCK_MODE) {
    const inc = await mock.getIncident(id);
    const top = inc?.causes?.[0];
    const actual = inc?.corrected_cause;
    if (actual) {
      return {
        answer: `The reviewer corrected this diagnosis. The actual cause was ${actual.service} (${actual.cause_type}): ${actual.summary}`,
        cited_exhibits: [],
      };
    }
    const cited = (top?.claims || []).flatMap((c) => c.exhibits || []).slice(0, 2);
    return {
      answer: top
        ? `Based on the verified evidence, ${top.service} (${top.cause_type}, ${Math.round(
            top.confidence * 100
          )}% confidence) is the root cause: ${top.summary}.`
        : "No diagnosis has been completed yet for this incident.",
      cited_exhibits: cited,
    };
  }
  return post(`/api/incidents/${encodeURIComponent(id)}/ask`, { question });
}

/** What the backend is connected to: { data_source: "cluster" | "simulated" | "sample", models, reviewers_configured }. */
export function getConfig() {
  return IS_MOCK_MODE ? Promise.resolve({ data_source: "sample", models: [], reviewers_configured: true }) : request("/api/config", { signal: AbortSignal.timeout(4500) });
}

// Cluster simulator controls. The backend serves these only when it runs against the simulator.
export const getSimulatorState = () => request("/api/sim/state");
export const injectFault = (scenarioId) => post("/api/sim/inject", { scenario_id: scenarioId });
export const clearFault = () => post("/api/sim/clear");
export const setSourceDown = (source, down) => post("/api/sim/outage", { source, down });

/** Check a reviewer token with the backend. Resolves to { reviewer }. */
export function whoAmI(token) {
  if (IS_MOCK_MODE) return Promise.resolve({ reviewer: "you (on-call)" });
  return request("/api/me", { signal: AbortSignal.timeout(4500), headers: { Authorization: `Bearer ${token}` } });
}

/** Mock mode only: restore the sample case files. */
export function resetMockData() {
  if (IS_MOCK_MODE) mock.resetMockData();
}
