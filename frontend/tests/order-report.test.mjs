import assert from "node:assert/strict";
import test from "node:test";
import {
  evidenceText,
  orderReport,
  serviceName,
} from "../src/lib/order-report.ts";

const lead = {
  hypothesis_id: "H1",
  service: "shippingservice",
  fault_type: "operation_rejected",
};
const finding = {
  hypotheses: [lead],
  lead_id: "H1",
  model_status: "ok",
  missing_checks: [
    "checkoutservice/log_error:empty",
    "shippingservice/restarts",
  ],
  sensitivity: [
    { omitted_source: "journal", outcome: "inconclusive" },
    { omitted_source: "loki", outcome: "stable" },
  ],
};
const order = {
  amount_minor: 2898,
  currency: "USD",
  eligible: true,
  tracking_ref: null,
  events: [
    { event_type: "PAYMENT_SUCCEEDED" },
    {
      event_type: "SHIPPING_REJECTED",
      service: "shippingservice",
      observed_at: "2026-12-27T18:00:00Z",
    },
  ],
};
const row = (query, status, value, source = "loki") => ({
  source,
  service: "checkoutservice",
  query,
  status,
  value,
  unit: "bool",
});
const text = (item, stage, purchase = order, evidence = []) =>
  orderReport({ finding, review: null, ...item }, purchase, evidence, stage)
    .flatMap(({ title, lines }) => [title, ...lines])
    .join("\n");

test("a suggested cause is never shown as confirmed", () => {
  const report = text({}, "review");
  assert.match(report, /A customer paid \$28\.98\./);
  assert.match(report, /Shipping Service refused the request\./);
  assert.match(report, /rests on the order record/);
  assert.match(report, /Nobody has confirmed it yet/);
  assert.match(report, /paid but not confirmed as shipped/);
  const review = { decision: "confirm", actor_id: "ann", reason: "Seen" };
  assert.match(text({ review }, "preview"), /ann confirmed this cause: Seen/);
});

test("a person's decision replaces the suggestion", () => {
  const base = { actor_id: "ann", reason: "Seen" };
  const correction = { service: "cartservice", fault_type: "latency" };
  const corrected = text(
    { review: { ...base, decision: "correct", correction } },
    "preview",
  );
  assert.match(corrected, /Cart Service was too slow/);
  assert.doesNotMatch(corrected, /refused the request/);
  const rejected = text(
    { review: { ...base, decision: "reject" } },
    "rejected",
  );
  assert.match(rejected, /No accepted cause/);
  assert.doesNotMatch(rejected, /refused the request|What a retry would do/);
});

test("no diagnosis says why instead of guessing", () => {
  assert.match(text({ finding: null }, "watching"), /Not known yet/);
  const silent = {
    ...finding,
    lead_id: null,
    hypotheses: [],
    model_status: "quota_exhausted",
  };
  assert.match(text({ finding: silent }, "review"), /usage limit was reached/);
  assert.match(
    text({ finding: { ...silent, model_status: "ok" } }, "review"),
    /found no clear cause/,
  );
});

test("a retry is called safe only while it can be offered", () => {
  assert.match(text({}, "preview"), /What a retry would do/);
  for (const stage of ["blocked", "rejected", "check", "done"])
    assert.doesNotMatch(text({}, stage), /What a retry would do/);
  assert.doesNotMatch(
    text({}, "review", { ...order, eligible: false }),
    /What a retry would do/,
  );
  const done = text({}, "done", {
    ...order, state: "recovered", tracking_ref: "T-1",
    events: [...order.events, { event_type: "SHIPPING_SUCCEEDED" }, { event_type: "ORDER_CONFIRMED" }],
  });
  assert.match(done, /tracking number T-1/);
  assert.match(done, /now recovered/);
});

test("found nothing, could not check and never checked read differently", () => {
  assert.equal(
    evidenceText(row("log_error", "empty", null)),
    "Looked for error logs from checkoutservice and found none.",
  );
  assert.equal(
    evidenceText(row("log_error", "unavailable", null)),
    "Couldn’t check error logs for checkoutservice.",
  );
  assert.equal(
    evidenceText(row("ready", "ok", 0, "kubernetes")),
    "checkoutservice was not ready.",
  );
  assert.match(
    text({}, "review"),
    /Not checked: restarts for Shipping Service\./,
  );
  // Two failed spans in one service say the same thing once.
  const span = row("rpc_error", "ok", 1, "jaeger");
  assert.equal(
    text({}, "review", order, [span, span]).split("failed call").length,
    2,
  );
});

test("the report names services plainly and admits an unknown reason", () => {
  assert.equal(serviceName("shippingservice"), "Shipping Service");
  assert.equal(serviceName("productcatalogservice"), "Product Catalog Service");
  assert.equal(serviceName("redis-cart"), "Redis Cart");
  const report = text({}, "review", order, [row("errors", "ok", 2)]);
  assert.match(report, /Checkout Service had 2 failed requests/);
  assert.doesNotMatch(report, /shippingservice|checkoutservice/);
  assert.match(report, /underlying reason is unknown/);
  const correction = { service: "cartservice", fault_type: "latency" };
  const review = {
    decision: "correct",
    actor_id: "a",
    reason: "b",
    correction,
  };
  assert.doesNotMatch(text({ review }, "preview"), /reason is unknown/);
});

test("a retry depends on healthy shipping, no alerts and approval", () => {
  const report = text({}, "review");
  assert.match(report, /Shipping must be healthy with no active alerts/);
  assert.match(report, /a person must approve it/);
  assert.doesNotMatch(report, /retry is safe/);
});

test("a verified action alone cannot prove that no additional payment occurred", () => {
  assert.match(text({}, "done"), /additional charge has not been ruled out/);
  const recovered = {
    ...order, state: "recovered", receipt_ref: "p1", revision: 2,
    events: [{ event_type: "PAYMENT_SUCCEEDED", receipt_ref: "p1" }, { event_type: "ORDER_CONFIRMED" }],
  };
  assert.match(text({}, "done", recovered), /No additional charge appears in its history/);
  assert.match(text({}, "done", { ...recovered, revision: 1 }), /not been ruled out/);
  assert.match(text({}, "done", { ...recovered, events: [...recovered.events, recovered.events[0]] }),
    /Multiple payment records need review/);
});
