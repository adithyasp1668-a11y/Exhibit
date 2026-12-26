import type {
  ActionKind,
  ActionRecord,
  ActionTarget,
  ApiErrorPayload,
  EvaluationAttempt,
  EvidenceRecord,
  Incident,
  IntegrationStatus,
  ListResponse,
  Review,
  ReviewCorrection,
  ReviewDecision,
  ServiceSummary,
  SessionInfo,
  Severity,
  TraceResponse,
  Transaction,
} from "@/types/contracts";

export const API_PREFIX = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly retryable: boolean;

  constructor(
    status: number,
    payload: Partial<ApiErrorPayload> & { message?: string },
  ) {
    super(payload.message ?? `Request failed (${status})`);
    this.name = "ApiError";
    this.status = status;
    this.code = payload.code ?? `HTTP_${status}`;
    this.requestId = payload.request_id ?? null;
    this.retryable = payload.retryable ?? (status === 429 || status >= 500);
  }
}

let cachedCsrfToken: string | null = null;

export function setCsrfToken(token: string | null) {
  cachedCsrfToken = token;
}

export function createIdempotencyKey(): string {
  return crypto.randomUUID();
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  idempotencyKey?: string;
}

async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    body,
    headers: extraHeaders,
    idempotencyKey,
    method = "GET",
    ...rest
  } = options;
  const headers = new Headers(extraHeaders);
  headers.set("Accept", "application/json");

  const isWrite = method !== "GET" && method !== "HEAD";
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  if (isWrite && cachedCsrfToken) {
    headers.set("X-CSRF-Token", cachedCsrfToken);
  }
  if (isWrite && idempotencyKey) {
    headers.set("Idempotency-Key", idempotencyKey);
  }

  const response = await fetch(`${API_PREFIX}${path}`, {
    ...rest,
    method,
    headers,
    credentials: "same-origin",
    cache: "no-store",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!response.ok) {
    let payload: Partial<ApiErrorPayload> = {};
    try {
      payload = (await response.json()) as Partial<ApiErrorPayload>;
    } catch {
      payload = { message: response.statusText || "Unexpected server error" };
    }
    throw new ApiError(response.status, payload);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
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

export const exibitApi = {
  // Session & auth (§10)
  getSession: () => apiRequest<SessionInfo>("/session"),
  signIn: (credentials: { username: string; password: string }) =>
    apiRequest<SessionInfo>("/session", { method: "POST", body: credentials }),
  signOut: () => apiRequest<void>("/session", { method: "DELETE" }),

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
  executeAction: (
    actionId: string,
    input: { plan_version: number },
    idempotencyKey = createIdempotencyKey(),
  ) =>
    apiRequest<{ action_id: string; state: string }>(
      `/actions/${encodeURIComponent(actionId)}/execute`,
      {
        method: "POST",
        body: input,
        idempotencyKey,
      },
    ),

  // Evaluation (§18)
  listEvaluations: () =>
    apiRequest<ListResponse<EvaluationAttempt>>("/evaluation"),
};

// The only browser streaming transport. The disconnected screens never open it.
export function openIncidentStream(incidentId: string) {
  return new EventSource(
    `${API_PREFIX}/incidents/${encodeURIComponent(incidentId)}/events`,
    { withCredentials: true },
  );
}
