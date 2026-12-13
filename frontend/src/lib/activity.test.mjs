import test from "node:test";
import assert from "node:assert/strict";
import { activityStats, mergeActivity } from "./activity.mjs";

test("replayed activity stays ordered and counts only tools and distinct exhibits", () => {
  let log = [];
  for (const event of [
    { type: "tool_call", step: 2, kind: "fallback" },
    { type: "tool_call", step: 1, exhibits: ["MET-1"] },
    { type: "retry", step: 3, retry_delay_s: 1.4 },
    { type: "attempt", step: 4, attempt: 2, max_attempts: 3 },
    { type: "tool_call", step: 5, status: "unavailable" },
    { type: "tool_call", step: 6, exhibits: ["MET-1", "LOG-2"] },
  ]) log = mergeActivity(log, event);
  assert.equal(mergeActivity(log, { type: "tool_call", step: 1 }), log);
  assert.deepEqual(log.map(row => row.step), [1, 2, 3, 4, 5, 6]);
  assert.deepEqual(activityStats(log), { calls: 3, retries: 1, issues: 1, exhibits: 2, attempt: 2, limit: 3 });
});

test("ranked causes do not change letters assigned to streamed exhibits", async () => {
  const { exhibitLetters } = await import("./format.js");
  const tool_log = [{ exhibits: ["TRACE-2", "LOG-17"] }, { exhibits: ["EVT-1"] }];
  const causes = [{ claims: [{ exhibits: ["EVT-1", "TRACE-2"] }] }];
  assert.deepEqual(exhibitLetters({ tool_log, causes }), exhibitLetters({ tool_log }));
});
