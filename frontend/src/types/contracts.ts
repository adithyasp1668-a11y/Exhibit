/**
 * Canonical Exhibit Integration Spec v1.0 types (§§09–15, §21).
 * The browser side of docs/contracts/openapi-1.0.json.
 */

export type ContractVersion = "1.0";

export type Role = "viewer" | "reviewer" | "operator" | "lab_operator";

export type Severity = "critical" | "high" | "medium" | "low";

export type CaseStatus =
  | "open"
  | "investigating"
  | "awaiting_review"
  | "reviewed"
  | "partially_recovered"
  | "resolved"
  | "closed_no_fault";

export type FindingOutcome = "provisional" | "inconclusive" | "unavailable";

export type ModelStatus =
  | "ok"
  | "unconfigured"
  | "quota_exhausted"
  | "timeout"
  | "invalid_output"
  | "unavailable";

export type JobState = "queued" | "running" | "completed" | "failed";

export type EvidenceSource =
  | "prometheus"
  | "loki"
  | "jaeger"
  | "kubernetes"
  | "journal";

export type EvidenceStatus = "ok" | "empty" | "stale" | "unavailable";

export type ServiceState =
  | "healthy"
  | "degraded"
  | "unavailable"
  | "stale"
  | "unknown";

export type MatrixVerdict =
  | "supports"
  | "contradicts"
  | "neutral"
  | "unknown";

export type ReviewDecision = "confirm" | "correct" | "reject";

export type ActionKind =
  | "inject_fault"
  | "restore_service"
  | "retry_shipping"
  | "cleanup_lab";

export type ActionState =
  | "pending"
  | "approved"
  | "blocked"
  | "expired"
  | "invalidated"
  | "executing"
  | "verifying"
  | "verified"
  | "failed"
  | "unknown";

export type DispatchState =
  | "not_started"
  | "rejected_before_dispatch"
  | "dispatched"
  | "acknowledged"
  | "unknown";

export type TransactionState =
  | "started"
  | "unpaid"
  | "paid"
  | "shipping_pending"
  | "incomplete"
  | "manual_review"
  | "recovered"
  | "confirmed";

export type StreamEventName =
  | "job.started"
  | "tool.finished"
  | "evidence.added"
  | "finding.ready"
  | "review.saved"
  | "impact.changed"
  | "action.changed"
  | "verification.updated"
  | "job.failed"
  | "reset";

export interface ApiErrorPayload {
  code: string;
  message: string;
  request_id: string;
  retryable: boolean;
}

export interface ListResponse<T> {
  items: T[];
  next_cursor: string | null;
}

export interface SessionInfo {
  actor_id: string;
  roles: Role[];
  csrf_token: string;
}

export interface IntegrationStatus {
  source: EvidenceSource | "alertmanager" | "lab_adapter";
  status: EvidenceStatus;
  last_sample_at: string | null;
  checked_at: string;
  reason: string | null;
}

export interface ModelUsage {
  calls: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  retries: number | null;
  elapsed_ms: number | null;
}

export interface Hypothesis {
  hypothesis_id: string;
  service: string;
  fault_type: string;
  rationale: string;
  supporting_ids: string[];
  contradicting_ids: string[];
  uncertainty: string;
}

export interface MatrixEntry {
  hypothesis_id: string;
  evidence_id: string;
  verdict: MatrixVerdict;
  predicate: string;
}

export interface SensitivityResult {
  omitted_source: EvidenceSource | null;
  omitted_evidence_id: string | null;
  lead_id: string | null;
  outcome: "stable" | "changed" | "inconclusive";
}

export interface Finding {
  outcome: FindingOutcome;
  hypotheses: Hypothesis[];
  lead_id: string | null;
  matrix: MatrixEntry[];
  critical_ids: string[];
  contradictions: string[];
  missing_checks: string[];
  next_check: string | null;
  sensitivity: SensitivityResult[];
  model_status: ModelStatus;
  model_id: string | null;
  usage: ModelUsage;
  summary: string;
}

export interface ReviewCorrection {
  service: string;
  fault_type: string;
  evidence_ids: string[];
}

export interface Review {
  review_id: string;
  actor_id: string;
  decision: ReviewDecision;
  reason: string;
  correction: ReviewCorrection | null;
  evidence_version: number;
  created_at: string;
}

export interface ExposureByCurrency {
  currency: string;
  amount_minor: number;
  incomplete_count: number;
  uncertain_count: number;
  eligible_count: number;
}

export interface VerificationState {
  service_state: "pending" | "healthy" | "failed" | "unknown";
  transaction_state: "pending" | "recovered" | "no_impact" | "manual_review";
}

export interface Incident {
  incident_id: string;
  environment_id: string;
  title: string;
  service: string;
  severity: Severity;
  status: CaseStatus;
  opened_at: string;
  case_version: number;
  evidence_version: number;
  alert_ids: string[];
  trace_ids: string[];
  job_id: string | null;
  finding: Finding | null;
  review: Review | null;
  exposure: ExposureByCurrency[];
  verification: VerificationState;
}

export interface EvidenceRecord {
  evidence_id: string;
  incident_id: string;
  evidence_version: number;
  source: EvidenceSource;
  service: string;
  namespace: string;
  query: string;
  window_start: string;
  window_end: string;
  observed_at: string | null;
  received_at: string;
  status: EvidenceStatus;
  value: number | string | null;
  unit: string | null;
  excerpt: string;
  source_ref: string;
  trace_id: string | null;
  span_id: string | null;
}

export interface TraceSpan {
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  service: string;
  operation: string;
  started_at: string;
  duration_ms: number;
  status: "ok" | "error" | "unknown";
  evidence_id: string;
}

export interface TraceResponse {
  trace_id: string;
  spans: TraceSpan[];
  partial: boolean;
}

export interface ServiceSummary {
  service: string;
  state: ServiceState;
  last_sample_at: string | null;
  evidence_ids: string[];
}

export interface TransactionEvent {
  schema_version: ContractVersion;
  event_id: string;
  environment_id: string;
  transaction_id: string;
  trace_id: string;
  sequence: number;
  event_type: string;
  service: string;
  operation: string;
  observed_at: string;
  amount_minor: number | null;
  currency: string;
  receipt_ref: string | null;
  tracking_ref: string | null;
  reason_code: string | null;
  retry_of: string | null;
  dispatch_state: DispatchState;
}

export interface Transaction {
  transaction_id: string;
  trace_id: string;
  incident_id: string | null;
  state: TransactionState;
  /** How many events arrived in order. A retry is approved for exactly this one. */
  revision: number;
  amount_minor: number | null;
  currency: string;
  receipt_ref: string | null;
  tracking_ref: string | null;
  eligible: boolean;
  eligibility_reason: string;
  updated_at: string;
  events: TransactionEvent[];
}

export interface ActionTarget {
  environment_id: string;
  namespace: string;
  service: string;
}

export interface ActionRecord {
  action_id: string;
  plan_version: number;
  kind: ActionKind;
  target: ActionTarget;
  parameters: Record<string, string | number | boolean | null>;
  scope: string;
  effect: string;
  preconditions: string[];
  evidence_version: number | null;
  target_revision: string;
  expires_at: string;
  state: ActionState;
  verification: VerificationState | null;
}

export interface AuditEntry {
  action_id: string;
  actor_id: string;
  occurred_at: string;
  state: ActionState | "denied";
  reason: string;
  target: ActionTarget;
}

export interface StreamEnvelope<TPayload = Record<string, unknown>> {
  id: number;
  event: StreamEventName;
  incident_id: string;
  case_version: number;
  occurred_at: string;
  payload: TPayload;
}

export interface EvaluationAttempt {
  attempt_id: string;
  incident_id: string;
  scenario_id: string | null;
  system: "exibit" | "baseline" | "holmesgpt";
  model_id: string | null;
  top1_correct: boolean | null;
  top3_correct: boolean | null;
  abstained: boolean;
  model_status: ModelStatus;
  usage: ModelUsage;
  created_at: string;
}
