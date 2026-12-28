"""A refused order's incident under /api/incidents must say what really happened to the shipment."""
import json

from sqlalchemy import select
from test_recovery_api import HEADERS, lab  # noqa: F401
from checkout_lab import shipping_case

from app import action_api
from app.db import IncidentRow


def incident(lab, order):  # noqa: F811
    """As the list and the page of one incident show it. They must agree."""
    path = "/api/incidents"
    found = lab.client.get(f"{path}/{shipping_case(order)}", headers=HEADERS).json()
    assert found in lab.client.get(path, headers=HEADERS).json()
    return found


def listed(lab, status):  # noqa: F811
    reply = lab.client.get("/api/incidents", headers=HEADERS, params=dict(status=status))
    return [i["id"] for i in reply.json()]


def sent(lab):  # noqa: F811
    order = lab.order()["transaction_id"]
    action = lab.prepare(order)
    assert lab.decide(action).status_code == 200 and lab.execute(action).status_code == 202
    return order, action


def test_an_order_that_was_not_sent_stays_open(lab):  # noqa: F811
    order = lab.order()["transaction_id"]
    before = incident(lab, order)
    assert before["status"] == "new" and before["proposed_action"] is None
    reviewed = lab.review(order)
    blocked, approved = lab.prepare(order, reviewed), lab.prepare(order, reviewed)
    lab.decide(blocked, "block"), lab.decide(approved)
    assert incident(lab, order) == before


def test_a_shipment_is_fixed_only_when_it_is_verified(lab):  # noqa: F811
    order, action = sent(lab)
    found = incident(lab, order)
    fix = found["proposed_action"]
    assert found["status"] == "confirmed" and fix["status"] == "approved" and fix["executed_at"]
    assert (fix["approved_by"], fix["approval_reason"]) == ("operator", "Reviewed shipping rejection")
    assert fix["recovery_confirmation"] is None  # sent, but nobody knows yet whether it worked

    lab.finish_retry(order)
    assert lab.post(action + "/verify").json()["state"] == "verified"
    found = incident(lab, order)
    result = found["proposed_action"]["recovery_confirmation"]
    assert result["recovered"] and result["confirmed_by"] == "operator" and result["confirmed_at"] > fix["executed_at"]
    assert found["corrected_cause"] == dict(service="shippingservice", cause_type="operation_rejected", summary="Observed rejection")

    other = lab.order()["transaction_id"]
    assert listed(lab, "confirmed") == [shipping_case(order)] and listed(lab, "new") == [shipping_case(other)]


def test_a_shipment_that_exhibit_verified_by_itself(lab):  # noqa: F811
    order, _ = sent(lab)
    lab.finish_retry(order)
    action_api.reconcile_pending(lab.client.app.state.store)
    assert incident(lab, order)["proposed_action"]["recovery_confirmation"]["confirmed_by"] == "Exhibit"


def test_an_order_is_not_fixed_while_shipping_is_down_or_after_a_conflict(lab):  # noqa: F811
    order, action = sent(lab)
    lab.finish_retry(order)
    lab.healthy = False
    lab.post(action + "/verify")
    assert incident(lab, order)["proposed_action"]["recovery_confirmation"] is None

    lab.healthy = True
    action_api.reconcile_pending(lab.client.app.state.store)
    assert incident(lab, order)["proposed_action"]["recovery_confirmation"]["recovered"]
    assert lab.send(dict(lab.journal[order][-1], amount_minor=9900)).status_code == 409
    assert incident(lab, order)["proposed_action"]["recovery_confirmation"] is None  # needs a person again


def test_nothing_is_saved_and_nothing_can_be_run(lab):  # noqa: F811
    order, action = sent(lab)
    key = shipping_case(order)
    fix = incident(lab, order)["proposed_action"]
    assert fix["command"] is None and fix["id"] == action.split("/")[1]
    for step in ("dry-run", "approve", "block", "recovery"):
        reply = lab.client.post(f"/api/incidents/{key}/actions/{fix['id']}/{step}", headers=HEADERS, json=dict(reason="Try"))
        assert reply.status_code == 404, step
    assert len(lab.sent) == 1
    with lab.client.app.state.store.engine.connect() as db:
        saved = json.loads(db.scalar(select(IncidentRow.data).where(IncidentRow.id == key)))
    assert saved["status"] == "new" and saved["proposed_action"] is None
