export function buildTopology(incident, tracesOnly = false) {
  const nodes = new Map();
  const links = new Map();
  const missing = new Set();
  const add = (name, ids = []) => {
    if (!name) return;
    if (!nodes.has(name)) nodes.set(name, new Set());
    for (const id of ids) nodes.get(name).add(id);
  };
  add(incident.service);
  const selected = incident.corrected_cause?.service || incident.causes?.[0]?.service;
  const role = incident.status === "rejected" ? "Rejected diagnosis" :
    incident.corrected_cause ? "Reviewer correction" :
    incident.status === "confirmed" ? "Confirmed cause" : "Suspected cause";
  add(selected);
  for (const cause of incident.causes ?? []) {
    add(cause.service, (cause.claims ?? []).flatMap(claim => claim.exhibits ?? []));
  }
  for (const entry of incident.tool_log ?? []) {
    const trace = entry.tool === "get_traces";
    const graph = entry.tool === "get_service_graph";
    if (entry.status && entry.status !== "ok") {
      if (trace || graph) missing.add(trace ? "Trace lookup" : "Dependency graph");
      continue;
    }
    add(entry.args?.service, entry.exhibits);
    if ((!trace && !graph) || (tracesOnly && !trace)) continue;
    for (const { caller, callee } of entry.edges ?? []) {
      if (!caller || !callee || caller === callee) continue;
      add(caller, entry.exhibits);
      add(callee, entry.exhibits);
      const key = JSON.stringify([caller, callee]);
      const edge = links.get(key) ?? { caller, callee, trace: false, graph: false };
      if (trace) edge.trace = true;
      if (graph) edge.graph = true;
      links.set(key, edge);
    }
  }
  return { nodes, edges: [...links.values()], missing: [...missing], selected, role };
}
