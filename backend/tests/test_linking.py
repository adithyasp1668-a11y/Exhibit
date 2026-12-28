"""Incidents with a shared root cause: what links them, what does not, and one recovery at a time."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app import linking
from app.action_gate import ActionRunner, OutcomeUnknown
from app.cases import CaseService, Conflict, build_proposed_action
from app.factory import create_app
from app.schemas import AlertIn, Cause, GeminiActionOut, ReviewIn, ServiceEdge, SettleIn, ToolLogEntry
from app.store import CaseStore

ACTION = "ACT-1"
UNDO = "kubectl rollout undo deployment/paymentservice"
PORT = {"key": "paymentservice:PORT", "before": "50051", "after": "50052"}


class Cluster:
    def __init__(self):
        self.executed, self.during = [], None

    def __call__(self, argv, timeout):
        if "--dry-run=server" not in argv:
            self.executed.append(argv)
            if self.during:
                self.during()
        return 0, "rolled back"


@pytest.fixture
def cluster():
    return Cluster()


@pytest.fixture
def svc(tmp_path, cluster):
    return CaseService(CaseStore(str(tmp_path / "links.db")), ActionRunner(cluster, kubeconfig=""), namespace="default")


def case(svc, service, at="10:00:00", cause="paymentservice", kind="bad_config", diff=PORT, failing="PaymentService/Charge",
         revision=2, changed="09:58:00", command=UNDO, status="confirmed"):
    """A diagnosed incident with the records that V1's own tools save."""
    inc = svc.create_incident(AlertIn(alert_name=f"{service} errors", service=service, metric="error_rate_pct",
                                      firing_time=f"2026-12-28T{at}+00:00"))
    ids = []
    for prefix, record in (
        ("CHG", {"type": "change", "revision": revision, "timestamp": changed, "diff": [diff] if diff else []}),
        ("TRACE", {"type": "trace", "spans": [
            {"service": "frontend", "operation": "/cart/checkout", "status": "ok"},
            {"service": "checkoutservice", "operation": f"hipstershop.{failing}", "status": "error", "note": "unavailable"}]}),
    ):
        ids.append(svc.store.next_exhibit_id(prefix))
        svc.store.save_exhibit(ids[-1], inc.id, {"id": ids[-1], **record})
    inc.tool_log = [ToolLogEntry(step=1, tool="traces", summary="", exhibits=ids, edges=[
        ServiceEdge(caller="frontend", callee="checkoutservice"), ServiceEdge(caller="checkoutservice", callee="paymentservice"),
        ServiceEdge(caller="checkoutservice", callee="emailservice")])]
    inc.status = "diagnosed"
    inc.causes = [Cause(rank=1, service=cause, cause_type=kind, summary="", confidence=0.9)]
    inc.proposed_action = build_proposed_action(ACTION, GeminiActionOut(description="Fix", command=command), "default")
    svc.store.update_incident(inc)
    if status == "confirmed":
        svc.record_review(inc.id, ReviewIn(decision="accept", reason="Matches"), "alice")
    return inc.id


def states(svc, incident_id):
    return {item.incident_id: item.state for item in linking.related(svc.store, svc.get(incident_id))}


def settle(svc, incident_id, result):
    last = [t for t in svc.transactions(incident_id) if t.kind == "execute"][-1]
    svc.settle(last.id, SettleIn(result=result, note="Looked at it"), "alice")


# --- the acceptance test in docs/EXHIBIT_V2.md ---


def test_a_payment_port_change_links_both_cases_but_not_another_checkout_failure(svc):
    payment, checkout = case(svc, "paymentservice"), case(svc, "checkoutservice", at="10:02:00")
    other = case(svc, "checkoutservice", at="10:03:00", cause="emailservice", failing="EmailService/SendOrderConfirmation")
    before = svc.get(checkout)
    found = {item.incident_id: item for item in linking.related(svc.store, svc.get(payment))}
    assert found[checkout].state == "linked"
    assert (found[checkout].change.setting, found[checkout].change.after) == ("PORT", "50052")
    assert {record.incident_id for record in found[checkout].records} == {payment, checkout}
    assert other not in found
    # The other failure has the same rollout in its cluster-wide record. It is only suggested, for its alert's service.
    assert states(svc, checkout) == {payment: "linked", other: "suggested"}
    assert svc.get(checkout) == before


def test_simultaneous_fix_requests_start_one_operation(svc, cluster):
    linked = [case(svc, "paymentservice"), case(svc, "checkoutservice")]
    for item in linked:
        svc.dry_run(item, ACTION, "alice")

    def approve(item):
        try:
            return svc.approve(item, ACTION, "bob").status
        except Conflict as refused:
            return str(refused)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(approve, linked))
    assert results.count("approved") == 1 and len(cluster.executed) == 1
    assert any("has the same cause" in result for result in results)


def test_a_fix_that_is_still_running_holds_the_linked_case(svc, cluster):
    payment, checkout = case(svc, "paymentservice"), case(svc, "checkoutservice")
    for item in (payment, checkout):
        svc.dry_run(item, ACTION, "alice")
    inside, leave = Event(), Event()
    cluster.during = lambda: (inside.set(), leave.wait(5))
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(svc.approve, payment, ACTION, "bob")
        assert inside.wait(5)
        with pytest.raises(Conflict, match="is running"):
            svc.approve(checkout, ACTION, "bob")
        leave.set()
        first.result()


def test_checkout_stays_open_after_payment_recovers(svc):
    payment, checkout = case(svc, "paymentservice"), case(svc, "checkoutservice")
    svc.dry_run(payment, ACTION, "alice")
    before = svc.get(checkout)
    svc.approve(payment, ACTION, "bob")
    settle(svc, payment, "recovered")
    assert svc.get(checkout) == before
    assert before.proposed_action.status == "pending"


# --- one recovery at a time ---


def test_a_repeated_rollback_is_refused_but_another_fix_may_run(svc, cluster):
    payment = case(svc, "paymentservice")
    again = case(svc, "checkoutservice")
    different = case(svc, "frontend", command="kubectl rollout restart deployment/paymentservice")
    for item in (payment, again, different):
        svc.dry_run(item, ACTION, "alice")
    svc.approve(payment, ACTION, "bob")
    with pytest.raises(Conflict, match="no confirmed result"):
        svc.approve(different, ACTION, "bob")
    settle(svc, payment, "recovered")
    with pytest.raises(Conflict, match="bad version back"):
        svc.approve(again, ACTION, "bob")
    svc.approve(different, ACTION, "bob")
    assert len(cluster.executed) == 2


def test_a_fix_that_did_not_help_does_not_hold_the_others_forever(svc):
    payment = case(svc, "paymentservice")
    different = case(svc, "checkoutservice", command="kubectl rollout restart deployment/paymentservice")
    for item in (payment, different):
        svc.dry_run(item, ACTION, "alice")
    svc.approve(payment, ACTION, "bob")
    settle(svc, payment, "not_recovered")
    assert svc.approve(different, ACTION, "bob").status == "approved"


@pytest.mark.parametrize("ran,message", [("ran", "no confirmed result"), ("did_not_run", None)])
def test_an_unknown_outcome_holds_the_linked_case_until_it_is_settled(svc, monkeypatch, ran, message):
    payment, checkout = case(svc, "paymentservice"), case(svc, "checkoutservice")
    for item in (payment, checkout):
        svc.dry_run(item, ACTION, "alice")

    def lost(cmd):
        raise OutcomeUnknown("no reply")

    with monkeypatch.context() as patch:
        patch.setattr(svc.runner, "execute", lost)
        with pytest.raises(Exception, match="may have run"):
            svc.approve(payment, ACTION, "bob")
    with pytest.raises(Conflict, match="no confirmed result"):
        svc.approve(checkout, ACTION, "bob")
    settle(svc, payment, ran)
    if message:
        with pytest.raises(Conflict, match=message):
            svc.approve(checkout, ACTION, "bob")
        settle(svc, payment, "recovered")
        with pytest.raises(Conflict, match="bad version back"):
            svc.approve(checkout, ACTION, "bob")
    else:
        assert svc.approve(checkout, ACTION, "bob").status == "approved"


@pytest.mark.parametrize("forget", ["reject", "rerun"])
def test_losing_the_link_does_not_lose_the_lock(svc, forget):
    payment, checkout = case(svc, "paymentservice"), case(svc, "checkoutservice")
    for item in (payment, checkout):
        svc.dry_run(item, ACTION, "alice")
    svc.approve(payment, ACTION, "bob")
    if forget == "reject":
        svc.record_review(payment, ReviewIn(decision="reject", reason="Second thoughts"), "alice")
    else:
        inc = svc.start_investigation(payment)
        inc.status = "failed"  # it ended without a diagnosis
        svc.store.update_incident(inc)
    assert linking.group(svc.store, svc.get(checkout)) == []
    with pytest.raises(Conflict, match="no confirmed result"):
        svc.approve(checkout, ACTION, "bob")
    settle(svc, payment, "recovered")
    with pytest.raises(Conflict, match="bad version back"):
        svc.approve(checkout, ACTION, "bob")
    with svc.store.unit() as unit:  # only a person can say that the two have nothing to do with each other
        unit.decide_link(payment, checkout, "unlinked", "alice", "Different rollouts")
    assert svc.approve(checkout, ACTION, "bob").status == "approved"


def test_a_link_found_after_the_fix_ran_is_kept_too(svc):
    payment = case(svc, "paymentservice")
    svc.dry_run(payment, ACTION, "alice")
    svc.approve(payment, ACTION, "bob")
    settle(svc, payment, "recovered")
    checkout = case(svc, "checkoutservice")  # diagnosed only now
    svc.dry_run(checkout, ACTION, "alice")
    svc.record_review(payment, ReviewIn(decision="reject", reason="Second thoughts"), "alice")
    assert linking.group(svc.store, svc.get(checkout)) == []
    with pytest.raises(Conflict, match="bad version back"):
        svc.approve(checkout, ACTION, "bob")


def test_nothing_is_kept_before_a_fix_runs(svc):
    first, second = case(svc, "paymentservice"), case(svc, "checkoutservice")
    svc.record_review(first, ReviewIn(decision="reject", reason="Wrong"), "alice")
    assert not [row for item in (first, second) for row in svc.audit(item) if row["event"] == "incident_links_kept"]


def test_unlinked_and_suggested_cases_do_not_hold_each_other(svc, cluster):
    first, second = case(svc, "paymentservice", diff=None), case(svc, "checkoutservice", diff=None)
    assert states(svc, first) == {second: "suggested"}
    for item in (first, second):
        svc.dry_run(item, ACTION, "alice")
        svc.approve(item, ACTION, "bob")
    assert len(cluster.executed) == 2


def test_a_link_holds_through_a_third_case(svc):
    first = case(svc, "paymentservice")
    middle = case(svc, "checkoutservice")
    last = case(svc, "frontend", diff=None, command="kubectl rollout restart deployment/paymentservice")
    with svc.store.unit() as unit:
        unit.decide_link(middle, last, "linked", "alice", "Same outage")
    assert states(svc, first)[last] == "suggested"
    for item in (first, last):
        svc.dry_run(item, ACTION, "alice")
    svc.approve(first, ACTION, "bob")
    with pytest.raises(Conflict, match="has the same cause"):
        svc.approve(last, ACTION, "bob")


# --- what does not prove a shared cause ---


@pytest.mark.parametrize("change", [
    {"revision": 3},  # a later rollout of the same setting
    {"changed": "09:40:00"},
    {"diff": {**PORT, "after": "50053"}},
    {"diff": None},
    {"failing": "EmailService/SendOrderConfirmation"},  # the failing request has nothing to do with the change
    {"kind": "latency"},  # a port does not make a service slow
])
def test_the_same_diagnosis_without_the_same_fault_is_only_suggested(svc, change):
    first, second = case(svc, "paymentservice"), case(svc, "checkoutservice", **change)
    assert states(svc, first).get(second) in ("suggested", None)
    assert states(svc, first).get(second) == (None if change.get("kind") else "suggested")


def test_a_log_level_change_does_not_explain_slowness(svc):
    noise = {"key": "paymentservice:LOG_LEVEL", "before": "<unset>", "after": "debug"}
    first, second = (case(svc, s, diff=noise, kind="latency") for s in ("paymentservice", "checkoutservice"))
    assert states(svc, first) == {second: "suggested"}


def test_a_rejected_diagnosis_links_nothing(svc):
    first, second = case(svc, "paymentservice"), case(svc, "checkoutservice", status="diagnosed")
    assert states(svc, first) == {second: "linked"}
    svc.record_review(second, ReviewIn(decision="reject", reason="Wrong"), "alice")
    assert states(svc, first) == {}


def test_unconnected_services_and_other_environments_stay_apart(svc):
    first = case(svc, "paymentservice")
    case(svc, "adservice")  # nothing recorded calls it
    elsewhere = svc.get(case(svc, "checkoutservice"))
    elsewhere.data_source = "simulated"
    svc.store.update_incident(elsewhere)
    assert states(svc, first) == {}


def test_a_record_with_several_rollouts_names_the_same_change(svc):
    several = {**PORT, "key": "09:58:00 paymentservice:PORT (revision 2)"}
    first = case(svc, "paymentservice")
    second = case(svc, "checkoutservice", diff=several, revision=7, changed="09:59:00")  # the record's newest rollout is another
    assert states(svc, first) == {second: "linked"}


def test_the_simulators_own_evidence_links(simulator, svc, monkeypatch):
    """The formats above are the ones the real tools write."""
    import httpx
    import os
    from datetime import datetime, timedelta, timezone
    from app.tools.changes import get_recent_changes
    from app.tools.jaeger import get_traces

    httpx.post(os.environ["EXHIBIT_SIMULATOR_URL"] + "/sim/inject", json={"scenario_id": "S10"}).raise_for_status()
    now = datetime.now(timezone.utc)
    window = (now - timedelta(minutes=15)).isoformat(), now.isoformat()
    found = []
    # Two alerts about checkout. A frontend trace can be of a healthy page, and then nothing ties it to the change.
    for n, service in enumerate(("checkoutservice", "checkoutservice")):
        inc = svc.get(case(svc, service, cause="checkoutservice"))
        records = [get_recent_changes("default", *window, f"CHG-9{n}"), get_traces(service, *window, 20, f"TRACE-9{n}")]
        for record in records:
            svc.store.save_exhibit(record["exhibit_id"], inc.id, record["exhibit"])
        inc.tool_log = [ToolLogEntry(step=1, summary="", exhibits=[r["exhibit_id"] for r in records], edges=records[1]["edges"])]
        svc.store.update_incident(inc)
        found.append(inc.id)
    item = linking.related(svc.store, svc.get(found[0]))[0]
    assert (item.state, item.change.setting) == ("linked", "PAYMENT_SERVICE_ADDR")


# --- the API ---


def test_a_reviewer_can_take_apart_and_link_again(svc, monkeypatch):
    alice, viewer = "alice-token-0123456789", "viewer-token-0123456789"
    monkeypatch.setenv("EXHIBIT_REVIEWERS", f"alice:{alice},vera:{viewer}")
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:reviewer,vera:viewer")
    first, second = case(svc, "paymentservice"), case(svc, "checkoutservice")
    api = TestClient(create_app(store=svc.store))

    def decide(decision, reason="Different rollouts", token=alice, other=second):
        return api.post(f"/api/incidents/{first}/links/{other}/review", json={"decision": decision, "reason": reason},
                        headers={"Authorization": f"Bearer {token}"})

    assert decide("unlink", token=viewer).status_code == 403
    assert decide("unlink", reason=" ").status_code == 400
    assert decide("link", other=first).status_code == 409
    assert decide("link", other="INC-0").status_code == 404
    gone = decide("unlink").json()[0]
    assert (gone["state"], gone["decided_by"], gone["reason"]) == ("unlinked", "alice", "Different rollouts")
    assert states(svc, second) == {first: "unlinked"} and linking.group(svc.store, svc.get(second)) == []
    assert decide("link").json()[0]["state"] == "linked"
    for incident_id in (first, second):
        assert [r["payload"]["state"] for r in svc.audit(incident_id) if r["event"] == "incident_link_decided"] == ["unlinked", "linked"]
    seen = api.get(f"/api/incidents/{second}/links", headers={"Authorization": f"Bearer {viewer}"})
    assert seen.json()[0]["incident_id"] == first
