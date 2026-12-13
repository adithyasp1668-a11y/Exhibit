import { test } from "node:test";
import assert from "node:assert/strict";
import { matchesQueue, needsAttention, priority } from "./queues.mjs";

test("critical attention spans investigation and review without counting completed cases", () => {
  const rows = ["confirmed", "new", "investigating", "failed", "diagnosed", "rejected"]
    .map(status => ({ status, severity: "critical" }));
  assert.deepEqual(rows.filter(i => matchesQueue(i, "critical")).map(i => i.status),
    ["new", "investigating", "failed", "diagnosed"]);
  assert.equal(rows.filter(i => matchesQueue(i, "decisions")).length, 1);
  assert.equal(rows.filter(i => matchesQueue(i, "new")).length, 1);
  assert.equal(rows.filter(i => matchesQueue(i, "investigating")).length, 1);
  assert.ok(priority(rows[1]) < priority({status: "new", severity: "high"}));
  assert.ok(priority(rows[0]) > priority(rows[1]));
});

test("action decisions require an outstanding command and an accepted diagnosis", () => {
  for (const status of ["pending", "dry_run_ready", "blocked", "approved", "none"]) {
    const inc = { status: "confirmed", proposed_action: { command: "example", status } };
    const open = ["pending", "dry_run_ready"].includes(status);
    assert.equal(matchesQueue(inc, "decisions"), open);
    assert.equal(needsAttention(inc), open);
    assert.equal(needsAttention({ ...inc, corrected_cause: {} }), false);
    assert.equal(needsAttention({ ...inc, status: "rejected" }), false);
    assert.equal(needsAttention({ ...inc, proposed_action: { status } }), false);
  }
});
