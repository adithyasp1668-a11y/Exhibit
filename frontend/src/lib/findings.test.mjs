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
