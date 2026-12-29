import type { V2PolicyMode, WorkspaceConnection } from "./types";

type Environment = WorkspaceConnection["environments"][number];

export const PROFILES: { mode: V2PolicyMode; label: string; may: string; never: string }[] = [
  { mode: "observe", label: "Observe", may: "Read the evidence you send and explain incidents.", never: "Proposes and changes nothing." },
  { mode: "recommend", label: "Recommend", may: "Also propose a fix and test it in isolation.", never: "Changes nothing." },
  { mode: "controlled", label: "Controlled recovery", may: "Also apply a fix after a person approved that exact plan.", never: "Never acts without approval." },
];

export const CAPABILITY: Record<string, string> = {
  metrics: "Metrics",
  business_events: "Business events",
  request_checks: "Request checks",
  logs: "Logs",
  traces: "Traces",
  configuration: "Configuration",
  repository_access: "Repository access",
  approved_execution: "Approved execution",
};

/** Each step is done only when the server confirms it. A created key is not a connection. */
export function onboardingSteps({ workspace, credential, profile, received, services }: {
  workspace?: string;
  credential: boolean;
  profile?: V2PolicyMode;
  received?: string | null;
  services: number;
}): { label: string; done: boolean }[] {
  return [
    { label: "Workspace", done: Boolean(workspace) },
    { label: "Credential", done: credential },
    { label: "Permissions", done: Boolean(profile) },
    { label: "Data received", done: Boolean(received) },
    { label: "Services seen", done: services > 0 },
  ];
}

export function serviceTone(service: Environment["services"][number]): ["good" | "bad" | "wait" | "quiet", string] {
  if (service.stale) return ["wait", "Out of date"];
  if (service.healthy === null) return ["quiet", "Health unknown"];
  return service.healthy ? ["good", "Healthy"] : ["bad", "Failing"];
}
