"""Watching a service after a fix: it must stay healthy for a while before Exhibit calls it recovered."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from test_simulation import ACTION, UNDO, Desk

from app import recovery, watch
from app.action_gate import OutcomeUnknown
from app.cases import CaseError, CaseService
from app.factory import create_app
from app.schemas import AlertIn, SettleIn, WatchReading
from app.store import CaseStore

RESTART = "kubectl rollout restart deployment/checkoutservice"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


class Ward(Desk):
    """Exhibit's clock follows the simulator's, and rounds of checks happen when a test says so."""

    def __init__(self, path, sim, monkeypatch):
        super().__init__(path, sim, monkeypatch)
        self.path, self.at = str(path), 0
        self.restart()

    def restart(self):
        now = lambda: datetime.fromtimestamp(self.sim.cluster.clock(), timezone.utc).isoformat()  # noqa: E731
        self.svc = CaseService(CaseStore(self.path), now=now)

    def until(self, seconds):
        """Let time pass, with a round of checks whenever one is due."""
        while self.at < seconds:
            self.at += watch.EVERY_S
            self.wait(self.at)
            self.svc.watch_recoveries()

    def fixed(self, scenario="S10", command=UNDO):
        case = self.case(scenario, command)
        self.fix(case)
        return case

    def watch(self, case):
        return self.svc.get(case).proposed_action.recovery_watch

    def listed(self, case):
        return [i.next_step for i in self.svc.incomplete_transactions(case)]

    def checks(self, case):
        return [t for t in self.svc.transactions(case) if t.kind == "recovery_check"]


@pytest.fixture
def ward(tmp_path, simulator, monkeypatch):
    return Ward(tmp_path / "watch.db", simulator, monkeypatch)


# -- what the readings add up to ----------------------------------------------------------


def judge(pattern, ends=300, now=None):
    """One letter for each round: g is healthy, b is not, and a dot is a round without a reading."""
    times = [(START + timedelta(seconds=watch.EVERY_S * (i + 1)), letter) for i, letter in enumerate(pattern)]
    readings = [WatchReading(checked_at=at.isoformat(), value=1, below_limit=letter == "g") for at, letter in times if letter != "."]
    found = watch.judge(readings, (START + timedelta(seconds=ends)).isoformat(), START + timedelta(seconds=now) if now else times[-1][0])
    since = (datetime.fromisoformat(found.healthy_since) - START).seconds if found.healthy_since else None
    return found.status, since


@pytest.mark.parametrize("pattern, status, healthy_since", [
    ("g", "watching", None),  # one good reading proves nothing
    ("bbgg", "watching", 45),
    ("bb" + 18 * "g", "recovered", 45),
    (20 * "b", "not_recovered", None),
    ("bbgggbb", "came_back", 45),  # said at once, not after five minutes
    ("bbggbg" + 14 * "g", "recovered", 45),  # one odd reading changes nothing
    (19 * "g" + "b", "watching", 15),  # not over while the newest reading disagrees
    (19 * "g" + "bg", "recovered", 15),
    (19 * "g" + "bb", "came_back", 15),
    (19 * "b" + "g", "watching", None),
    (10 * "gb", "unknown", None),
    ("gggg..gggggggggggggg", "recovered", 15),  # a missing reading or two is no gap
    ("gggg.....ggggggggggg", "recovered", 150),  # after a real gap it has to prove itself again
    ("gggg.....bbbbbbbbbbb", "came_back", None),
    (15 * "g" + 5 * ".", "unknown", 15),  # nobody knows how it ended
    (20 * ".", "unknown", None),
])
def test_what_the_readings_mean(pattern, status, healthy_since):
    assert judge(pattern) == (status, healthy_since)


def test_a_long_silence_ends_without_an_answer():
    assert judge("bbggg" + 60 * "." + "g") == ("unknown", None)


# -- on the simulator -----------------------------------------------------------------------


def test_a_fix_that_holds(ward):
    case = ward.fixed()
    assert ward.watch(case).status == "watching" and ward.watch(case).readings == []
    assert "Exhibit checks checkoutservice error rate every 15 seconds" in ward.listed(case)[0]

    ward.until(90)
    found = ward.watch(case)
    assert found.status == "watching" and found.healthy_since and "has been below 5% since" in found.summary
    assert ward.svc.get(case).proposed_action.recovery.below_limit  # the case shows the newest reading
    assert len(ward.listed(case)) == 1 and ward.checks(case) == []  # not confirmed yet

    ward.until(330)
    found = ward.watch(case)
    assert found.status == "recovered" and found.finished_at and found.summary.startswith("The service recovered: checkoutservice error rate")
    assert ward.listed(case) == []
    inc = ward.svc.get(case)
    assert inc.timeline[-1].text == found.summary and inc.impact is not None
    (step,) = ward.checks(case)  # one step for the whole watch
    assert (step.status, step.actor, step.detail, step.started_at) == ("succeeded", "Exhibit", found.summary, found.started_at)
    row = next(r for r in ward.svc.audit(case) if r["event"] == "recovery_watched")
    assert row["payload"]["transaction_id"] == step.id and row["payload"]["watch"] == found.model_dump()

    ward.until(400)
    assert ward.watch(case) == found and len(ward.checks(case)) == 1  # it is over


def test_the_failed_requests_agree_with_the_readings(ward):
    case = ward.fixed()
    ward.svc.measure_impact(case)
    assert {s.status for s in ward.svc.get(case).impact.services} == {"failing"}

    ward.until(90)
    inc = ward.svc.get(case)
    assert ward.watch(case).status == "watching" and inc.proposed_action.recovery.below_limit
    assert {s.status for s in inc.impact.services} == {"recovered"}  # not "still failing" until the watch ends

    ward.until(150)
    assert ward.watch(case).status == "watching" and ward.svc.get(case).impact == inc.impact  # once is enough


def test_a_fix_that_does_not_help(ward):
    case = ward.fixed(command=RESTART)
    ward.until(285)
    assert ward.watch(case).status == "watching"
    ward.until(300)
    assert ward.watch(case).status == "not_recovered" and "after 5 minutes of checks" in ward.watch(case).summary
    assert "did not recover" in ward.listed(case)[0] and "Rerun the investigation" in ward.listed(case)[0]


def test_a_problem_that_comes_back(ward):
    case = ward.fixed()
    ward.until(120)
    assert ward.svc.check_recovery(case, ACTION, "bob").recovery.below_limit
    assert ward.listed(case) == []  # a reviewer's own check was good

    assert ward.sim.cluster.kubectl(UNDO.split())[0] == 0  # someone else undoes the rollback
    ward.until(135)
    assert ward.watch(case).status == "watching" and "but the newest reading is" in ward.watch(case).summary
    ward.until(180)
    found = ward.watch(case)
    assert found.status == "came_back" and found.summary.startswith("The problem came back: checkoutservice error rate was below 5%")
    assert found.summary in ward.listed(case)[0]  # listed again
    inc = ward.svc.get(case)
    assert inc.timeline[-1].text == found.summary and not inc.proposed_action.recovery.below_limit


@pytest.mark.parametrize("change", ["cleared", "replaced"])
def test_another_exercise_says_nothing_about_this_one(ward, change):
    """A restart does not fix this fault, and the healthy shop of the next exercise must not make it look as if it did."""
    case = ward.fixed(command=RESTART)
    ward.until(60)
    readings = ward.watch(case).readings
    if change == "cleared":
        ward.sim.cluster.reset()
    else:
        ward.case("S01")
    ward.until(75)
    found = ward.watch(case)
    assert found.status == "unknown" and "no longer runs this incident's exercise" in found.summary
    assert found.readings == readings and not ward.svc.get(case).proposed_action.recovery.below_limit
    assert ward.checks(case)[0].status == "failed" and "record what you find" in ward.listed(case)[0]


def test_a_watch_carries_on_after_a_restart(ward):
    case = ward.fixed()
    ward.until(90)
    ward.restart()
    ward.until(300)
    assert ward.watch(case).status == "recovered" and len(ward.watch(case).readings) > 15


def test_metrics_that_cannot_be_read(ward):
    case = ward.fixed()

    def silent(*_):
        raise ValueError("Recovery unverified")

    ward.monkeypatch.setattr(recovery, "observe", silent)
    ward.until(300)
    assert ward.watch(case).status == "unknown" and "enough steady readings" in ward.watch(case).summary
    assert len(ward.listed(case)) == 1


def test_a_rerun_ends_the_watch(ward):
    case = ward.fixed()
    ward.until(60)
    read = recovery.observe

    def rerun_meanwhile(*args):
        found = read(*args)
        ward.svc.start_investigation(case)
        return found

    ward.monkeypatch.setattr(recovery, "observe", rerun_meanwhile)
    ward.until(75)
    assert ward.svc.get(case).proposed_action is None and ward.svc.get(case).status == "investigating"
    ward.until(330)
    assert ward.checks(case) == [] and len(ward.listed(case)) == 1  # the old command still has no answer


def test_what_is_watched(ward):
    restarts = ward.fixed("S08", "kubectl set resources deployment/adservice --limits=memory=600Mi")
    assert ward.watch(restarts) is None and "Look at its metrics" in ward.listed(restarts)[0]
    real = ward.case(data_source="cluster")
    ward.fix(real)
    assert ward.watch(real) is None

    by_hand = ward.svc.create_incident(AlertIn(
        alert_name="Checkout fails", service="checkoutservice", firing_time=ward.svc.now(), severity="critical",
        metric="error_rate_pct", threshold="> 5% for 1m", observed_value="100%",
    ))
    ward.sim.inject(ward.sim.Inject(scenario_id="S10"))
    ward.fix(ward.propose(by_hand.id))
    ward.until(330)
    assert ward.watch(by_hand.id).status == "recovered"


def test_a_command_that_ran_after_all_is_watched_too(ward):
    case = ward.case()
    ward.prepare(case)
    run = ward.svc.runner.executor

    def lost_answer(argv, timeout):
        run(argv, timeout)
        raise OutcomeUnknown("no answer")

    ward.monkeypatch.setattr(ward.svc.runner, "executor", lost_answer)
    with pytest.raises(CaseError, match="may have run"):
        ward.svc.approve(case, ACTION, "bob")
    assert ward.watch(case) is None
    execute = ward.svc.transactions(case)[-1]
    ward.svc.settle(execute.id, SettleIn(result="ran", note="The new revision is live"), "alice")
    assert ward.watch(case).status == "watching"


# -- the loop -----------------------------------------------------------------------------------


def test_one_broken_case_does_not_stop_the_others(ward):
    first = ward.fixed()
    ward.wait(1)
    second = ward.fixed()
    get = ward.svc.get

    def broken(incident_id):
        if incident_id == first:
            raise RuntimeError("unreadable case")
        return get(incident_id)

    with ward.monkeypatch.context() as patch:
        patch.setattr(ward.svc, "get", broken)
        ward.until(60)
    assert ward.watch(first).readings == [] and len(ward.watch(second).readings) > 2


def test_the_loop_outlives_an_error_and_ends_with_the_backend(ward):
    ward.monkeypatch.setattr(watch, "EVERY_S", 0.01)
    app, rounds, enough = create_app(store=ward.svc.store), [], threading.Event()

    def round_():
        rounds.append(threading.current_thread().name)
        if len(rounds) >= 3:
            enough.set()
        raise RuntimeError("database is locked")

    ward.monkeypatch.setattr(app.state.cases, "watch_recoveries", round_)
    with TestClient(app):
        assert enough.wait(5)
    assert set(rounds) == {"recovery-watch"}
    assert not any(t.name == "recovery-watch" for t in threading.enumerate())
