import assert from "node:assert/strict";
import test from "node:test";
import { explain, OFFLINE } from "../src/lib/messages.ts";
import {
  gapLabel,
  gapSentence,
  isOver,
  milestones,
  percent,
  serviceHealth,
  severities,
  span,
} from "../src/lib/recovery.ts";

const at = (minute) =>
  `2026-12-27T10:${String(minute).padStart(2, "0")}:00.000Z`;
const event = (minute, kind, text, extra) => ({
  occurred_at: at(minute),
  kind,
  text,
  actor_id: null,
  reason: null,
  transaction_id: null,
  action_id: null,
  source: "system",
  ...extra,
});
const money = (extra) => ({
  currency: "USD",
  amount_minor: 2500,
  incomplete_count: 1,
  uncertain_count: 0,
  eligible_count: 1,
  recovered_minor: 0,
  ...extra,
});
const incident = (extra) => ({
  incident_id: "case",
  title: "CheckoutShipmentRejected",
  service: "shippingservice",
  severity: "critical",
  status: "open",
  opened_at: at(0),
  service_restored_at: null,
  service_restored_source: null,
  service_restored_after_s: null,
  business_state: "open",
  business_recovered_at: null,
  business_recovered_after_s: null,
  recovery_gap_s: null,
  recovery_gap_running: false,
  orders_open: 1,
  oldest_open_order: null,
  exposure: [money()],
  timeline: [],
  ...extra,
});
const find = (item, key) => milestones(item).find((step) => step.key === key);
const REFUSED = event(0, "order", "Shipment refused before it was sent");

test("a percentage needs something to divide by and is never rounded to done", () => {
  assert.equal(percent(0, 0), null);
  assert.equal(percent(0, 3), 0);
  assert.equal(percent(3, 3), 100);
  assert.equal(percent(999, 1000), 99);
  assert.equal(percent(1, 1000), 1);
});

test("services without a fresh reading are not counted as healthy", () => {
  const service = (state, last_sample_at) => ({
    service: state,
    state,
    last_sample_at,
    evidence_ids: [],
  });
  const found = serviceHealth([
    service("healthy", at(5)),
    service("degraded", at(4)),
    service("stale", at(1)),
    service("unknown", null),
  ]);
  assert.deepEqual(found, {
    healthy: 1,
    measured: 2,
    known: 4,
    percent: 50,
    lastSampleAt: at(5),
  });
  assert.equal(serviceHealth([service("stale", at(1))]).percent, null);
});

test("an incident stays open while customers wait, even with a healthy service", () => {
  const restored = { service_restored_at: at(5) };
  assert.equal(isOver(incident(restored)), false);
  assert.equal(
    isOver(incident({ ...restored, business_state: "manual_review" })),
    false,
  );
  assert.equal(
    isOver(incident({ ...restored, business_state: "recovered" })),
    true,
  );
  assert.equal(isOver(incident({ business_state: "recovered" })), false);
});

test("the most urgent severity comes first, and an unknown one last", () => {
  const items = ["warning", "odd", "critical", "warning"].map((severity) =>
    incident({ severity }),
  );
  assert.deepEqual(severities(items), [
    { level: "critical", count: 1 },
    { level: "warning", count: 2 },
    { level: "odd", count: 1 },
  ]);
});

test("spans read as time and an unknown one is a dash", () => {
  assert.equal(span(null), "—");
  assert.equal(span(0), "0 s");
  assert.equal(span(420), "7 min");
  assert.equal(span(7500), "2 h 5 min");
  assert.equal(span(3 * 86400), "3 days");
});

test("a recovery gap never claims more than is known", () => {
  const healthy = { service_restored_at: at(8) };
  const running = { ...healthy, recovery_gap_s: 720, recovery_gap_running: true };
  const label = (extra) => gapLabel(incident(extra));
  assert.equal(label({}), "Not started");
  assert.equal(label(healthy), "Not known");
  assert.equal(label({ ...healthy, business_state: "not_affected" }), "Nobody waited");
  assert.equal(label(running), "12 min so far");
  assert.equal(label({ ...running, orders_open: 0 }), "At least 12 min");
  assert.equal(label({ ...healthy, recovery_gap_s: 1740 }), "29 min");
  assert.equal(label({ ...healthy, recovery_gap_s: 0 }), "No extra wait");
  assert.equal(gapSentence(incident(healthy)), null);
  assert.match(gapSentence(incident({ ...running, orders_open: 0 })), /when this was last measured/);
  assert.match(gapSentence(incident({ ...healthy, recovery_gap_s: 1740 })), /^The last customer recovered 29 min after/);
});

test("a new incident has only been detected", () => {
  const steps = milestones(incident({ timeline: [REFUSED] }));
  assert.deepEqual(
    steps.map(({ key, state }) => [key, state]),
    [
      ["detected", "done"],
      ["pending", "now"],
      ["investigating", "waiting"],
      ["cause", "waiting"],
      ["service", "waiting"],
      ["approved", "waiting"],
      ["verified", "waiting"],
    ],
  );
});

test("a finding is only a suspicion until a reviewer decides", () => {
  const timeline = [
    event(1, "investigation", "Investigation started"),
    event(2, "investigation", "Investigation finished"),
  ];
  assert.equal(find(incident({ timeline }), "cause").state, "now");
  const rejected = [...timeline, event(3, "review", "Cause rejected")];
  assert.equal(find(incident({ timeline: rejected }), "cause").state, "now");
  const accepted = [...timeline, event(3, "review", "Cause corrected")];
  assert.equal(find(incident({ timeline: accepted }), "cause").at, at(3));
  // Investigating again replaces what was decided before.
  const again = [
    ...accepted,
    event(4, "investigation", "Investigation started"),
  ];
  assert.equal(find(incident({ timeline: again }), "cause").state, "waiting");
});

test("an approval that ran out no longer counts", () => {
  const step = { action_id: "a1", actor_id: "operator" };
  const approved = event(5, "action", "Shipping retry approved", step);
  assert.equal(
    find(incident({ timeline: [approved] }), "approved").state,
    "done",
  );
  const expired = [approved, event(7, "action", "Shipping retry expired", step)];
  const found = find(incident({ timeline: expired }), "approved");
  assert.deepEqual([found.state, found.at], ["waiting", null]);
  // Another step running out says nothing about this one.
  const other = event(7, "action", "Shipping retry expired", { action_id: "a2" });
  assert.equal(
    find(incident({ timeline: [approved, other] }), "approved").state,
    "done",
  );
});

test("reached steps are listed in the order they happened", () => {
  const item = incident({
    service_restored_at: at(1),
    service_restored_source: "shipping_check",
    business_state: "recovered",
    business_recovered_at: at(9),
    exposure: [money({ amount_minor: 0, incomplete_count: 0, recovered_minor: 2500 })],
    timeline: [
      REFUSED,
      event(1, "service_restored", "shippingservice is healthy again"),
      event(2, "investigation", "Investigation started"),
      event(3, "investigation", "Investigation finished"),
      event(4, "review", "Cause confirmed"),
      event(5, "action", "Shipping retry approved", { action_id: "a1" }),
      event(8, "action", "Shipping retry verified", { action_id: "a1" }),
      event(9, "business_recovered", "Customers have what they paid for"),
    ],
  });
  const steps = milestones(item);
  assert.deepEqual(
    steps.map(({ key }) => key),
    ["detected", "pending", "service", "investigating", "cause", "approved", "verified"],
  );
  assert.ok(steps.every(({ state }) => state === "done"));
});

test("the sentences of incidents with a proposed command are understood", () => {
  const item = incident({
    exposure: [],
    business_state: "unknown",
    timeline: [
      event(1, "incident", "Investigation started"),
      event(2, "incident", "Diagnosed: checkoutservice bad_config (90%)"),
      event(3, "incident", "Diagnosis accepted by alice"),
      event(4, "incident", "Action approved by bob and run: kubectl rollout undo"),
    ],
  });
  for (const key of ["investigating", "cause", "approved"])
    assert.equal(find(item, key).state, "done", key);
  assert.equal(find(item, "pending").state, "unknown");
  assert.equal(find(item, "verified").state, "waiting");
});

test("nothing has to be approved when no customer was affected", () => {
  const item = incident({ business_state: "not_affected", exposure: [] });
  for (const key of ["pending", "approved", "verified"])
    assert.equal(find(item, key).state, "skipped", key);
});

test("errors say what to do, and an unknown sentence is passed on", () => {
  assert.match(explain("Unknown incident", 404), /no incident/);
  assert.match(explain("Not Found", 404), /isn’t available/);
  assert.equal(explain("Pick a fix first", 400), "Pick a fix first");
  assert.equal(explain(undefined, 502), OFFLINE);
  assert.match(explain(undefined, 429), /Wait a moment/);
  assert.equal(
    explain([{ loc: ["body", "firing_time"], msg: "Value error, too old" }], 422),
    "firing time: too old",
  );
});
