/** TypeScript mirror of V2 contract 2.2: backend/app/v2/contract.py and docs/contracts/v2.md. */

export type V2Check = {
  check: string;
  ok: boolean;
  detail: string;
};

export type V2ProbeCheck =
  | "call_ok"
  | "call_failed"
  | "connection_refused"
  | "dns_ok"
  | "endpoints_ready"
  | "auth_ok"
  | "error_percent"
  | "log_error"
  | "revision_changed";

export type V2Probe = {
  dependency: string;
  check: V2ProbeCheck;
  trace_id: string | null;
  value: number | null;
};

export type V2EvidenceKind =
  | "event"
  | "request"
  | "metric"
  | "log"
  | "trace"
  | "deployment";

export type V2Evidence = {
  evidence_id: string;
  kind: V2EvidenceKind;
  source: string;
  service: string | null;
  observed_at: string;
  /** When Exhibit got it. Null for evidence stored before this was kept. */
  received_at: string | null;
  stale: boolean;
  healthy: boolean | null;
  deployed_sha: string | null;
  config: Record<string, string>;
  probe: V2Probe | null;
  summary: string;
  evidence_ref: string | null;
};

export type V2SetConfig = {
  type: "set_config";
  key: string;
  from_value: string;
  to_value: string;
};

export type V2DeployRevision = {
  type: "deploy_revision";
  revision: string;
};

export type V2Change = V2SetConfig | V2DeployRevision;

export type V2Finding = {
  service: string;
  summary: string;
  supporting_ids: string[];
  conflicting_ids: string[];
  uncertainty: string;
  /** The investigator's own word. Null: it did not say. There is never a number. */
  confidence: "low" | "medium" | "high" | null;
};

export type V2Risk = "low" | "medium" | "high" | "unknown";

export type V2Report = {
  prevention?: Prevention[];
  incident_id: string;
  model: string | null;
  findings: V2Finding[];
  gaps: string[];
  risk: V2Risk;
  proposed_change: V2Change | null;
};

export type V2Cause = {
  service: string;
  summary: string;
  evidence_ids: string[];
};

export type V2ReviewDecision = "accept" | "correct" | "reject";

export type V2ReviewOut = {
  decision: V2ReviewDecision;
  reason: string;
  cause: V2Cause | null;
  reviewed_by: string;
  reviewed_at: string;
};

export type V2ReviewIn = {
  decision: V2ReviewDecision;
  reason: string;
  cause?: V2Cause | null;
};

export type V2OutcomeValue = "completed" | "refunded" | "cancelled";

export type V2Outcome = {
  outcome: V2OutcomeValue;
  evidence_ref: string;
  reason: string;
  recorded_by: string;
  recorded_at: string;
};

export type V2OutcomeIn = {
  outcome: V2OutcomeValue;
  evidence_ref: string;
  reason: string;
  seen_updated_at: string;
};

export type V2TransactionState =
  | "complete"
  | "incomplete"
  | "in_progress"
  | "uncertain";

export type V2StepStatus =
  | "succeeded"
  | "rejected"
  | "timed_out"
  | "not_reported"
  | "conflicting";

export type V2Transaction = {
  transaction_id: string;
  environment: string;
  workflow: string;
  workflow_version: number;
  updated_at: string;
  state: V2TransactionState;
  reason: string;
  failed_step: string | null;
  missing_sequences: number[];
  steps: { name: string; status: V2StepStatus }[];
  recovery_available: boolean;
  outcome: V2Outcome | null;
  settled: boolean;
  incident_id: string | null;
};

export type V2Investigation = {
  status: "waiting" | "running" | "done" | "failed";
  detail: string;
};

export type V2IncidentProblem = "rejected" | "timed_out" | "conflicting" | "request_failed";
export type V2ServiceState = "unknown" | "failing" | "healthy";
export type V2BusinessState = "open" | "settled";

export type V2Incident = {
  incident_id: string;
  environment: string;
  /** Set with `step` when a transaction failed. Null when monitoring opened the incident. */
  workflow: string | null;
  step: string | null;
  /** Set when monitoring opened the incident. No transaction is linked to it. */
  service: string | null;
  problem: V2IncidentProblem;
  title: string;
  status: "open" | "closed";
  opened_at: string;
  updated_at: string;
  closed_at: string | null;
  affected: number;
  unresolved: number;
  service_state: V2ServiceState;
  business_state: V2BusinessState;
  investigation: V2Investigation;
};

export type V2IncidentPage = {
  workspace: string;
  items: V2Incident[];
  total: number;
};

export type V2PlanState =
  | "blocked"
  | "proposed"
  | "approved"
  | "rejected"
  | "expired"
  | "invalidated"
  | "executing"
  | "unknown"
  | "failed"
  | "applied"
  | "verified"
  | "not_recovered";

export type V2TestResult = {
  name: string;
  ok: boolean;
  detail: string;
};

export type V2Verification = {
  result: "waiting" | "verified" | "not_recovered";
  checked_at: string;
  checks: V2Check[];
  evidence_ids: string[];
};

export type V2PlanAction = "approve" | "reject" | "execute" | "verify" | "reconcile";

export type V2Plan = {
  plan_id: string;
  incident_id: string;
  environment: string;
  service: string;
  check_service: string;
  state: V2PlanState;
  base_revision: string;
  change: V2Change;
  evidence_ids: string[];
  reason: string;
  tests: V2TestResult[];
  rollback: string;
  policy_revision: string;
  plan_digest: string;
  expires_at: string;
  proposed_by: string;
  proposed_at: string;
  approved_by: string | null;
  approved_at: string | null;
  dispatched_by: string | null;
  dispatched_at: string | null;
  applied_at: string | null;
  detail: string;
  checks: V2Check[];
  /** What the server lets the signed-in person do now. For showing only: every step is checked again. */
  allowed_actions: V2PlanAction[];
  verification: V2Verification | null;
};

export type V2PlanPage = {
  workspace: string;
  items: V2Plan[];
  total: number;
};

export type V2PlanIn = {
  service: string;
  check_service?: string;
  base_revision: string;
  change: V2Change;
  evidence_ids: string[];
  reason: string;
};

export type V2PlanDecisionIn = {
  decision: "approve" | "reject";
  reason: string;
  plan_digest: string;
};

export type V2ExecutionIn = {
  plan_digest: string;
};

export type V2SettlementOutcome = "applied" | "not_applied" | "not_recovered";

export type V2SettlementIn = {
  outcome: V2SettlementOutcome;
  evidence_id: string;
  reason: string;
};

export type V2ClosingIn = {
  reason: string;
};

export type V2IncidentDetail = V2Incident & {
  analysis?: IncidentAnalysis | null;
  transactions: V2Transaction[];
  evidence: V2Evidence[];
  report: V2Report | null;
  review: V2ReviewOut | null;
  plans: V2Plan[];
  close_checks: V2Check[];
};

export type V2PolicyMode = "observe" | "recommend" | "controlled";

export type V2Policy = {
  environment: string;
  mode: V2PolicyMode;
  services: string[];
  changes: string[];
  config_keys: string[];
  separate_approver: boolean;
  plan_valid_s: number;
  executor_connected: boolean;
  policy_revision: string;
};

export type V2AuditKind =
  | "memory"
  | "sandbox"
  | "incident"
  | "investigation"
  | "diagnosis"
  | "transaction"
  | "proposal"
  | "approval"
  | "rejection"
  | "execution"
  | "verification"
  | "reconciliation";

export type V2AuditItem = {
  id: number;
  occurred_at: string;
  environment: string;
  incident_id: string | null;
  plan_id: string | null;
  actor: string;
  actor_type: "person" | "system" | "source";
  kind: V2AuditKind;
  result: string;
  reason: string;
  data: Record<string, unknown>;
};

export type V2AuditPage = {
  workspace: string;
  items: V2AuditItem[];
  total: number;
};

export type V2ServiceSample = {
  service: string;
  requests_per_second: number | null;
  error_percent: number | null;
  p95_ms: number | null;
  unavailable?: boolean;
};

export type V2ServiceSnapshot = {
  source: string;
  /** Null for a sample stored before the environment was kept. */
  environment: string | null;
  sampled_at: string;
  received_at: string;
  stale: boolean;
  services: V2ServiceSample[];
  /** Newest reading per service. `kind: "request"` is a repeated check, not customer traffic. */
  observations: V2Evidence[];
};

export type V2ServiceSnapshotsResponse = {
  sources: V2ServiceSnapshot[];
};

export type V2EnvironmentList = {
  workspace: string;
  items: string[];
};

export type IntakePermission = "events" | "service_snapshots";
export type WorkspaceConnection = {
  workspace: string;
  environments: {
    environment: string;
    profile: V2PolicyMode;
    capabilities: { name: string; granted: boolean; detail: string; last_received_at: string | null }[];
    sources: { source: string; credential: "api_key" | "server"; key_id: string | null;
      may_send: string[]; last_received_at: string | null; status: "receiving" | "quiet" | "never" }[];
    services: { service: string; source: string; last_observed_at: string; stale: boolean; healthy: boolean | null }[];
  }[];
};
export type IncidentAnalysis = {
  decision_source: "memory" | "model" | "rules" | "none";
  provider: string | null; model: string | null; model_requests: number | null;
  fallback_reason: string; memory: "hit" | "miss" | "unavailable" | "off";
  memory_detail: string; resolution_id: string | null; previous_incident_id: string | null;
};
export type Prevention = { check: string; service: string; summary: string; key?: string; expected?: string };
export type Resolution = { resolution_id: string; incident_id: string; plan_id: string; environment: string;
  cause: string; change: V2Change; verified_at: string; withdrawn_at: string | null; withdrawn_reason: string;
  times_matched: number; verification_ids: string[]; prevention: Prevention[] };
export type SandboxCatalog = {
  enabled: boolean; may_start: boolean;
  environments: { environment: string; available: boolean; detail: string; max_duration_s: number;
    scenarios: { scenario_id: string; title: string; description: string; baseline_healthy: boolean; baseline_detail: string }[] }[];
};
export type Experiment = {
  experiment_id: string; environment: string; scenario_id: string;
  state: "running" | "stopping" | "cleaned_up" | "refused" | "unknown" | "cleanup_failed";
  detail: string; reason: string; authorized_by: string; started_at: string; ends_at: string;
  finished_at: string | null; incident_ids: string[];
};
