"""Trial runs: a command is tried on a copy of the simulated cluster, and the prediction must match what it really does."""

from __future__ import annotations

from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient

from app import simulation
from app.action_gate import OutcomeUnknown
from app.cases import CaseError, CaseService, Conflict, NotFound, Unavailable, build_proposed_action
from app.factory import create_app
from app.schemas import AlertIn, AlertmanagerAlert, Cause, GeminiActionOut, ReviewIn
from app.store import CaseStore
from app.tools.prometheus import METRICS
from simulator.telemetry import prometheus_range

ACTION = "ACT-1"
UNDO = "kubectl rollout undo deployment/checkoutservice"


class Desk:
    """A case service on the running simulator, whose clock only moves when a test says so."""

    def __init__(self, path, sim, monkeypatch):
        self.sim, self.monkeypatch, self.start = sim, monkeypatch, sim.cluster.clock()
        self.wait(0)
        self.svc = CaseService(CaseStore(str(path)))

    def wait(self, seconds):
        self.monkeypatch.setattr(self.sim.cluster, "clock", lambda: self.start + seconds)

    def case(self, scenario="S10", command=UNDO, **changes):
        alert = self.sim.inject(self.sim.Inject(scenario_id=scenario))["alert"]
        return self.propose(self.svc.receive_alertmanager([AlertmanagerAlert(**alert)])[0].id, command, **changes)

    def propose(self, case, command=UNDO, **changes):
        inc = self.svc.get(case)
        inc.status = "diagnosed"
        inc.causes = [Cause(rank=1, service=inc.service, cause_type="bad_config", summary="x", confidence=0.9)]
        inc.proposed_action = build_proposed_action(ACTION, GeminiActionOut(description="x", command=command), "default")
        self.svc.store.update_incident(inc.model_copy(update=changes))
        return case

    def simulate(self, case):
        return self.svc.simulate(case, ACTION, "alice").simulation

    def prepare(self, case):
        self.svc.dry_run(case, ACTION, "alice")
        self.svc.record_review(case, ReviewIn(decision="accept", reason="Matches the change"), "alice")

    def fix(self, case):
        self.prepare(case)
        self.svc.approve(case, ACTION, "bob", "To see what it really does")  # some of these fail their trial run

    def really(self, reading):
        """What the cluster itself shows over the five minutes that the trial run covered."""
        self.wait(300)
        query = METRICS[reading.metric].query.format(s=reading.service)
        points = prometheus_range(self.sim.cluster, query, self.start, self.start + 300, 10)[0]["values"]
        values = [float(v) for _, v in points]
        return values[-1] - values[0] if reading.metric == "restarts" else max(values[-7:])

    def state(self):
        return deepcopy({k: v for k, v in vars(self.sim.cluster).items() if k != "clock"})


@pytest.fixture
def desk(tmp_path, simulator, monkeypatch):
    return Desk(tmp_path / "sim.db", simulator, monkeypatch)


# -- the prediction -------------------------------------------------------------------


@pytest.mark.parametrize("scenario, command, verdict", [
    ("S10", UNDO, "recovers"),
    ("S10", "kubectl rollout restart deployment/checkoutservice", "does_not_recover"),
    ("S12", "kubectl rollout undo deployment/frontend", "recovers"),
    ("S01", "kubectl rollout restart deployment/productcatalogservice", "does_not_recover"),
    ("S07", "kubectl set resources deployment/recommendationservice --limits=memory=900Mi", "recovers"),
    ("S07", "kubectl set resources deployment/recommendationservice --limits=memory=460Mi", "does_not_recover"),
])
def test_the_prediction_is_what_then_happens(desk, scenario, command, verdict):
    case = desk.case(scenario, command)
    before = desk.state()
    found = desk.simulate(case)
    assert found.verdict == verdict
    assert desk.state() == before  # only the copy changed

    desk.fix(case)
    for reading in found.readings:
        assert desk.really(reading) == pytest.approx(reading.with_command, abs=0.01)


def test_what_a_prediction_says(desk):
    found = desk.simulate(desk.case())
    assert [(r.service, r.metric, r.unit, r.limit) for r in found.readings] == [
        ("checkoutservice", "error_rate", "%", 5.0), ("frontend", "error_rate", "%", 5.0)
    ]
    assert found.readings[0].without_command > 95 and found.readings[0].with_command < 2
    assert found.recovers_after_s == 30 and "within 30 seconds" in found.summary  # the simulator takes 30 s to settle
    assert found.simulated_by == "alice" and found.duration_s == 300


def test_restarts_are_counted_over_the_whole_run(desk):
    found = desk.simulate(desk.case("S08", "kubectl set resources deployment/adservice --limits=memory=600Mi"))
    assert (found.readings[0].metric, found.readings[0].without_command, found.readings[0].with_command) == ("restarts", 3, 0)
    assert found.verdict == "recovers" and found.recovers_after_s is None


def test_a_fault_that_is_over_needs_no_command(desk):
    case = desk.case()
    desk.sim.cluster.end_faults()
    desk.wait(60)
    assert desk.simulate(case).verdict == "not_needed"


def test_refused_calls_are_fast_but_not_healthy(desk):
    case = desk.case(metric="http_request_duration_p95_ms", threshold="> 400ms for 1m")
    found = desk.simulate(case)
    latency, errors = found.readings[0], found.readings[1]
    assert latency.metric == "p95_latency" and latency.without_command < 400
    assert errors.without_command > 95 and found.verdict == "recovers"


def test_a_second_rollback_brings_the_fault_back(desk):
    case = desk.case()
    desk.fix(case)
    desk.wait(60)
    desk.propose(case)
    found = desk.simulate(case)
    assert found.verdict == "makes_worse" and "made things worse" in found.summary

    desk.fix(case)
    assert desk.sim.cluster.error_share("checkoutservice", desk.start + 120) > 0.95
    desk.wait(120)
    desk.propose(case)
    assert desk.simulate(case).verdict == "recovers"  # and a third one repairs it again


# -- when there is nothing to predict ---------------------------------------------------


@pytest.mark.parametrize("changes, message", [
    ({"data_source": "cluster"}, "A real cluster cannot be copied"),
    ({"metric": "memory", "threshold": "> 100MB"}, "needs an alert with an upper limit"),
    ({"metric": "kube_pod_container_status_restarts_total", "threshold": ">= 1 in 10m"}, "needs an alert with an upper limit"),
    ({"status": "rejected"}, "was rejected"),
])
def test_cases_without_a_trial_run(desk, changes, message):
    case = desk.case(**changes)
    with pytest.raises(Conflict, match=message):
        desk.simulate(case)
    assert desk.svc.transactions(case) == []


def test_the_fault_of_another_incident_is_not_this_ones(desk):
    slow = desk.case("S01", "kubectl rollout restart deployment/productcatalogservice")
    checkout = desk.case("S10")  # the simulator runs one fault at a time, so this one replaced the first
    with pytest.raises(Conflict, match="now runs another incident's fault"):
        desk.simulate(slow)
    assert [(t.kind, t.status) for t in desk.svc.transactions(slow)] == [("simulation", "failed")]
    action = desk.svc.get(slow).proposed_action
    assert action.status == "pending" and action.simulation is None
    assert desk.simulate(checkout).verdict == "recovers"

    desk.wait(1)
    desk.case("S10")  # the same scenario, but a new fault
    with pytest.raises(Conflict, match="now runs another incident's fault"):
        desk.simulate(checkout)

    desk.sim.cluster.reset()
    assert desk.simulate(slow).verdict == "not_needed"


def test_an_incident_reported_by_hand_is_tried_on_whatever_runs(desk):
    desk.case()
    by_hand = desk.svc.create_incident(AlertIn(
        alert_name="Checkout fails", service="checkoutservice", firing_time=desk.svc.now(), severity="critical",
        metric="error_rate_pct", threshold="> 5% for 1m", observed_value="100%",
    ))
    assert by_hand.alert_fingerprint is None
    assert desk.simulate(desk.propose(by_hand.id)).verdict == "recovers"


def test_actions_without_a_trial_run(desk):
    case = desk.case(command="kubectl scale deployment/checkoutservice --replicas=0")
    with pytest.raises(Conflict, match="does not model the number of replicas"):
        desk.simulate(case)
    desk.propose(case, command=None)
    with pytest.raises(Conflict, match="Action is none"):
        desk.simulate(case)
    desk.propose(case)
    desk.fix(case)
    with pytest.raises(Conflict, match="Action is approved"):
        desk.simulate(case)
    with pytest.raises(NotFound):
        desk.svc.simulate(case, "ACT-OTHER", "alice")


def test_a_command_that_fails_on_the_copy(desk):
    case = desk.case(command="kubectl rollout undo deployment/emailservice")
    with pytest.raises(CaseError, match="no rollout history found"):
        desk.simulate(case)
    assert [(t.kind, t.status) for t in desk.svc.transactions(case)] == [("simulation", "failed")]
    action = desk.svc.get(case).proposed_action
    assert action.status == "pending" and action.simulation is None


@pytest.mark.parametrize("answer", [
    None,
    {},
    {"without_command": [], "trials": [{"exit_code": 0, "output": "", "with_command": []}]},
    {"without_command": [[[1, "1"]]] * 2, "trials": [{"exit_code": 0, "output": "", "with_command": [[[1, "NaN"]]] * 2}]},
    {"without_command": [[[1, "1"]]] * 2, "trials": []},
])
def test_no_usable_answer_is_not_a_prediction(desk, answer):
    case = desk.case()

    def post(url, json, timeout):
        if answer is None:
            raise httpx.ReadTimeout("no answer")
        return httpx.Response(200, request=httpx.Request("POST", url), json=answer)

    desk.monkeypatch.setattr(simulation.httpx, "post", post)
    with pytest.raises(Unavailable, match="did not answer"):
        desk.simulate(case)
    assert desk.svc.get(case).proposed_action.simulation is None


def test_a_service_the_simulator_does_not_have(desk):
    with pytest.raises(CaseError, match="no error rate for billing"):
        desk.simulate(desk.case(service="billing"))


# -- its place in the action gate ---------------------------------------------------------


def test_a_prediction_does_not_replace_the_dry_run_and_stays_after_approval(desk):
    case = desk.case()
    found = desk.simulate(case)
    with pytest.raises(Conflict, match="Run a passing dry run"):
        desk.svc.approve(case, ACTION, "bob")
    desk.fix(case)
    assert desk.svc.get(case).proposed_action.simulation == found
    steps = desk.svc.transactions(case)
    assert [(t.kind, t.status) for t in steps] == [("simulation", "succeeded"), ("dry_run", "succeeded"), ("execute", "succeeded")]
    row = next(r for r in desk.svc.audit(case) if r["event"] == "action_simulated")
    assert row["payload"]["transaction_id"] == steps[0].id and row["payload"]["simulation"]["verdict"] == "recovers"


def test_a_prediction_from_before_an_unknown_outcome_is_dropped(desk):
    case = desk.case()
    desk.simulate(case)
    desk.prepare(case)
    run = desk.svc.runner.executor

    def lost_answer(argv, timeout):
        run(argv, timeout)
        raise OutcomeUnknown("no answer")

    desk.monkeypatch.setattr(desk.svc.runner, "executor", lost_answer)
    with pytest.raises(CaseError, match="may have run"):
        desk.svc.approve(case, ACTION, "bob")
    assert desk.svc.get(case).proposed_action.simulation is None
    desk.wait(60)
    assert desk.simulate(case).verdict == "makes_worse"  # it did run, so running it again undoes the fix


def test_a_trial_run_locks_the_case_while_it_runs(desk):
    case, predict, refused = desk.case(), simulation.predict, []

    def meanwhile(*args):
        with pytest.raises(Conflict, match="A trial run started by alice is still running") as error:
            desk.svc.dry_run(case, ACTION, "eve")
        refused.append(error)
        return predict(*args)

    desk.monkeypatch.setattr(simulation, "predict", meanwhile)
    desk.simulate(case)
    assert refused


def test_simulate_over_http(desk):
    desk.monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    http, case = TestClient(create_app(store=desk.svc.store)), desk.case()
    url = f"/api/incidents/{case}/actions/{ACTION}/simulate"
    assert http.post(url).status_code == 401
    signed_in = {"Authorization": "Bearer alice-token-0123456789"}
    body = http.post(url, headers=signed_in).json()
    assert body["status"] == "pending" and body["simulation"]["verdict"] == "recovers"
    http.headers.update(signed_in)
    assert http.get(f"/api/incidents/{case}").json()["proposed_action"] == body
    rows = http.get("/api/transactions", params={"kind": "simulation"}).json()
    assert [(r["incident_id"], r["detail"]) for r in rows] == [(case, body["simulation"]["summary"])]
    desk.svc.record_review(case, ReviewIn(decision="reject", reason="Wrong service"), "alice")
    assert http.post(url, headers=signed_in).status_code == 409
