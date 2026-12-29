import type { Experiment, SandboxCatalog } from "./types";

/** The server enforces these gates again when a human authorizes an experiment. */
export function sandboxStartAvailable(catalog: SandboxCatalog, environment: string, history?: Experiment[]) {
  return catalog.enabled && catalog.may_start && history !== undefined &&
    !history.some((entry) => entry.environment === environment &&
      ["running", "stopping", "unknown", "cleanup_failed"].includes(entry.state));
}
