import test from "node:test";
import assert from "node:assert/strict";
import { generatedName, validateAlert } from "./alerts.mjs";

const form = { service: "redis-cart", alert_name: "RedisCartHighLatency", metric: "p95", threshold: "> 1s", severity: "high" };

test("generated names track hyphenated services and the selected preset", () => {
  assert.equal(generatedName(" redis-cart ", "HighLatency"), form.alert_name);
  assert.equal(generatedName("api-2", "PodRestarts"), "Api2PodRestarts");
});

test("service and alert name boundaries follow AlertIn", () => {
  for (const service of ["", "-start", "end-", "Upper", "bad.name", "x".repeat(64)]) {
    assert.ok(validateAlert({ ...form, service }).errors.service);
  }
  for (const service of ["a", "2", "x".repeat(63)]) {
    assert.deepEqual(validateAlert({ ...form, service, alert_name: "a".repeat(200) }).errors, {});
  }
  assert.ok(validateAlert({ ...form, alert_name: "a".repeat(201) }).errors.alert_name);
});

test("empty fields, optional observations and payload allowlist", () => {
  for (const key of ["alert_name", "metric", "threshold"]) {
    assert.ok(validateAlert({ ...form, [key]: "  " }).errors[key]);
  }
  const { payload } = validateAlert({ ...form, id: "preset", label: "Example", metric: " p95 ", summary: " slow " });
  assert.deepEqual(payload, { ...form, summary: "slow", observed_value: "threshold exceeded" });
});
