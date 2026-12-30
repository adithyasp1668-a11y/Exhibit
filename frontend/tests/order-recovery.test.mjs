import assert from "node:assert/strict";
import test from "node:test";
import {
  approver,
  currentAction,
  orderStage,
  retryRequest,
  secondsLeft,
} from "../src/lib/order-recovery.ts";

const NOW = Date.parse("2026-12-27T10:00:00Z");
const soon = "2026-12-27T10:02:00Z";
const past = "2026-12-27T09:59:00Z";
const item = (extra) => ({
  incident_id: "case",
  environment_id: "exibit-lab",
  evidence_version: 2,
  status: "open",
  finding: null,
  review: null,
  ...extra,
});
const found = { status: "awaiting_review", finding: {} };
const reviewed = (decision) => ({
  ...found,
  status: "reviewed",
  review: { review_id: "r1", decision },
});
const order = {
  transaction_id: "t1",
  receipt_ref: "p1",
  revision: 5,
  eligible: true,
  events: [
    { event_type: "PAYMENT_SUCCEEDED", event_id: "e3" },
    { event_type: "SHIPPING_REJECTED", event_id: "e5" },
  ],
};
const action = (state, expires_at = soon) => ({ state, expires_at });
const stage = (extra, plan = null, purchase = order) =>
  orderStage(item(extra), purchase, plan, NOW);

test("each step waits for the one before it", () => {
  assert.equal(stage({}), "investigate");
  assert.equal(stage({ status: "investigating" }), "watching");
  assert.equal(stage(found), "review");
  assert.equal(stage(reviewed("correct")), "preview");
  assert.equal(stage(reviewed("confirm"), action("pending")), "decide");
  assert.equal(stage(reviewed("confirm"), action("approved")), "run");
  assert.equal(stage(reviewed("confirm"), action("verifying")), "check");
  assert.equal(stage(reviewed("confirm"), action("verified")), "done");
});

test("a rejected cause or a changed order offers nothing to send", () => {
  assert.equal(stage(reviewed("reject")), "rejected");
  assert.equal(stage(reviewed("reject"), action("approved")), "rejected");
  assert.equal(
    stage(reviewed("confirm"), null, { ...order, eligible: false }),
    "blocked",
  );
});

test("a plan that ran out cannot be approved or run", () => {
  for (const state of ["pending", "approved"])
    assert.equal(stage(reviewed("confirm"), action(state, past)), "preview");
  // Read just before it ran out, the order still looks taken by that plan.
  const held = { ...order, eligible: false };
  assert.equal(
    stage(reviewed("confirm"), action("approved", past), held),
    "preview",
  );
  assert.equal(
    stage(reviewed("confirm"), action("expired", past), held),
    "blocked",
  );
  assert.equal(secondsLeft(action("pending"), NOW), 120);
  assert.equal(secondsLeft(action("pending", past), NOW), 0);
});

test("an unclear result is checked and never offered again", () => {
  const list = [action("pending"), action("unknown", past), action("blocked")];
  assert.equal(currentAction(list).state, "unknown");
  assert.equal(stage(reviewed("confirm"), currentAction(list)), "check");
  // Even if new evidence arrives afterwards.
  assert.equal(stage({}, currentAction(list)), "check");
  assert.equal(currentAction([]), null);
});

test("a retry names one exact order, receipt and rejection", () => {
  const wanted = retryRequest(item(reviewed("correct")), order);
  assert.deepEqual(wanted.parameters, {
    transaction_id: "t1",
    receipt_ref: "p1",
    rejected_event_id: "e5",
    order_revision: 5,
  });
  assert.equal(wanted.review_id, "r1");
  assert.equal(retryRequest(item({}), order), null);
  assert.equal(
    retryRequest(item(reviewed("correct")), { ...order, receipt_ref: null }),
    null,
  );
});

test("the last person to approve is the one who may run it", () => {
  const entry = (actor_id, state) => ({ actor_id, state });
  assert.equal(approver([entry("ann", "pending")]), null);
  assert.equal(
    approver([
      entry("ann", "pending"),
      entry("bo", "approved"),
      entry("ann", "denied"),
    ]),
    "bo",
  );
});

test("an uncertain outcome blocks a preview or dispatch even if the approval is current", () => {
  const uncertain = { ...order, state: "manual_review" };
  assert.equal(stage(reviewed("confirm"), action("approved"), uncertain), "blocked");
  assert.equal(retryRequest(item(reviewed("confirm")), uncertain), null);
  const lost = { ...order, events: [...order.events, { dispatch_state: "unknown" }] };
  assert.equal(stage(reviewed("confirm"), null, lost), "blocked");
  assert.equal(retryRequest(item(reviewed("confirm")), lost), null);
});
