"""Steps nobody can call finished: found, explained, and never able to lock an incident for good."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.action_gate import ActionRunner, OutcomeUnknown
from app.cases import CaseError, CaseService, Conflict, NotFound, build_proposed_action
from app.factory import create_app
from app.schemas import AlertIn, Cause, GeminiActionOut, RecoveryCheck, ReviewIn
from app.store import CaseStore, Unit

ACTION = "ACT-1"


class Clock:
    ahead = timedelta(0)

    def __call__(self):
        return (datetime.now(timezone.utc) + self.ahead).isoformat()


class Desk:
    """A case service, a pretend cluster, and shortcuts for the steps a reviewer takes."""

    def __init__(self, path, monkeypatch):
        self.clock, self.executed, self.fail_with, self.monkeypatch = Clock(), 0, None, monkeypatch
        monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "http://127.0.0.1:9")
        self.svc = CaseService(CaseStore(str(path)), ActionRunner(self.kubectl, kubeconfig=""), namespace="default", now=self.clock)

    def kubectl(self, argv, timeout):
        if "--dry-run=server" not in argv:
            self.executed += 1
            if self.fail_with:
                raise self.fail_with
        return 0, "rolled back"

    def case(self, **changes):
        inc = self.svc.create_incident(AlertIn(alert_name="A", service="checkoutservice"))
        return self.propose(inc.id, **changes)

    def propose(self, case, **changes):
        inc = self.svc.get(case)
        inc.status = "diagnosed"
        inc.causes = [Cause(rank=1, service="paymentservice", cause_type="bad_config", summary="Bad port", confidence=0.9)]
        inc.proposed_action = build_proposed_action(ACTION, GeminiActionOut(description="x", command="kubectl rollout undo deployment/paymentservice"), "default")
        self.svc.store.update_incident(inc.model_copy(update=changes))
        return case

    def prepare(self, case):
        self.svc.dry_run(case, ACTION, "alice")
        self.svc.record_review(case, ReviewIn(decision="accept", reason="Matches the change"), "alice")

    def fix(self, case):
        self.prepare(case)
        self.svc.approve(case, ACTION, "bob")

    def lose_contact(self, case):
        self.fail_with = OutcomeUnknown("no answer")
        with pytest.raises(CaseError):
            self.fix(case)
        self.fail_with = None

    def check(self, case, below_limit):
        found = RecoveryCheck(service="checkoutservice", metric="error_rate", unit="%", limit=5, checked_at="2026", values=[1], request_rates=[1], below_limit=below_limit)
        self.monkeypatch.setattr("app.recovery.observe", lambda *_: found)
        self.svc.check_recovery(case, ACTION, "bob")

    def open(self, case=None):
        return [(i.transaction.kind, i.reason) for i in self.svc.incomplete_transactions(case)]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    return Desk(tmp_path / "t.db", monkeypatch)


UNCONFIRMED, UNKNOWN = ("execute", "recovery_not_confirmed"), ("execute", "outcome_unknown")


def test_a_fix_is_incomplete_until_a_check_confirms_it(desk):
    case = desk.case()
    desk.prepare(case)
    assert desk.open() == []  # waiting for a decision is not unfinished work
    desk.svc.approve(case, ACTION, "bob")
    assert desk.open() == [UNCONFIRMED]
    desk.check(case, below_limit=False)
    assert desk.open() == [UNCONFIRMED]
    desk.check(case, below_limit=True)
    assert desk.open() == []
    desk.check(case, below_limit=False)  # the problem came back
    assert desk.open() == [UNCONFIRMED]


def test_an_unknown_outcome_stays_open_until_someone_settles_it(desk):
    retried, blocked = desk.case(), desk.case()
    desk.lose_contact(retried)
    desk.lose_contact(blocked)
    assert desk.open() == [UNKNOWN, UNKNOWN]

    desk.svc.block(blocked, ACTION, "carol", "It did take effect")
    assert desk.open(blocked) == []
    desk.fix(retried)
    assert desk.open(retried) == [UNCONFIRMED]


def test_a_rerun_does_not_hide_what_happened_before_it(desk):
    lost, fixed = desk.case(), desk.case()
    desk.lose_contact(lost)
    desk.fix(fixed)
    for case in (lost, fixed):
        desk.svc.start_investigation(case)  # drops the old action from the case
        desk.propose(case)
    assert desk.open(lost) == [UNKNOWN] and desk.open(fixed) == [UNCONFIRMED]
    desk.svc.block(fixed, ACTION, "carol", "Not needed")  # blocking the new action confirms nothing about the old one
    assert desk.open(fixed) == [UNCONFIRMED]


def test_failures_with_a_known_outcome_are_finished(desk):
    case = desk.case()
    desk.fail_with = RuntimeError("deployment not found")
    with pytest.raises(CaseError):
        desk.fix(case)
    assert desk.svc.transactions(case)[-1].status == "failed" and desk.open() == []


def test_the_next_step_fits_the_cluster(desk):
    simulated, real = desk.case(), desk.case(data_source="cluster")
    desk.fix(simulated)
    desk.fix(real)

    def next_steps():
        return {i.transaction.incident_id: i.next_step for i in desk.svc.incomplete_transactions()}

    assert "Exhibit checks checkoutservice" in next_steps()[simulated] and "Look at its metrics" in next_steps()[real]
    desk.clock.ahead = timedelta(minutes=7)  # nothing took the readings, so do not send anyone to wait for them
    assert "Run a recovery check" in next_steps()[simulated]


# -- stuck steps ----------------------------------------------------------------------


@pytest.fixture
def stuck(desk):
    """The command ran, and then its result could not be saved."""
    case = desk.case()
    desk.prepare(case)
    with desk.monkeypatch.context() as patch:

        def disk_full(*_):
            raise OSError("disk full")

        patch.setattr(Unit, "finish_transaction", disk_full)
        with pytest.raises(OSError):
            desk.svc.approve(case, ACTION, "bob")
    assert desk.executed == 1 and desk.svc.transactions(case)[-1].status == "running"
    return case


def test_a_step_is_stuck_only_after_its_time_is_up(desk, stuck):
    assert desk.open() == []
    with pytest.raises(Conflict, match="still running"):
        desk.svc.dry_run(stuck, ACTION, "alice")
    desk.clock.ahead = timedelta(minutes=3)
    assert desk.open() == [("execute", "stuck")]


def test_a_stuck_command_frees_the_case_but_is_not_repeated(desk, stuck):
    desk.clock.ahead = timedelta(minutes=3)
    with pytest.raises(Conflict, match="Run a passing dry run"):
        desk.svc.approve(stuck, ACTION, "eve")  # the old dry run no longer counts
    assert desk.executed == 1
    assert desk.open() == [UNKNOWN]  # closed, although the approval was refused
    assert [row["event"] for row in desk.svc.audit(stuck)[-2:]] == ["action_interrupted", "action_refused"]
    desk.fix(stuck)
    assert desk.executed == 2 and desk.open() == [UNCONFIRMED]


@pytest.mark.parametrize("step", [
    lambda svc, case: svc.start_investigation(case),
    lambda svc, case: svc.block(case, ACTION, "eve", "Stop"),
    lambda svc, case: svc.dry_run(case, ACTION, "eve"),
])
def test_every_other_step_works_again(desk, stuck, step):
    desk.clock.ahead = timedelta(minutes=3)
    step(desk.svc, stuck)
    assert [t.status for t in desk.svc.transactions(stuck) if t.kind == "execute"] == ["interrupted"]


# -- old cases and HTTP ------------------------------------------------------------------


def test_actions_from_before_transactions_are_left_alone(desk):
    case = desk.case()
    desk.svc.store.append_audit(case, "action_approved", {"actor": "bob", "action": {}})
    assert desk.open() == []
    desk.fix(case)
    assert desk.open() == [UNCONFIRMED]


def test_incomplete_over_http(desk, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    http = TestClient(create_app(store=desk.svc.store), headers={"Authorization": "Bearer alice-token-0123456789"})
    first, second = desk.case(), desk.case()
    assert http.get("/api/transactions/incomplete").json() == []
    desk.fix(first)
    desk.lose_contact(second)
    rows = http.get("/api/transactions/incomplete").json()
    assert [(r["transaction"]["incident_id"], r["reason"]) for r in rows] == [(second, "outcome_unknown"), (first, "recovery_not_confirmed")]
    assert all(r["next_step"] for r in rows)
    assert http.get("/api/transactions/incomplete", params={"incident_id": first}).json() == rows[1:]
    assert http.get("/api/transactions/incomplete", params={"incident_id": "INC-NONE"}).status_code == 404
    with pytest.raises(NotFound):
        desk.svc.incomplete_transactions("INC-NONE")
