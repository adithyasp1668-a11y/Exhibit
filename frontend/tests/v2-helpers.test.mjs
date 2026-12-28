import assert from "node:assert/strict";
import test from "node:test";
import {
  canCloseIncident,
  canProposePlan,
  canReviewIncident,
  CUSTOMWORKS_PROBE_NAME,
  describeChange,
  PLAN_STATE_LABEL,
  planActions,
  postDispatchEvidence,
  snapshotStatus,
} from "../src/lib/v2/helpers.ts";

const NOW = Date.parse("2026-12-29T10:00:00Z");

const basePolicy = {
  environment: "staging",
  mode: "controlled",
  services: ["catalog"],
  changes: ["set_config", "deploy_revision"],
  config_keys: ["DB_PORT"],
  separate_approver: true,
  plan_valid_s: 900,
  executor_connected: true,
  policy_revision: "rev-1",
};

const basePlan = {
  plan_id: "plan-1",
  incident_id: "inc-1",
  environment: "staging",
  service: "catalog",
  check_service: "catalog",
  state: "proposed",
  base_revision: "a".repeat(40),
  change: {
    type: "set_config",
    key: "DB_PORT",
    from_value: "5433",
    to_value: "5432",
  },
  evidence_ids: ["observation:cw/obs-1"],
  reason: "Restore DB port",
  tests: [{ name: "smoke", ok: true, detail: "ok" }],
  rollback: "Revert DB_PORT to 5433",
  policy_revision: "rev-1",
  plan_digest: "d".repeat(64),
  expires_at: "2026-12-29T10:15:00Z",
  proposed_by: "alice",
  proposed_at: "2026-12-29T09:59:00Z",
  approved_by: null,
  approved_at: null,
  dispatched_by: null,
  dispatched_at: null,
  applied_at: null,
  detail: "",
  checks: [{ check: "base_revision", ok: true, detail: "ok" }],
  verification: null,
};

const baseIncident = {
  incident_id: "inc-1",
  environment: "staging",
  workflow: "checkout",
  step: "payment",
  problem: "rejected",
  title: "checkout: payment rejected",
  status: "open",
  opened_at: "2026-12-29T09:50:00Z",
  updated_at: "2026-12-29T09:55:00Z",
  closed_at: null,
  affected: 2,
  unresolved: 2,
  service_state: "failing",
  business_state: "open",
  investigation: { status: "done", detail: "" },
};

test("separate_approver prevents the proposer from approving their own plan", () => {
  const alice = { name: "alice", roles: ["viewer", "reviewer", "operator"] };
  const bob = { name: "bob", roles: ["viewer", "reviewer", "operator"] };
  const aliceActions = planActions(basePlan, basePolicy, alice, NOW);
  const bobActions = planActions(basePlan, basePolicy, bob, NOW);
  assert.equal(aliceActions.canApprove, false);
  assert.equal(aliceActions.canReject, true);
  assert.equal(bobActions.canApprove, true);
  assert.equal(bobActions.canExecute, false);
});

test("only operators can execute approved plans, and only in controlled mode", () => {
  const approved = { ...basePlan, state: "approved", approved_by: "bob" };
  const viewer = { name: "v", roles: ["viewer"] };
  const reviewerOnly = { name: "bob", roles: ["viewer", "reviewer"] };
  const operator = { name: "ops", roles: ["viewer", "operator"] };

  assert.equal(planActions(approved, basePolicy, viewer, NOW).canExecute, false);
  assert.equal(planActions(approved, basePolicy, reviewerOnly, NOW).canExecute, false);
  assert.equal(planActions(approved, basePolicy, operator, NOW).canExecute, true);
  assert.equal(
    planActions(approved, { ...basePolicy, mode: "recommend" }, operator, NOW).canExecute,
    false,
  );
  assert.equal(
    planActions(approved, { ...basePolicy, policy_revision: "rev-2" }, operator, NOW).canExecute,
    false,
  );
});

test("applied is distinct from verified, and unknown blocks with reconcile options", () => {
  const operator = { name: "ops", roles: ["operator"] };
  const applied = { ...basePlan, state: "applied", dispatched_at: "2026-12-29T09:59:30Z" };
  const unknown = { ...basePlan, state: "unknown", dispatched_at: "2026-12-29T09:59:30Z" };

  assert.notEqual(PLAN_STATE_LABEL.applied[0], "good");
  assert.equal(PLAN_STATE_LABEL.verified[0], "good");

  const appliedActions = planActions(applied, basePolicy, operator, NOW);
  assert.equal(appliedActions.canVerify, true);
  assert.deepEqual(appliedActions.reconcileOutcomes, ["not_recovered"]);

  const unknownActions = planActions(unknown, basePolicy, operator, NOW);
  assert.equal(unknownActions.canVerify, false);
  assert.deepEqual(unknownActions.reconcileOutcomes, ["applied", "not_applied"]);
});

test("describeChange renders exact before/after values for config and revision changes", () => {
  const cfg = describeChange(basePlan.change, basePlan.base_revision);
  assert.equal(cfg.before, "5433");
  assert.equal(cfg.after, "5432");
  assert.equal(cfg.target, "DB_PORT");

  const deploy = describeChange(
    { type: "deploy_revision", revision: "b".repeat(40) },
    "a".repeat(40),
  );
  assert.equal(deploy.before, "a".repeat(40));
  assert.equal(deploy.after, "b".repeat(40));
});

test("CustomWorks probe reports fresh synthetic, failing, stale, unavailable, and no-data accurately", () => {
  const freshSnap = { stale: false, sampled_at: "2026-12-29T09:59:45Z" };
  const oldSnap = { stale: false, sampled_at: "2026-12-29T09:55:00Z" };

  const ok = snapshotStatus(
    freshSnap,
    { service: CUSTOMWORKS_PROBE_NAME, requests_per_second: null, error_percent: 0, p95_ms: 44, unavailable: false },
    NOW,
  );
  assert.equal(ok.tone, "good");
  assert.match(ok.label, /probe/i);

  const failing = snapshotStatus(
    freshSnap,
    { service: CUSTOMWORKS_PROBE_NAME, requests_per_second: null, error_percent: 100, p95_ms: 210, unavailable: false },
    NOW,
  );
  assert.equal(failing.tone, "bad");

  const unavailable = snapshotStatus(
    freshSnap,
    { service: CUSTOMWORKS_PROBE_NAME, requests_per_second: null, error_percent: null, p95_ms: null, unavailable: true },
    NOW,
  );
  assert.equal(unavailable.label, "Unavailable");

  const stale = snapshotStatus(
    oldSnap,
    { service: CUSTOMWORKS_PROBE_NAME, requests_per_second: null, error_percent: 0, p95_ms: 40, unavailable: false },
    NOW,
  );
  assert.equal(stale.label, "Stale");

  const noData = snapshotStatus(
    freshSnap,
    { service: "api", requests_per_second: null, error_percent: null, p95_ms: null, unavailable: false },
    NOW,
  );
  assert.equal(noData.label, "No data");
});

test("incident review, proposal, and closing obey backend permissions and state", () => {
  const viewer = { name: "v", roles: ["viewer"] };
  const reviewer = { name: "r", roles: ["reviewer"] };
  const operator = { name: "o", roles: ["operator"] };

  assert.equal(canReviewIncident(baseIncident, viewer).allowed, false);
  assert.equal(canReviewIncident(baseIncident, reviewer).allowed, true);
  assert.equal(
    canReviewIncident({ ...baseIncident, status: "closed" }, reviewer).allowed,
    false,
  );
  assert.equal(canProposePlan(baseIncident, { ...basePolicy, mode: "observe" }, operator).allowed, false);
  assert.equal(canProposePlan(baseIncident, basePolicy, operator).allowed, true);
  assert.equal(
    canCloseIncident({ ...baseIncident, close_checks: [{ ok: false }] }, operator).allowed,
    false,
  );
  assert.equal(
    canCloseIncident({ ...baseIncident, close_checks: [{ ok: true }] }, operator).allowed,
    true,
  );
});

test("postDispatchEvidence keeps only matching service observations at or after dispatch", () => {
  const items = [
    { evidence_id: "event:s/e1", kind: "event", service: null, observed_at: "2026-12-29T10:01:00Z" },
    { evidence_id: "observation:s/old", kind: "request", service: "catalog", observed_at: "2026-12-29T09:50:00Z" },
    { evidence_id: "observation:s/other", kind: "request", service: "billing", observed_at: "2026-12-29T10:01:00Z" },
    { evidence_id: "observation:s/new", kind: "request", service: "catalog", observed_at: "2026-12-29T10:01:00Z" },
  ];
  const filtered = postDispatchEvidence(items, {
    service: "catalog",
    check_service: "catalog",
    dispatched_at: "2026-12-29T10:00:00Z",
  });
  assert.deepEqual(filtered.map((item) => item.evidence_id), ["observation:s/new"]);
});
