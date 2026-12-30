"""The six safeguards around sending a paid order again. Each test counts what really reached the lab."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from checkout_lab import OLD, REFUSED, now, old_plan, shipping_case
from fastapi import HTTPException
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from test_recovery_api import lab  # noqa: F401

from app import action_api, safety
from app.db import ShippingPlan as Plan, open_database


def engine(lab):
    return lab.client.app.state.store.engine


def message(reply):
    return reply.json()["message"]


def state(lab, action):
    return lab.get(action).json()["state"]


def trail(lab, action):
    return [(entry["state"], entry["actor_id"]) for entry in lab.get(action + "/audit").json()["items"]]


def run_out(lab, action, ago=1):
    """Let the time to approve and send pass."""
    key = action.split("/")[1]
    with engine(lab).begin() as db:
        doc = json.loads(db.scalar(select(Plan.data).where(Plan.id == key)))
        for part in ("preview", "signed"):
            if part in doc:
                doc[part]["expires_at"] = now(ago)
        db.execute(update(Plan).where(Plan.id == key).values(data=json.dumps(doc)))


def judged(lab, order):
    with engine(lab).connect() as db:
        safety.require(safety.judge(db, order))


def approved(lab):
    order = lab.order()["transaction_id"]
    action = lab.prepare(order)
    assert lab.decide(action).status_code == 200
    return order, action


def test_every_safeguard_is_shown_on_the_action(lab):
    _, action = approved(lab)
    checks = lab.get(action).json()["safety"]
    assert {c["check"] for c in checks} == {"one_payment", "not_shipped", "complete_evidence", "known_outcome", "healthy_shipping", "valid_approval"}
    assert all(c["ok"] and not c["detail"] for c in checks)
    assert lab.execute(action).status_code == 202 and len(lab.sent) == 1


@pytest.mark.parametrize("says, reason", [
    (dict(payment_calls=2), "The lab counts 2 payments"),
    (dict(payment_calls=None), "The lab counts None payments"),
    (dict(shipment_count=1, tracking_ref="TRACK-7", confirmed=True), "already shipped"),
    (dict(shipment_count=None, dispatch_state="unknown"), "cannot tell whether this order was sent"),
    (dict(receipt_ref=None), "does not match the journal"),
    (dict(revision=6), "does not match the journal"),
])
def test_a_fact_that_changed_stops_every_step(lab, says, reason):
    order, ready = approved(lab)
    other = lab.order()["transaction_id"]
    reviewed = lab.review(other)
    waiting = lab.prepare(other, reviewed)

    lab.says = says
    for reply in (lab.post("actions/dry-run", reviewed), lab.decide(waiting), lab.execute(ready)):
        assert reply.status_code == 409 and reason in message(reply)
    assert lab.sent == []
    assert trail(lab, ready)[-1] == trail(lab, waiting)[-1] == ("denied", "operator")
    assert reason in lab.get(ready + "/audit").json()["items"][-1]["reason"]

    lab.says = {}  # the approval still counts once the facts are right again
    assert lab.execute(ready).status_code == 202 and [s["parameters"]["transaction_id"] for s in lab.sent] == [order]


def test_unhealthy_shipping_stops_every_step(lab):
    _, ready = approved(lab)
    other = lab.order()["transaction_id"]
    reviewed = lab.review(other)
    waiting = lab.prepare(other, reviewed)
    lab.healthy = False
    for reply in (lab.post("actions/dry-run", reviewed), lab.decide(waiting), lab.execute(ready)):
        assert reply.status_code == 409 and "not confirmed healthy" in message(reply)
    assert lab.sent == [] and state(lab, ready) == "approved"


def test_a_silent_lab_is_not_a_yes(lab):
    _, ready = approved(lab)
    lab.silent = True
    reply = lab.execute(ready)
    assert reply.status_code == 503 and reply.json()["retryable"] and "does not answer" in message(reply)
    assert lab.sent == [] and state(lab, ready) == "approved"


# -- payments and shipments that count twice ---------------------------------------------------


def test_a_second_payment_or_a_shared_receipt_needs_a_person(lab):
    twice = lab.order(REFUSED[:3])
    assert lab.send(lab.event("PAYMENT_SUCCEEDED", twice)).status_code == 409
    other = lab.order(REFUSED[:2])
    assert lab.send(lab.event("PAYMENT_SUCCEEDED", other, receipt_ref=twice["receipt_ref"])).status_code == 409
    for event in (twice, other):
        assert lab.get("transactions/" + event["transaction_id"]).json()["state"] == "manual_review"


def test_one_tracking_number_cannot_count_for_two_orders(lab):
    first, action = approved(lab)
    lab.execute(action), lab.finish_retry(first, "TRACK-SAME")
    assert lab.post(action + "/verify").json()["state"] == "verified"

    second, action = approved(lab)
    lab.execute(action)
    with pytest.raises(AssertionError):
        lab.finish_retry(second, "TRACK-SAME")
    assert lab.post(action + "/verify").status_code == 409
    figures = lab.get("recovery").json()["statistics"]
    assert figures["orders_recovered"] == 0 and figures["orders_uncertain"] == 2  # one of the two was not shipped


def test_two_plans_for_one_order_send_one_shipment(lab):
    order = lab.order()["transaction_id"]
    reviewed = lab.review(order)
    plans = [lab.prepare(order, reviewed), lab.prepare(order, reviewed)]
    with ThreadPoolExecutor() as pool:
        assert sorted(r.status_code for r in pool.map(lab.decide, plans)) == [200, 409]
        winner = next(p for p in plans if state(lab, p) == "approved")
        assert sorted(r.status_code for r in pool.map(lab.execute, [winner] * 4)) == [202, 403, 403, 403]
    assert len(lab.sent) == 1
    reply = lab.post("actions/dry-run", reviewed)
    assert reply.status_code == 409 and "Another retry of this order" in message(reply)


def test_the_database_itself_refuses_a_second_claim(lab, tmp_path):
    order, action = approved(lab)
    with pytest.raises(IntegrityError), engine(lab).begin() as db:
        db.execute(Plan.__table__.insert().values(id="second", purchase=order, state="submitted", data="{}"))
    with engine(lab).begin() as db:
        db.execute(text("DROP INDEX one_claimed_retry_per_order"))
    reopened = open_database(lab.client.app.state.store.db_path)  # a database from before this rule
    with reopened.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM sqlite_master WHERE name = 'one_claimed_retry_per_order'")) == 1


# -- time and evidence -----------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["approve", "execute"])
def test_an_approval_that_ran_out(lab, step):
    order = lab.order()["transaction_id"]
    action = lab.prepare(order)
    if step == "execute":
        assert lab.decide(action).status_code == 200
    run_out(lab, action)
    reply = lab.decide(action) if step == "approve" else lab.execute(action)
    assert reply.status_code == 409 and "ran out" in message(reply) and lab.sent == []
    assert state(lab, action) == "expired" and trail(lab, action)[-1] == ("expired", "operator")
    assert lab.decide(lab.prepare(order)).status_code == 200  # the order is free for a new plan


def test_an_order_with_missing_events(lab):
    rows, last = [], None
    for kind in REFUSED:
        last = lab.event(kind, last)
        rows.append(last)
    for event in rows[:1] + rows[2:]:
        lab.send(event)
    with pytest.raises(HTTPException, match="does not show one complete, paid order"):
        judged(lab, last["transaction_id"])


def test_a_conflict_after_the_approval_stops_the_shipment(lab):
    order, action = approved(lab)
    assert lab.send(dict(lab.journal[order][-1], amount_minor=9900)).status_code == 409
    reply = lab.execute(action)
    assert reply.status_code == 409 and "conflicting events" in message(reply) and lab.sent == []


# -- outcomes that nobody knows ------------------------------------------------------------------------


def later(lab):
    action_api.reconcile_pending(lab.client.app.state.store)


def test_an_unknown_first_shipment_is_never_retried(lab):
    order = lab.order(REFUSED[:4] + ("SHIPPING_OUTCOME_UNKNOWN",))["transaction_id"]
    with pytest.raises(HTTPException, match="Nobody knows whether an earlier shipment"):
        judged(lab, order)


def test_a_lost_reply_needs_a_person_until_the_lab_can_tell(lab):
    order, action = approved(lab)
    lab.lost_reply = True
    assert lab.execute(action).status_code == 202 and state(lab, action) == "unknown"
    assert lab.get("transactions/" + order).json()["state"] == "manual_review"
    assert lab.get("recovery").json()["exposure"][0]["uncertain_count"] == 1
    assert lab.execute(action).status_code == 403
    later(lab)
    assert state(lab, action) == "unknown" and len(lab.sent) == 1  # the lab is still at it

    lab.finish_retry(order)
    later(lab)
    assert state(lab, action) == "verified" and len(lab.sent) == 1


def test_a_shipment_that_never_started_frees_the_order(lab):
    order, action = approved(lab)
    lab.refuses = True
    assert lab.execute(action).status_code == 202 and state(lab, action) == "unknown"
    lab.refuses = False
    later(lab)
    assert state(lab, action) == "unknown"  # the approval could still be used
    run_out(lab, action, ago=61)

    lab.says = dict(shipment_count=None, dispatch_state="unknown")
    later(lab)
    assert state(lab, action) == "unknown"  # no record of the request, but the order is not untouched either
    lab.says = {}
    later(lab)
    assert state(lab, action) == "failed" and trail(lab, action)[-1] == ("failed", "system")
    assert lab.sent == [] and lab.get("transactions/" + order).json()["eligible"]
    again = lab.prepare(order)
    assert lab.decide(again).status_code == 200 and lab.execute(again).status_code == 202 and len(lab.sent) == 1


def test_a_shipment_the_lab_lost_track_of(lab):
    order, action = approved(lab)
    assert lab.execute(action).status_code == 202 and state(lab, action) == "verifying"
    refused = lab.journal[order][4]
    started = lab.event("SHIPPING_STARTED", refused, retry_of=refused["event_id"], trace_id="f" * 32, service="lab-adapter")
    unknown = lab.event("SHIPPING_OUTCOME_UNKNOWN", started, service="lab-adapter")
    assert lab.send(started).status_code == lab.send(unknown).status_code == 202
    later(lab), later(lab)
    assert state(lab, action) == "unknown" and trail(lab, action).count(("unknown", "system")) == 1
    run_out(lab, action, ago=600)
    later(lab)
    assert state(lab, action) == "unknown" and len(lab.sent) == 1  # it was claimed, so it is never given up as unsent


# -- no shipment without a reviewed cause -----------------------------------------------------------------


def test_no_shipment_without_a_reviewed_cause(lab):
    order = lab.order()["transaction_id"]
    action = lab.prepare(lab.order()["transaction_id"])  # gives this order's reviewed plan an ID to try with
    body = dict(target=dict(environment_id="exibit-lab", namespace="boutique", service="shippingservice"), kind="retry_shipping",
                environment_id="exibit-lab", incident_id=shipping_case(order), review_id="none", evidence_version=1,
                parameters=dict(transaction_id=order, receipt_ref=lab.journal[order][4]["receipt_ref"],
                                rejected_event_id=lab.journal[order][4]["event_id"], order_revision=5))
    reply = lab.post("actions/dry-run", body)
    assert reply.status_code == 409 and "accepted review" in message(reply)

    key = action.split("/")[1]
    for path in ("preview", f"actions/{key}/approve", f"actions/{key}/execute"):  # the older way, which skipped the review
        assert lab.post(f"orders/{order}/{path}", key=key).status_code == 404
    assert lab.sent == []


def test_an_approval_from_before_this_rule_cannot_be_sent(lab):
    order = lab.order()["transaction_id"]
    old_plan(lab, order, "approved")
    assert lab.execute("actions/" + OLD).status_code == 404 and lab.sent == []
