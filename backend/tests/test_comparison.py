"""Comparing fixes: several are tried on copies from the same moment, and a chosen one still goes through the whole gate."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from test_simulation import ACTION, UNDO, Desk

from app import cases, simulation
from app.action_gate import OutcomeUnknown
from app.cases import CaseError, Conflict, NotFound, Unavailable
from app.comparison import candidates
from app.factory import create_app
from app.remediation import parse_command
from app.schemas import CorrectedCause, ReviewIn, SettleIn

RESTART = "kubectl rollout restart deployment/checkoutservice"
IN_DEFAULT = " -n default"


class Bench(Desk):
    def compare(self, case):
        return self.svc.compare_fixes(case, "alice")

    def choose(self, case, command):
        return self.svc.choose_fix(case, command, "alice")

    def accept(self, case):
        self.svc.record_review(case, ReviewIn(decision="accept", reason="Matches the change"), "alice")

    def kinds(self, case):
        return [(t.kind, t.status) for t in self.svc.transactions(case)]


@pytest.fixture
def bench(tmp_path, simulator, monkeypatch):
    return Bench(tmp_path / "compare.db", simulator, monkeypatch)


def outcomes(found):
    return [(o.command.split(" deployment/")[0], o.simulation.verdict if o.simulation else "fails") for o in found.options]


# -- what is tried, and how it is ranked ------------------------------------------------


def test_the_fix_that_works_comes_first_and_nothing_changes(bench):
    case = bench.case(command=RESTART)  # the investigation proposed the wrong one
    before = bench.state()
    found = bench.compare(case)
    assert outcomes(found) == [
        ("kubectl rollout undo", "recovers"),
        ("kubectl rollout restart", "does_not_recover"),
        ("kubectl set resources", "does_not_recover"),
    ]
    assert [o.proposed for o in found.options] == [False, True, False]
    assert found.options[0].simulation.recovers_after_s == 30
    assert found.summary == (
        "Tried 3 fixes on copies of the simulated cluster; 1 worked. "
        "Best: Roll back checkoutservice to the version before, healthy within 30 seconds."
    )
    assert bench.state() == before
    # Every fix is measured against the same run without one.
    assert len({tuple(r.without_command for r in o.simulation.readings) for o in found.options}) == 1
    saved = bench.svc.get(case)
    assert saved.fix_comparison == found and saved.proposed_action.command == RESTART + IN_DEFAULT
    assert bench.kinds(case) == [("comparison", "succeeded")]


def test_more_memory_wins_when_memory_is_the_problem(bench):
    case = bench.case("S07", command=None)
    found = bench.compare(case)
    assert outcomes(found)[0] == ("kubectl set resources", "recovers")
    assert ("kubectl rollout restart", "does_not_recover") in outcomes(found)


def test_a_fault_that_no_fix_removes(bench):
    case = bench.case("S01", "kubectl rollout restart deployment/productcatalogservice")
    found = bench.compare(case)
    assert all(verdict != "recovers" for _, verdict in outcomes(found)) and "None of them fixed this" in found.summary


def test_a_command_that_fails_on_the_copy_does_not_stop_the_others(bench):
    case = bench.case(command="kubectl rollout undo deployment/emailservice")
    found = bench.compare(case)
    last = found.options[-1]
    assert last.proposed and last.simulation is None and "no rollout history found" in last.error
    assert outcomes(found)[0] == ("kubectl rollout undo", "recovers")
    assert bench.svc.get(case).proposed_action.simulation is None


def test_nothing_is_wrong_any_more(bench):
    case = bench.case()
    bench.sim.cluster.end_faults()
    bench.wait(60)
    assert "Nothing was over its limit even without a fix" in bench.compare(case).summary


@pytest.mark.parametrize("limit, tried, left_out", [
    (256, "memory=512Mi", None),
    (3000, "memory=4096Mi", None),
    (4096, None, "it already has 4096 MiB"),
    (None, None, "could not be read"),
])
def test_how_much_memory_is_tried(bench, limit, tried, left_out):
    inc = bench.svc.get(bench.case())
    proposed = parse_command(UNDO, "default")
    found = candidates(inc, proposed, "default", lambda *_: limit)
    assert found.commands[0] == proposed and len(found.commands) == (3 if tried else 2)  # the same rollback is not tried twice
    if tried:
        assert found.commands[-1].display().endswith(tried)
    assert [left_out in line for line in found.left_out] == ([True] if left_out else [])


def test_a_proposal_that_cannot_be_tried_is_named(bench):
    case = bench.case(command="kubectl scale deployment/checkoutservice --replicas=3")
    found = bench.compare(case)
    assert not any(o.proposed for o in found.options)
    assert len(found.left_out) == 1 and "does not model the number of replicas" in found.left_out[0]


# -- when fixes cannot be compared --------------------------------------------------------


@pytest.mark.parametrize("changes, message", [
    ({"data_source": "cluster"}, "A real cluster cannot be copied"),
    ({"status": "new", "causes": []}, "no diagnosis"),
    ({"status": "investigating"}, "no diagnosis"),
    ({"metric": "memory", "threshold": "> 100MB"}, "needs an alert with an upper limit"),
    ({"status": "rejected"}, "was rejected"),
    ({"status": "confirmed", "corrected_cause": CorrectedCause(service="frontend", cause_type="latency", summary="x")}, "was corrected"),
])
def test_refused(bench, changes, message):
    case = bench.case(**changes)
    with pytest.raises(Conflict, match=message):
        bench.compare(case)
    assert bench.svc.transactions(case) == [] and bench.svc.get(case).fix_comparison is None


def test_not_after_a_decision_about_the_action(bench):
    blocked = bench.case("S12", "kubectl rollout undo deployment/frontend")
    bench.compare(blocked)
    bench.svc.block(blocked, ACTION, "bob", "Not now")
    done = bench.case()
    bench.compare(done)
    bench.accept(done)
    bench.svc.dry_run(done, ACTION, "alice")
    bench.svc.approve(done, ACTION, "bob", "Go")
    for case, status in ((done, "approved"), (blocked, "blocked")):
        with pytest.raises(Conflict, match=f"Action is {status}"):
            bench.compare(case)
        with pytest.raises(Conflict, match=f"Action is {status}"):
            bench.choose(case, bench.svc.get(case).fix_comparison.options[1].command)


def test_an_old_exercise_is_not_compared_on_the_next_one(bench):
    """The demo leaves a slow storefront to review while a broken checkout runs. Its fixes were judged by the checkout's errors."""
    bench.monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    bench.monkeypatch.setenv("EXHIBIT_ROLES", "alice:lab_operator,alice:operator")
    http = TestClient(create_app(store=bench.svc.store), headers={"Authorization": "Bearer alice-token-0123456789"})

    def exercise(key):
        return bench.propose(http.post(f"/api/lab/start/{key}").json()["incident"], command=None)

    def compare(case):
        return http.post(f"/api/incidents/{case}/fixes/compare")

    slow = exercise("S01")
    try:
        assert compare(slow).status_code == 200
        first = bench.svc.get(slow).fix_comparison
        assert http.post(f"/api/lab/{slow}/clear").status_code == 200
        checkout = exercise("S10")
        refused = compare(slow)
        assert refused.status_code == 409 and "now runs another incident's fault" in refused.json()["detail"]
        assert bench.svc.get(slow).fix_comparison == first  # what was really tried for it stays
        assert compare(checkout).json()["options"][0]["simulation"]["verdict"] == "recovers"
    finally:
        running = http.get("/api/lab").json()["incident"]
        assert http.post(f"/api/lab/{running}/clear").status_code == 200
    assert {o["simulation"]["verdict"] for o in compare(slow).json()["options"] if o["simulation"]} == {"not_needed"}


def test_no_answer_from_the_simulator_saves_nothing(bench):
    case = bench.case()

    def post(*_, **__):
        raise httpx.ReadTimeout("no answer")

    bench.monkeypatch.setattr(simulation.httpx, "post", post)
    with pytest.raises(Unavailable, match="did not answer"):
        bench.compare(case)
    assert bench.svc.get(case).fix_comparison is None and bench.kinds(case) == [("comparison", "failed")]


def test_the_case_is_locked_while_fixes_are_compared(bench):
    case, predict, refused = bench.case(), simulation.predict_all, []

    def meanwhile(*args):
        for step in (lambda: bench.svc.dry_run(case, ACTION, "eve"), lambda: bench.choose(case, UNDO + IN_DEFAULT)):
            with pytest.raises(Conflict, match="A comparison of fixes started by alice is still running"):
                step()
            refused.append(step)
        return predict(*args)

    bench.monkeypatch.setattr(simulation, "predict_all", meanwhile)
    bench.compare(case)
    assert len(refused) == 2


# -- choosing one ---------------------------------------------------------------------------


def test_a_chosen_fix_goes_through_the_whole_gate_and_does_what_was_predicted(bench):
    case = bench.case("S07", command=None)
    best = bench.compare(case).options[0]
    chosen = bench.choose(case, best.command)
    assert (chosen.status, chosen.chosen_by, chosen.command, chosen.simulation) == ("pending", "alice", best.command, best.simulation)
    assert bench.sim.state()["injected"]["active"]  # choosing runs nothing
    bench.accept(case)
    with pytest.raises(Conflict, match="Run a passing dry run"):
        bench.svc.approve(case, chosen.id, "bob")
    bench.svc.dry_run(case, chosen.id, "alice")
    assert bench.svc.approve(case, chosen.id, "bob").status == "approved"
    for reading in best.simulation.readings:
        assert bench.really(reading) == pytest.approx(reading.with_command, abs=0.01)


def test_nobody_can_approve_a_different_command_from_an_old_page(bench):
    case = bench.case(command=RESTART)
    bench.compare(case)
    chosen = bench.choose(case, UNDO + IN_DEFAULT)
    bench.svc.dry_run(case, chosen.id, "alice")
    bench.accept(case)
    with pytest.raises(NotFound):
        bench.svc.approve(case, ACTION, "bob", "I still see the restart")
    assert bench.sim.state()["injected"]["active"]
    row = next(r for r in bench.svc.audit(case) if r["event"] == "fix_chosen")["payload"]
    assert row["actor"] == "alice" and row["replaced"]["command"] == RESTART + IN_DEFAULT
    assert "alice chose another fix" in bench.svc.get(case).timeline[-2].text


def test_choosing_the_fix_already_on_the_case_keeps_its_dry_run(bench):
    case = bench.case()
    bench.compare(case)
    bench.svc.dry_run(case, ACTION, "alice")
    assert bench.choose(case, UNDO + IN_DEFAULT).id == ACTION
    assert bench.svc.get(case).proposed_action.status == "dry_run_ready"


def test_only_a_fix_that_was_tried_and_works_can_be_chosen(bench):
    case = bench.case(command="kubectl rollout undo deployment/emailservice")
    with pytest.raises(Conflict, match="Compare the fixes first"):
        bench.choose(case, UNDO + IN_DEFAULT)
    bench.compare(case)
    for command in ("kubectl delete namespace default", "kubectl rollout restart deployment/frontend -n default"):
        with pytest.raises(Conflict, match="Only a fix from the newest comparison"):
            bench.choose(case, command)
    with pytest.raises(Conflict, match="does not work on a copy"):
        bench.choose(case, "kubectl rollout undo deployment/emailservice" + IN_DEFAULT)


def test_a_comparison_counts_as_the_trial_run_of_the_proposed_fix(bench):
    case = bench.case(command=RESTART)
    bench.compare(case)
    bench.svc.dry_run(case, ACTION, "alice")
    bench.accept(case)
    with pytest.raises(CaseError, match="Say why you are approving it anyway"):
        bench.svc.approve(case, ACTION, "bob")


def test_choosing_a_fix_that_failed_still_needs_a_reason(bench):
    case = bench.case()
    bench.compare(case)
    chosen = bench.choose(case, RESTART + IN_DEFAULT)
    bench.svc.dry_run(case, chosen.id, "alice")
    bench.accept(case)
    with pytest.raises(CaseError, match="Say why you are approving it anyway"):
        bench.svc.approve(case, chosen.id, "bob")


# -- when a comparison is out of date ----------------------------------------------------------


def test_a_rerun_drops_it(bench):
    case = bench.case()
    bench.compare(case)
    bench.svc.start_investigation(case)
    assert bench.svc.get(case).fix_comparison is None


def test_an_unknown_outcome_drops_it_and_stays_with_its_own_command(bench):
    case = bench.case()
    bench.compare(case)
    bench.accept(case)
    bench.svc.dry_run(case, ACTION, "alice")

    def lost_answer(argv, timeout):
        raise OutcomeUnknown("no answer")

    with bench.monkeypatch.context() as patch:
        patch.setattr(bench.svc.runner, "executor", lost_answer)
        with pytest.raises(CaseError, match="may have run"):
            bench.svc.approve(case, ACTION, "bob")
    assert bench.svc.get(case).fix_comparison is None

    bench.compare(case)
    chosen = bench.choose(case, RESTART + IN_DEFAULT)
    unknown = bench.svc.incomplete_transactions(case)
    assert [i.reason for i in unknown] == ["outcome_unknown"]  # another fix does not answer what became of the first one
    bench.svc.settle(unknown[0].transaction.id, SettleIn(result="ran", note="Seen in the rollout history"), "bob")
    assert bench.svc.get(case).proposed_action == chosen  # the rollback ran, not this restart


# -- over HTTP -----------------------------------------------------------------------------------


def test_over_http(bench):
    bench.monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    http, case = TestClient(create_app(store=bench.svc.store)), bench.case(command=RESTART)
    signed_in = {"Authorization": "Bearer alice-token-0123456789"}
    url = f"/api/incidents/{case}/fixes"
    assert http.post(f"{url}/compare").status_code == 401
    assert http.post(f"{url}/choose", json={"command": UNDO}).status_code == 401
    body = http.post(f"{url}/compare", headers=signed_in).json()
    http.headers.update(signed_in)
    assert http.get(f"/api/incidents/{case}").json()["fix_comparison"] == body
    assert http.post(f"{url}/choose", json={}, headers=signed_in).status_code == 422
    assert http.post(f"{url}/choose", json={"command": "kubectl get secrets"}, headers=signed_in).status_code == 409
    chosen = http.post(f"{url}/choose", json={"command": body["options"][0]["command"]}, headers=signed_in).json()
    assert chosen["status"] == "pending" and chosen["chosen_by"] == "alice"
    rows = http.get("/api/transactions", params={"kind": "comparison"}).json()
    assert [(r["incident_id"], r["detail"], r["command"]) for r in rows] == [(case, body["summary"], None)]
    assert http.post("/api/incidents/INC-NOPE/fixes/compare", headers=signed_in).status_code == 404


def test_the_memory_limit_comes_from_the_cluster(bench):
    assert cases.memory_limit_mib("recommendationservice", "default") == bench.sim.cluster.current("recommendationservice").limit_mb
    assert cases.memory_limit_mib("billing", "default") is None
