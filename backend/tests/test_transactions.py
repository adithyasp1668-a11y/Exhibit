"""Transactions: what Exhibit did, recorded so that a crash or a race cannot hide it or run it twice."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app import action_gate
from app.action_gate import ActionRunner, OutcomeUnknown
from app.cases import CaseError, CaseService, Conflict, Forbidden, NotFound, build_proposed_action
from app.factory import create_app
from app.schemas import AlertIn, Cause, GeminiActionOut, RecoveryCheck, ReviewIn
from app.store import CaseStore

ACTION = "ACT-1"


class Cluster:
    """Stands in for kubectl. `during` runs while a command is in progress."""

    def __init__(self):
        self.calls = []
        self.during = None

    def __call__(self, argv, timeout):
        self.calls.append(argv)
        if self.during:
            self.during()
        return 0, "deployment.apps/paymentservice rolled back"

    @property
    def executed(self):
        return [c for c in self.calls if "--dry-run=server" not in c]


def service(path, cluster):
    return CaseService(CaseStore(str(path)), ActionRunner(cluster, kubeconfig=""), namespace="default")


@pytest.fixture
def cluster():
    return Cluster()


@pytest.fixture
def svc(tmp_path, cluster):
    return service(tmp_path / "t.db", cluster)


def diagnosed(svc, submitted_by=None):
    """An incident whose diagnosis was accepted, so that its action can be approved."""
    inc = svc.create_incident(AlertIn(alert_name="CheckoutErrors", service="checkoutservice"), submitted_by=submitted_by)
    inc.status = "diagnosed"
    inc.causes = [Cause(rank=1, service="paymentservice", cause_type="bad_config", summary="Bad port", confidence=0.9)]
    proposal = GeminiActionOut(description="Roll back", command="kubectl rollout undo deployment/paymentservice")
    inc.proposed_action = build_proposed_action(ACTION, proposal, "default")
    svc.store.update_incident(inc)
    svc.record_review(inc.id, ReviewIn(decision="accept", reason="Matches the change"), "alice")
    return inc.id


def steps(svc, case):
    return [(t.kind, t.status, t.actor) for t in svc.transactions(case)]


def test_each_step_is_recorded_with_its_outcome(svc):
    case = diagnosed(svc)
    svc.dry_run(case, ACTION, "alice")
    svc.approve(case, ACTION, "bob")
    assert steps(svc, case) == [("dry_run", "succeeded", "alice"), ("execute", "succeeded", "bob")]
    ran = svc.transactions(case)[1]
    assert ran.command == "kubectl rollout undo deployment/paymentservice -n default"
    assert "rolled back" in ran.detail and ran.started_at <= ran.finished_at
    approved = [row for row in svc.audit(case) if row["event"] == "action_approved"]
    assert approved[0]["payload"]["transaction_id"] == ran.id


def test_refused_steps_are_not_transactions(svc, cluster):
    case = diagnosed(svc, submitted_by="alice")
    with pytest.raises(Conflict):
        svc.approve(case, ACTION, "bob")  # no dry run yet
    svc.dry_run(case, ACTION, "alice")
    with pytest.raises(Forbidden):
        svc.approve(case, ACTION, "alice")  # her own alert
    assert steps(svc, case) == [("dry_run", "succeeded", "alice")] and not cluster.executed


def test_a_running_step_is_visible_and_locks_the_case(svc, cluster):
    case = diagnosed(svc)
    svc.dry_run(case, ACTION, "alice")
    seen = []

    def meanwhile():
        seen.extend(steps(svc, case))
        for blocked in (
            lambda: svc.approve(case, ACTION, "eve"),
            lambda: svc.dry_run(case, ACTION, "eve"),
            lambda: svc.block(case, ACTION, "eve", "stop"),
            lambda: svc.start_investigation(case),
        ):
            with pytest.raises(Conflict, match="started by bob is still running"):
                blocked()
        svc.record_review(case, ReviewIn(decision="accept", reason="Matches the change"), "carol")

    cluster.during = meanwhile
    svc.approve(case, ACTION, "bob")
    assert seen[-1] == ("execute", "running", "bob")
    assert len(cluster.executed) == 1
    inc = svc.get(case)
    assert inc.proposed_action.status == "approved"
    assert inc.reviews[0].reviewer == "carol"  # saved while the command ran, and still there after it


def test_simultaneous_approvals_run_the_command_once(tmp_path, cluster):
    path = tmp_path / "race.db"
    first = service(path, cluster)
    case = diagnosed(first)
    first.dry_run(case, ACTION, "alice")
    clients = [service(path, cluster) for _ in range(8)]
    gate, lock, outcomes = Barrier(len(clients)), Lock(), []

    def approve(number):
        gate.wait(timeout=10)
        try:
            result = clients[number].approve(case, ACTION, f"reviewer-{number}").status
        except Conflict:
            result = "conflict"
        with lock:
            outcomes.append(result)

    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        list(pool.map(approve, range(len(clients))))
    assert sorted(outcomes) == ["approved"] + ["conflict"] * 7
    assert len(cluster.executed) == 1
    assert [s for s in steps(first, case) if s[0] == "execute" and s[1] == "succeeded"]


def test_failures_say_why_and_can_be_retried(svc, cluster):
    case = diagnosed(svc)

    def refuse():
        raise RuntimeError("deployment not found")

    cluster.during = refuse
    with pytest.raises(CaseError, match="Dry run failed"):
        svc.dry_run(case, ACTION, "alice")
    cluster.during = None
    svc.dry_run(case, ACTION, "alice")
    cluster.during = refuse
    with pytest.raises(CaseError, match="The command failed"):
        svc.approve(case, ACTION, "bob")
    assert [s[:2] for s in steps(svc, case)] == [("dry_run", "failed"), ("dry_run", "succeeded"), ("execute", "failed")]
    assert svc.transactions(case)[2].detail == "deployment not found"
    cluster.during = None
    assert svc.approve(case, ACTION, "bob").status == "approved"


@pytest.mark.parametrize("error, raised", [(OutcomeUnknown("no answer within 30s"), CaseError), (KeyError("exit_code"), KeyError)])
def test_unknown_outcome_needs_a_new_dry_run(svc, cluster, error, raised):
    case = diagnosed(svc)
    svc.dry_run(case, ACTION, "alice")

    def lose_contact():
        raise error

    cluster.during = lose_contact
    with pytest.raises(raised):
        svc.approve(case, ACTION, "bob")
    cluster.during = None
    assert steps(svc, case)[-1] == ("execute", "interrupted", "bob")
    inc = svc.get(case)
    assert inc.proposed_action.status == "pending" and "Outcome unknown" in inc.action_log[-1].note
    with pytest.raises(Conflict, match="dry run"):
        svc.approve(case, ACTION, "bob")
    assert [row["event"] for row in svc.audit(case)[-2:]] == ["action_interrupted", "action_refused"]


CRASH = """
import os, sys
from app.action_gate import ActionRunner
from app.cases import CaseService
from app.store import CaseStore
def dies(argv, timeout):
    os._exit(7)
CaseService(CaseStore(sys.argv[1]), ActionRunner(dies, kubeconfig=""), namespace="default").approve(sys.argv[2], "ACT-1", "bob")
"""


def test_a_process_that_dies_mid_command_leaves_a_trace(tmp_path, cluster, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    path = tmp_path / "crash.db"
    svc = service(path, cluster)
    case = diagnosed(svc)
    svc.dry_run(case, ACTION, "alice")
    env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    died = subprocess.run([sys.executable, "-c", CRASH, str(path), case], env=env, capture_output=True, text=True, timeout=60)
    assert died.returncode == 7, died.stderr
    assert steps(svc, case)[-1] == ("execute", "running", "bob")

    http = TestClient(create_app(store=CaseStore(str(path))), headers={"Authorization": "Bearer alice-token-0123456789"})  # the restart
    last = http.get(f"/api/incidents/{case}/transactions").json()[-1]
    assert last["status"] == "interrupted" and last["finished_at"] and "backend stopped" in last["detail"]
    assert http.get(f"/api/incidents/{case}").json()["proposed_action"]["status"] == "pending"
    assert svc.close_interrupted_transactions() == 0


def test_recovery_checks_are_recorded(svc, monkeypatch):
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "http://127.0.0.1:9")
    case = diagnosed(svc)
    svc.dry_run(case, ACTION, "alice")
    svc.approve(case, ACTION, "bob")

    def too_soon(*_):
        raise ValueError("Wait 12 seconds after execution")

    monkeypatch.setattr("app.recovery.observe", too_soon)
    with pytest.raises(Conflict, match="Wait 12 seconds"):
        svc.check_recovery(case, ACTION, "bob")
    check = RecoveryCheck(service="checkoutservice", metric="error_rate", unit="%", limit=5, checked_at="2026-12-26T00:00:00+00:00",
                          values=[0.5, 0.4, 0.4], request_rates=[1, 1, 1], below_limit=True)
    monkeypatch.setattr("app.recovery.observe", lambda *_: check)
    assert svc.check_recovery(case, ACTION, "bob").recovery == check
    assert svc.get(case).proposed_action.recovery == check
    failed, passed = svc.transactions(case)[2:]
    assert (failed.kind, failed.status) == ("recovery_check", "failed")
    assert passed.status == "succeeded" and passed.detail == "error_rate 0.5, 0.4, 0.4 %, below 5 %"


# -- the database ----------------------------------------------------------------


def test_a_unit_is_saved_whole_or_not_at_all(svc):
    case = diagnosed(svc)
    before = len(svc.audit(case))
    with pytest.raises(ZeroDivisionError):
        with svc.store.unit() as unit:
            inc = unit.get_incident(case)
            inc.summary = "half saved"
            unit.save_incident(inc)
            unit.audit(case, "half_saved", {})
            unit.start_transaction(case, ACTION, "dry_run", "alice", None)
            1 / 0
    assert svc.get(case).summary != "half saved"
    assert len(svc.audit(case)) == before and svc.transactions(case) == []


def test_the_database_enforces_one_running_step_and_one_outcome(svc):
    case, other = diagnosed(svc), diagnosed(svc)
    with svc.store.unit() as unit:
        tx = unit.start_transaction(case, ACTION, "dry_run", "alice", None)
        unit.start_transaction(other, ACTION, "dry_run", "alice", None)
    with pytest.raises(IntegrityError):
        with svc.store.unit() as unit:
            unit.start_transaction(case, ACTION, "execute", "bob", None)
    with svc.store.unit() as unit:
        unit.finish_transaction(tx.id, "succeeded", "ok")
    with pytest.raises(RuntimeError, match="not running"):
        with svc.store.unit() as unit:
            unit.finish_transaction(tx.id, "failed", "changed my mind")
    assert svc.transaction(tx.id).status == "succeeded"


OLD_SCHEMA = """
CREATE TABLE incidents (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE lab_answers (incident_id TEXT PRIMARY KEY, truth TEXT NOT NULL);
CREATE TABLE exhibits (id TEXT PRIMARY KEY, incident_id TEXT NOT NULL, created_at TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, event_type TEXT NOT NULL,
                        payload TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE exhibit_counters (prefix TEXT PRIMARY KEY, last INTEGER NOT NULL);
"""


def test_a_database_from_before_sqlalchemy_still_opens(tmp_path, svc, cluster):
    case = diagnosed(svc)
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(OLD_SCHEMA)
    old.execute("INSERT INTO incidents VALUES (?, ?, ?)", (case, "2026-12-12T00:00:00+00:00", svc.get(case).model_dump_json()))
    old.execute("INSERT INTO exhibits VALUES ('MET-7', ?, '2026-12-12T00:00:00+00:00', '{\"kind\": \"metric\"}')", (case,))
    old.execute("INSERT INTO audit_log (incident_id, event_type, payload, created_at) VALUES (?, 'alert_received', '{}', '2026')", (case,))
    old.commit()
    old.close()

    reopened = service(path, cluster)
    assert reopened.get(case).id == case and reopened.transactions(case) == []
    assert reopened.store.get_exhibit("MET-7") == {"kind": "metric"} and reopened.store.next_exhibit_id("MET") == "MET-8"
    reopened.dry_run(case, ACTION, "alice")
    assert [row["event"] for row in reopened.audit(case)] == ["alert_received", "action_dry_run"]
    assert steps(reopened, case) == [("dry_run", "succeeded", "alice")]


# -- telling a failure from silence ------------------------------------------------


@pytest.mark.parametrize("error, unknown", [
    (httpx.ConnectError("refused"), False),
    (httpx.ReadTimeout("silence"), True),
    (httpx.RemoteProtocolError("cut off"), True),
])
def test_simulator_silence_is_not_a_failure(monkeypatch, error, unknown):
    def post(*_, **__):
        raise error

    monkeypatch.setattr(action_gate.httpx.Client, "post", post)
    with pytest.raises(RuntimeError) as caught:
        action_gate.simulator_executor(["kubectl"], 1)
    assert isinstance(caught.value, OutcomeUnknown) is unknown


def test_kubectl_timeout_is_not_a_failure():
    with pytest.raises(OutcomeUnknown):
        action_gate.subprocess_executor([sys.executable, "-c", "import time; time.sleep(5)"], 1)


# -- HTTP ----------------------------------------------------------------------------


def test_transactions_over_http(svc, cluster, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    app = create_app(store=svc.store)
    http = TestClient(app, headers={"Authorization": "Bearer alice-token-0123456789"})
    first, second = diagnosed(svc), diagnosed(svc)
    for case in (first, second):
        svc.dry_run(case, ACTION, "alice")
    svc.approve(first, ACTION, "bob")

    everything = http.get("/api/transactions")
    assert [t["kind"] for t in everything.json()] == ["execute", "dry_run", "dry_run"]
    assert everything.headers["x-total-count"] == "3"
    page = http.get("/api/transactions", params={"kind": "dry_run", "limit": 1, "offset": 1})
    assert [t["incident_id"] for t in page.json()] == [first] and page.headers["x-total-count"] == "2"
    assert http.get("/api/transactions", params={"status": "failed"}).json() == []
    assert [t["kind"] for t in http.get(f"/api/incidents/{first}/transactions").json()] == ["dry_run", "execute"]

    one = everything.json()[0]
    assert http.get(f"/api/transactions/{one['id']}").json() == one
    assert http.get("/api/transactions/9999").status_code == 404
    assert http.get("/api/incidents/INC-NONE/transactions").status_code == 404
    assert http.get("/api/transactions", params={"status": "lost"}).status_code == 422
    with pytest.raises(NotFound):
        svc.transaction(9999)
