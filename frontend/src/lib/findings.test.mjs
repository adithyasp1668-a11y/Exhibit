import { test } from "node:test";
import assert from "node:assert/strict";
import { claimEvidence, reviewLabel } from "./findings.mjs";

test("citation counts exclude empty references and keep hypotheses separate", () => {
  const result = claimEvidence({rank: 2, claims: [
    {status: "supported", exhibits: ["", "  "]},
    {status: "hypothesis", exhibits: ["LOG-1"]},
    {status: "supported", exhibits: ["MET-1", "MET-1"]},
    {status: "supported", exhibits: ["MET-1", "LOG-1"]},
  ]});
  assert.equal(result.count, 2);
  assert.equal(result.distinct, 2);
  assert.deepEqual(result.first.ids, ["MET-1"]);
  assert.equal(result.first.number, 3);
  assert.equal(result.first.rank, 2);
  assert.equal(claimEvidence({}).first, undefined);
});

test("review decisions override the default pending status", () => {
  assert.equal(reviewLabel({status:"diagnosed"}), "Awaiting review");
  assert.equal(reviewLabel({status:"rejected"}), "Rejected by reviewer");
  assert.equal(reviewLabel({status:"confirmed"}), "Accepted by reviewer");
  assert.equal(reviewLabel({status:"confirmed", corrected_cause:{}}), "Replaced by reviewer");
});

import { uncertainty } from "./findings.mjs";

const leading = { cause: { rank: 1 }, count: 1, claims: [{}] };
const checked = { adversarial_check: { status: "passed", note: "No conflict found" } };

test("a passed check applies only to the top cause", () => {
  assert.equal(uncertainty(checked, leading).needsReview, false);
  const other = uncertainty(checked, { ...leading, cause: { rank: 2 } });
  assert.equal(other.note, null);
  assert.equal(other.needsReview, true);
});

test("missing checks, uncited claims and unavailable tools are separate gaps", () => {
  assert.equal(uncertainty({}, leading).needsReview, true);
  assert.equal(uncertainty(checked, { ...leading, count: 0 }).needsReview, true);
  const result = uncertainty({ ...checked, unknowns: ["Why?", "Why?"],
    tool_log: [{tool:"trace",status:"unavailable"}] }, leading);
  assert.deepEqual(result.gaps, ["Why?"]);
  assert.deepEqual(result.tools, ["trace"]);
  assert.equal(result.limited, true);
});

test("warning preserves recorded conflict independently of reviewer decisions", () => {
  for (const review of [{status:"rejected"}, {status:"confirmed", corrected_cause:{}}]) {
    const result = uncertainty({...review, adversarial_check:{status:"warning",note:"Trace conflicts with log"}}, leading);
    assert.equal(result.note, "Trace conflicts with log");
    assert.equal(result.limited, false);
    assert.equal(result.needsReview, true);
  }
});

test("unavailable references are excluded and repeated trace IDs flagged", () => {
  const summary = "Trace 00006ad3343e took 100ms";
  const sources = new Map([["TRACE-1",{summary}],["TRACE-2",{summary}]]);
  const result = claimEvidence({claims:[
    {text:"Trace took 100ms",status:"supported",exhibits:["TRACE-1","TRACE-2"]},
    {text:"Trace",status:"supported",exhibits:["TRACE-3"]},
  ]},sources);
  assert.equal(result.count,1);
  assert.match(result.first.overlap,/same trace/);
  assert.deepEqual(result.claims[1].ids,[]);
  assert.match(result.claims[1].issue,/unavailable/);
});
