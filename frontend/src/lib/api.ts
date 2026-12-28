import { request } from "@/lib/live/client";
import type { IncidentRecoveryDetail, RecoveryOverview } from "@/lib/recovery";
import type {
  ActionKind,
  ActionRecord,
  ActionTarget,
  AuditEntry,
  EvaluationAttempt,
  EvidenceRecord,
  Incident,
  IntegrationStatus,
  ListResponse,
  Review,
  ReviewCorrection,
  ReviewDecision,
  ServiceSummary,
  Severity,
  TraceResponse,
  Transaction,
} from "@/types/contracts";

export const API_PREFIX = "/api/v1";

export function createIdempotencyKey(): string {
  return crypto.randomUUID();
}

/** The backend waits for the lab, which can take up to 25 seconds a call. */
const LAB = 60_000;

function apiRequest<T>(
  path: string,
  {
    method = "GET",
    body,
    idempotencyKey,
    timeout,
  }: {
    method?: string;
    body?: unknown;
    idempotencyKey?: string;
    timeout?: number;
  } = {},
): Promise<T> {
  return request<T>(
    `${API_PREFIX}${path}`,
    {
      method,
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    timeout,
  );
}

function toQueryString(
  params: Record<string, string | number | undefined | null>,
): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export const exhibitApi = {
  // Recovery figures (docs/contracts/member2-handoff.md)
  recovery: (cursor?: string | null) =>
    apiRequest<RecoveryOverview>(
      `/recovery${toQueryString({ limit: 100, cursor })}`,
    ),
  incidentRecovery: (incidentId: string) =>
    apiRequest<IncidentRecoveryDetail>(
      `/recovery/${encodeURIComponent(incidentId)}`,
    ),

  // Integrations (§10)
  listIntegrations: () =>
    apiRequest<ListResponse<IntegrationStatus>>("/integrations"),
  testIntegrations: (environment_id: string) =>
    apiRequest<ListResponse<IntegrationStatus>>("/integrations/test", {
      method: "POST",
      body: { environment_id },
      idempotencyKey: createIdempotencyKey(),
    }),

  // Alerts & incidents (§10, §11)
  submitManualAlert: (input: {
    environment_id: string;
    service: string;
    title: string;
    severity: Severity;
    observed_at: string;
    trace_id?: string | null;
  }) =>
    apiRequest<{ alert_id: string; incident_id: string }>("/alerts", {
      method: "POST",
      body: input,
      idempotencyKey: createIdempotencyKey(),
    }),
  listIncidents: (filters?: {
    environment_id?: string;
    status?: string;
    service?: string;
    q?: string;
    limit?: number;
    cursor?: string;
  }) =>
    apiRequest<ListResponse<Incident>>(
      `/incidents${toQueryString(filters ?? {})}`,
    ),
  getIncident: (incidentId: string) =>
    apiRequest<Incident>(`/incidents/${encodeURIComponent(incidentId)}`),
  startInvestigation: (incidentId: string, evidence_version: number) =>
    apiRequest<{ job_id: string; state: string }>(
      `/incidents/${encodeURIComponent(incidentId)}/investigate`,
      {
        method: "POST",
        body: { evidence_version },
        idempotencyKey: createIdempotencyKey(),
      },
    ),
  challengeFinding: (
    incidentId: string,
    input: {
      evidence_version: number;
      omitted_source?: string;
      omitted_evidence_id?: string;
    },
  ) =>
    apiRequest<Incident>(
      `/incidents/${encodeURIComponent(incidentId)}/challenge`,
      {
        method: "POST",
        body: input,
        idempotencyKey: createIdempotencyKey(),
      },
    ),
  submitReview: (
    incidentId: string,
    input: {
      evidence_version: number;
      decision: ReviewDecision;
      reason: string;
      correction?: ReviewCorrection | null;
    },
  ) =>
    apiRequest<{ review_id: string; case_version: number; review: Review }>(
      `/incidents/${encodeURIComponent(incidentId)}/review`,
      {
        method: "POST",
        body: input,
        idempotencyKey: createIdempotencyKey(),
      },
    ),

  // Evidence, traces & services (§10, §11)
  getEvidence: (evidenceId: string) =>
    apiRequest<EvidenceRecord>(`/evidence/${encodeURIComponent(evidenceId)}`),
  getTrace: (traceId: string) =>
    apiRequest<TraceResponse>(`/traces/${encodeURIComponent(traceId)}`),
  listServices: () => apiRequest<ListResponse<ServiceSummary>>("/services"),

  // Transactions (§10, §13, §21)
  listTransactions: (filters?: { incident_id?: string; state?: string }) =>
    apiRequest<ListResponse<Transaction>>(
      `/transactions${toQueryString(filters ?? {})}`,
    ),
  getTransaction: (transactionId: string) =>
    apiRequest<Transaction>(
      `/transactions/${encodeURIComponent(transactionId)}`,
    ),

  // Actions & approvals (§15)
  listActions: (filters?: { incident_id?: string; state?: string }) =>
    apiRequest<ListResponse<ActionRecord>>(
      `/actions${toQueryString(filters ?? {})}`,
    ),
  getAction: (actionId: string) =>
    apiRequest<ActionRecord>(`/actions/${encodeURIComponent(actionId)}`),
  dryRunAction: (input: {
    kind: ActionKind;
    environment_id: string;
    target: ActionTarget;
    parameters: Record<string, string | number | boolean | null>;
    incident_id?: string | null;
    review_id?: string | null;
    evidence_version?: number | null;
  }) =>
    apiRequest<ActionRecord>("/actions/dry-run", {
      method: "POST",
      timeout: LAB,
      body: input,
      idempotencyKey: createIdempotencyKey(),
    }),
  approveAction: (
    actionId: string,
    input: { plan_version: number; reason: string },
  ) =>
    apiRequest<ActionRecord>(
      `/actions/${encodeURIComponent(actionId)}/approve`,
      {
        method: "POST",
        body: input,
        idempotencyKey: createIdempotencyKey(),
      },
    ),
  blockAction: (
    actionId: string,
    input: { plan_version: number; reason: string },
  ) =>
    apiRequest<ActionRecord>(`/actions/${encodeURIComponent(actionId)}/block`, {
      method: "POST",
      body: input,
      idempotencyKey: createIdempotencyKey(),
    }),
  getActionAudit: (actionId: string) =>
    apiRequest<ListResponse<AuditEntry>>(
      `/actions/${encodeURIComponent(actionId)}/audit`,
    ),
  /** One key per action, so a repeated click is answered and never run twice. */
  executeAction: (actionId: string, input: { plan_version: number }) =>
    apiRequest<{ action_id: string; state: string }>(
      `/actions/${encodeURIComponent(actionId)}/execute`,
      { method: "POST", body: input, idempotencyKey: actionId, timeout: LAB },
    ),
  /** Reads the result. It never sends the shipment again. */
  verifyAction: (actionId: string) =>
    apiRequest<ActionRecord>(
      `/actions/${encodeURIComponent(actionId)}/verify`,
      { method: "POST", timeout: LAB },
    ),

  // Evaluation (§18)
  listEvaluations: () =>
    apiRequest<ListResponse<EvaluationAttempt>>("/evaluation"),
};

// Signed in by the same cookie as every other request.
export function openIncidentStream(incidentId: string) {
  return new EventSource(
    `${API_PREFIX}/incidents/${encodeURIComponent(incidentId)}/events`,
    { withCredentials: true },
  );
}
