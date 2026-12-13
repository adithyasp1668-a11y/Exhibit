import test from "node:test";
import assert from "node:assert/strict";
import { buildTopology } from "./topology.mjs";

const edge = { caller: "api", callee: "db" };
const incident = {
  service: "api", status: "diagnosed", causes: [{ service: "db" }],
  tool_log: [
    { tool: "get_service_graph", edges: [edge, edge, { caller: "web", callee: "api" }] },
    { tool: "get_traces", edges: [edge, { caller: "api", callee: "api" }], exhibits: ["TRACE-1"] },
    { tool: "get_metrics", args: { service: "db" }, exhibits: ["MET-2"] },
  ],
};

test("merge duplicate links, keep direction and link trace evidence to both endpoints", () => {
  const graph = buildTopology(incident);
  assert.equal(graph.edges.length, 2);
  assert.deepEqual(graph.edges[0], { ...edge, graph: true, trace: true });
  assert.deepEqual([...graph.nodes.get("db")], ["TRACE-1", "MET-2"]);
  assert.deepEqual([...graph.nodes.get("api")], ["TRACE-1"]);
  assert.deepEqual(buildTopology(incident, true).edges, [{ ...edge, graph: false, trace: true }]);
});

test("unavailable telemetry and legacy summaries do not invent calls", () => {
  const graph = buildTopology({ ...incident, tool_log: [
    { tool: "get_service_graph", summary: "api -> db" },
    { tool: "get_traces", status: "unavailable", edges: [edge] },
  ] });
  assert.deepEqual(graph.edges, []);
  assert.deepEqual(graph.missing, ["Trace lookup"]);
  assert.equal(graph.role, "Suspected cause");
});

test("review states distinguish correction, rejection and confirmation", () => {
  const confirmed = { ...incident, status: "confirmed" };
  assert.equal(buildTopology(confirmed).role, "Confirmed cause");
  const corrected = buildTopology({ ...confirmed, corrected_cause: { service: "cache" } });
  assert.equal(corrected.selected, "cache");
  assert.equal(corrected.role, "Reviewer correction");
  assert.equal(buildTopology({ ...incident, status: "rejected" }).role, "Rejected diagnosis");
});
