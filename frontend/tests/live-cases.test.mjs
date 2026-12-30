import assert from "node:assert/strict";
import test from "node:test";
import {
  alertTitle,
  approvalLock,
  average,
  canCheckRecovery,
  canCompare,
  canRunFix,
  causeEvidence,
  caseState,
  edgesNear,
  evidenceIds,
  failedRequests,
  filterCases,
  improving,
  layoutServices,
  mergeSteps,
  minutesToFix,
  needsPerson,
  optionResult,
  plainCauses,
  recovered,
  requestsThrough,
  serviceEdges,
  silentSources,
  sourceStatus,
  stepsForPeople,
  spansOf,
  when,
  withoutSource,
} from "../src/lib/live/cases.ts";

const cause = {
  rank: 1,
  service: "checkoutservice",
  cause_type: "bad_config",
  summary: "Wrong port",
  confidence: 0.87,
  claims: [{ text: "Port changed", exhibits: ["CHG-2"], status: "supported" }],
};
const fix = (extra = {}) => ({
  id: "ACT-1",
  command: "kubectl rollout undo deployment/checkoutservice -n default",
  status: "pending",
  recovery: null,
  recovery_confirmation: null,
  ...extra,
});
const check = (values, checked_at = "2026-12-26T21:30:00Z") => ({
  values,
  checked_at,
  below_limit: Math.max(...values) < 5,
});
const make = (extra = {}) => ({
  id: "INC-1",
  alert_name: "CheckoutHighErrorRate",
  service: "checkoutservice",
  summary: "Customers cannot pay",
  severity: "critical",
  firing_time: "2026-12-26T21:20:00Z",
  status: "diagnosed",
  causes: [cause],
  tool_log: [],
  timeline: [],
  reviews: [],
  corrected_cause: null,
  proposed_action: null,
  submitted_by: null,
  impact: null,
  ...extra,
});

test("each stage of a case has one plain status", () => {
  const ran = (extra) =>
    make({ status: "confirmed", proposed_action: fix({ status: "approved", ...extra }) });
  for (const [item, key, open] of [
    [make({ status: "new", causes: [] }), "new", true],
    [make({ status: "investigating" }), "investigating", true],
    [make({ status: "failed" }), "failed", true],
    [make(), "review", true],
    [make({ status: "rejected", proposed_action: fix() }), "rejected", false],
    [make({ status: "confirmed" }), "reviewed", false],
    [make({ status: "confirmed", proposed_action: fix() }), "fix", true],
    [make({ status: "confirmed", proposed_action: fix({ status: "blocked" }) }), "blocked", false],
    [ran(), "check", true],
    [ran({ recovery: check([1, 1, 1]) }), "fixed", false],
    [ran({ recovery: check([60, 70, 80]) }), "check", true],
  ]) {
    const state = caseState(item);
    assert.deepEqual([state.key, state.open], [key, open], state.label);
  }
});

test("a case that Exhibit handles by itself waits for nobody until it is handed over", () => {
  const auto = (status, extra = {}) => make({ automation: { status, checks: [] }, ...extra });
  for (const item of [auto("working"), auto("watching", { proposed_action: fix({ status: "approved" }) })]) {
    assert.deepEqual([caseState(item).key, caseState(item).open, needsPerson(item)], ["auto", true, false]);
  }
  assert.match(approvalLock(auto("working", { status: "confirmed", proposed_action: fix() }), "Ben"), /by itself/);
  assert.equal(needsPerson(auto("handed_over")), true);
  assert.equal(needsPerson(auto("handed_over", { status: "failed", causes: [] })), true);
  const steps = [{ transaction: { incident_id: "INC-1" } }];
  assert.deepEqual(stepsForPeople(steps, [auto("watching")]), []);
  assert.deepEqual(stepsForPeople(steps, [auto("handed_over")]), steps);
  const done = fix({ status: "approved", recovery: check([1, 1, 1]) });
  assert.equal(caseState(auto("fixed", { proposed_action: done })).key, "fixed");
});

test("falling numbers are not called failing, and never called fixed", () => {
  const falling = fix({ status: "approved", recovery: check([6.6, 0.7, 0.7]) });
  assert.equal(improving(falling), true);
  assert.equal(recovered(falling), false);
  assert.equal(
    caseState(make({ status: "confirmed", proposed_action: falling })).label,
    "Getting better",
  );
  assert.equal(improving(fix({ status: "approved", recovery: check([9, 3, 8]) })), false);
  assert.equal(improving(fix({ status: "approved", recovery: check([9, 9, 9]) })), false);
});

test("the newest answer about recovery wins", () => {
  const told = (value, confirmed_at) => ({ recovered: value, confirmed_at, note: "" });
  const good = check([1, 1, 1]);
  assert.equal(recovered(fix({ recovery: good })), null, "it never ran");
  assert.equal(
    recovered(fix({ status: "approved", recovery: good, recovery_confirmation: told(false, "2026-12-26T22:00:00Z") })),
    false,
  );
  assert.equal(
    recovered(fix({ status: "approved", recovery: good, recovery_confirmation: told(false, "2026-12-26T21:00:00Z") })),
    true,
  );
});

test("a fix stays locked until the cause is accepted, checked and approved by someone else", () => {
  const ready = fix({ status: "dry_run_ready" });
  const accepted = { status: "confirmed", proposed_action: ready };
  assert.match(approvalLock(make({ proposed_action: ready }), "Ben"), /Accept the cause/);
  assert.match(approvalLock(make({ status: "rejected", proposed_action: ready }), "Ben"), /overruled/);
  assert.match(approvalLock(make({ ...accepted, corrected_cause: cause }), "Ben"), /overruled/);
  assert.match(approvalLock(make({ ...accepted, proposed_action: fix() }), "Ben"), /safety check/);
  assert.match(approvalLock(make({ ...accepted, submitted_by: "Ben" }), "Ben"), /another reviewer/);
  assert.equal(approvalLock(make({ ...accepted, submitted_by: "Asha" }), "Ben"), null);
  assert.equal(canRunFix(make({ ...accepted, corrected_cause: cause })), false);
});

test("replayed steps are not listed twice", () => {
  const step = (number, summary) => ({ step: number, summary });
  assert.deepEqual(
    mergeSteps([step(1, "old"), step(2, "b")], [step(3, "c"), step(1, "new")]).map((s) => s.summary),
    ["new", "b", "c"],
  );
});

test("search reads the words on screen, and filters combine", () => {
  const cases = [
    make(),
    make({ id: "INC-2", service: "frontend", alert_name: "FrontendHighLatency", severity: "warning", status: "new", causes: [], firing_time: "2026-12-26T22:00:00Z" }),
  ];
  const find = (extra) =>
    filterCases(cases, { query: "", state: "all", severity: "all", sort: "newest", ...extra }).map((item) => item.id);
  assert.deepEqual(find({}), ["INC-2", "INC-1"]);
  assert.deepEqual(find({ sort: "severity" }), ["INC-1", "INC-2"]);
  assert.deepEqual(find({ query: "wrong setting" }), ["INC-1"]);
  assert.deepEqual(find({ state: "mine" }), ["INC-1"]);
  assert.deepEqual(find({ state: "open", severity: "warning" }), ["INC-2"]);
  assert.equal(needsPerson(cases[1]), false);
});

test("one failed request is not counted once for every service it passed", () => {
  const services = [{ failed_requests: 961 }, { failed_requests: 1100 }, { failed_requests: null }];
  assert.equal(failedRequests(make({ impact: { services } })), 1100);
  assert.equal(failedRequests(make({ impact: { services: [{ failed_requests: null }] } })), null);
  assert.equal(failedRequests(make()), null);
});

test("the map draws each connection once and survives a loop", () => {
  const edge = (caller, callee) => ({ caller, callee });
  const item = make({
    tool_log: [
      { edges: [edge("web", "shop"), edge("shop", "pay")], exhibits: ["TRACE-1"] },
      { edges: [edge("web", "shop"), edge("pay", "pay")], exhibits: ["TRACE-1", "MET-1"] },
    ],
  });
  const edges = serviceEdges([item]);
  assert.equal(edges.length, 2);
  assert.deepEqual(evidenceIds(item), ["TRACE-1", "MET-1", "CHG-2"]);
  assert.deepEqual(edgesNear(edges, ["pay"]), [edge("shop", "pay")]);
  const x = Object.fromEntries(layoutServices(["pay", "web", "shop"], edges).map((n) => [n.name, n.x]));
  assert.ok(x.web < x.shop && x.shop < x.pay);
  assert.equal(layoutServices(["a", "b"], [edge("a", "b"), edge("b", "a")]).length, 2);
});

test("times and averages leave out what is not known", () => {
  const fixed = make({ status: "confirmed", proposed_action: fix({ status: "approved", recovery: check([1, 1, 1]) }) });
  assert.equal(minutesToFix(fixed), 10);
  assert.equal(minutesToFix(make()), null);
  assert.equal(average([10, null, undefined, 20]), 15);
  assert.equal(average([null]), null);
  assert.equal(when("2026-12-26T21:14:15Z"), "26 Dec, 21:14");
  assert.equal(when(null), "—");
});

test("codes are shown as words", () => {
  assert.equal(alertTitle("CheckoutHighErrorRate"), "Checkout high error rate");
  assert.equal(plainCauses("speaks against x (bad_config)."), "speaks against x (wrong setting).");
});

test("fixes can be compared until one has run or was blocked", () => {
  const practice = { data_source: "simulated" };
  assert.equal(canCompare(make(practice)), true, "no fix was suggested");
  assert.equal(canCompare(make({ ...practice, status: "confirmed", proposed_action: fix() })), true);
  assert.equal(canCompare(make({ data_source: "cluster" })), false);
  assert.equal(canCompare(make({ ...practice, status: "new", causes: [] })), false);
  assert.equal(canCompare(make({ ...practice, status: "rejected" })), false);
  assert.equal(canCompare(make({ ...practice, status: "confirmed", corrected_cause: cause })), false);
  for (const status of ["approved", "blocked"])
    assert.equal(canCompare(make({ ...practice, proposed_action: fix({ status }) })), false);
});

test("a compared fix says what it did to the worst reading", () => {
  const line = (service, without_command, with_command) => ({
    service, metric: "error_rate", unit: "%", limit: 5, without_command, with_command,
  });
  const option = (verdict, readings, recovers_after_s = null) => ({
    title: "x", command: "x", proposed: false, error: null, simulation: { verdict, readings, recovers_after_s },
  });
  const both = [line("frontend", 8.5, 0.6), line("checkoutservice", 100, 0.82)];
  assert.deepEqual(optionResult(option("recovers", both, 30)), {
    tone: "good", label: "Works in 30 seconds", detail: "Failed requests on checkoutservice go from 100% to 0.8%.",
  });
  assert.equal(optionResult(option("recovers", both)).label, "Works");
  const same = optionResult(option("does_not_recover", [line("checkoutservice", 100, 100)]));
  assert.deepEqual([same.tone, same.detail], ["bad", "Failed requests on checkoutservice stay at 100%."]);
  const failed = (error) => optionResult({ title: "x", command: "x", proposed: false, simulation: null, error });
  assert.equal(failed('$ kubectl\nerror: no rollout history found for deployment "x"').detail, "There is no earlier version to go back to.");
  assert.equal(failed("$ kubectl\nsomething else").detail, "something else");
});

test("a person checks recovery when Exhibit cannot measure it", () => {
  const practice = { data_source: "simulated" };
  assert.equal(canCheckRecovery(make({ ...practice, metric: "error_rate_pct" })), true);
  assert.equal(canCheckRecovery(make({ ...practice, metric: "kube_pod_container_status_restarts_total" })), false);
  assert.equal(canCheckRecovery(make({ data_source: "cluster", metric: "error_rate_pct" })), false);
});

const look = (tool, extra = {}) => ({
  step: 1, kind: "tool", tool, args: {}, status: "ok", summary: "", exhibits: [], edges: [], ...extra,
});
const slow = { ...cause, service: "cart", cause_type: "latency", claims: [{ text: "x", exhibits: ["TRACE-1", "MET-1"], status: "supported" }] };

test("a cause is doubted only when every telltale reading stayed normal", () => {
  const read = (id, summary, service = "cart") =>
    look("get_metrics", { args: { service, metric: "http_request_duration_p95_ms" }, exhibits: [id], summary });
  const against = (...tool_log) => causeEvidence(make({ tool_log }), slow).against.map(({ id }) => id);
  assert.deepEqual(against(read("MET-1", "baseline 5ms, no anomaly")), ["MET-1"]);
  assert.deepEqual(against(read("MET-1", "no anomaly"), read("MET-2", "ANOMALY from 10:00")), []);
  const other = causeEvidence(make({ tool_log: [read("MET-1", "no anomaly", "frontend")] }), slow);
  assert.deepEqual([other.against, other.missing], [[], ["The response time of cart was never read."]]);
  assert.deepEqual(causeEvidence(make({ tool_log: [] }), { ...slow, cause_type: "bad_config" }).missing, []);
});

test("removing a source counts the evidence that is left", () => {
  assert.deepEqual(withoutSource(slow), [
    { name: "Prometheus", lost: 1, left: 1 },
    { name: "Jaeger", lost: 1, left: 1 },
  ]);
  assert.deepEqual(withoutSource({ ...slow, claims: [] }), []);
});

test("a source's last answer is kept apart from its latest result", () => {
  const old = make({ id: "old", firing_time: "2026-12-26T10:00:00Z", tool_log: [look("get_logs")] });
  const fresh = make({ id: "new", firing_time: "2026-12-27T10:00:00Z", tool_log: [look("get_logs", { status: "unavailable" })] });
  const loki = sourceStatus([old, fresh], "Loki");
  assert.deepEqual([loki.state, loki.answered.id], ["silent", "old"]);
  assert.deepEqual(sourceStatus([old], "Jaeger"), { state: "unused", answered: null });
  assert.deepEqual(silentSources(fresh), ["Loki"]);
});

test("a service only reports the parts of a request it handled", () => {
  const span = (service, duration_ms, status = "ok") => ({ service, duration_ms, status });
  const record = { spans: [span("cart", 4), span("cart", 9, "error"), span("web", 20, "slow")] };
  assert.deepEqual(spansOf(record, "cart"), { count: 2, longest: 9, failed: 1 });
  assert.equal(spansOf(record, "web").failed, 0);
  assert.equal(spansOf(record, "mail"), null);
  const trace = look("get_traces", { args: { service: "web" }, exhibits: ["TRACE-1"], edges: [{ caller: "web", callee: "cart" }] });
  const item = make({ tool_log: [trace] });
  assert.deepEqual(requestsThrough([item], "cart").map(({ id }) => id), ["TRACE-1"]);
  assert.deepEqual(requestsThrough([item], "mail"), []);
});

test("blocked fixes report health without claiming execution", () => {
  const fix = { status: "blocked" };
  const item = { status: "accepted", proposed_action: fix };
  assert.equal(caseState(item).label, "Fix blocked");
  fix.recovery = { below_limit: false };
  assert.equal(caseState(item).open, true);
  fix.recovery.below_limit = true;
  assert.equal(caseState(item).label, "Service healthy");
  assert.equal(recovered(fix), null);
});
