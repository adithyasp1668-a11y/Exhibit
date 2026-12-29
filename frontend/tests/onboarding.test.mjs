import assert from "node:assert/strict";
import test from "node:test";
import { onboardingSteps, serviceTone } from "../src/lib/v2/onboarding.ts";
import { describeDecision } from "../src/lib/v2/decision.ts";
import { sandboxBlock, validDuration, validExperimentReason } from "../src/lib/v2/sandbox.ts";

const analysis = {
  decision_source: "memory", provider: null, model: null, model_requests: 0, fallback_reason: "",
  memory: "hit", memory_detail: "", resolution_id: "7a1e", previous_incident_id: "90bd",
};

test("a key without received data is not a finished connection", () => {
  const steps = onboardingSteps({ workspace: "acme", credential: true, profile: "observe", received: null, services: 0 });
  assert.deepEqual(steps.map((step) => step.done), [true, true, true, false, false]);
});

test("zero AI requests are shown only when the server reported zero", () => {
  assert.match(describeDecision(analysis).aiRequests, /^0/);
  assert.equal(describeDecision({ ...analysis, model_requests: null }).aiRequests, "Not reported");
  assert.equal(describeDecision({ ...analysis, model_requests: 2 }).aiRequests, "2");
});

test("a failed AI call is a fallback, and no vendor or model is named", () => {
  const found = describeDecision({ ...analysis, decision_source: "rules", provider: "vendor-x", model: "model-y",
    model_requests: 1, fallback_reason: "timeout", memory: "miss" });
  assert.equal(found.source, "Fixed rules");
  assert.equal(found.fellBack, true);
  assert.doesNotMatch(JSON.stringify(found), /vendor-x|model-y/);
});

test("an old or unchecked service is never healthy", () => {
  const service = { service: "catalog", source: "monitor", last_observed_at: "", stale: false, healthy: true };
  assert.equal(serviceTone(service)[0], "good");
  assert.notEqual(serviceTone({ ...service, stale: true })[0], "good");
  assert.notEqual(serviceTone({ ...service, healthy: null })[0], "good");
});

test("the sandbox says why nothing can start and keeps the contract's limits", () => {
  const env = { environment: "staging", available: true, detail: "", max_duration_s: 300, scenarios: [] };
  const catalog = { enabled: true, may_start: true, environments: [env] };
  assert.equal(sandboxBlock(catalog, env, []), null);
  assert.match(sandboxBlock({ ...catalog, may_start: false }, env, []), /lab_operator/);
  assert.match(sandboxBlock(catalog, { ...env, available: false }, []), /not answering/);
  assert.match(sandboxBlock(catalog, env, [{ environment: "staging", state: "cleanup_failed" }]), /cleanup failed/);
  assert.ok(sandboxBlock(catalog, env, undefined));
  assert.equal(validExperimentReason("   test "), false);
  assert.equal(validExperimentReason("  check  "), true);
  assert.equal(validExperimentReason("x".repeat(400)), true);
  assert.equal(validExperimentReason("x".repeat(401)), false);
  assert.equal(validDuration(29, 300), false);
  assert.equal(validDuration(30, 300), true);
  assert.equal(validDuration(301, 300), false);
});
