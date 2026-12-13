import { test } from "node:test";
import assert from "node:assert/strict";
import { caseHistory, matchesFilters, matchesQueue, needsAttention, priority } from "./queues.mjs";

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

test("combined search respects alert service, severity and inclusive UTC dates", () => {
  const row = { service: "frontend", severity: "critical", status: "diagnosed",
    firing_time: "2026-12-13T05:29:59+05:30", causes: [{ service: "catalog" }],
    reviews: [{ reviewer: "Sam" }] };
  const filters = { query: "SAM  catalog", queue: "decisions", service: "frontend",
    severity: "critical", from: "2026-12-12", to: "2026-12-12" };
  assert.equal(matchesFilters(row, filters), true);
  for (const change of [{ service: "catalog" }, { severity: "high" }, { queue: "failed" },
    { query: "sam missing" }, { from: "2026-12-13" }]) {
    assert.equal(matchesFilters(row, { ...filters, ...change }), false);
  }
  assert.equal(matchesFilters({ ...row, firing_time: "2026-12-13T00:00:00Z" }, filters), false);
});

test("history merges retained evidence, reviews and actions newest first", () => {
  const events = caseHistory({
    timeline: [{ time: "2026-12-12T00:00:00Z", text: "Alert", exhibits: ["LOG-1"] }],
    reviews: [{ timestamp: "2026-12-12T02:00:00Z", reviewer: "Sam", decision: "accept" }],
    action_log: [{ timestamp: "2026-12-12T03:00:00Z", actor: "Jo", event: "blocked" }],
  });
  assert.deepEqual(events.map(e => e.title), ["Action blocked", "Diagnosis accepted", "Alert"]);
  assert.equal(events[1].actor, "Sam");
  assert.equal(events[2].note, "LOG-1");
  assert.deepEqual(caseHistory({}), []);
});
