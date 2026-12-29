import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  canCloseIncident,
  canProposePlan,
  canReviewIncident,
  customerImpact,
  describeAnalysis,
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

test("postDispatchEvidence keeps only readings of the service seen and received after the change was sent", () => {
  const sent = "2026-12-29T10:00:00+00:00";
  const later = "2026-12-29T10:01:00Z";
  const row = (name, changes) => ({
    evidence_id: name, kind: "request", service: "catalog", observed_at: later, received_at: later, ...changes,
  });
  const filtered = postDispatchEvidence(
    [
      row("event", { kind: "event", service: null }),
      row("old", { observed_at: "2026-12-29T09:50:00Z" }),
      row("fast-clock", { received_at: "2026-12-29T09:59:59Z" }),
      row("no-receipt", { received_at: null }),
      row("other", { service: "billing" }),
      row("new", {}),
    ],
    { service: "catalog", check_service: "catalog", dispatched_at: sent },
  );
  assert.deepEqual(filtered.map((item) => item.evidence_id), ["new"]);
});

const sample = (name) =>
  JSON.parse(readFileSync(new URL(`../../docs/contracts/v2-samples/${name}.json`, import.meta.url), "utf8"));

test("an incident without linked transactions says the impact is unknown, never zero", () => {
  const impact = customerImpact(sample("web-incident-monitoring"));
  assert.equal(impact.label, "Business impact unknown");
  assert.equal(impact.count, null);
  assert.notEqual(impact.tone, "good");
  assert.doesNotMatch(impact.note, /\b0\b|settled/);

  assert.equal(customerImpact(sample("web-incident")).label, "1 of 1 unresolved");
  assert.equal(customerImpact({ affected: 2, unresolved: 0 }).tone, "good");
});

const finding = {
  service: "catalog", summary: "x", supporting_ids: ["observation:m/1"], conflicting_ids: [],
  uncertainty: "Moderate confidence. Evidence supports a hypothesis, not a confirmed cause.", confidence: null,
};
const report = (changes) => ({
  incident_id: "i", model: null, findings: [finding], gaps: [], risk: "medium", proposed_change: null, ...changes,
});

test("Gemini is named as the source only when the report names it", () => {
  assert.equal(describeAnalysis(report({ model: "gemini-3-flash" })).source, "gemini");
  const other = describeAnalysis(sample("web-incident").report);
  assert.equal(other.source, "other");
  assert.match(other.sourceNote, /fixture, no model was called/);
  assert.equal(describeAnalysis(report({})).sourceLabel, "Rule-based analysis");

  for (const [status, words] of [
    ["quota_exhausted", /quota/], ["timeout", /in time/], ["disabled", /not switched on/],
    ["invalid_output", /not used/], ["insufficient_or_conflicting", /not asked/], ["brand_new_status", /brand new status/],
  ]) {
    const found = describeAnalysis(report({ gaps: [`Local rules only. Gemini status: ${status}.`] }));
    assert.equal(found.source, "rules");
    assert.equal(found.sourceLabel, "Rule-based fallback");
    assert.match(found.sourceNote, words);
    assert.doesNotMatch(found.sourceNote, /no AI model was used|zero (model )?calls/i);
    assert.deepEqual(found.missing, []); // the source is not a missing reading
  }
});

test("insufficient, conflicting, competing and missing evidence are told apart", () => {
  const kind = (changes) => describeAnalysis(report(changes)).evidence;
  assert.equal(kind({}), "supported");
  assert.equal(kind({ findings: [] }), "insufficient");
  assert.equal(kind({ findings: [{ ...finding, conflicting_ids: ["observation:m/2"] }] }), "conflicting");
  const unsure = { ...finding, uncertainty: "Low confidence. Resolve conflicting or competing evidence first." };
  assert.equal(kind({ findings: [unsure] }), "conflicting");
  assert.equal(kind({ findings: [unsure, unsure] }), "competing");

  const found = describeAnalysis(report({ gaps: ["Business impact unknown.", "No DNS reading."] }));
  assert.deepEqual(found.missing, ["No DNS reading."]);
  assert.deepEqual(found.impact, ["Business impact unknown."]);
  // Nothing here may look like a confirmed result.
  assert.notEqual(found.evidenceTone, "good");
});

test("the server's allowed_actions has the last word on every button", () => {
  const boss = { name: "bob", roles: ["viewer", "reviewer", "operator"] };
  const approved = { ...sample("web-incident").plans[0], policy_revision: "rev-1", expires_at: "2026-12-29T10:15:00Z" };
  assert.equal(planActions(approved, basePolicy, boss, NOW).canExecute, true);
  const refused = planActions({ ...approved, allowed_actions: [] }, basePolicy, boss, NOW);
  assert.deepEqual([refused.canExecute, refused.canReject], [false, false]);
  assert.match(refused.executeReason, /server/);
  const unknown = { ...approved, state: "unknown", allowed_actions: [] };
  assert.deepEqual(planActions(unknown, basePolicy, boss, NOW).reconcileOutcomes, []);
  const verified = planActions(sample("web-plan-verified"), basePolicy, boss, NOW);
  assert.deepEqual([verified.canApprove, verified.canReject, verified.canExecute, verified.canVerify], [false, false, false, false]);
});

test("a service whose requests all fail is not shown as good", () => {
  const { sources: [source] } = sample("web-service-snapshots");
  const status = snapshotStatus(source, source.services[0], Date.parse(source.sampled_at) + 1000);
  assert.deepEqual([status.tone, status.label], ["bad", "Failing"]);
});
