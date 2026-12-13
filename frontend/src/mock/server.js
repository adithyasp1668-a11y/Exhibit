// In-browser stand-in for the FastAPI backend, used when NEXT_PUBLIC_MOCK=1.
// It follows the README API: investigations run step by step and stream events,
// state survives reloads (localStorage), and actions need a dry run before approval.

import { SEED_EVALUATION, SEED_EXHIBITS, SEED_INCIDENTS } from "./seed";
import { generateInvestigation } from "./generate";

const STORAGE_KEY = "exhibit.mock.v2";
const STEP_MS = 850;
const LATENCY_MS = 150;
const REVIEWER = "you (on-call)";

let db = null;
const listeners = new Map();
const running = new Set();

const clone = (v) => JSON.parse(JSON.stringify(v));
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const nowIso = () => new Date().toISOString();

function freshDb() {
  return {
    incidents: clone(SEED_INCIDENTS).map(normalize),
    exhibits: clone(SEED_EXHIBITS),
    nextExhibit: 100,
  };
}

function normalize(inc) {
  return {
    timeline: [],
    action_log: [],
    reviews: [],
    unknowns: [],
    tool_log: [],
    causes: [],
    ...inc,
  };
}

function load() {
  if (db) return db;
  db = freshDb();
  if (typeof window !== "undefined") {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) db = JSON.parse(raw);
    } catch {
      db = freshDb();
    }
    // Resume investigations that a page reload interrupted.
    db.incidents
      .filter((i) => i.status === "investigating" && i._plan)
      .forEach((i) => runPlan(i.id));
  }
  return db;
}

function save() {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
  } catch {
    // Storage full or disabled: keep working in memory.
  }
}

function findRaw(id) {
  const inc = load().incidents.find((i) => i.id === id);
  if (!inc) throw new Error(`Incident ${id} not found.`);
  return inc;
}

function view(inc) {
   
  const { _plan, ...rest } = inc;
  return clone(rest);
}

function emit(id, evt) {
  listeners.get(id)?.forEach((fn) => fn(evt));
}

function nextExhibitId(prefix) {
  const n = load().nextExhibit++;
  return `${prefix}-${n}`;
}

function freshAction(action) {
  if (!action) return null;
  return {
    ...action,
    status: action.command ? "pending" : "none",
    dry_run_output: null,
    block_reason: undefined,
  };
}

function buildPlan(inc) {
  const startedAt = nowIso();
  const replay = inc.causes?.length > 0 && inc.tool_log?.length > 0;

  if (replay) {
    // A rerun of a seeded case replays its recorded steps and reaches the same result.
    const top = inc.causes[0];
    return {
      startedAt,
      cursor: 0,
      events: clone(inc.tool_log),
      result: {
        causes: clone(inc.causes),
        unknowns: clone(inc.unknowns || []),
        metrics: clone(inc.metrics),
        proposed_action: freshAction(inc.proposed_action),
        timeline: [
          ...(inc.timeline || []),
          { time: startedAt, text: "Investigation rerun", exhibits: [] },
          { time: "__done__", text: `Diagnosed again: ${top.service} ${top.cause_type} (${Math.round(top.confidence * 100)}%)`, exhibits: [] },
        ],
      },
    };
  }

  const gen = generateInvestigation(inc, nextExhibitId);
  Object.assign(load().exhibits, gen.exhibits);
  const top = gen.causes[0];
  return {
    startedAt,
    cursor: 0,
    events: gen.steps,
    result: {
      causes: gen.causes,
      unknowns: gen.unknowns,
      metrics: gen.metrics,
      proposed_action: gen.proposed_action,
      timeline: [
        gen.firstSignal,
        { time: inc.firing_time, text: `${inc.alert_name} fires`, exhibits: [] },
        { time: startedAt, text: "Investigation started", exhibits: [] },
        { time: "__done__", text: `Diagnosed: ${top.service} ${top.cause_type} (${Math.round(top.confidence * 100)}%)`, exhibits: [] },
      ],
    },
  };
}

async function runPlan(id) {
  if (running.has(id)) return;
  running.add(id);
  try {
    for (;;) {
      await wait(STEP_MS);
      const inc = load().incidents.find((i) => i.id === id);
      if (!inc || !inc._plan) return; // reset or deleted
      const plan = inc._plan;

      if (plan.cursor < plan.events.length) {
        const entry = plan.events[plan.cursor++];
        inc.tool_log = [...(inc.tool_log || []), entry];
        save();
        emit(id, { type: entry.kind === "attempt" ? "attempt" : "tool_call", ...entry });
        continue;
      }

      const done = nowIso();
      const { result } = plan;
      inc.causes = result.causes;
      inc.unknowns = result.unknowns;
      inc.metrics = result.metrics;
      inc.proposed_action = result.proposed_action;
      inc.timeline = result.timeline.map((t) => (t.time === "__done__" ? { ...t, time: done } : t));
      inc.status = "diagnosed";
      delete inc._plan;
      save();
      emit(id, { type: "complete", status: "diagnosed" });
      return;
    }
  } finally {
    running.delete(id);
  }
}

// ---------------------------------------------------------------------------
// Handlers (one per README endpoint)
// ---------------------------------------------------------------------------

export async function listIncidents() {
  await wait(LATENCY_MS);
  return load()
    .incidents.slice()
    .sort((a, b) => Date.parse(b.firing_time) - Date.parse(a.firing_time))
    .map(view);
}

export async function getIncident(id) {
  await wait(LATENCY_MS);
  return view(findRaw(id));
}

export async function submitAlert(payload) {
  await wait(LATENCY_MS);
  const store = load();
  const maxNum = Math.max(0, ...store.incidents.map((i) => Number(i.id.split("-").pop()) || 0));
  const inc = normalize({
    id: `INC-2026-${String(maxNum + 1).padStart(3, "0")}`,
    alert_name: payload.alert_name || "ManualAlert",
    service: payload.service,
    metric: payload.metric,
    threshold: payload.threshold,
    observed_value: payload.observed_value || "above threshold",
    firing_time: payload.firing_time || nowIso(),
    status: "new",
    severity: payload.severity || "high",
    summary: payload.summary || `${payload.service} ${payload.metric} ${payload.threshold}`,
    metrics: null,
    proposed_action: null,
  });
  store.incidents.unshift(inc);
  save();
  return view(inc);
}

export async function startInvestigation(id) {
  await wait(LATENCY_MS);
  const inc = findRaw(id);
  if (inc.status === "investigating") return view(inc);
  inc._plan = buildPlan(inc);
  inc.status = "investigating";
  inc.tool_log = [];
  inc.causes = [];
  inc.unknowns = [];
  inc.metrics = null;
  inc.proposed_action = null;
  delete inc.corrected_cause;
  save();
  runPlan(id);
  return view(inc);
}

export function subscribe(id, onEvent) {
  load();
  if (!listeners.has(id)) listeners.set(id, new Set());
  listeners.get(id).add(onEvent);
  return () => listeners.get(id)?.delete(onEvent);
}

export async function getExhibit(exhibitId) {
  await wait(LATENCY_MS / 2);
  const ex = load().exhibits[exhibitId];
  if (!ex) throw new Error(`Exhibit ${exhibitId} is not in this case file.`);
  return clone(ex);
}

const DECISION_TEXT = { accept: "accepted", correct: "corrected", reject: "rejected" };

export async function submitReview(id, payload) {
  await wait(LATENCY_MS);
  const inc = findRaw(id);
  if (!payload.reason?.trim()) throw new Error("Add a reason before recording a decision.");
  const at = nowIso();
  inc.reviews = [{ ...payload, reviewer: REVIEWER, timestamp: at }, ...(inc.reviews || [])];
  inc.status = payload.decision === "reject" ? "rejected" : "confirmed";
  if (payload.decision === "correct") inc.corrected_cause = payload.corrected_cause;
  else delete inc.corrected_cause;
  const detail =
    payload.decision === "correct" && payload.corrected_cause
      ? `: ${payload.corrected_cause.service} ${payload.corrected_cause.cause_type}`
      : "";
  inc.timeline = [...(inc.timeline || []), { time: at, text: `Diagnosis ${DECISION_TEXT[payload.decision]} by ${REVIEWER}${detail}`, exhibits: [] }];
  save();
  return view(inc);
}

function dryRunOutput(command) {
  const target = command.match(/deployment\/([\w-]+)/)?.[1] || "resource";
  let result = `deployment.apps/${target} configured (server dry run)`;
  if (command.includes("rollout undo")) result = `deployment.apps/${target} rolled back (server dry run)`;
  else if (command.includes("rollout restart")) result = `deployment.apps/${target} restarted (server dry run)`;
  else if (command.includes("set resources")) result = `deployment.apps/${target} resource requirements updated (server dry run)`;
  return `$ ${command} --dry-run=server\n${result}\nNo changes were made to the cluster.`;
}

function actionFor(id, actionId) {
  const inc = findRaw(id);
  const action = inc.proposed_action;
  if (!action || action.id !== actionId) throw new Error(`Action ${actionId} not found on ${id}.`);
  return { inc, action };
}

// Same rule as the backend: an action is only as good as the diagnosis it fixes.
function refuseIfOverruled(inc) {
  const verdict = inc.status === "rejected" ? "rejected" : inc.corrected_cause ? "corrected" : null;
  if (verdict) throw new Error(`The diagnosis behind this action was ${verdict}. Accept the diagnosis or rerun the investigation first.`);
}

export async function dryRunAction(id, actionId) {
  await wait(600);
  const { inc, action } = actionFor(id, actionId);
  if (!action.command) throw new Error("This action has no command to dry run.");
  if (action.status === "approved" || action.status === "blocked") throw new Error(`Action is already ${action.status}.`);
  refuseIfOverruled(inc);
  const at = nowIso();
  inc.proposed_action = { ...action, status: "dry_run_ready", dry_run_output: dryRunOutput(action.command), dry_run_by: REVIEWER };
  inc.action_log = [...(inc.action_log || []), { event: "dry_run", actor: REVIEWER, timestamp: at, note: "Server dry run passed" }];
  save();
  return clone(inc.proposed_action);
}

export async function approveAction(id, actionId) {
  await wait(700);
  const { inc, action } = actionFor(id, actionId);
  if (action.status !== "dry_run_ready") throw new Error("Run the dry run before approving this action.");
  refuseIfOverruled(inc);
  const at = nowIso();
  inc.proposed_action = { ...action, status: "approved", executed_at: at, approved_by: REVIEWER };
  inc.action_log = [...(inc.action_log || []), { event: "approved", actor: REVIEWER, timestamp: at, note: "Executed with the scoped remediation account" }];
  inc.timeline = [...(inc.timeline || []), { time: at, text: `Action approved and run: ${action.command}`, exhibits: [] }];
  save();
  return clone(inc.proposed_action);
}

export async function blockAction(id, actionId, reason) {
  await wait(LATENCY_MS);
  const { inc, action } = actionFor(id, actionId);
  if (action.status === "approved") throw new Error("This action already ran and can't be blocked.");
  const at = nowIso();
  inc.proposed_action = { ...action, status: "blocked", block_reason: reason, blocked_by: REVIEWER };
  inc.action_log = [...(inc.action_log || []), { event: "blocked", actor: REVIEWER, timestamp: at, note: reason }];
  inc.timeline = [...(inc.timeline || []), { time: at, text: `Action blocked: ${reason}`, exhibits: [] }];
  save();
  return clone(inc.proposed_action);
}

export async function getLatestEvaluation() {
  await wait(LATENCY_MS);
  return clone(SEED_EVALUATION);
}

export function resetMockData() {
  db = freshDb();
  save();
}
