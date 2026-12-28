import type { Edge } from "./types";
import { commitLink } from "./git-review.ts";

/** Local declarations are scoped to one selected environment and never prove a deployment. */
export interface ServiceDefinition {
  id: string;
  label: string;
  kind: string;
  provider: string;
  calls: string[];
  repository?: string;
  revision?: string;
}

export interface ServiceManifest {
  environment: string;
  services: ServiceDefinition[];
  github?: boolean;
  partial?: boolean;
}

export type MapEdge = Edge & { origin: "declared" | "observed" | "both" };

function field(value: unknown, label: string) {
  if (typeof value !== "string" || !value.trim() || value.length > 100 || /[\x00-\x1f\x7f]/.test(value))
    throw new Error(`Enter a short ${label}.`);
  return value.trim();
}

function serviceId(value: unknown) {
  const id = field(value, "service ID");
  if (!/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/.test(id))
    throw new Error("Use service IDs that match the names in traces.");
  return id;
}

export function parseServiceManifest(text: string): ServiceManifest {
  if (text.length > 256 * 1024) throw new Error("The service map exceeds 256 KB.");
  let input: unknown;
  try {
    input = JSON.parse(text);
  } catch {
    throw new Error("Choose a valid JSON service map.");
  }
  if (!input || typeof input !== "object" || !("services" in input) ||
      !Array.isArray(input.services) || !input.services.length || input.services.length > 200)
    throw new Error("The map must contain between 1 and 200 services.");
  const environment = field("environment" in input ? input.environment : undefined, "environment");
  const ids = new Set<string>();
  const services = input.services.map((entry: unknown): ServiceDefinition => {
    if (!entry || typeof entry !== "object" || Array.isArray(entry))
      throw new Error("Each service must be an object.");
    const row = entry as Record<string, unknown>;
    const id = serviceId(row.id);
    if (ids.has(id)) throw new Error(`Duplicate service ID: ${id}`);
    ids.add(id);
    if (row.calls !== undefined && !Array.isArray(row.calls))
      throw new Error(`${id}: calls must be a list of service IDs.`);
    const calls = [...new Set<string>((row.calls ?? []).map(serviceId))];
    const result: ServiceDefinition = {
      id, calls,
      label: field(row.label ?? id, "service name"),
      kind: field(row.kind ?? "Service", "service type"),
      provider: field(row.provider ?? "Hosting unknown", "provider"),
    };
    if (row.repository !== undefined || row.revision !== undefined) {
      const repository = field(row.repository, "repository");
      const revision = field(row.revision, "commit SHA");
      if (!commitLink(repository, revision))
        throw new Error(`${id}: use owner/repository and a full commit SHA.`);
      result.repository = repository;
      result.revision = revision;
    }
    return result;
  });
  for (const service of services) {
    for (const callee of service.calls) {
      if (callee === service.id || !ids.has(callee))
        throw new Error(`${service.id}: invalid dependency ${callee}.`);
    }
  }
  return { environment, services };
}

export function mapEdges(observed: Edge[], manifest?: ServiceManifest): MapEdge[] {
  const edges = new Map<string, MapEdge>();
  for (const { caller, callee } of observed) {
    if (caller && callee && caller !== callee)
      edges.set(JSON.stringify([caller, callee]), { caller, callee, origin: "observed" });
  }
  for (const { id: caller, calls } of manifest?.services ?? []) {
    for (const callee of calls) {
      const key = JSON.stringify([caller, callee]);
      edges.set(key, { caller, callee, origin: edges.has(key) ? "both" : "declared" });
    }
  }
  return [...edges.values()];
}

/** Follow the whole path both ways without pulling in unrelated applications. */
export function connectedEdges<T extends Edge>(edges: T[], roots: string[]): T[] {
  const seen = new Set(roots);
  const pending = [...roots];
  while (pending.length) {
    const name = pending.pop();
    for (const edge of edges) {
      const next = edge.caller === name ? edge.callee : edge.callee === name ? edge.caller : null;
      if (next && !seen.has(next)) {
        seen.add(next);
        pending.push(next);
      }
    }
  }
  return edges.filter(({ caller, callee }) => seen.has(caller) && seen.has(callee));
}
