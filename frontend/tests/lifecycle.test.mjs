import assert from "node:assert/strict";
import test from "node:test";
import {
  verificationLabels,
  diagnosisLabels,
  actionLabels,
} from "../src/lib/lifecycle.ts";

test("restoration does not change order verification", () => {
  for (const [state, expected] of [
    ["pending", "Transaction recovery pending"],
    ["manual_review", "Manual intervention required"],
    ["recovered", "Transaction recovered"],
    ["no_impact", "No transaction impact verified"],
    ["unexpected", "Transaction outcome unknown"],
  ]) {
    assert.deepEqual(
      verificationLabels({
        service_state: "healthy",
        transaction_state: state,
      }),
      { service: "Service restored", transaction: expected },
    );
  }
  assert.equal(verificationLabels().transaction, "Transaction outcome unknown");
});

test("a provisional lead still needs human review of this evidence version", () => {
  const incident = {
    status: "awaiting_review",
    evidence_version: 2,
    finding: { outcome: "provisional", lead_id: "fixture" },
    review: { decision: "confirm", evidence_version: 1 },
  };
  assert.deepEqual(diagnosisLabels(incident), [
    "Suspected cause",
    "Awaiting human review",
  ]);
  assert.deepEqual(
    diagnosisLabels({
      ...incident,
      review: { decision: "confirm", evidence_version: 2 },
    }),
    ["Root cause identified"],
  );
  assert.deepEqual(diagnosisLabels({ ...incident, status: "investigating" }), [
    "Investigating",
  ]);
  assert.deepEqual(
    diagnosisLabels({ ...incident, finding: { outcome: "inconclusive" } }),
    ["Investigation inconclusive"],
  );
});

test("preview, approval, execution and verified outcome remain independent", () => {
  const plan = {
    state: "pending",
    plan_version: 1,
    effect: "Test preview",
    expires_at: "2000-01-01T00:00:00.000Z",
  };
  assert.deepEqual(actionLabels(plan, 0), [
    "Recovery simulated",
    "Awaiting approval",
  ]);
  assert.deepEqual(actionLabels(plan, Date.parse(plan.expires_at)), [
    "Plan expired",
  ]);
  assert.deepEqual(actionLabels({ ...plan, state: "executing" }), [
    "Recovery executing",
  ]);
  assert.deepEqual(actionLabels({ ...plan, state: "verified" }), [
    "Action verified",
  ]);
});

import { traceGraph } from "../src/lib/trace-graph.ts";
test("graph keeps observed direction and reports missing parents without inventing edges", () => {
  const a = {
    trace_id: "t",
    span_id: "1",
    parent_span_id: null,
    service: "checkout",
    operation: "checkout",
    status: "error",
  };
  const b = { ...a, span_id: "2", parent_span_id: "1", service: "shipping" };
  const graph = traceGraph({
    trace_id: "t",
    partial: false,
    spans: [
      a,
      b,
      { ...b, span_id: "3", parent_span_id: "missing" },
      { ...a, trace_id: "other", service: "foreign" },
    ],
  });
  assert.equal(graph.partial, true);
  assert.deepEqual(
    graph.nodes.map((n) => n.id),
    ["checkout", "shipping"],
  );
  assert.deepEqual(
    graph.edges.map((e) => [e.source, e.target, e.label]),
    [["checkout", "shipping", "Errors at both ends"]],
  );
});

import { caseEvents } from "../src/lib/case-events.ts";
test("SSE ignores duplicates and refreshes for gaps, reset, wrong case or malformed data", () => {
  const events = [];
  let refreshes = 0;
  const receive = caseEvents(
    "case",
    (e) => events.push(e),
    () => refreshes++,
  );
  const payload = JSON.stringify({
    incident_id: "case",
    case_version: 1,
    occurred_at: "2026-01-01T00:00:00.000Z",
    payload: {},
  });
  for (const id of ["1", "1", "3"]) receive("tool.finished", id, payload);
  receive("tool.finished", "4", payload.replace('"case"', '"other"'));
  receive("tool.finished", "4", "{");
  receive("tool.finished", "4", payload);
  receive("reset", "", "");
  receive("job.started", "1", payload);
  assert.deepEqual(
    events.map((e) => e.id),
    [1, 4, 1],
  );
  assert.equal(refreshes, 4);
});

import { formatMinorCurrency } from "../src/lib/format.ts";
test("minor units retain currency-specific precision", () => {
  assert.match(formatMinorCurrency(2500, "USD"), /25\.00/);
  assert.match(formatMinorCurrency(2500, "JPY"), /2,500/);
  assert.match(formatMinorCurrency(2500, "KWD"), /2\.500/);
});
