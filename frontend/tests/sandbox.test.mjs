import assert from "node:assert/strict";
import test from "node:test";
import { sandboxStartAvailable } from "../src/lib/v2/sandbox.ts";

const catalog = { enabled: true, may_start: true };

test("starting requires a granted sandbox and a loaded experiment history", () => {
  assert.equal(sandboxStartAvailable(catalog, "staging"), false);
  assert.equal(sandboxStartAvailable({ ...catalog, enabled: false }, "staging", []), false);
  assert.equal(sandboxStartAvailable({ ...catalog, may_start: false }, "staging", []), false);
  assert.equal(sandboxStartAvailable(catalog, "staging", []), true);
});

test("uncertain or incomplete cleanup blocks another experiment in its environment", () => {
  for (const state of ["running", "stopping", "unknown", "cleanup_failed"]) {
    const history = [{ environment: "staging", state }];
    assert.equal(sandboxStartAvailable(catalog, "staging", history), false);
    assert.equal(sandboxStartAvailable(catalog, "other", history), true);
  }
  for (const state of ["cleaned_up", "refused"]) {
    assert.equal(sandboxStartAvailable(catalog, "staging", [{ environment: "staging", state }]), true);
  }
});
