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
