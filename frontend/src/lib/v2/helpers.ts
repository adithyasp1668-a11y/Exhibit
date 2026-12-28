import type { Role } from "../../types/contracts.ts";
import type { Tone } from "../live/cases.ts";
import type {
  V2Change,
  V2Evidence,
  V2Incident,
  V2Plan,
  V2PlanState,
  V2Policy,
  V2Risk,
  V2ServiceSample,
  V2ServiceSnapshot,
  V2SettlementOutcome,
} from "./types.ts";

export type ActorLike = { name: string; roles: readonly Role[] } | null | undefined;

export const INVESTIGATION_LABEL: Record<
  V2Incident["investigation"]["status"],
  [Tone, string]
> = {
  waiting: ["wait", "Waiting"],
  running: ["busy", "Investigating"],
  done: ["good", "Report ready"],
  failed: ["bad", "Investigation failed"],
};

export const SERVICE_STATE_LABEL: Record<V2Incident["service_state"], [Tone, string]> = {
  healthy: ["good", "Healthy"],
  failing: ["bad", "Failing"],
  unknown: ["quiet", "Unknown"],
};

export const BUSINESS_STATE_LABEL: Record<V2Incident["business_state"], [Tone, string]> = {
  settled: ["good", "All settled"],
  open: ["act", "Unresolved"],
};

export const RISK_LABEL: Record<V2Risk, [Tone, string]> = {
  low: ["good", "Low risk"],
  medium: ["wait", "Medium risk"],
  high: ["bad", "High risk"],
  unknown: ["quiet", "Unknown risk"],
};

export const POLICY_MODE_LABEL: Record<V2Policy["mode"], [Tone, string]> = {
  observe: ["quiet", "Read-only (observe)"],
  recommend: ["wait", "Propose & test (recommend)"],
  controlled: ["act", "Controlled execution"],
};

export const PLAN_STATE_LABEL: Record<V2PlanState, [Tone, string, string]> = {
  blocked: ["bad", "Blocked", "A pre-approval test failed or a limit was not met."],
  proposed: ["act", "Awaiting review", "Tests passed; waiting for reviewer approval or rejection."],
  approved: ["wait", "Approved · not sent", "Signed by a reviewer and waiting for an operator to send it once."],
  rejected: ["bad", "Rejected", "A reviewer rejected this plan."],
  expired: ["quiet", "Expired", "The approval window elapsed. Propose a fresh plan if still needed."],
  invalidated: ["quiet", "Invalidated", "The policy changed or the approver lost access."],
  executing: ["busy", "Deploying", "Sent to the executor once. Waiting for its response."],
  unknown: ["act", "Outcome unknown", "The executor response was lost. Blocks further changes for this service until reconciled."],
  failed: ["bad", "Not applied", "The executor confirmed the change was not applied."],
  applied: ["wait", "Applied · awaiting proof", "Executor reported applied. Independent post-change checks have not verified recovery yet."],
  verified: ["good", "Verified recovery", "Independent fresh readings confirmed the change and two healthy request checks."],
  not_recovered: ["bad", "Not recovered", "Independent readings after the grace window did not confirm recovery."],
};

export const hasRole = (actor: ActorLike, role: Role): boolean =>
  Boolean(actor && actor.roles.includes(role));

export function describeChange(
  change: V2Change,
  baseRevision?: string,
): {
  kindLabel: string;
  target: string;
  before: string;
  after: string;
  summary: string;
} {
  if (change.type === "set_config") {
    return {
      kindLabel: "Configuration change",
      target: change.key,
      before: change.from_value,
      after: change.to_value,
      summary: `${change.key}: ${change.from_value} -> ${change.to_value}`,
    };
  }
  return {
    kindLabel: "Revision deployment",
    target: "Deployed revision",
    before: baseRevision ?? "Current revision",
    after: change.revision,
    summary: `Deploy ${shortRev(change.revision)}`,
  };
}

export function shortRev(revision: string | null | undefined): string {
  if (!revision) return "—";
  if (revision.startsWith("sha256:") && revision.length > 19) {
    return `${revision.slice(0, 19)}…`;
  }
  if (/^[0-9a-f]{40}$/i.test(revision)) return revision.slice(0, 10);
  return revision;
}

export function canReviewIncident(incident: V2Incident, actor: ActorLike): {
  allowed: boolean;
  reason?: string;
} {
  if (!actor) return { allowed: false, reason: "Sign in to review this incident." };
  if (!hasRole(actor, "reviewer"))
    return { allowed: false, reason: "Reviewer role required to submit a diagnosis review." };
  if (incident.status === "closed")
    return { allowed: false, reason: "This incident is closed." };
  if (incident.investigation.status === "running")
    return { allowed: false, reason: "Wait for the running investigation to finish." };
  return { allowed: true };
}

export function canProposePlan(
  incident: V2Incident,
  policy: V2Policy | null | undefined,
  actor: ActorLike,
): { allowed: boolean; reason?: string } {
  if (!actor) return { allowed: false, reason: "Sign in as an operator to propose a plan." };
  if (!hasRole(actor, "operator"))
    return { allowed: false, reason: "Operator role required to propose a recovery plan." };
  if (incident.status === "closed")
    return { allowed: false, reason: "This incident is closed." };
  if (!policy)
    return { allowed: false, reason: "Environment policy is unavailable." };
  if (policy.mode === "observe")
    return { allowed: false, reason: `${policy.environment} policy is read-only (observe).` };
  if (!policy.executor_connected)
    return { allowed: false, reason: "No executor is connected for this environment." };
  if (!policy.services.length || !policy.changes.length)
    return { allowed: false, reason: "Policy does not allow any services or change types here." };
  return { allowed: true };
}

export type PlanActions = {
  canApprove: boolean;
  approveReason?: string;
  canReject: boolean;
  rejectReason?: string;
  canExecute: boolean;
  executeReason?: string;
  canVerify: boolean;
  verifyReason?: string;
  reconcileOutcomes: V2SettlementOutcome[];
  reconcileReason?: string;
};

/** Exact UI action availability mirroring backend/app/v2/plans.py and sessions.py. */
export function planActions(
  plan: V2Plan,
  policy: V2Policy | null | undefined,
  actor: ActorLike,
  nowMs = Date.now(),
): PlanActions {
  const isReviewer = hasRole(actor, "reviewer");
  const isOperator = hasRole(actor, "operator");
  const open = plan.state === "proposed" || plan.state === "approved";
  const expiresMs = Date.parse(plan.expires_at);
  const expired = Number.isFinite(expiresMs) && nowMs >= expiresMs;
  const checksFailed = plan.checks.some((item) => !item.ok);
  const separateBlocked = Boolean(
    policy?.separate_approver && actor && actor.name === plan.proposed_by,
  );
  const policyChanged = Boolean(policy && policy.policy_revision !== plan.policy_revision);
  const modeBlocks = Boolean(policy && policy.mode !== "controlled");

  let canApprove = false;
  let approveReason: string | undefined;
  if (!actor) approveReason = "Sign in as a reviewer to approve.";
  else if (!isReviewer) approveReason = "Reviewer role required to approve.";
  else if (plan.state !== "proposed") approveReason = `Plan is ${PLAN_STATE_LABEL[plan.state][1].toLowerCase()}.`;
  else if (expired) approveReason = "Plan window expired. Propose a new plan.";
  else if (separateBlocked) approveReason = "A different reviewer must approve a plan you proposed.";
  else if (policyChanged) approveReason = "Policy changed since this plan was proposed.";
  else if (modeBlocks) approveReason = "Environment policy is not in controlled mode.";
  else if (checksFailed) approveReason = "One or more readiness checks are currently failing.";
  else canApprove = true;

  let canReject = false;
  let rejectReason: string | undefined;
  if (!actor) rejectReason = "Sign in as a reviewer to reject.";
  else if (!isReviewer) rejectReason = "Reviewer role required to reject.";
  else if (!open) rejectReason = `Plan is already ${PLAN_STATE_LABEL[plan.state][1].toLowerCase()}.`;
  else canReject = true;

  let canExecute = false;
  let executeReason: string | undefined;
  if (!actor) executeReason = "Sign in as an operator to send this plan.";
  else if (!isOperator) executeReason = "Operator role required to execute.";
  else if (plan.state !== "approved") executeReason = plan.dispatched_at ? "Already sent once." : "Approval is required before sending.";
  else if (expired) executeReason = "Plan window expired.";
  else if (policyChanged) executeReason = "Policy changed since this plan was proposed.";
  else if (modeBlocks) executeReason = "Environment policy is not in controlled mode.";
  else if (checksFailed) executeReason = "One or more readiness checks are currently failing.";
  else canExecute = true;

  let canVerify = false;
  let verifyReason: string | undefined;
  if (!actor) verifyReason = "Sign in as an operator to check verification.";
  else if (!isOperator) verifyReason = "Operator role required to run verification check.";
  else if (plan.state !== "applied") verifyReason = "Only applied plans wait for verification.";
  else canVerify = true;

  const reconcileOutcomes: V2SettlementOutcome[] =
    plan.state === "unknown"
      ? ["applied", "not_applied"]
      : plan.state === "applied"
        ? ["not_recovered"]
        : [];
  let reconcileReason: string | undefined;
  if (reconcileOutcomes.length && !actor) {
    reconcileReason = "Sign in as an operator to reconcile this outcome.";
  } else if (reconcileOutcomes.length && !isOperator) {
    reconcileReason = "Operator role required to reconcile.";
  }
  const allowedReconcile = actor && isOperator ? reconcileOutcomes : [];

  return {
    canApprove,
    approveReason,
    canReject,
    rejectReason,
    canExecute,
    executeReason,
    canVerify,
    verifyReason,
    reconcileOutcomes: allowedReconcile,
    reconcileReason,
  };
}

/**
 * Best-effort filter for observations eligible to reconcile a dispatched plan.
 * Note: backend/app/v2/plans.py strictly checks `received_at > dispatched_at`,
 * while contract.py's Evidence model does not yet expose `received_at`.
 */
export function postDispatchEvidence(
  evidence: V2Evidence[],
  plan: Pick<V2Plan, "service" | "check_service" | "dispatched_at">,
): V2Evidence[] {
  if (!plan.dispatched_at) return [];
  const sentMs = Date.parse(plan.dispatched_at);
  if (!Number.isFinite(sentMs)) return [];
  const services = new Set([plan.service, plan.check_service]);
  return evidence.filter((item) => {
    if (item.kind === "event") return false;
    if (!item.service || !services.has(item.service)) return false;
    const seenMs = Date.parse(item.observed_at);
    return Number.isFinite(seenMs) && seenMs >= sentMs;
  });
}

export function canCloseIncident(
  incident: V2Incident & { close_checks: { ok: boolean }[] },
  actor: ActorLike,
): { allowed: boolean; reason?: string } {
  if (!actor) return { allowed: false, reason: "Sign in as an operator to close this incident." };
  if (!hasRole(actor, "operator"))
    return { allowed: false, reason: "Operator role required to close an incident." };
  if (incident.status === "closed")
    return { allowed: false, reason: "Already closed." };
  if (incident.close_checks.some((check) => !check.ok))
    return { allowed: false, reason: "All close checks must pass before closing." };
  return { allowed: true };
}

export const CUSTOMWORKS_PROBE_NAME = "customworks-catalog-probe";

export function isSyntheticProbe(serviceName: string): boolean {
  return serviceName === CUSTOMWORKS_PROBE_NAME || serviceName.endsWith("-probe");
}

export function snapshotAgeLabel(sampledAt: string, nowMs = Date.now()): string {
  const parsed = Date.parse(sampledAt);
  if (!Number.isFinite(parsed)) return "Age unknown";
  const seconds = Math.max(0, Math.round((nowMs - parsed) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ago`;
}

export function snapshotStatus(
  snapshot: Pick<V2ServiceSnapshot, "stale" | "sampled_at">,
  sample: V2ServiceSample,
  nowMs = Date.now(),
): { tone: Tone; label: string; detail: string } {
  const parsed = Date.parse(snapshot.sampled_at);
  const expired = Number.isFinite(parsed) && nowMs - parsed > 90_000;
  if (snapshot.stale || expired) {
    return {
      tone: "wait",
      label: "Stale",
      detail: `Older than 90s (${snapshotAgeLabel(snapshot.sampled_at, nowMs)}).`,
    };
  }
  if (sample.unavailable) {
    return {
      tone: "bad",
      label: "Unavailable",
      detail: "Source reported this service could not be reached.",
    };
  }
  const hasAnyMetric =
    sample.requests_per_second !== null ||
    sample.error_percent !== null ||
    sample.p95_ms !== null;
  if (!hasAnyMetric) {
    return {
      tone: "quiet",
      label: "No data",
      detail: "No numeric readings were reported in this sample.",
    };
  }
  if (isSyntheticProbe(sample.service)) {
    const failing = (sample.error_percent ?? 0) > 0;
    return failing
      ? {
          tone: "bad",
          label: "Probe failing",
          detail: "Synthetic catalogue probe recorded errors (not user throughput).",
        }
      : {
          tone: "good",
          label: "Current · probe",
          detail: "Synthetic check passing (does not measure live user traffic).",
        };
  }
  if (sample.requests_per_second === 0) {
    return {
      tone: "quiet",
      label: "No traffic",
      detail: "Connected, zero requests/s reported.",
    };
  }
  return {
    tone: "good",
    label: "Current",
    detail: "Fresh reading within the last 90s.",
  };
}

export function formatMetricValue(value: number | null | undefined, digits = 2): string {
  return value == null || Number.isNaN(value) ? "—" : value.toFixed(digits);
}
