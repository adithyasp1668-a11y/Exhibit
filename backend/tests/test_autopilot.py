"""Automatic fixes: what Exhibit may finish by itself on the simulator, and when it must call a person."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_simulation import UNDO
from test_watch import RESTART, Ward

from app import autopilot_policy as policy
from app import linking
from app.action_gate import OutcomeUnknown
from app.autopilot import Autopilot
from app.cases import Conflict
from app.factory import create_app
from app.orchestrator import InvestigationOrchestrator
from app.schemas import AdversarialCheck, AlertIn, AlertmanagerAlert, GeminiDiagnosisOut, ReviewIn

HEADERS = {"Authorization": "Bearer alice-token-0123456789"}


class Rules(InvestigationOrchestrator):
    """Collects real evidence from the simulator. A test decides what the model makes of it."""

    def __init__(self, store):
        stats = dict(total_tokens=0, peak_prompt_tokens=0, calls=0, retries=0, cost_usd=0, model_label="test")
        super().__init__(store, lambda: SimpleNamespace(**stats))
        self.compact, self.max_attempts = False, 1
        self.command, self.confidence, self.cited, self.rival = UNDO, 0.9, ("get_recent_changes", "get_logs"), None
        self.meanwhile = lambda incident_id: None

    def _opening(self, incident, evidence):
        return []

    def _collect(self, gemini, contents, evidence):
        evidence.call("get_recent_changes", {})
        evidence.call("get_logs", {"service": evidence.incident.service})
        return ""

    def _diagnose(self, gemini, incident, evidence, notes):
        self.meanwhile(incident.id)
        claims = [dict(text="This record supports it.", exhibits=t.exhibits) for t in incident.tool_log if t.tool in self.cited]
        causes = [dict(rank=1, service=incident.service, cause_type="bad_config", summary="x", confidence=self.confidence, claims=claims)]
        if self.rival:
            causes.append(dict(rank=2, service="paymentservice", cause_type="latency", summary="y", confidence=self.rival, claims=[]))
        action = dict(description="x", command=self.command) if self.command else None
        return GeminiDiagnosisOut(causes=causes, proposed_action=action, unknowns=[])


class Shift(Ward):
    def __init__(self, *args):
        super().__init__(*args)
        self.rules = Rules(self.svc.store)
        self.pilot = Autopilot(self.svc, self.rules)
        # Exhibit's clock stands at the simulator's, a moment before the real one that the store stamps with.
        self.monkeypatch.setattr(self.pilot, "_fresh", lambda incident_id: True)
        self.pilot.start()

    def alert(self, scenario="S10"):
        alert = self.sim.inject(self.sim.Inject(scenario_id=scenario))["alert"]
        return self.svc.receive_alertmanager([AlertmanagerAlert(**alert)])[0].id

    def handled(self, scenario="S10"):
        case = self.alert(scenario)
        self.pilot.tick()
        return case

    def result(self, case):
        return self.svc.get(case).automation

    def ran(self, case):
        return [t for t in self.svc.transactions(case) if t.kind == "execute"]


@pytest.fixture
def shift(tmp_path, simulator, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AUTOPILOT", "1")
    return Shift(tmp_path / "auto.db", simulator, monkeypatch)


def failed(result):
    return [check.label for check in result.checks if not check.ok]


# -- a clear case ---------------------------------------------------------------------


def test_a_clear_case_goes_from_alert_to_recovery_by_itself(shift):
    case = shift.handled()
    inc = shift.svc.get(case)
    assert inc.proposed_action.status == "approved" and inc.proposed_action.approved_by == policy.ACTOR
    assert inc.automation.status == "watching" and failed(inc.automation) == []
    assert inc.status == "diagnosed" and inc.reviews == []  # nobody pretends that a person accepted the cause

    shift.until(330)
    shift.pilot.tick()
    assert shift.watch(case).status == "recovered"
    assert shift.result(case).status == "fixed" and shift.result(case).finished_at
    assert [row["event"] for row in shift.svc.store.list_audit(case) if row["event"].startswith("automation")] == [
        "automation_started", "automation_fixed"]
    assert len(shift.ran(case)) == 1


# -- unclear cases go to a person --------------------------------------------------------


@pytest.mark.parametrize("change, label", [
    (dict(confidence=0.75), "Confidence"),
    (dict(cited=("get_logs",)), "Evidence"),
    (dict(cited=("get_logs",)), "Change to undo"),
    (dict(rival=0.7), "One clear cause"),
    (dict(command=None), "Fix"),
    (dict(command="kubectl rollout undo deployment/frontend"), "Fix"),
    (dict(command=UNDO + " --to-revision=1"), "Change to undo"),
    (dict(command="kubectl delete deployment checkoutservice"), "Fix"),
    (dict(command=RESTART), "Trial"),  # it would not help, and the trial shows it
])
def test_one_limit_that_does_not_hold_is_enough(shift, change, label):
    vars(shift.rules).update(change)
    case = shift.handled()
    result = shift.result(case)
    assert result.status == "handed_over" and label in failed(result) and result.reason
    assert shift.ran(case) == []


def test_an_alert_that_exhibit_cannot_measure_goes_to_a_person(shift):
    shift.rules.command = "kubectl set resources deployment/adservice --limits=memory=600Mi"
    case = shift.handled("S08")  # counts restarts
    assert "Recovery can be measured" in failed(shift.result(case)) and shift.ran(case) == []


def test_a_doubt_about_the_evidence_goes_to_a_person(shift):
    shift.sim.cluster.down_sources = ["loki", "kubernetes"]  # logs are read from the cluster when Loki is down
    case = shift.handled()
    assert shift.result(case).status == "handed_over" and shift.ran(case) == []


def test_a_failed_investigation_goes_to_a_person(shift):
    def broken(incident_id):
        raise RuntimeError("no answer")
    shift.rules.meanwhile = broken
    case = shift.handled()
    assert shift.result(case).status == "handed_over" and shift.svc.get(case).status == "failed"


def test_a_fix_in_progress_on_a_linked_incident_goes_to_a_person(shift, monkeypatch):
    monkeypatch.setattr(linking, "blocker", lambda *args: "INC-1 has a fix in progress.")
    case = shift.handled()
    assert shift.result(case).reason == "INC-1 has a fix in progress." and shift.ran(case) == []


# -- a fix that goes wrong ------------------------------------------------------------------


def test_a_service_that_does_not_recover_goes_to_a_person_without_a_second_try(shift):
    case = shift.handled()
    alert_id = shift.sim.cluster.alert_id
    shift.sim.cluster.inject(shift.sim.load_scenarios()["S10"]["simulate"], 0)  # the same fault again
    shift.sim.cluster.alert_id = alert_id
    shift.until(330)
    shift.pilot.tick()
    assert shift.watch(case).status in ("not_recovered", "came_back")
    assert shift.result(case).status == "handed_over" and shift.result(case).reason == shift.watch(case).summary
    assert len(shift.ran(case)) == 1


def test_the_same_service_is_not_fixed_again_right_away(shift):
    shift.handled()
    shift.until(330)
    shift.pilot.tick()
    again = shift.handled()
    assert failed(shift.result(again)) == ["Not fixed recently"] and shift.ran(again) == []


def test_an_unknown_outcome_goes_to_a_person(shift, monkeypatch):
    def lost(*args, **kwargs):
        raise OutcomeUnknown("no answer from the cluster")
    monkeypatch.setattr(shift.svc.runner, "execute", lost)
    case = shift.handled()
    assert shift.result(case).status == "handed_over"
    assert "no answer from the cluster" in shift.result(case).reason


def test_a_restart_halfway_goes_to_a_person(shift):
    case = shift.alert()
    shift.svc.start_investigation(case, automatic=True)
    shift.pilot.start()
    assert shift.result(case).status == "handed_over" and "restarted" in shift.result(case).reason


# -- people stay in charge -------------------------------------------------------------------


def test_off_unless_it_is_set_up(shift, monkeypatch):
    monkeypatch.delenv("EXHIBIT_AUTOPILOT")
    case = shift.handled()
    assert shift.svc.get(case).status == "new" and shift.result(case) is None


def test_stopping_works_in_the_middle_of_a_case(shift):
    shift.rules.meanwhile = lambda incident_id: shift.svc.store.switch_autopilot(False, "alice", "")
    case = shift.handled()
    assert shift.result(case).reason == "Automatic fixes were stopped." and shift.ran(case) == []
    shift.wait(60)  # a new alert has its own start time
    waiting = shift.handled()
    assert shift.svc.get(waiting).status == "new"


def test_stopping_between_the_safety_check_and_the_fix_still_counts(shift, monkeypatch):
    dry_run = shift.svc.dry_run

    def then_stop(*args, **kwargs):
        found = dry_run(*args, **kwargs)
        shift.svc.store.switch_autopilot(False, "alice", "")
        return found
    monkeypatch.setattr(shift.svc, "dry_run", then_stop)
    case = shift.handled()
    assert shift.result(case).status == "handed_over" and shift.ran(case) == []


def test_a_person_who_steps_in_takes_over(shift, monkeypatch):
    simulate = shift.svc.simulate

    def then_review(case, *args):
        found = simulate(case, *args)
        shift.svc.record_review(case, ReviewIn(decision="accept", reason="I will do it"), "alice")
        return found
    monkeypatch.setattr(shift.svc, "simulate", then_review)
    case = shift.handled()
    assert shift.result(case).reason == "alice took over." and shift.ran(case) == []


def test_reports_from_people_are_left_to_people(shift):
    alert = AlertIn(alert_name="x", service="checkoutservice", firing_time=shift.svc.now(), severity="critical",
                    metric="error_rate_pct", summary="x", observed_value="40%", threshold="> 5%")
    case = shift.svc.create_incident(alert, submitted_by="alice", fingerprint="practice").id
    shift.pilot.tick()
    assert shift.svc.get(case).status == "new"


def test_the_automatic_path_cannot_be_used_on_other_incidents(shift):
    case = shift.case()  # diagnosed for a person, never picked up automatically
    with pytest.raises(Conflict, match="not working on this incident"):
        shift.svc.dry_run(case, "ACT-1", policy.ACTOR, automatic=True)


def test_a_diagnosis_that_changes_after_the_checks_stops_the_fix(shift, monkeypatch):
    dry_run = shift.svc.dry_run

    def then_doubt(case, *args, **kwargs):
        found = dry_run(case, *args, **kwargs)
        inc = shift.svc.get(case)
        inc.adversarial_check = AdversarialCheck(status="warning", note="Something speaks against it.")
        shift.svc.store.update_incident(inc)
        return found
    monkeypatch.setattr(shift.svc, "dry_run", then_doubt)
    case = shift.handled()
    assert shift.result(case).reason == "Something speaks against it." and shift.ran(case) == []


def test_older_alerts_wait_for_people(shift):
    pilot = Autopilot(shift.svc, shift.rules)
    case = shift.alert()
    shift.svc.now = lambda: "2020-01-01T00:00:00+00:00"
    shift.svc.store.switch_autopilot(True, "alice", "")  # turned on after the alert came in
    pilot.tick()
    assert shift.svc.get(case).status == "new"


# -- the switch -------------------------------------------------------------------------------


@pytest.fixture
def client(shift, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789,olga:olga-token-0123456789")
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:reviewer,alice:operator,olga:operator")
    return TestClient(create_app(store=shift.svc.store))


def test_the_switch(client, shift):
    assert client.get("/api/autopilot", headers=HEADERS).json()["running"] is True
    stopped = client.post("/api/autopilot/stop", headers=HEADERS, json={"reason": "Release tonight"}).json()
    assert (stopped["running"], stopped["changed_by"], stopped["reason"]) == (False, "alice", "Release tonight")
    assert policy.running(shift.svc.store) is False
    create_app(store=shift.svc.store)  # a restart does not turn it on again
    assert policy.running(shift.svc.store) is False
    assert client.post("/api/autopilot/resume/review", headers=HEADERS, json={}).json()["running"] is True


def test_an_operator_may_stop_it_but_only_a_reviewer_may_resume(client):
    olga = {"Authorization": "Bearer olga-token-0123456789"}
    assert client.post("/api/autopilot/stop", headers=olga, json={}).status_code == 200
    assert client.post("/api/autopilot/resume/review", headers=olga, json={}).status_code == 403


def test_the_switch_needs_the_setting(client, monkeypatch):
    monkeypatch.delenv("EXHIBIT_AUTOPILOT")
    state = client.get("/api/autopilot", headers=HEADERS).json()
    assert (state["available"], state["running"]) == (False, False)
    assert client.post("/api/autopilot/resume/review", headers=HEADERS, json={}).status_code == 409


def test_no_request_can_ask_for_the_automatic_path(client, shift):
    case = shift.case()
    done = client.post(f"/api/incidents/{case}/actions/ACT-1/approve", headers=HEADERS, json={"reason": "x", "automatic": True})
    assert done.status_code in (409, 422) and shift.ran(case) == []


def test_the_audit_trail_says_that_no_person_approved(client, shift):
    case = shift.handled()
    items = client.get("/api/v1/recovery/audit", headers=HEADERS, params={"incident_id": case})
    assert items.status_code == 200, items.text
    rows = [row for row in items.json()["items"] if row["actor_id"] == policy.ACTOR]
    assert rows and {row["actor_type"] for row in rows} == {"system"}
