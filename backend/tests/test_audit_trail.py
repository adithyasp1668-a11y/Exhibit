"""Every approval, rejection, execution and verification leaves one row that names the person, and nobody can change it."""
from datetime import datetime
from uuid import uuid4

import pytest
from checkout_lab import shipping_case
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_approval import ACTION, desk  # noqa: F401
from test_recovery_api import HEADERS, lab  # noqa: F401
from test_simulation import UNDO
from test_watch import Ward

from app.action_gate import OutcomeUnknown
from app.cases import CaseError
from app.factory import create_app
from app.schemas import ReviewIn, SettleIn

BEN = {"Authorization": "Bearer " + "d" * 32}


@pytest.fixture
def two(lab, monkeypatch):  # noqa: F811
    """The lab with a second operator, so that names can be told apart."""
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "operator:" + "a" * 32 + ",ben:" + "d" * 32)
    return lab


def rows(lab, **wanted):  # noqa: F811
    """Oldest first, which reads like the story."""
    reply = lab.get("recovery/audit", limit=100, **wanted)
    assert reply.status_code == 200, reply.text
    return reply.json()["items"][::-1]


def told(items):
    return [(i["kind"], i["result"], i["actor_id"]) for i in items]


def test_a_shipment_from_review_to_verification(two):
    order = two.order()["transaction_id"]
    action = two.prepare(order)
    assert two.decide(action, headers=BEN).status_code == 200
    assert two.execute(action).status_code == 403  # approved by ben, so operator may not send it
    assert two.execute(action, headers=BEN).status_code == 202
    assert two.post(action + "/verify", headers=BEN).status_code == 409  # too early
    two.finish_retry(order)
    assert two.post(action + "/verify").status_code == 200

    story = rows(two, incident_id=shipping_case(order))
    assert told(story) == [
        ("approval", "corrected", "operator"), ("approval", "approved", "ben"), ("execution", "refused", "operator"),
        ("execution", "started", "ben"), ("verification", "not_confirmed", "ben"), ("verification", "recovered", "operator")]
    assert [i["subject"] for i in story] == ["diagnosis"] + 5 * ["shipment"]
    assert all(i["actor_type"] == "person" and datetime.fromisoformat(i["occurred_at"]) for i in story)
    assert {(i["action_id"], i["transaction_id"]) for i in story[1:]} == {(action.split("/")[1], order)}
    assert story[1]["reason"] == "Reviewed shipping rejection" and story[2]["reason"] == "Approval required"

    assert told(rows(two, action_id=action.split("/")[1])) == told(story[1:])
    assert told(rows(two, actor_id="ben")) == [t for t in told(story) if t[2] == "ben"]
    assert told(rows(two, kind="execution")) == [t for t in told(story) if t[0] == "execution"]
    assert two.get("recovery/audit", kind="payment").status_code == 422
    assert two.client.get("/api/v1/recovery/audit").status_code == 401


def test_rejections(two):
    order = two.order()["transaction_id"]
    reviewed = two.review(order)
    blocked, dropped = two.prepare(order, reviewed), two.prepare(order, reviewed)
    assert two.decide(blocked, "block", BEN).status_code == 200
    assert two.decide(blocked, "approve", BEN).status_code == 409
    two.review(order, "reject", BEN)
    story = rows(two, incident_id=shipping_case(order))
    assert told(story) == [
        ("approval", "corrected", "operator"), ("rejection", "blocked", "ben"), ("approval", "refused", "ben"),
        ("rejection", "rejected", "ben"), ("rejection", "withdrawn", "system")]
    assert story[-1]["action_id"] == dropped.split("/")[1] and story[-1]["actor_type"] == "system"


def test_a_lost_reply_and_what_the_lab_said_later(two):
    from app import action_api
    order = two.order()["transaction_id"]
    action = two.prepare(order)
    two.lost_reply = True
    two.decide(action), two.execute(action), two.finish_retry(order)
    action_api.reconcile_pending(two.client.app.state.store)
    assert told(rows(two, incident_id=shipping_case(order)))[2:] == [
        ("execution", "started", "operator"), ("execution", "unknown", "operator"), ("verification", "recovered", "system")]


def test_the_older_order_routes(two):
    def call(path, body=None, headers=HEADERS, key=""):
        return two.client.post(f"/api/v1/orders/{order}/{path}", json=body, headers={**headers, "Idempotency-Key": key})

    order = two.order()["transaction_id"]
    plan = call("preview").json()
    step, key = "actions/" + plan["action_id"], plan["action_id"]
    decision = dict(preview_ref=plan["preview_ref"], target_revision="rev1", reason="Verified rejection", accept_rejection=True)
    assert call(step + "/approve", decision, BEN).status_code == 409
    assert call(step + "/approve", decision).status_code == 200
    two.refuses = True
    assert call(step + "/execute", key=key).status_code == 409
    assert call(step + "/verify").status_code == 404  # the lab never started it
    two.refuses = False
    two.sent.append(two.previews[key]), two.finish_retry(order)
    assert call(step + "/verify", headers=BEN).status_code == 200
    assert told(rows(two, action_id=key)) == [
        ("approval", "refused", "ben"), ("approval", "approved", "operator"), ("execution", "started", "operator"),
        ("execution", "unknown", "operator"), ("verification", "not_confirmed", "operator"), ("verification", "recovered", "ben")]
    before = len(rows(two))
    assert call("actions/" + str(uuid4()) + "/verify").status_code == 404 and len(rows(two)) == before  # no such retry


def test_nobody_can_change_the_trail(two):
    two.review(two.order()["transaction_id"])
    before = rows(two)
    engine = two.client.app.state.store.engine
    for change in ("UPDATE audit_log SET payload = '{}'", "DELETE FROM audit_log"):
        with pytest.raises(IntegrityError, match="cannot be changed"), engine.begin() as db:
            db.execute(text(change))
    assert rows(two) == before


def test_a_decision_and_its_row_are_saved_together(two, monkeypatch):
    from app import records
    action = two.prepare(two.order()["transaction_id"])
    before = rows(two)

    def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr(records, "trail", broken)
        two.decide(action)
    assert two.get(action).json()["state"] == "pending" and rows(two) == before


def test_history_from_before_the_trail(two):
    order = two.order()["transaction_id"]
    action = two.prepare(order)
    two.decide(action, "block", BEN)
    want = rows(two)
    store = two.client.app.state.store
    with store.engine.begin() as db:  # as an older version left it: only inside the plan and the review
        db.execute(text("DROP TRIGGER audit_log_no_delete"))
        db.execute(text("DELETE FROM audit_log WHERE event_type LIKE 'retry_%' OR event_type = 'cause_reviewed'"))
    assert rows(two) == []
    for _ in range(2):  # copied once, however often the backend starts
        create_app(store=type(store)(store.db_path))
        assert [{**i, "id": 0} for i in rows(two)] == [{**i, "id": 0} for i in want]


# -- commands ---------------------------------------------------------------------------------------


def trail(desk, case, monkeypatch):  # noqa: F811
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "operator:" + "a" * 32)
    reply = TestClient(create_app(store=desk.svc.store)).get("/api/v1/recovery/audit", headers=HEADERS, params=dict(incident_id=case, limit=100))
    return reply.json()["items"][::-1]


def test_a_command_from_review_to_verification(tmp_path, simulator, monkeypatch):
    ward = Ward(tmp_path / "trail.db", simulator, monkeypatch)
    case, svc = ward.case("S10", UNDO), ward.svc
    with pytest.raises(CaseError):
        svc.approve(case, ACTION, "bob")  # no dry run yet
    svc.record_review(case, ReviewIn(decision="accept", reason="Matches the rollout"), "alice")
    svc.dry_run(case, ACTION, "bob")
    svc.approve(case, ACTION, "bob", "Traffic is low")
    ward.until(90)
    svc.check_recovery(case, ACTION, "carol")
    ward.until(330)
    story = [i for i in trail(ward, case, monkeypatch) if i["subject"] == "command"]
    assert told(story) == [("approval", "refused", "bob"), ("approval", "approved", "bob"), ("execution", "ran", "bob"),
                           ("verification", "recovered", "carol"), ("verification", "recovered", "Exhibit")]
    assert [i["actor_type"] for i in story] == 4 * ["person"] + ["system"]
    assert "dry run" in story[0]["reason"] and story[1]["reason"] == "Traffic is low"
    assert story[1]["command"] == story[2]["command"] == UNDO + " -n default" and {i["action_id"] for i in story} == {ACTION}


@pytest.mark.parametrize("failure, result", [(RuntimeError("forbidden"), "failed"), (OutcomeUnknown("timed out"), "unknown")])
def test_an_approval_is_kept_when_its_command_fails(desk, monkeypatch, failure, result):  # noqa: F811
    case = desk.ready()
    desk.fail_with = failure
    with pytest.raises(CaseError):
        desk.svc.approve(case, ACTION, "bob")
    story = trail(desk, case, monkeypatch)[-2:]
    assert told(story) == [("approval", "approved", "bob"), ("execution", result, "bob")] and str(failure) in story[1]["reason"]
    if result == "unknown":
        step = desk.command(case)
        desk.svc.settle(step.id, SettleIn(result="did_not_run", note="The revision is unchanged"), "carol")
        assert told(trail(desk, case, monkeypatch))[-1] == ("execution", "not_run", "carol")


def test_a_rejected_diagnosis_and_a_blocked_command(desk, monkeypatch):  # noqa: F811
    case = desk.case()
    desk.svc.record_review(case, ReviewIn(decision="reject", reason="Payment is fine"), "carol")
    desk.svc.block(case, ACTION, "bob", "Wrong cause")
    with pytest.raises(CaseError):
        desk.svc.block(case, ACTION, "bob", "Again")
    assert told(trail(desk, case, monkeypatch))[-3:] == [
        ("rejection", "rejected", "carol"), ("rejection", "blocked", "bob"), ("rejection", "refused", "bob")]


def test_rows_from_before_approvals_had_their_own(desk, monkeypatch):  # noqa: F811
    case = desk.case()
    desk.svc.store.append_audit(case, "action_approved", {"actor": "bob", "transaction_id": 7, "action": {
        "id": ACTION, "command": UNDO, "approval_reason": "Known false alarm"}})
    story = trail(desk, case, monkeypatch)[-2:]
    assert sorted(told(story)) == [("approval", "approved", "bob"), ("execution", "ran", "bob")]
    assert next(i for i in story if i["kind"] == "approval")["reason"] == "Known false alarm"
