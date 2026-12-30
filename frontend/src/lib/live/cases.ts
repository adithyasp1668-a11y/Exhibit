import type {
  OpenStep,
  Case,
  Cause,
  Edge,
  Fix,
  FixOption,
  Step,
  TraceRecord,
} from "./types";

export type Tone = "wait" | "busy" | "act" | "good" | "bad" | "quiet";
export interface CaseState {
  key:
    | "new"
    | "investigating"
    | "failed"
    | "auto"
    | "review"
    | "fix"
    | "check"
    | "fixed"
    | "blocked"
    | "rejected"
    | "reviewed";
  label: string;
  tone: Tone;
  /** Whether someone still has to do something. */
  open: boolean;
}

/** The newest answer to "did the fix work?": a measurement or a person's own check. */
export function recovered(fix: Fix | null): boolean | null {
  if (!fix || fix.status !== "approved") return null;
  const checked = Date.parse(fix.recovery?.checked_at ?? "") || 0;
  const told = Date.parse(fix.recovery_confirmation?.confirmed_at ?? "") || 0;
  if (!checked && !told) return null;
  return told > checked
    ? fix.recovery_confirmation!.recovered
    : fix.recovery!.below_limit;
}

/** Not healthy yet, but every reading since the fix points the right way. */
export function improving(fix: Fix | null): boolean {
  const check = fix?.recovery;
  if (!check || recovered(fix) !== false || fix?.recovery_confirmation)
    return false;
  const { values } = check;
  return (
    values.at(-1)! < values[0] &&
    values.every((value, index) => !index || value <= values[index - 1])
  );
}

/** Where a case stands, in one plain label. */
export function caseState(item: Case): CaseState {
  const fix = item.proposed_action;
  switch (item.status) {
    case "new":
      return { key: "new", label: "Not started", tone: "wait", open: true };
    case "investigating":
      return {
        key: "investigating",
        label: "Investigating",
        tone: "busy",
        open: true,
      };
    case "failed":
      return {
        key: "failed",
        label: "Investigation failed",
        tone: "bad",
        open: true,
      };
  }
  // While Exhibit works on a case by itself, nobody has to act on it.
  const auto = item.automation?.status;
  if (auto === "working" || auto === "watching")
    return {
      key: "auto",
      label: auto === "working" ? "Fixing by itself" : "Checking the fix",
      tone: "busy",
      open: true,
    };
  // A command that already ran matters more than the verdict on the diagnosis.
  if (fix?.status === "approved") {
    if (recovered(fix))
      return { key: "fixed", label: "Fixed", tone: "good", open: false };
    const failing = recovered(fix) === false && !improving(fix);
    return {
      key: "check",
      label: failing
        ? "Still failing"
        : improving(fix)
          ? "Getting better"
          : "Check the fix",
      tone: failing ? "bad" : "act",
      open: true,
    };
  }
  const code = item.status === "confirmed" ? item.code_fix?.status : undefined;
  if (code === "working")
    return { key: "fixed", label: "Fixed", tone: "good", open: false };
  if (code === "not_working")
    return { key: "check", label: "Still failing", tone: "bad", open: true };
  if (code === "checked" || code === "opening")
    return { key: "fix", label: "Fix waiting", tone: "act", open: true };
  if (code === "open" || code === "merged")
    return { key: "check", label: "Check the fix", tone: "act", open: true };
  if (item.status === "diagnosed")
    return {
      key: "review",
      label: item.causes.length ? "Needs your review" : "No cause found",
      tone: "act",
      open: true,
    };
  if (item.status === "rejected")
    return {
      key: "rejected",
      label: "Cause rejected",
      tone: "quiet",
      open: false,
    };
  if (fix?.status === "blocked" && fix.recovery)
    return fix.recovery.below_limit
      ? { key: "reviewed", label: "Service healthy", tone: "good", open: false }
      : { key: "check", label: "Still failing", tone: "bad", open: true };
  if (fix?.status === "blocked")
    return { key: "blocked", label: "Fix blocked", tone: "quiet", open: false };
  if (canRunFix(item))
    return { key: "fix", label: "Fix waiting", tone: "act", open: true };
  return { key: "reviewed", label: "Reviewed", tone: "good", open: false };
}

/** Whether a cause, a fix or its result is waiting for a person to decide. */
export const needsPerson = (item: Case) =>
  ["review", "fix", "check"].includes(caseState(item).key) ||
  (item.status === "failed" && item.automation?.status === "handed_over");

/** Unanswered steps that a person has to answer. Exhibit answers its own while it still works on a case. */
export const stepsForPeople = (steps: OpenStep[], cases: Case[]) => {
  const own = new Set(
    cases.filter((item) => caseState(item).key === "auto").map(({ id }) => id),
  );
  return steps.filter((step) => !own.has(step.transaction.incident_id));
};

/** Fixes can be compared on the practice cluster, until one has run or was blocked. */
export function canCompare(item: Case): boolean {
  const status = item.proposed_action?.status;
  return (
    item.data_source === "simulated" &&
    item.causes.length > 0 &&
    (item.status === "diagnosed" || item.status === "confirmed") &&
    !item.corrected_cause &&
    status !== "approved" &&
    status !== "blocked"
  );
}

const MEASURABLE = [
  "error_rate_pct",
  "error_rate",
  "http_request_duration_p95_ms",
  "p95_latency",
];
/** Exhibit can only measure recovery for these alerts. For others, such as restarts, a person looks. */
export function canCheckRecovery(item: Case): boolean {
  return item.data_source === "simulated" && MEASURABLE.includes(item.metric);
}

/** What one compared fix did, in a few words. */
export function optionResult({ simulation: trial, error }: FixOption): {
  tone: "good" | "bad" | "quiet";
  label: string;
  detail: string;
} {
  if (!trial)
    return {
      tone: "quiet",
      label: "Can’t be used",
      detail: error?.includes("no rollout history")
        ? "There is no earlier version to go back to."
        : (error?.trim().split("\n").at(-1) ?? ""),
    };
  // The reading furthest over its limit says most about what happened.
  const worst = [...trial.readings].sort(
    (a, b) =>
      Math.max(b.without_command, b.with_command) / b.limit -
      Math.max(a.without_command, a.with_command) / a.limit,
  )[0];
  const name = {
    error_rate: "Failed requests",
    p95_latency: "Slowest responses",
    restarts: "Restarts",
  }[worst.metric];
  const before = reading(worst.without_command, worst.unit);
  const after = reading(worst.with_command, worst.unit);
  const detail =
    before === after
      ? `${name} on ${worst.service} stay at ${after}.`
      : `${name} on ${worst.service} go from ${before} to ${after}.`;
  const seconds = trial.recovers_after_s;
  return {
    recovers: {
      tone: "good" as const,
      label: seconds === null ? "Works" : `Works in ${seconds} seconds`,
      detail,
    },
    does_not_recover: { tone: "bad" as const, label: "Doesn’t help", detail },
    makes_worse: { tone: "bad" as const, label: "Makes it worse", detail },
    not_needed: {
      tone: "quiet" as const,
      label: "Not needed",
      detail: "Nothing is over its limit right now.",
    },
  }[trial.verdict];
}

/** A fix may only run for a cause that a reviewer accepted as it stands. */
export function canRunFix(item: Case): boolean {
  const fix = item.proposed_action;
  return Boolean(
    item.status === "confirmed" &&
      !item.corrected_cause &&
      fix?.command &&
      (fix.status === "pending" || fix.status === "dry_run_ready"),
  );
}

/** Why the approve button is locked, or null when it may be pressed. */
export function approvalLock(item: Case, reviewer: string): string | null {
  if (item.automation?.status === "working")
    return "Exhibit is working on this by itself. Stop automatic fixes to take over.";
  const fix = item.proposed_action;
  if (item.status === "diagnosed")
    return "Accept the cause first. The fix is only right if the cause is.";
  if (item.status === "rejected" || item.corrected_cause)
    return "The cause behind this fix was overruled, so the fix can't be run. Investigate again to get a new one.";
  if (fix?.status !== "dry_run_ready")
    return "Run the safety check first. It changes nothing.";
  if (item.submitted_by && item.submitted_by === reviewer)
    return "You opened this incident, so another reviewer has to approve its fix.";
  return null;
}

const CAUSES: Record<string, string> = {
  latency: "Running slowly",
  pod_crash: "Keeps crashing",
  oom: "Out of memory",
  bad_config: "Wrong setting",
  cpu_saturation: "Processor overloaded",
  downstream_cascade: "Broken by another service",
  code_defect: "Bug in the code",
};
export const causeTypes = Object.entries(CAUSES);
export const causeLabel = (type: string) =>
  CAUSES[type] ?? sentence(type.replaceAll("_", " "));

/** Backend sentences name causes by code. Say them in words instead. */
export const plainCauses = (text: string) =>
  text.replace(
    /\b(pod_crash|bad_config|cpu_saturation|downstream_cascade|code_defect|oom)\b/g,
    (code) => causeLabel(code).toLowerCase(),
  );
/** Ends a sentence that was written without a full stop. */
export const stop = (text: string) =>
  /[.!?]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`;

const TOOLS: Record<string, string> = {
  get_service_graph: "Mapped how services connect",
  get_traces: "Followed the slowest requests",
  get_metrics: "Checked the numbers",
  get_logs: "Read the logs",
  get_k8s_events: "Checked cluster events",
  get_recent_changes: "Looked for recent changes",
  get_source_code: "Read the source code",
};
export function stepLabel(step: Step): string {
  if (step.kind === "attempt") return "Went back for more evidence";
  if (step.kind === "retry") return "Asked the AI again";
  if (step.kind === "fallback") return "Switched to another AI model";
  return TOOLS[step.tool] ?? sentence(step.tool.replaceAll("_", " "));
}

export function sentence(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}
/** "CheckoutHighErrorRate" reads better as "Checkout high error rate". */
export function alertTitle(name: string): string {
  const words = name
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .trim()
    .split(/\s+/);
  return sentence(
    words
      .map((word) => (/^[A-Z0-9]{2,}$/.test(word) ? word : word.toLowerCase()))
      .join(" "),
  );
}

/** Newest version of each step, in order. Replayed steps carry the same number. */
export function mergeSteps(saved: Step[], live: Step[]): Step[] {
  const steps = new Map<number, Step>();
  for (const step of [...saved, ...live]) steps.set(step.step, step);
  return [...steps.values()].sort((a, b) => a.step - b.step);
}

/** Every record the investigation collected, in the order it was found. */
export function evidenceIds(item: Case): string[] {
  const ids = [
    ...item.tool_log.flatMap((step) => step.exhibits),
    ...item.causes.flatMap((cause) => cause.claims.flatMap((c) => c.exhibits)),
    ...item.timeline.flatMap((entry) => entry.exhibits),
  ];
  return [...new Set(ids)];
}
export type EvidenceKind = "metric" | "trace" | "log" | "event" | "change" | "code";
const KINDS: Record<string, EvidenceKind> = {
  MET: "metric",
  TRACE: "trace",
  LOG: "log",
  EVT: "event",
  CHG: "change",
  CODE: "code",
};
export const evidenceKind = (id: string): EvidenceKind | undefined =>
  KINDS[id.split("-")[0]];

/** Service connections seen in these cases, each once. */
export function serviceEdges(cases: Case[]): Edge[] {
  const edges = new Map<string, Edge>();
  for (const step of cases.flatMap((item) => item.tool_log))
    for (const edge of step.edges ?? [])
      if (edge.caller && edge.callee && edge.caller !== edge.callee)
        edges.set(`${edge.caller}>${edge.callee}`, edge);
  return [...edges.values()];
}

/** Only the connections that touch one of these services. */
export const edgesNear = (edges: Edge[], services: string[]) =>
  edges.filter(
    ({ caller, callee }) =>
      services.includes(caller) || services.includes(callee),
  );

/** Callers on the left, what they depend on to the right. Loops do not hang it. */
export function layoutServices(
  names: string[],
  edges: Edge[],
  gap = { x: 215, y: 76 },
) {
  const depth = new Map(names.map((name) => [name, 0]));
  for (let pass = 0; pass < names.length; pass++) {
    let moved = false;
    for (const { caller, callee } of edges) {
      const next = (depth.get(caller) ?? 0) + 1;
      if (next > (depth.get(callee) ?? 0) && next < names.length) {
        depth.set(callee, next);
        moved = true;
      }
    }
    if (!moved) break;
  }
  const columns = new Map<number, string[]>();
  for (const name of names) {
    const column = depth.get(name)!;
    columns.set(column, [...(columns.get(column) ?? []), name]);
  }
  const tallest = Math.max(1, ...[...columns.values()].map((c) => c.length));
  return [...columns.keys()]
    .sort((a, b) => a - b)
    .flatMap((column, x) => {
      const members = columns.get(column)!;
      return members.map((name, y) => ({
        name,
        x: x * gap.x,
        y: (y + (tallest - members.length) / 2) * gap.y,
      }));
    });
}

export interface Filters {
  query: string;
  state: "all" | "open" | "mine" | "done";
  severity: string;
  sort: "newest" | "oldest" | "severity";
}
const RANK: Record<string, number> = { critical: 0, high: 1, warning: 2 };
export function filterCases(cases: Case[], filters: Filters): Case[] {
  const terms = filters.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const found = cases.filter((item) => {
    const state = caseState(item);
    if (filters.state === "open" && !state.open) return false;
    if (filters.state === "done" && state.open) return false;
    if (filters.state === "mine" && !needsPerson(item)) return false;
    if (filters.severity !== "all" && item.severity !== filters.severity)
      return false;
    const text = [
      item.id,
      item.alert_name,
      alertTitle(item.alert_name),
      item.service,
      item.summary,
      state.label,
      ...item.causes.flatMap((c) => [c.service, causeLabel(c.cause_type)]),
    ]
      .join(" ")
      .toLowerCase();
    return terms.every((term) => text.includes(term));
  });
  const time = (item: Case) => Date.parse(item.firing_time) || 0;
  return found.sort((a, b) => {
    if (filters.sort === "oldest") return time(a) - time(b);
    if (filters.sort === "severity") {
      const gap = (RANK[a.severity] ?? 9) - (RANK[b.severity] ?? 9);
      if (gap) return gap;
    }
    return time(b) - time(a);
  });
}

/**
 * Requests that failed in one case. One bad call can fail in every service it
 * passes through, so this is the worst-hit service, not the sum of them all.
 */
export function failedRequests(item: Case): number | null {
  const counts = (item.impact?.services ?? [])
    .map((service) => service.failed_requests)
    .filter((count): count is number => count !== null);
  return counts.length ? Math.max(...counts) : null;
}

/** Minutes from the alert until a check showed that the fix worked. */
export function minutesToFix(item: Case): number | null {
  const code = item.code_fix;
  if (code?.status === "working" && code.settled_at) {
    const took = (Date.parse(code.settled_at) - Date.parse(item.firing_time)) / 60_000;
    return Number.isFinite(took) && took >= 0 ? took : null;
  }
  const fix = item.proposed_action;
  if (!fix || !recovered(fix)) return null;
  const end = Math.max(
    fix.recovery?.below_limit ? Date.parse(fix.recovery.checked_at) || 0 : 0,
    fix.recovery_confirmation?.recovered
      ? Date.parse(fix.recovery_confirmation.confirmed_at) || 0
      : 0,
  );
  const minutes = (end - Date.parse(item.firing_time)) / 60_000;
  return Number.isFinite(minutes) && minutes >= 0 ? minutes : null;
}

export function average(values: (number | null | undefined)[]): number | null {
  const known = values.filter((value): value is number =>
    Number.isFinite(value),
  );
  return known.length
    ? known.reduce((sum, value) => sum + value, 0) / known.length
    : null;
}

/** One decimal is enough to compare a reading with its limit. */
export const reading = (value: number, unit: string) =>
  `${Math.round(value * 10) / 10}${unit}`;

/** "26 Dec, 21:14" in UTC, like the times inside the evidence. */
export function when(iso: string | null | undefined): string {
  const date = new Date(iso ?? "");
  if (Number.isNaN(date.getTime())) return iso || "—";
  const month = date.toLocaleString("en-GB", {
    month: "short",
    timeZone: "UTC",
  });
  return `${date.getUTCDate()} ${month}, ${date.toISOString().slice(11, 16)}`;
}
export function duration(minutes: number | null): string {
  if (minutes === null) return "—";
  if (minutes < 1) return "under 1 min";
  if (minutes < 60) return `${Math.round(minutes)} min`;
  const hours = minutes / 60;
  return hours < 48 ? `${hours.toFixed(1)} h` : `${Math.round(hours / 24)} days`;
}

/** Where evidence comes from, and which investigation steps ask each source. */
export const SOURCES = [
  { name: "Prometheus", type: "Numbers", tools: ["get_metrics"], kinds: ["metric"] },
  { name: "Jaeger", type: "Requests", tools: ["get_traces", "get_service_graph"], kinds: ["trace"] },
  { name: "Loki", type: "Logs", tools: ["get_logs"], kinds: ["log"] },
  {
    name: "Kubernetes",
    type: "Cluster",
    tools: ["get_k8s_events", "get_recent_changes"],
    kinds: ["event", "change"],
  },
] as const;
export type SourceName = (typeof SOURCES)[number]["name"];
const asked = (step: Step, tools: readonly string[]) =>
  step.kind === "tool" && tools.includes(step.tool);

/**
 * How a source answered the newest incident that asked it, and which incident
 * last got an answer. Steps carry no clock time, so the incident dates them.
 */
export function sourceStatus(cases: Case[], name: SourceName) {
  const { tools } = SOURCES.find((source) => source.name === name)!;
  const newest = [...cases].sort(
    (a, b) => (Date.parse(b.firing_time) || 0) - (Date.parse(a.firing_time) || 0),
  );
  const last = newest.find((item) => item.tool_log.some((s) => asked(s, tools)));
  const step = last?.tool_log.findLast((s) => asked(s, tools));
  const answered = newest.find((item) =>
    item.tool_log.some((s) => asked(s, tools) && s.status === "ok"),
  );
  return {
    state: !step
      ? ("unused" as const)
      : step.status === "ok"
        ? ("answered" as const)
        : ("silent" as const),
    answered: answered ?? null,
  };
}

/** The reading that should look wrong if a service really has this fault. */
const SIGNATURE: Record<string, { match: RegExp; label: string }> = {
  latency: { match: /latenc|p95|duration/i, label: "response time" },
  oom: { match: /mem/i, label: "memory use" },
  cpu_saturation: { match: /cpu/i, label: "processor use" },
  pod_crash: { match: /restart/i, label: "restart count" },
};

/**
 * What backs one cause, what speaks against it and what nobody checked.
 * Uses the backend's own rule (proof_linker.py) for every cause, not just the first:
 * a fault whose telltale reading stayed normal is in doubt.
 */
export function causeEvidence(item: Case, cause: Cause) {
  const backing = [...new Set(cause.claims.flatMap((claim) => claim.exhibits))];
  const against: { id: string; text: string }[] = [];
  const missing: string[] = [];
  const sign = SIGNATURE[cause.cause_type];
  if (sign) {
    const readings = item.tool_log.filter(
      (step) =>
        step.tool === "get_metrics" &&
        step.exhibits.length > 0 &&
        step.args.service === cause.service &&
        sign.match.test(String(step.args.metric)),
    );
    if (!readings.length)
      missing.push(`The ${sign.label} of ${cause.service} was never read.`);
    else if (readings.every((step) => step.summary.includes("no anomaly")))
      for (const id of new Set(readings.flatMap((step) => step.exhibits)))
        against.push({
          id,
          text: `The ${sign.label} of ${cause.service} stayed normal.`,
        });
  }
  if (!backing.length)
    missing.push(
      `Nothing collected backs ${cause.service}: ${causeLabel(cause.cause_type).toLowerCase()}.`,
    );
  return { backing, against, missing };
}

/** Sources that were asked but gave no answer, so a cause there can't be ruled out. */
export const silentSources = (item: Case) =>
  SOURCES.filter(({ tools }) =>
    item.tool_log.some((step) => asked(step, tools) && step.status !== "ok"),
  ).map(({ name }) => name);

/** How much of a cause's evidence would be left without each source it cites. */
export function withoutSource(cause: Cause) {
  const ids = [...new Set(cause.claims.flatMap((claim) => claim.exhibits))];
  return SOURCES.flatMap(({ name, kinds }) => {
    const lost = ids.filter((id) =>
      (kinds as readonly string[]).includes(evidenceKind(id) ?? ""),
    ).length;
    return lost ? [{ name, lost, left: ids.length - lost }] : [];
  });
}

/** Saved requests that passed through a service, newest incident first. */
export function requestsThrough(cases: Case[], service: string) {
  return cases.flatMap((item) =>
    item.tool_log
      .filter(
        (step) =>
          step.tool === "get_traces" &&
          (step.args.service === service ||
            step.edges?.some((e) => e.caller === service || e.callee === service)),
      )
      .flatMap((step) => step.exhibits.map((id) => ({ id, item }))),
  );
}

/** One service's part in a request. Null when it does not appear in it. */
export function spansOf(record: TraceRecord, service: string) {
  const spans = record.spans.filter((span) => span.service === service);
  return spans.length
    ? {
        count: spans.length,
        longest: Math.max(...spans.map((span) => span.duration_ms)),
        failed: spans.filter((span) => span.status === "error").length,
      }
    : null;
}
