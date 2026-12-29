import { isSample, sampleAnswer, setLive } from "./sample";
import type { SessionInfo } from "@/types/contracts";
import { explain, OFFLINE } from "@/lib/messages";
import { getReviewer, setReviewer, type Reviewer } from "./reviewer";
import type {
  Autopilot,
  Case,
  CodeFix,
  Config,
  CorrectedCause,
  Evaluation,
  EvidenceRecord,
  Fix,
  FixComparison,
  Health,
  LabAnswer,
  LabState,
  OpenStep,
  Review,
  RunStep,
  Settlement,
  Step,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    /** 0 when the backend could not be reached. */
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const STALE_SESSION = "Invalid CSRF token";

async function send(path: string, init: RequestInit, timeout: number) {
  const headers = new Headers(init.headers);
  const reviewer = getReviewer();
  if (reviewer && init.method && init.method !== "GET")
    headers.set("X-CSRF-Token", reviewer.csrf);
  if (init.body) headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = isSample()
      ? await sampleAnswer(path, init.method ?? "GET")
      : await fetch(path, {
          ...init,
          headers,
          credentials: "same-origin",
          cache: "no-store",
          signal: AbortSignal.timeout(timeout),
        });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError")
      throw new ApiError(
        init.method === "POST"
          ? "No answer yet. The step may still be running, so check its result before trying again."
          : OFFLINE,
        0,
      );
    throw new ApiError(OFFLINE, 0);
  }
  const body: unknown = await response.json().catch(() => undefined);
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  return { response, body, detail };
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
  timeout = 15_000,
): Promise<T> {
  const sent = getReviewer();
  let answer = await send(path, init, timeout);
  // The backend can close an idle connection just as it is reused. Reading again
  // is safe. A change is never repeated here, because it may have gone through.
  if (
    (init.method ?? "GET") === "GET" &&
    answer.response.status >= 500 &&
    answer.detail === undefined
  )
    answer = await send(path, init, timeout);
  if (answer.response.status === 403 && answer.detail === STALE_SESSION) {
    // Refresh the session, but never repeat a write automatically.
    const now = await restoreSession();
    if (!now || now.name !== sent?.name)
      throw new ApiError(
        now
          ? `This browser is now signed in as ${now.name}. Check that’s right, then try again.`
          : explain("Sign in required", 401),
        403,
      );
    if ((init.method ?? "GET") !== "GET")
      throw new ApiError("Your session changed. Check the latest state before submitting again.", 403);
    answer = await send(path, init, timeout);
  }
  const { response, body, detail } = answer;
  if (response.status === 204 || (response.ok && body !== undefined))
    return body as T;
  // A gateway error without a backend message means the backend itself is away.
  if (detail === undefined && (response.ok || response.status >= 500))
    throw new ApiError(OFFLINE, 0);
  if (response.status === 401 && getReviewer() === sent) setReviewer(null);
  throw new ApiError(explain(detail, response.status), response.status);
}

const SESSION = "/api/v1/session";
const remember = (info: SessionInfo) => {
  const reviewer: Reviewer = {
    name: info.actor_id,
    roles: info.roles,
    csrf: info.csrf_token,
  };
  setReviewer(reviewer);
  return reviewer;
};

/** Picks up a sign-in this browser already has. Null when there is none. */
export async function restoreSession(): Promise<Reviewer | null> {
  try {
    return remember(await request<SessionInfo>(SESSION, {}, 6_000));
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
    setReviewer(null);
    return null;
  }
}

export async function signIn(username: string, password: string) {
  const sample = isSample();
  if (sample) setLive(true);
  try {
    const reviewer = remember(
      await request<SessionInfo>(SESSION, {
        method: "POST",
        body: JSON.stringify({ username, password }),
      }),
    );
    // Nothing of the sample data may stay on screen next to live incidents.
    if (sample) window.location.reload();
    return reviewer;
  } catch (error) {
    if (sample) setLive(false);
    throw error;
  }
}

export async function signOut() {
  try {
    await request<void>(SESSION, { method: "DELETE" });
  } catch (error) {
    // Already signed out is what was asked for.
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
  }
  setLive(false);
  setReviewer(null);
  window.location.reload();
}

const id = encodeURIComponent;
const post = <T>(path: string, body?: unknown, timeout?: number) =>
  request<T>(
    path,
    {
      method: "POST",
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    timeout,
  );
/** The backend gives a step 30 seconds. Wait a little longer than that. */
const STEP = 45_000;
const fix = (caseId: string, fixId: string, step: string) =>
  `/api/incidents/${id(caseId)}/actions/${id(fixId)}/${step}`;
const codeFix = (caseId: string, step: string) =>
  `/api/incidents/${id(caseId)}/code-fix/${step}`;

export interface NewAlert {
  alert_name: string;
  service: string;
  metric: string;
  threshold: string;
  observed_value: string;
  severity: string;
  summary: string | null;
  firing_time: string;
}

export const api = {
  config: () => request<Config>("/api/config", {}, 6_000),
  cases: () => request<Case[]>("/api/incidents"),
  case: (caseId: string) => request<Case>(`/api/incidents/${id(caseId)}`),
  createAlert: (alert: NewAlert) => post<Case>("/api/alerts", alert),
  investigate: (caseId: string) =>
    post<Case>(`/api/incidents/${id(caseId)}/investigate`),
  ask: (caseId: string, question: string) =>
    post<{ answer: string; cited_exhibits: string[] }>(
      `/api/incidents/${id(caseId)}/ask`,
      { question },
      90_000,
    ),
  review: (
    caseId: string,
    decision: Review["decision"],
    reason: string,
    corrected_cause?: CorrectedCause,
  ) =>
    post<Case>(`/api/incidents/${id(caseId)}/review`, {
      decision,
      reason,
      corrected_cause,
    }),
  trial: (caseId: string, fixId: string) =>
    post<Fix>(fix(caseId, fixId, "simulate"), undefined, STEP),
  /** Tries several fixes on copies and ranks them. Nothing is chosen or run. */
  compareFixes: (caseId: string) =>
    post<FixComparison>(
      `/api/incidents/${id(caseId)}/fixes/compare`,
      undefined,
      STEP,
    ),
  chooseFix: (caseId: string, command: string) =>
    post<Fix>(`/api/incidents/${id(caseId)}/fixes/choose`, { command }),
  /** Tries a code change on the newest version of the file. Nothing is written. */
  codeDryRun: (
    caseId: string,
    change: { path: string; before: string; after: string; reason: string },
  ) => post<CodeFix>(codeFix(caseId, "dry-run"), change, STEP),
  practicePreview: (caseId: string) =>
    post<CodeFix>(codeFix(caseId, "practice-preview"), undefined, STEP),
  practiceDeploy: (caseId: string, fixId: string) =>
    post<CodeFix>(codeFix(caseId, `${id(fixId)}/practice-deploy`), undefined, STEP),
  practiceCheck: (caseId: string, fixId: string) =>
    post<CodeFix>(codeFix(caseId, `${id(fixId)}/practice-check`), undefined, STEP),
  /** Opens a pull request. It is never merged from here. */
  codeApprove: (caseId: string, fixId: string) =>
    post<CodeFix>(codeFix(caseId, `${id(fixId)}/approve`), undefined, STEP),
  codeBlock: (caseId: string, fixId: string, reason: string) =>
    post<CodeFix>(codeFix(caseId, `${id(fixId)}/block`), { reason }),
  codeCheck: (caseId: string, fixId: string) =>
    post<CodeFix>(codeFix(caseId, `${id(fixId)}/check`), undefined, STEP),
  codeResult: (caseId: string, fixId: string, working: boolean, note: string) =>
    post<CodeFix>(codeFix(caseId, `${id(fixId)}/result`), { working, note }),
  dryRun: (caseId: string, fixId: string) =>
    post<Fix>(fix(caseId, fixId, "dry-run"), undefined, STEP),
  /** Approves the fix AND runs its command. The backend has no separate run step. */
  approveAndRun: (caseId: string, fixId: string, reason: string) =>
    post<Fix>(fix(caseId, fixId, "approve"), { reason }, STEP),
  block: (caseId: string, fixId: string, reason: string) =>
    post<Fix>(fix(caseId, fixId, "block"), { reason }),
  checkRecovery: (caseId: string, fixId: string) =>
    post<Fix>(fix(caseId, fixId, "recovery"), undefined, STEP),
  steps: () => request<RunStep[]>("/api/transactions?limit=200"),
  openSteps: () => request<OpenStep[]>("/api/transactions/incomplete"),
  settle: (stepId: number, result: Settlement, note: string) =>
    post<Case>(`/api/transactions/${stepId}/settle`, { result, note }),
  evidence: (evidenceId: string) =>
    request<EvidenceRecord>(`/api/exhibits/${id(evidenceId)}`),
  health: (service: string) => request<Health>(`/api/health/${id(service)}`),
  evaluation: () => request<Evaluation>("/api/eval/latest"),
  autopilot: () => request<Autopilot>("/api/autopilot"),
  stopAutopilot: () => post<Autopilot>("/api/autopilot/stop", {}),
  resumeAutopilot: () => post<Autopilot>("/api/autopilot/resume/review", {}),
  lab: () => request<LabState>("/api/lab"),
  startLab: (choice: string) =>
    post<{ incident: string }>(`/api/lab/start/${id(choice)}`),
  clearLab: (caseId: string) => post(`/api/lab/${id(caseId)}/clear`),
  labAnswer: (caseId: string) =>
    request<LabAnswer>(`/api/lab/${id(caseId)}/result`),
};

export type StreamEvent =
  | ({ type: "tool_call" | "attempt" | "retry" } & Step)
  | { type: "complete"; status: string }
  | { type: "error"; message: string | null };

/** Follows an investigation live: earlier steps first, then each new one. */
export function followCase(
  caseId: string,
  on: { open: () => void; event: (event: StreamEvent) => void },
) {
  const source = new EventSource(`/api/incidents/${id(caseId)}/stream`);
  source.onopen = on.open;
  source.onmessage = (message: MessageEvent<string>) => {
    let event: StreamEvent;
    try {
      event = JSON.parse(message.data) as StreamEvent;
    } catch {
      return;
    }
    if (event.type === "complete" || event.type === "error") source.close();
    on.event(event);
  };
  return () => source.close();
}
