import assert from "node:assert/strict";
import test from "node:test";
import { keyState, nameProblem, replacementScope } from "../src/lib/live/api-keys.ts";

const now = Date.parse("2026-12-29T09:00:00Z");
const key = (more) => ({ status: "active", expires_at: null, ...more });

test("a key's label says when a person has to act", () => {
  const label = (more) => keyState(key(more), now).label;
  assert.equal(label({}), "Active");
  assert.equal(label({ expires_at: "2027-01-28T09:00:00+00:00" }), "Active");
  assert.equal(label({ expires_at: "2027-01-02T09:00:00+00:00" }), "Expires soon");
  assert.equal(label({ status: "expired", expires_at: "2026-12-28T09:00:00+00:00" }), "Expired");
  // It ran out while the page was open.
  assert.equal(label({ expires_at: "2026-12-29T08:59:00+00:00" }), "Expired");
  assert.equal(label({ status: "revoked", expires_at: "2027-01-02T09:00:00+00:00" }), "Revoked");
});

test("system names follow the backend's rule", () => {
  for (const good of ["production", "eu-west_1", "a", "a".repeat(64)])
    assert.equal(nameProblem(good), undefined, good);
  for (const bad of ["", "Production", "1st", "my app", "a/b", "a".repeat(65)])
    assert.ok(nameProblem(bad), bad);
});

test("replacing a key keeps the environment and never widens its permissions", () => {
  for (const permission of ["events", "service_snapshots"]) {
    const scope = { environment: "staging", permissions: [permission] };
    assert.deepEqual(replacementScope(key(scope)), scope);
  }
  assert.deepEqual(replacementScope(key({})), {
    environment: "default", permissions: ["events", "service_snapshots"],
  });
});
