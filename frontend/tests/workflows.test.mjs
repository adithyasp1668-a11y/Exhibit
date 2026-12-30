import assert from "node:assert/strict";
import test from "node:test";
import { byAttention, keyOf, STATE, STEP } from "../src/lib/workflows.ts";

test("what needs a person comes first, and equal states keep their order", () => {
  const items = ["complete", "incomplete", "uncertain", "in_progress", "incomplete"].map(
    (state, n) => ({ state, n }),
  );
  assert.deepEqual(byAttention(items).map((item) => item.n), [2, 1, 4, 3, 0]);
  assert.equal(items[0].n, 0);
});

test("the same transaction ID in two workflows is two transactions", () => {
  assert.notEqual(
    keyOf({ workflow: "checkout", transaction_id: "1" }),
    keyOf({ workflow: "subscription", transaction_id: "1" }),
  );
});

test("only success looks good, and a timeout never looks like a rejection", () => {
  const good = (map) => Object.keys(map).filter((key) => map[key][0] === "good");
  assert.deepEqual([good(STATE), good(STEP)], [["complete"], ["succeeded"]]);
  assert.notDeepEqual(STEP.timed_out, STEP.rejected);
});
