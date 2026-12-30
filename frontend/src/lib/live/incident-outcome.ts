import type { IncidentRecoveryDetail } from "../recovery";
import type { Case, Health } from "./types";

/** A successful service check cannot establish the outcome of a customer operation. */
export function customerOutcome(record: IncidentRecoveryDetail): {
  label: string;
  transactions: string[];
  recoveredAt?: string;
} {
  const transactions = [...new Set(
    record.timeline.flatMap((event) => event.transaction_id ? [event.transaction_id] : []),
  )];
  if (record.business_state === "manual_review")
    return { label: "Outcome unknown · reconcile before retrying", transactions };
  if (record.orders_open || record.business_state === "open")
    return { label: "Still awaiting completion", transactions };
  if (record.business_state === "recovered" && record.business_recovered_at)
    return { label: "Recovery recorded", transactions, recoveredAt: record.business_recovered_at };
  return {
    label: record.business_state === "not_affected" ? "No impact recorded" : "Outcome unconfirmed",
    transactions,
  };
}

/** The health endpoint dates the check, not each individual metric. */
export function metricStatus(health: Health, metric: string, now: number) {
  const checked = Date.parse(health.time);
  if (!Number.isFinite(checked) || now - checked > 90_000) return "Stale";
  const sample = health.metrics[metric];
  if (!sample || sample.status === "empty") return "No reading";
  if (sample.status === "unavailable") return "Unavailable";
  if (sample.status === "stale") return "Stale";
  return sample.value == null ? "No reading" : `${sample.value} ${sample.unit ?? ""}`.trim();
}

export function diagnosisBlock(item: Case) {
  if (item.status === "rejected" || item.corrected_cause)
    return "The proposed cause was rejected or corrected. A new proposal is required.";
  if (item.proposed_action?.status === "blocked")
    return item.proposed_action.block_reason || "A reviewer blocked this change.";
  if (item.inconclusive || !item.causes[0]?.claims.some(
    (claim) => claim.status === "supported" && claim.exhibits.length > 0,
  )) return "A cited diagnosis is required.";
  if (item.status !== "confirmed") return "An engineer must review the cause first.";
  return null;
}

export function deploymentBlock(item: Case, operator: string | null) {
  const blocked = diagnosisBlock(item);
  if (blocked) return blocked;
  if (!operator) return "An operator must approve this change.";
  if (item.code_fix?.status !== "checked") return "A successful code dry run is required.";
  if (operator === item.code_fix.author || operator === item.submitted_by)
    return "Another operator must approve this change.";
  return null;
}
