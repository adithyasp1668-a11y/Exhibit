import type { Experiment, SandboxCatalog } from "./types";
import type { Tone } from "../live/cases";

/** The shortest run the server registers. */
export const MIN_DURATION_S = 30;

const BLOCKING: Experiment["state"][] = ["running", "stopping", "unknown", "cleanup_failed"];

export const EXPERIMENT_STATE: Record<Experiment["state"], [Tone, string, string]> = {
  running: ["busy", "Running", "Waiting for the sandbox to finish. The test may end early."],
  stopping: ["busy", "Cleaning up", "The sandbox is ending the experiment."],
  cleaned_up: ["good", "Cleaned up", "The sandbox reported cleanup. Check the incident for recovery."],
  refused: ["quiet", "Refused", "It never began."],
  unknown: ["act", "Outcome unknown", "The sandbox gave no usable answer. No other experiment can start here until it does."],
  cleanup_failed: ["bad", "Cleanup failed", "Somebody has to check the sandbox. No other experiment can start here."],
};

/** The server enforces these gates again when a human authorizes an experiment. */
export function sandboxStartAvailable(catalog: SandboxCatalog, environment: string, history?: Experiment[]) {
  return catalog.enabled && catalog.may_start && history !== undefined &&
    !history.some((entry) => entry.environment === environment && BLOCKING.includes(entry.state));
}

/** Why nothing can start here, or null when something can. */
export function sandboxBlock(
  catalog: SandboxCatalog,
  env: SandboxCatalog["environments"][number],
  history?: Experiment[],
): string | null {
  if (!catalog.may_start) return "You need the operator and lab_operator roles to start an experiment.";
  if (!env.available) return "This sandbox is not answering, so nothing can start.";
  if (!history) return "Waiting for the experiment history.";
  const active = history.find((entry) => entry.environment === env.environment && BLOCKING.includes(entry.state));
  return active ? `Another experiment is not finished: ${EXPERIMENT_STATE[active.state][1].toLowerCase()}.` : null;
}

export function validExperimentReason(reason: string) {
  const length = Array.from(reason.trim()).length;
  return length >= 5 && length <= 400;
}

export const validDuration = (seconds: number, max: number) =>
  Number.isInteger(seconds) && seconds >= MIN_DURATION_S && seconds <= max;
