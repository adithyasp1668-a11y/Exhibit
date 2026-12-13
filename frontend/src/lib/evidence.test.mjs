import test from "node:test";
import assert from "node:assert/strict";
import { queryWindow, evidenceSources, checkAnswer, evidenceIssue, spanPosition } from "./evidence.mjs";

const sources = evidenceSources([
  { step: 1, tool: "get_metrics", status: "ok", exhibits: ["MET-1"], summary: "checkout latency peak 950ms" },
  { step: 2, status: "unavailable", exhibits: ["LOG-2"] },
  { step: 3, kind: "retry", exhibits: ["LOG-3"] },
]);
const ask = (answer, cited_exhibits = ["MET-1"]) => checkAnswer({ answer, cited_exhibits }, sources);

test("withhold unsupported, foreign, missing and mismatched citations", () => {
  assert.equal(sources.size, 1);
  for (const ids of [[], ["MET-88"], ["LOG-2"], ["LOG-3"], ["MET-1","EVT-4"]]) {
    assert.equal(ask("checkout latency", ids).answer, "");
  }
  assert.equal(ask("See TRACE-9").answer, "");
  assert.equal(ask("").answer, "");
});

test("a real ID can cite unrelated content", () => {
  assert.match(ask("Redis evicted keys").warning, /term match/);
  assert.match(ask("checkout hit 800ms").warning, /800ms/);
  const result = ask("checkout hit 950 ms", ["MET-1","MET-1"]);
  assert.deepEqual(result.cited, ["MET-1"]);
  assert.equal(result.warning, "");
});

test("a denied peak is withheld even with vocabulary overlap", () => {
  const result = ask("checkout latency never reached 950ms");
  assert.equal(result.answer, ""); assert.match(result.warning, /peak/);
});
test("withhold reversed meaning and unsupported claims", () => {
  const result = ask("checkout latency never reached 950ms");
  assert.match(result.warning, /withheld/);
  assert.equal(result.answer, "");
  assert.equal(ask("Redis evicted keys").answer, "");
  assert.equal(ask("checkout hit 800ms").answer, "");
});

test("evidence records reject mismatches, missing payloads and malformed samples", () => {
  for (const [type, field] of Object.entries({ metric:"series", trace:"spans", log:"lines", event:"events", change:"diff" })) {
    const item = { id:"a", type, [field]: [{value:0}] };
    assert.equal(evidenceIssue(item, "a"), "");
    assert.ok(evidenceIssue(item, "b"));
    assert.ok(evidenceIssue({...item,[field]:[]}, "a"));
  }
  assert.ok(evidenceIssue({type:"metric", id:"a", series:[{value:null}]}, "a"));
});

test("span bars use recorded offsets, reject invalid timings and allow rounding", () => {
  assert.deepEqual(spanPosition({start_ms:25, duration_ms:50}, 100), {left:25,width:50});
  assert.deepEqual(spanPosition({start_ms:25, duration_ms:75.1}, 100), {left:25,width:75});
  assert.equal(spanPosition({start_ms:50,duration_ms:70},100), null);
  assert.equal(spanPosition({},0), null);
});

test("query windows retain both dates across UTC midnight and preserve unknown zones", () => {
  assert.equal(queryWindow("2026-12-12T23:59:00Z","2026-12-13T05:31:00+05:30"),
    "2026-12-12 23:59:00 → 2026-12-13 00:01:00 UTC");
  assert.equal(queryWindow("08:10","08:20"), "08:10 → 08:20");
});

test("withhold unsupported measurements, categorical conclusions and swapped citations", () => {
  for (const text of ["checkout hit 800ms", "checkout definitely caused the outage", "Redis evicted keys"])
    assert.equal(ask(text).answer, "");
  const both = new Map([...sources, ["MET-2", {summary:"cart latency peak 500ms"}]]);
  const result = checkAnswer({answer:"Cart hit 500ms MET-1. Checkout hit 950ms MET-2.", cited_exhibits:["MET-1","MET-2"]}, both);
  assert.equal(result.answer, "");
  assert.match(result.warning, /sentence/);
});
