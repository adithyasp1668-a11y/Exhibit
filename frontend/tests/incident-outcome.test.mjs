import assert from "node:assert/strict";
import test from "node:test";
import {
  customerOutcome,
  deploymentBlock,
  metricStatus,
} from "../src/lib/live/incident-outcome.ts";

const now = Date.parse("2026-12-29T12:00:00Z");
const health = {
  time: new Date(now).toISOString(),
  metrics: {
    error_rate: { status: "ok", value: 0, unit: "%" },
    p95_latency: { status: "stale" },
    memory: { status: "unavailable" },
  },
};

test("a missing metric is distinct from a recorded zero and a stale reading", () => {
  assert.equal(metricStatus(health, "error_rate", now), "0 %");
  assert.equal(metricStatus(health, "p95_latency", now), "Stale");
  assert.equal(metricStatus(health, "memory", now), "Unavailable");
  assert.equal(metricStatus(health, "cpu", now), "No reading");
  assert.equal(metricStatus(health, "error_rate", now + 91_000), "Stale");
});

test("service restoration cannot prove customer completion", () => {
  const record = {
    service_restored_at: health.time,
    business_state: "manual_review",
    orders_open: 1,
    timeline: [{ transaction_id: "t1" }, { transaction_id: "t1" }, {}],
  };
  const result = customerOutcome(record);
  assert.deepEqual(result.transactions, ["t1"]);
  assert.match(result.label, /reconcile before retrying/);
  assert.match(customerOutcome({ ...record, business_state: "recovered" }).label, /awaiting/);
  assert.equal(customerOutcome({ ...record, orders_open: 0, business_state: "recovered" }).label,
    "Outcome unconfirmed");
  assert.equal(customerOutcome({ ...record, orders_open: 0, business_state: "recovered",
    business_recovered_at: health.time }).label, "Recovery recorded");
});

test("approval of a cause cannot authorize a deployment without a tested patch", () => {
  const item = {
    status: "confirmed",
    causes: [{ claims: [{ status: "supported", exhibits: ["LOG-1"] }] }],
    proposed_action: { status: "dry_run_ready" },
  };
  assert.match(deploymentBlock(item, "operator"), /dry run/);
  assert.match(deploymentBlock({ ...item, status: "diagnosed" }), /review/);
  assert.match(deploymentBlock({ ...item, status: "rejected" }), /rejected/);
  assert.match(deploymentBlock({ ...item, causes: [] }), /cited diagnosis/);
  assert.match(deploymentBlock({ ...item, inconclusive: true }), /cited diagnosis/);
  assert.equal(deploymentBlock({ ...item, proposed_action: {
    status: "blocked", block_reason: "Target changed",
  } }), "Target changed");
});

test("only an independent operator can advance a checked change to approval", () => {
  const item = {
    status: "confirmed", submitted_by: "reporter",
    causes: [{ claims: [{ status: "supported", exhibits: ["CODE-1"] }] }],
    code_fix: { status: "checked", author: "author" },
  };
  assert.equal(deploymentBlock(item, "peer"), null);
  assert.match(deploymentBlock(item, null), /operator/);
  for (const actor of ["author", "reporter"]) assert.match(deploymentBlock(item, actor), /Another operator/);
  for (const status of ["blocked", "open", "failed"])
    assert.ok(deploymentBlock({ ...item, code_fix: { ...item.code_fix, status } }, "peer"));
  for (const claims of [[], [{ status: "supported", exhibits: [] }],
    [{ status: "hypothesis", exhibits: ["CODE-1"] }]])
    assert.match(deploymentBlock({ ...item, causes: [{ claims }] }, "peer"), /cited diagnosis/);
  assert.match(deploymentBlock({ ...item, corrected_cause: {} }, "peer"), /corrected/);
});
