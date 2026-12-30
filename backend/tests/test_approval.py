"""A person decides: accepting the diagnosis, approving against a failed trial run, and settling by hand what Exhibit cannot find out."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import recovery
from app.action_gate import ActionRunner, OutcomeUnknown
from app.cases import CaseError, CaseService, Conflict, NotFound, build_proposed_action
from app.factory import create_app
from app.schemas import ActionSimulation, AlertIn, Cause, GeminiActionOut, RecoveryCheck, ReviewIn, SettleIn, SimulatedReading
from app.store import CaseStore, Unit

ACTION = "ACT-1"
UNCONFIRMED, UNKNOWN = "recovery_not_confirmed", "outcome_unknown"


class Desk:
    def __init__(self, path, monkeypatch):
        self.executed, self.fail_with, self.ahead, self.monkeypatch = 0, None, timedelta(0), monkeypatch
        monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "http://127.0.0.1:9")
        self.svc = CaseService(CaseStore(str(path)), ActionRunner(self.kubectl, kubeconfig=""), namespace="default", now=self.now)

    def now(self):
        return (datetime.now(timezone.utc) + self.ahead).isoformat()

    def kubectl(self, argv, timeout):
        if "--dry-run=server" not in argv:
            self.executed += 1
            if self.fail_with:
                raise self.fail_with
        return 0, "rolled back"

    def case(self, trial=None, **changes):
        inc = self.svc.create_incident(AlertIn(alert_name="A", service="checkoutservice"))
        return self.propose(inc.id, trial, **changes)

    def propose(self, case, trial=None, **changes):
        inc = self.svc.get(case)
        inc.status = "diagnosed"
        inc.causes = [Cause(rank=1, service="checkoutservice", cause_type="bad_config", summary="Bad port", confidence=0.9)]
        action = build_proposed_action(ACTION, GeminiActionOut(description="x", command="kubectl rollout undo deployment/checkoutservice"), "default")
        if trial:
            reading = SimulatedReading(service="checkoutservice", metric="error_rate", unit="%", limit=5, without_command=1, with_command=90)
            action.simulation = ActionSimulation(verdict=trial, summary="The trial run said so.", simulated_at="2026", simulated_by="alice", duration_s=300, readings=[reading])
        inc.proposed_action = action
        self.svc.store.update_incident(inc.model_copy(update=changes))
        return case

    def accept(self, case):
        self.svc.record_review(case, ReviewIn(decision="accept", reason="Matches the change"), "alice")

    def ready(self, trial=None, **changes):
        case = self.case(trial, **changes)
        self.svc.dry_run(case, ACTION, "alice")
        self.accept(case)
        return case

    def fixed(self, **changes):
        case = self.ready(**changes)
        self.svc.approve(case, ACTION, "bob")
        return case

    def lost(self):
        case = self.ready()
        self.fail_with = OutcomeUnknown("no answer")
        with pytest.raises(CaseError):
            self.svc.approve(case, ACTION, "bob")
        self.fail_with = None
        return case

    def command(self, case):
        return [t for t in self.svc.transactions(case) if t.kind == "execute"][-1]

    def settle(self, case, result, note="Looked at the dashboard"):
        return self.svc.settle(self.command(case).id, SettleIn(result=result, note=note), "carol")

    def open(self, case):
        return [i.reason for i in self.svc.incomplete_transactions(case)]

    def events(self, case, event):
        return [row["payload"] for row in self.svc.audit(case) if row["event"] == event]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    return Desk(tmp_path / "t.db", monkeypatch)


# -- the diagnosis comes first ------------------------------------------------------------


def test_an_action_waits_for_an_accepted_diagnosis(desk):
    case = desk.case()
    desk.svc.dry_run(case, ACTION, "alice")  # changes nothing, so it need not wait
    with pytest.raises(Conflict, match="Nobody has accepted the diagnosis"):
        desk.svc.approve(case, ACTION, "bob", "It is urgent")
    assert desk.executed == 0 and [t.kind for t in desk.svc.transactions(case)] == ["dry_run"]
    assert desk.events(case, "approval_reason") == []
    desk.accept(case)
    assert desk.executed == 0  # accepting a diagnosis never approves its action
    assert desk.svc.approve(case, ACTION, "bob").status == "approved" and desk.executed == 1


def test_a_rerun_needs_its_own_review(desk):
    case = desk.ready()
    desk.svc.start_investigation(case)
    desk.propose(case)
    desk.svc.dry_run(case, ACTION, "alice")
    assert desk.svc.get(case).reviews  # the old review is kept, but it was about the old diagnosis
    with pytest.raises(Conflict, match="Nobody has accepted the diagnosis"):
        desk.svc.approve(case, ACTION, "bob")
    assert desk.executed == 0


# -- approving against a trial run ------------------------------------------------------


@pytest.mark.parametrize("verdict", ["does_not_recover", "makes_worse"])
@pytest.mark.parametrize("reason", ["", "   "])
def test_a_failed_trial_run_cannot_be_approved_in_silence(desk, verdict, reason):
    case = desk.ready(verdict)
    with pytest.raises(CaseError, match="The trial run said so. Say why you are approving it anyway"):
        desk.svc.approve(case, ACTION, "bob", reason)
    assert desk.executed == 0 and [t.kind for t in desk.svc.transactions(case)] == ["dry_run"]
    assert desk.svc.get(case).proposed_action.status == "dry_run_ready"


def test_the_reason_is_saved_everywhere_people_look(desk):
    case = desk.ready("does_not_recover")
    action = desk.svc.approve(case, ACTION, "bob", " The simulator lacks this fault ")
    assert action.status == "approved" and action.approval_reason == "The simulator lacks this fault"
    assert desk.events(case, "approval_reason") == [
        {"actor": "bob", "transaction_id": desk.command(case).id, "reason": "The simulator lacks this fault", "trial_run": "does_not_recover"}
    ]
    inc = desk.svc.get(case)
    for text in (inc.action_log[-1].note, inc.timeline[-1].text):
        assert "although its trial run failed: The simulator lacks this fault" in text


@pytest.mark.parametrize("verdict", [None, "recovers", "not_needed"])
def test_no_reason_is_needed_otherwise(desk, verdict):
    case = desk.ready(verdict)
    assert desk.svc.approve(case, ACTION, "bob").approval_reason is None
    assert desk.events(case, "approval_reason") == []


def test_a_reason_can_always_be_given(desk):
    case = desk.ready()
    desk.svc.approve(case, ACTION, "bob", "Agreed on the call")
    assert desk.svc.get(case).action_log[-1].note.endswith("Reason: Agreed on the call")
    assert desk.events(case, "approval_reason")[0]["trial_run"] is None


def test_the_reason_survives_a_command_that_never_answers(desk):
    case = desk.ready("makes_worse")
    desk.fail_with = OutcomeUnknown("no answer")
    with pytest.raises(CaseError, match="may have run"):
        desk.svc.approve(case, ACTION, "bob", "Known false alarm")
    assert desk.events(case, "approval_reason")[0]["reason"] == "Known false alarm"


# -- did it recover? ----------------------------------------------------------------------


@pytest.mark.parametrize("changes", [
    {"data_source": "cluster"},
    {"metric": "kube_pod_container_status_restarts_total", "threshold": ">= 1 in 5m"},
])
def test_recovery_by_hand_where_the_check_does_not_work(desk, changes):
    case = desk.fixed(**changes)
    assert "record what you find" in desk.svc.incomplete_transactions(case)[0].next_step
    inc = desk.settle(case, "not_recovered", "Still restarting")
    assert desk.open(case) == [UNCONFIRMED] and inc.proposed_action.recovery_confirmation.recovered is False
    inc = desk.settle(case, "recovered", "Quiet for ten minutes")
    found = inc.proposed_action.recovery_confirmation
    assert (found.recovered, found.note, found.confirmed_by) == (True, "Quiet for ten minutes", "carol")
    assert desk.open(case) == [] and inc.timeline[-1].text == "carol confirmed that the service recovered: Quiet for ten minutes"


def test_the_latest_answer_counts(desk):
    case = desk.fixed()
    desk.settle(case, "recovered")
    reading = RecoveryCheck(service="checkoutservice", metric="error_rate", unit="%", limit=5, checked_at="2026", values=[90], request_rates=[1], below_limit=False)
    desk.monkeypatch.setattr(recovery, "observe", lambda *_: reading)
    desk.svc.check_recovery(case, ACTION, "bob")
    assert desk.open(case) == [UNCONFIRMED]
    desk.settle(case, "recovered")
    assert desk.open(case) == []
    desk.settle(case, "not_recovered", "It came back")
    assert desk.open(case) == [UNCONFIRMED]


# -- did it run? ----------------------------------------------------------------------------


def test_a_command_that_did_run_counts_as_approved(desk):
    case = desk.lost()
    action = desk.settle(case, "ran").proposed_action
    assert (action.status, action.approved_by, action.executed_at) == ("approved", "bob", desk.command(case).started_at)
    assert desk.open(case) == [UNCONFIRMED]
    with pytest.raises(Conflict, match="Action is approved"):
        desk.svc.dry_run(case, ACTION, "alice")  # so nobody can run it twice
    assert desk.command(case).status == "interrupted" and desk.executed == 1  # what Exhibit saw stays as it was
    desk.settle(case, "recovered")
    assert desk.open(case) == []


def test_a_command_that_did_not_run_can_be_tried_again(desk):
    case = desk.lost()
    assert desk.settle(case, "did_not_run").proposed_action.status == "pending"
    assert desk.open(case) == []
    with pytest.raises(Conflict, match="Run a passing dry run"):
        desk.svc.approve(case, ACTION, "bob")
    with pytest.raises(Conflict, match="nothing to record"):
        desk.settle(case, "ran")  # already answered


def test_a_stuck_command_can_be_settled(desk):
    case = desk.ready()
    with desk.monkeypatch.context() as patch:

        def disk_full(*_):
            raise OSError("disk full")

        patch.setattr(Unit, "finish_transaction", disk_full)
        with pytest.raises(OSError):
            desk.svc.approve(case, ACTION, "bob")
    with pytest.raises(Conflict, match="still running"):
        desk.settle(case, "ran")
    desk.ahead = timedelta(minutes=3)
    assert desk.open(case) == ["stuck"]
    assert desk.settle(case, "ran").proposed_action.status == "approved"


# -- after a rerun the case holds a new action with the same ID --------------------------------


def test_an_old_command_does_not_touch_the_new_action(desk):
    lost, fixed = desk.lost(), desk.fixed()
    for case in (lost, fixed):
        desk.svc.start_investigation(case)
        with pytest.raises(Conflict, match="investigation"):
            desk.settle(case, "ran")
        desk.propose(case)
    new = desk.svc.get(lost).proposed_action
    assert desk.settle(lost, "ran").proposed_action == new
    assert desk.settle(fixed, "recovered").proposed_action == desk.svc.get(fixed).proposed_action == new
    assert desk.open(lost) == [UNCONFIRMED] and desk.open(fixed) == []
    assert "record what you find" in desk.svc.incomplete_transactions(lost)[0].next_step  # the check needs the old action


def test_blocking_the_new_action_says_nothing_about_the_old_command(desk):
    case = desk.lost()
    desk.svc.start_investigation(case)
    desk.propose(case)
    desk.svc.block(case, ACTION, "carol", "Not needed")
    assert desk.open(case) == [UNKNOWN]


# -- refusals and HTTP ---------------------------------------------------------------------------


def test_what_cannot_be_settled(desk):
    case = desk.fixed()
    with pytest.raises(CaseError, match="Say how you know"):
        desk.settle(case, "recovered", "  ")
    with pytest.raises(Conflict, match="recovered or not_recovered"):
        desk.settle(case, "ran")
    with pytest.raises(Conflict, match="ran or did_not_run"):
        desk.settle(desk.lost(), "recovered")
    dry_run = desk.svc.transactions(case)[0]
    with pytest.raises(Conflict, match="nothing to record"):
        desk.svc.settle(dry_run.id, SettleIn(result="ran", note="x"), "carol")
    with pytest.raises(NotFound):
        desk.svc.settle(999, SettleIn(result="ran", note="x"), "carol")
    assert desk.events(case, "step_settled") == []


def test_over_http(desk):
    desk.monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    app = create_app(store=desk.svc.store)
    app.state.cases.runner = desk.svc.runner
    http, signed_in = TestClient(app), {"Authorization": "Bearer alice-token-0123456789"}
    measured = []
    desk.monkeypatch.setattr(app.state.cases, "refresh_impact", measured.append)

    unread, plain, doubted = desk.case(), desk.ready(), desk.ready("makes_worse")
    desk.svc.dry_run(unread, ACTION, "alice")
    # The frontend sends a JSON content type and no body.
    headers = {**signed_in, "Content-Type": "application/json"}
    assert http.post(f"/api/incidents/{plain}/actions/{ACTION}/approve", headers=headers).json()["status"] == "approved"
    waiting = http.post(f"/api/incidents/{unread}/actions/{ACTION}/approve", headers=headers)
    assert waiting.status_code == 409 and "Accept it before approving" in waiting.json()["detail"]
    url = f"/api/incidents/{doubted}/actions/{ACTION}/approve"
    refused = http.post(url, headers=headers)
    assert refused.status_code == 400 and "Say why" in refused.json()["detail"]
    assert http.post(url, headers=signed_in, json={"reason": "I know"}).json()["approval_reason"] == "I know"

    url = f"/api/transactions/{desk.command(plain).id}/settle"
    answer = {"result": "recovered", "note": "Errors are gone"}
    assert http.post(url, json=answer).status_code == 401
    assert http.post(url, headers=signed_in, json={"result": "maybe", "note": "x"}).status_code == 422
    body = http.post(url, headers=signed_in, json=answer).json()
    assert body["id"] == plain and body["proposed_action"]["recovery_confirmation"]["confirmed_by"] == "alice"
    assert measured == [plain]  # the failed requests are counted again
    assert desk.open(plain) == []


def test_blocked_health_check_is_read_only(desk):
    from app.recovery_api import _commands

    case = desk.ready(metric="error_rate", threshold="> 5% for 1m")
    desk.svc.block(case, ACTION, "alice", "No improvement")
    with pytest.raises(Conflict, match="12 seconds"):
        desk.svc.check_recovery(case, ACTION, "alice")
    desk.ahead = timedelta(seconds=20)
    for healthy in (False, True):
        reading = RecoveryCheck(service="checkoutservice", metric="error_rate", unit="%", limit=5,
                                checked_at=desk.now(), values=[1 if healthy else 90] * 3,
                                request_rates=[1] * 3, below_limit=healthy)
        desk.monkeypatch.setattr(recovery, "observe", lambda *_: reading)
        result = desk.svc.check_recovery(case, ACTION, "alice")
        assert result.status == "blocked" and result.recovery == reading and desk.executed == 0
        trail = [("recovery_checked", entry, "") for entry in desk.events(case, "recovery_checked")]
        restored, commands = _commands(trail)
        assert bool(restored.at) == healthy and commands == []
