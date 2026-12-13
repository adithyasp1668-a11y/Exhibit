// One place for every backend call (README: API reference).

import { getReviewerToken } from "@/lib/reviewer";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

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
      `Can't reach the Exhibit backend at ${API_BASE}. Start it with "uvicorn app.main:app --port 8000".`,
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

export const serviceHealth = service => request("/api/health/" + encodeURIComponent(service), {signal: AbortSignal.timeout(12000)});

export const labStatus = () => request("/api/lab");
export const startLab = choice => post("/api/lab/start/" + encodeURIComponent(choice));
export const revealLab = id => request("/api/lab/" + encodeURIComponent(id) + "/result");
export const clearLab = id => post("/api/lab/" + encodeURIComponent(id) + "/clear");

export function listIncidents() {
  return request("/api/incidents");
}

export function getIncident(id) {
  return request(`/api/incidents/${encodeURIComponent(id)}`, { signal: AbortSignal.timeout(12000) });
}

export function submitAlert(payload) {
  return post("/api/alerts", payload);
}

export function startInvestigation(id) {
  return request(`/api/incidents/${encodeURIComponent(id)}/investigate`, { method: "POST", signal: AbortSignal.timeout(15000) });
}

/**
 * Follow an investigation live. Events: tool_call, attempt, retry, complete, error.
 * Returns a function that stops listening.
 */
export function streamInvestigation(id, onEvent, onError) {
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
  return request(`/api/exhibits/${encodeURIComponent(exhibitId)}`);
}

export function submitReview(id, payload) {
  return post(`/api/incidents/${encodeURIComponent(id)}/review`, payload);
}

export function dryRunAction(id, actionId) {
  return post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/dry-run`);
}

export function approveAction(id, actionId) {
  return post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/approve`);
}

export function blockAction(id, actionId, reason) {
  return post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/block`, { reason });
}

export function getLatestEvaluation() {
  return request("/api/eval/latest");
}

export async function askIncident(id, question) {
  return post(`/api/incidents/${encodeURIComponent(id)}/ask`, { question });
}

/** What the backend is connected to: { data_source: "cluster" | "simulated", models, reviewers_configured }. */
export function getConfig() {
  return request("/api/config", { signal: AbortSignal.timeout(4500) });
}

/** Check a reviewer token with the backend. Resolves to { reviewer }. */
export function whoAmI(token) {
  return request("/api/me", { signal: AbortSignal.timeout(4500), headers: { Authorization: `Bearer ${token}` } });
}

export async function getAuditSummary(id) {
  const rows = await request(`/api/incidents/${encodeURIComponent(id)}/audit`, { signal: AbortSignal.timeout(10000) });
  return rows.map(({ id, event, timestamp, payload }) => ({
    id, event, timestamp, actor: payload?.actor ?? payload?.reviewer ?? payload?.review?.reviewer ?? null,
  }));
}

export function checkRecovery(id, actionId) {
  return post(`/api/incidents/${encodeURIComponent(id)}/actions/${encodeURIComponent(actionId)}/recovery`);
}
