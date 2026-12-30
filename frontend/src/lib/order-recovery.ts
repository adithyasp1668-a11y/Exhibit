import type {
  ActionRecord,
  AuditEntry,
  Incident,
  Transaction,
} from "../types/contracts";

/** Where one paid but unshipped order stands. Each step needs the one before it. */
export type Stage =
  | "investigate"
  | "watching"
  | "review"
  | "rejected"
  | "blocked"
  | "preview"
  | "decide"
  | "run"
  | "check"
  | "done";

const RUNNING = ["executing", "verifying", "unknown"];

/** The plan that counts now. A sent one always wins: it must never be sent twice. */
export function currentAction(actions: ActionRecord[]): ActionRecord | null {
  return (
    actions.find((action) => action.state === "verified") ??
    actions.find((action) => RUNNING.includes(action.state)) ??
    actions.find((action) => action.state === "approved") ??
    actions[0] ??
    null
  );
}

/** Seconds left to use a plan. The backend decides; this only keeps the screen honest. */
export const secondsLeft = (action: ActionRecord, now: number) =>
  Math.max(0, Math.ceil((Date.parse(action.expires_at) - now) / 1000));

function uncertainDispatch(order: Transaction) {
  return order.state === "manual_review" || order.events.some(
    (event) => event.dispatch_state === "unknown" || event.event_type === "SHIPPING_OUTCOME_UNKNOWN",
  );
}

export function orderStage(
  item: Incident,
  order: Transaction,
  action: ActionRecord | null,
  now: number,
): Stage {
  if (action?.state === "verified") return "done";
  if (action && RUNNING.includes(action.state)) return "check";
  if (uncertainDispatch(order)) return "blocked";
  if (item.status === "investigating") return "watching";
  if (!item.finding) return "investigate";
  if (!item.review) return "review";
  if (item.review.decision === "reject") return "rejected";
  if (action && secondsLeft(action, now) > 0) {
    if (action.state === "approved") return "run";
    if (action.state === "pending") return "decide";
  }
  // An approved plan holds the order until it runs out, so one that just did frees it.
  return order.eligible || action?.state === "approved" ? "preview" : "blocked";
}

/** The backend only lets the person who approved a plan run it. */
export const approver = (audit: AuditEntry[]) =>
  audit.findLast((entry) => entry.state === "approved")?.actor_id ?? null;

/** Exactly this order, this receipt and this rejection. Null when it can't be tied down. */
export function retryRequest(item: Incident, order: Transaction) {
  const rejected = order.events.find(
    (event) => event.event_type === "SHIPPING_REJECTED",
  );
  if (!item.review || item.review.decision === "reject" || !order.eligible ||
      uncertainDispatch(order) || !rejected || !order.receipt_ref) return null;
  return {
    kind: "retry_shipping" as const,
    environment_id: item.environment_id,
    target: {
      environment_id: item.environment_id,
      namespace: "boutique",
      service: "shippingservice",
    },
    parameters: {
      transaction_id: order.transaction_id,
      receipt_ref: order.receipt_ref,
      rejected_event_id: rejected.event_id,
      order_revision: order.revision,
    },
    incident_id: item.incident_id,
    review_id: item.review.review_id,
    evidence_version: item.evidence_version,
  };
}
