import { test } from "node:test";
import assert from "node:assert/strict";
import { timelineEvents } from "./timeline.mjs";

const time = "2026-12-13T00:10:00Z";
const alert = { id: "a", firing_time: time, alert_name: "Slow", service: "cart" };

test("UTC across midnight, stable ties, unique evidence and undated events last", () => {
  const rows = timelineEvents({ ...alert, timeline: [
    { time, text: "Slow fires on cart" },
    { time, text: "Diagnosed: cart" },
    { time: "invalid", text: "Unknown" },
    { time: "2026-12-13T05:29:00+05:30", source: "gemini", text: "Spike", exhibits: ["M","M"] },
  ] });
  assert.deepEqual(rows.map(r => r.origin), ["Gemini","Alert","Diagnosis","System"]);
  assert.equal(rows[0].stamp, "2026-12-12 23:59:00 UTC");
  assert.deepEqual(rows[0].ids, ["M"]);
  assert.equal(rows.at(-1).stamp, "Time unavailable");
});

test("review and action mirrors keep reasons without hiding dry runs and failures", () => {
  const rows = timelineEvents({
    timeline: [{ time, text: "Diagnosis corrected by A: cart oom" }, { time, text: "Action blocked by A: unsafe" }],
    reviews: [{ timestamp: time, decision: "correct", reviewer: "A", reason: "trace" }],
    action_log: ["blocked","dry_run","failed"].map(event => ({ timestamp:"2026-12-13T00:09:59Z", event, actor:"A" })),
  });
  assert.equal(rows.length, 4);
  assert.equal(rows.find(row => row.origin === "Review").note, "trace");
  assert.equal(rows.filter(row => row.origin === "Action").length, 3);
});

test("reruns preserve system history without inferring previous Gemini evidence", () => {
  const start = { time, text: "Investigation started" };
  const timeline = [start, start, { time, source:"gemini", text:"Action blocked by A: hypothetical" }];
  const rows = timelineEvents({ ...alert, timeline });
  assert.equal(rows.filter(row => row.origin === "System").length, 2);
  assert.equal(rows.filter(row => row.origin === "Gemini").length, 1);
  assert.equal(new Set(rows.map(row => row.key)).size, 4);
  assert.equal(timeline.length, 3);
});
