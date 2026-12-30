import assert from "node:assert/strict";
import test from "node:test";
import {
  calledBy,
  callersOf,
  dependents,
  serviceRole,
  serviceState,
} from "../src/lib/live/services.ts";

const edge = (caller, callee) => ({ caller, callee });
const edges = [
  edge("frontend", "checkoutservice"),
  edge("frontend", "currencyservice"),
  edge("checkoutservice", "currencyservice"),
  edge("checkoutservice", "paymentservice"),
];

test("a fault reaches everything that calls a service, also through others", () => {
  assert.deepEqual(dependents(edges, "paymentservice"), ["checkoutservice", "frontend"]);
  assert.deepEqual(dependents(edges, "frontend"), []);
  assert.deepEqual(dependents([edge("a", "b"), edge("b", "a")], "a"), ["b"]);
});

test("callers and callees are listed once", () => {
  assert.deepEqual(callersOf(edges, "currencyservice"), ["checkoutservice", "frontend"]);
  assert.deepEqual(calledBy(edges, "checkoutservice"), ["currencyservice", "paymentservice"]);
});

test("an unknown service gets no made-up description or state", () => {
  assert.deepEqual(serviceRole("billing"), { title: "billing", does: null });
  assert.equal(serviceRole("constructor").does, null);
  assert.equal(serviceState([], "billing").label, "Health not checked");
  assert.equal(serviceState([{ service: "a", state: "stale" }], "a").tone, "quiet");
});
