import type { Tone } from "./live/cases";
import type { V2Check, V2Outcome } from "./v2/types";

export type TransactionState =
  | "complete"
  | "incomplete"
  | "in_progress"
  | "uncertain";
export type StepStatus =
  | "succeeded"
  | "rejected"
  | "timed_out"
  | "conflicting"
  | "not_reported";
export type WorkflowTransaction = {
  transaction_id: string;
  environment?: string;
  workflow: string;
  workflow_version: number;
  updated_at: string;
  state: TransactionState;
  reason: string;
  failed_step: string | null;
  missing_sequences: number[];
  steps: { name: string; status: StepStatus }[];
  recovery_available: boolean;
  outcome?: V2Outcome | null;
  settled?: boolean;
  incident_id?: string | null;
};
export type WorkflowEvent = {
  event_id: string;
  sequence: number;
  operation: string;
  status: "succeeded" | "rejected" | "timed_out";
  occurred_at: string;
  evidence_ref: string;
  source: string;
  received_at: string;
};
export type WorkflowDetail = WorkflowTransaction & {
  timeline: WorkflowEvent[];
  conflicts: (WorkflowEvent & { reason: string })[];
  retry?: { allowed: boolean; checks: V2Check[] };
};
export type WorkflowList = {
  workspace: string;
  items: WorkflowTransaction[];
  total: number;
};

export const STATE: Record<TransactionState, [Tone, string]> = {
  complete: ["good", "Complete"],
  incomplete: ["bad", "Incomplete"],
  in_progress: ["wait", "In progress"],
  uncertain: ["act", "Needs review"],
};
export const STEP: Record<StepStatus, [Tone, string]> = {
  succeeded: ["good", "Succeeded"],
  rejected: ["bad", "Rejected"],
  timed_out: ["act", "Outcome unknown"],
  conflicting: ["act", "Reports disagree"],
  not_reported: ["quiet", "No report"],
};

/** A transaction ID is unique only within its workflow. */
export const keyOf = (item: { workflow: string; transaction_id: string }) =>
  `${item.workflow}/${item.transaction_id}`;

/** What needs a person first. The backend's order is kept within each group. */
export function byAttention<T extends { state: TransactionState }>(items: T[]) {
  const order = ["uncertain", "incomplete", "in_progress", "complete"];
  return [...items].sort(
    (a, b) => order.indexOf(a.state) - order.indexOf(b.state),
  );
}
