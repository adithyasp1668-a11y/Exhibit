import { request } from "../live/client";
import type { WorkflowDetail, WorkflowList } from "../workflows";
import type {
  V2AuditPage, WorkspaceConnection, Resolution, SandboxCatalog, Experiment,
  V2ClosingIn,
  V2EnvironmentList,
  V2ExecutionIn,
  V2IncidentDetail,
  V2IncidentPage,
  V2OutcomeIn,
  V2Plan,
  V2PlanDecisionIn,
  V2PlanIn,
  V2PlanPage,
  V2Policy,
  V2ReviewIn,
  V2ServiceSnapshotsResponse,
  V2SettlementIn,
} from "./types";

const id = encodeURIComponent;
const post = <T>(path: string, body?: unknown, timeout = 30_000) =>
  request<T>(
    path,
    {
      method: "POST",
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    timeout,
  );

/** Typed client covering ONLY existing routes in backend/app/v2/api.py. */
export const v2Api = {
  connection: () => request<WorkspaceConnection>("/api/v2/connection"),
  resolution: (resolutionId: string) => request<Resolution>(`/api/v2/resolutions/${id(resolutionId)}`),
  sandbox: () => request<SandboxCatalog>("/api/v2/sandbox"),
  experiments: () => request<{ items: Experiment[] }>("/api/v2/sandbox/experiments"),
  startExperiment: (body: { environment: string; scenario_id: string; reason: string; duration_s: number; authorize: true; reconcile_checkout?: boolean }) =>
    post<Experiment>("/api/v2/sandbox/experiments", body),
  stopExperiment: (experimentId: string) => post<Experiment>(`/api/v2/sandbox/experiments/${id(experimentId)}/stop`),
  serviceSnapshots: () =>
    request<V2ServiceSnapshotsResponse>("/api/v2/service-snapshots"),

  transactions: (params?: { state?: string[]; environment?: string; limit?: number; offset?: number }) => {
    const query = new URLSearchParams();
    params?.state?.forEach((s) => query.append("state", s));
    if (params?.environment) query.set("environment", params.environment);
    if (params?.limit != null) query.set("limit", String(params.limit));
    if (params?.offset != null) query.set("offset", String(params.offset));
    const qs = query.toString();
    return request<WorkflowList>(`/api/v2/transactions${qs ? `?${qs}` : ""}`);
  },
  transaction: (workflow: string, transactionId: string) =>
    request<WorkflowDetail>(`/api/v2/transactions/${id(workflow)}/${id(transactionId)}`),
  settleTransaction: (workflow: string, transactionId: string, body: V2OutcomeIn) =>
    post<WorkflowDetail>(`/api/v2/transactions/${id(workflow)}/${id(transactionId)}/review`, body),

  incidents: (params?: { status?: "open" | "closed"; environment?: string; limit?: number; offset?: number }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.environment) query.set("environment", params.environment);
    if (params?.limit != null) query.set("limit", String(params.limit));
    if (params?.offset != null) query.set("offset", String(params.offset));
    const qs = query.toString();
    return request<V2IncidentPage>(`/api/v2/incidents${qs ? `?${qs}` : ""}`);
  },
  incident: (incidentId: string) =>
    request<V2IncidentDetail>(`/api/v2/incidents/${id(incidentId)}`),
  reviewIncident: (incidentId: string, body: V2ReviewIn) =>
    post<V2IncidentDetail>(`/api/v2/incidents/${id(incidentId)}/review`, body),
  closeIncident: (incidentId: string, body: V2ClosingIn) =>
    post<V2IncidentDetail>(`/api/v2/incidents/${id(incidentId)}/close`, body),

  plans: (params?: { incidentId?: string; limit?: number; offset?: number }) => {
    const query = new URLSearchParams();
    if (params?.incidentId) query.set("incident_id", params.incidentId);
    if (params?.limit != null) query.set("limit", String(params.limit));
    if (params?.offset != null) query.set("offset", String(params.offset));
    const qs = query.toString();
    return request<V2PlanPage>(`/api/v2/plans${qs ? `?${qs}` : ""}`);
  },
  plan: (planId: string) =>
    request<V2Plan>(`/api/v2/plans/${id(planId)}`),
  proposePlan: (incidentId: string, body: V2PlanIn) =>
    // The isolated test may take a minute. The website's proxy waits for two.
    post<V2Plan>(`/api/v2/incidents/${id(incidentId)}/plans`, body, 100_000),
  reviewPlan: (planId: string, body: V2PlanDecisionIn) =>
    post<V2Plan>(`/api/v2/plans/${id(planId)}/review`, body),
  executePlan: (planId: string, body: V2ExecutionIn) =>
    post<V2Plan>(`/api/v2/plans/${id(planId)}/execute`, body, 45_000),
  verifyPlan: (planId: string) =>
    post<V2Plan>(`/api/v2/plans/${id(planId)}/verify`, undefined, 30_000),
  reconcilePlan: (planId: string, body: V2SettlementIn) =>
    post<V2Plan>(`/api/v2/plans/${id(planId)}/reconcile`, body),

  environments: () => request<V2EnvironmentList>("/api/v2/environments"),
  policy: (environment: string) =>
    request<V2Policy>(`/api/v2/policy/${id(environment)}`),

  audit: (params?: { incidentId?: string; planId?: string; limit?: number; offset?: number }) => {
    const query = new URLSearchParams();
    if (params?.incidentId) query.set("incident_id", params.incidentId);
    if (params?.planId) query.set("plan_id", params.planId);
    if (params?.limit != null) query.set("limit", String(params.limit));
    if (params?.offset != null) query.set("offset", String(params.offset));
    const qs = query.toString();
    return request<V2AuditPage>(`/api/v2/audit${qs ? `?${qs}` : ""}`);
  },
};
