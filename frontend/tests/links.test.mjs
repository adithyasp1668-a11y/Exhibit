import assert from "node:assert/strict";
import test from "node:test";
import { linkChoices, linkState } from "../src/lib/live/links.ts";

test("a link that no person confirmed never reads as settled", () => {
  assert.deepEqual(linkState({ state: "linked", decided_by: null }), ["act", "Likely the same cause"]);
  assert.deepEqual(linkState({ state: "linked", decided_by: "alice" }), ["good", "Same cause"]);
  assert.equal(linkState({ state: "suggested", decided_by: null })[0], "wait");
});

test("only a decision that changes something is offered", () => {
  const offered = (state) => linkChoices(state).map((choice) => choice.decision);
  assert.deepEqual(offered("linked"), ["unlink"]);
  assert.deepEqual(offered("unlinked"), ["link"]);
  assert.deepEqual(offered("suggested"), ["link", "unlink"]);
});
