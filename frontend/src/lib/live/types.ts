/**
 * What the running backend serves under `/api` (backend/app/schemas.py).
 * The planned `/api/v1` shapes stay in `src/types/contracts.ts`.
 */
export type CaseStatus =
  | "new"
  | "investigating"
  | "diagnosed"
  | "confirmed"
  | "rejected"
  | "failed";

export interface Claim {
  text: string;
  exhibits: string[];
  status: "supported" | "hypothesis";
}
export interface Cause {
  rank: number;
  service: string;
  cause_type: string;
  summary: string;
  confidence: number;
  claims: Claim[];
}
export interface CorrectedCause {
  service: string;
  cause_type: string;
  summary: string;
}
export interface Edge {
  caller: string;
  callee: string;
}
export interface Step {
  step: number;
  kind: "tool" | "attempt" | "fallback" | "retry";
  tool: string;
  args: Record<string, unknown>;
  status: string;
  duration_ms: number;
  summary: string;
  exhibits: string[];
  attempt?: number | null;
  max_attempts?: number | null;
  edges: Edge[];
}
export interface TrialReading {
  service: string;
  metric: string;
  unit: string;
  limit: number;
  without_command: number;
  with_command: number;
}
export interface Trial {
  verdict: "recovers" | "does_not_recover" | "not_needed" | "makes_worse";
  summary: string;
  simulated_at: string;
  simulated_by: string;
  /** Only set when it recovers, and never for restart counts. */
  recovers_after_s: number | null;
  readings: TrialReading[];
}
export interface FixOption {
  title: string;
  command: string;
  proposed: boolean;
  /** Missing when the command does not work; `error` says why. */
  simulation: Trial | null;
  error: string | null;
}
/** Several fixes tried from the same moment, best first. */
export interface FixComparison {
  summary: string;
  compared_at: string;
  compared_by: string;
  options: FixOption[];
  left_out: string[];
}
export interface RecoveryCheck {
  service: string;
  metric: string;
  unit: string;
  limit: number;
  checked_at: string;
  values: number[];
  below_limit: boolean;
}
export interface RecoveryConfirmation {
  recovered: boolean;
  note: string;
  confirmed_by: string;
  confirmed_at: string;
}
export interface Fix {
  id: string;
  description: string;
  command: string | null;
  status: "none" | "pending" | "dry_run_ready" | "approved" | "blocked";
  simulation: Trial | null;
  /** The reviewer who picked it from a comparison. */
  chosen_by?: string | null;
  recovery: RecoveryCheck | null;
  recovery_confirmation: RecoveryConfirmation | null;
  dry_run_output: string | null;
  block_reason: string | null;
  rejected_reason: string | null;
  approved_by: string | null;
  approval_reason: string | null;
  blocked_by: string | null;
  executed_at: string | null;
  execution_output: string | null;
}
export interface Review {
  decision: "accept" | "correct" | "reject";
  reason: string;
  corrected_cause: CorrectedCause | null;
  reviewer: string;
  timestamp: string;
}
export interface ServiceImpact {
  service: string;
  status: "failing" | "recovered" | "no_extra_failures" | "no_data";
  failed_requests: number | null;
  total_requests: number | null;
  error_rate_pct: number | null;
}
/** What Exhibit did with an incident by itself. */
export interface Automation {
  status: "working" | "watching" | "fixed" | "handed_over";
  step: string;
  started_at: string;
  finished_at: string | null;
  reason: string | null;
  checks: { label: string; ok: boolean; detail: string }[];
}
export interface Autopilot {
  available: boolean;
  running: boolean;
  changed_by: string | null;
  changed_at: string | null;
  reason: string | null;
  limits: string[];
}
export interface Case {
  initial_suggestion?: string | null;
  source_ref?: { exhibit_id: string; repository: string; revision: string } | null;
  source_review?: {
    exhibit_id: string;
    repository: string;
    revision: string;
    path: string;
    line: number;
    signal: string;
    runtime: string[];
    suggestion: string | null;
  } | null;
  automation?: Automation | null;
  review_before_dry_run?: boolean;
  id: string;
  alert_name: string;
  service: string;
  metric: string;
  threshold: string;
  observed_value: string;
  firing_time: string;
  status: CaseStatus;
  severity: string;
  summary: string;
  metrics: {
    time_to_diagnosis_s: number;
    tool_calls: number;
    attempts: number;
    cost_usd: number;
    api_requests: number;
    model: string;
  } | null;
  tool_log: Step[];
  causes: Cause[];
  unknowns: string[];
  timeline: { time: string; text: string; exhibits: string[] }[];
  proposed_action: Fix | null;
  fix_comparison?: FixComparison | null;
  code_fix?: CodeFix | null;
  action_log: {
    event: "dry_run" | "approved" | "blocked" | "failed";
    actor: string;
    timestamp: string;
    note: string | null;
  }[];
  reviews: Review[];
  corrected_cause: CorrectedCause | null;
  submitted_by: string | null;
  data_source: "cluster" | "simulated";
  similar_incidents: {
    id: string;
    service: string;
    cause_type: string;
    summary: string;
    confirmed_at: string;
  }[];
  /** Missing on incidents saved before this was recorded. */
  decision_source?: "memory" | "model" | null;
  solved_like?: string | null;
  inconclusive: boolean;
  adversarial_check: { status: "passed" | "warning"; note: string } | null;
  impact: { measured_at: string; services: ServiceImpact[] } | null;
  error: string | null;
}
export interface RunStep {
  id: number;
  incident_id: string;
  action_id: string;
  kind: "simulation" | "comparison" | "dry_run" | "execute" | "recovery_check";
  status: "running" | "succeeded" | "failed" | "interrupted";
  actor: string;
  command: string | null;
  started_at: string;
  finished_at: string | null;
  detail: string | null;
}
export interface OpenStep {
  transaction: RunStep;
  reason: "stuck" | "outcome_unknown" | "recovery_not_confirmed";
  next_step: string;
}
export type Settlement = "ran" | "did_not_run" | "recovered" | "not_recovered";
export interface Config {
  ai_providers?: Record<string, string[]>;
  data_source: "cluster" | "simulated";
  models: string[];
  reviewers_configured: boolean;
  /** The GitHub repository behind a service. Missing on an older backend. */
  repositories?: Record<string, string>;
}
export interface Health {
  service: string;
  time: string;
  source: string;
  metrics: Record<
    string,
    {
      status: "ok" | "empty" | "stale" | "unavailable";
      value?: number | null;
      unit?: string;
    }
  >;
}
export interface LabState {
  active: boolean;
  options: Record<string, string>;
  incident: string | null;
  status: CaseStatus | null;
  can_reveal: boolean;
}
export interface LabAnswer {
  name: string;
  service: string;
  cause_type: string;
  rank: number | null;
  inconclusive: boolean;
}
export interface Score {
  top1_accuracy: number;
  top3_accuracy: number;
  median_time_s: number;
  tokens_per_incident: number;
  cost_per_incident_usd: number;
}
export interface Evaluation {
  run_id: string;
  model: string;
  scenarios_count: number;
  runs_per_scenario: number;
  summary: { exhibit: Score; baseline: Score };
  scenarios: {
    id: string;
    name: string;
    target_service: string;
    exhibit_top1: boolean;
    baseline_top1: boolean;
  }[];
}
interface Record_<T extends string> {
  id: string;
  type: T;
  title: string;
  service?: string;
}
export interface MetricRecord extends Record_<"metric"> {
  unit: string;
  baseline: string;
  anomaly_peak: string | null;
  threshold: number | null;
  series: { time: string; value: number; anomaly: boolean }[];
}
export interface TraceRecord extends Record_<"trace"> {
  trace_id: string;
  total_duration_ms: number;
  spans: {
    span_id: string;
    service: string;
    operation: string;
    start_ms: number;
    duration_ms: number;
    status: string;
    note?: string | null;
  }[];
}
export interface LogRecord extends Record_<"log"> {
  lines: {
    timestamp: string;
    level: string;
    pod: string;
    count: number;
    message: string;
  }[];
}
export interface EventRecord extends Record_<"event"> {
  events: {
    time: string;
    type: string;
    reason: string;
    object: string;
    message: string;
  }[];
}
export interface ChangeRecord extends Record_<"change"> {
  revision: number;
  timestamp: string;
  actor: string;
  diff: { key: string; before: string | null; after: string | null }[];
}
/** A change of one file, from its dry run to the check after the deployment. */
export interface CodeFix {
  id: string;
  status:
    | "checked" | "blocked" | "opening" | "failed" | "open"
    | "closed" | "merged" | "working" | "not_working";
  path: string;
  diff: string;
  reason: string;
  author: string;
  decided_by: string | null;
  pull_number: number | null;
  pull_url: string | null;
  tests: "none" | "running" | "passed" | "failed" | null;
  check: {
    checked_at: string;
    code_changed: boolean | null;
    answers: boolean | null;
    deployed: boolean | null;
    running_revision?: string | null;
  } | null;
  settled_by: string | null;
  settled_at?: string | null;
  note: string | null;
}
export interface CodeRecord extends Record_<"code"> {
  repository: string;
  revision: string;
  files_read: number;
  snippets: { path: string; start: number; end: number; code: string; url: string }[];
}
export type EvidenceRecord =
  | MetricRecord
  | TraceRecord
  | LogRecord
  | EventRecord
  | ChangeRecord
  | CodeRecord;
