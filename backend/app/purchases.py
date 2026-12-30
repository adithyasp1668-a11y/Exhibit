"""Customer checkout ledger. Recovery command history is independent."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import sys
from uuid import uuid5, NAMESPACE_URL

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import or_, select, func

from .api.deps import get_store
from .auth import require_reviewer, load_reviewers
from .db import PurchaseEvent as Event, PurchaseConflict as Conflict, ShippingPlan, IncidentRow, AuditRow
from .schemas import Incident, TimelineEntry

router = APIRouter(prefix="/api/v1")
ROOT = Path(__file__).resolve().parents[2]
NORMAL = ["CHECKOUT_STARTED", "CART_VALIDATED", "PAYMENT_SUCCEEDED", "SHIPPING_STARTED"]
REJECT = NORMAL + ["SHIPPING_REJECTED"]
SUCCESS = ["SHIPPING_SUCCEEDED", "ORDER_CONFIRMED"]
PATHS = [NORMAL + SUCCESS, NORMAL[:2] + ["PAYMENT_FAILED"], NORMAL + ["SHIPPING_OUTCOME_UNKNOWN"],
         REJECT + ["SHIPPING_STARTED"] + SUCCESS, REJECT + ["SHIPPING_STARTED", "SHIPPING_OUTCOME_UNKNOWN"]]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def guard():
    # The repository root is not on sys.path when launched from backend/.
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    try:
        from faults.guard import delivery
        return delivery
    except ImportError:
        raise HTTPException(503, "Checkout contract is not installed")


def check(value, detail="Order evidence changed. Review again.", status=409):
    if not value:
        raise HTTPException(status, detail)


def writer(store):
    return store.engine.execution_options(writes=True).begin()


def history(db, key):
    return [json.loads(x) for x in db.scalars(select(Event.data).where(Event.purchase == key).order_by(Event.seq))]


def contiguous(rows):
    for index, row in enumerate(rows):
        if row["sequence"] != index + 1:
            return rows[:index]
    return rows


def consistent(rows):
    kinds = [r["event_type"] for r in rows]
    if not any(kinds == path[:len(kinds)] for path in PATHS):
        return False
    if any(len({r[f] for r in rows if r[f] is not None}) > 1
           for f in ("receipt_ref", "tracking_ref", "amount_minor")):
        return False
    times = [datetime.fromisoformat(r["observed_at"]) for r in rows]
    if times != sorted(times):
        return False
    for i, r in enumerate(rows):
        retry = i >= 5 and kinds[:5] == REJECT
        if r["sequence"] != i+1 or r["retry_of"] != (rows[4]["event_id"] if retry else None):
            return False
        if r["trace_id"] != rows[5 if retry else 0]["trace_id"]:
            return False
        if retry and rows[0]["trace_id"] == r["trace_id"]:
            return False
    return True


def case_id(key):
    return str(uuid5(NAMESPACE_URL,"exibit/order/"+key))


def open_case(db, event):
    """Commit the incident and rejection together. No time-window joins."""
    key = event["transaction_id"]
    now = datetime.now(timezone.utc).isoformat()
    when = event["observed_at"]
    incident = Incident(id=case_id(key),alert_name="CheckoutShipmentRejected",
                        service="checkoutservice", metric="shipment_rejected_after_payment",
                        threshold="0",observed_value="1",firing_time=when,
                        summary="A paid order was rejected before shipping. Verify fulfillment separately.",
                        timeline=[TimelineEntry(time=when,text="Journal recorded a pre-dispatch rejection")])
    db.execute(IncidentRow.__table__.insert().values(id=incident.id,created_at=now,data=incident.model_dump_json()))
    from .records import create_case, emit
    case = create_case(db, incident, [event["trace_id"]])
    emit(db, case, "impact.changed", {"transaction_id": key})
    db.execute(AuditRow.__table__.insert().values(incident_id=incident.id,event_type="purchase_rejected",
               payload=canonical({"event_id":event["event_id"],"trace_id":event["trace_id"]}),created_at=now))


@router.post("/transactions/events", status_code=202)
def receive(event: dict, authorization: str = Header(""), idempotency_key: str = Header(""),
            store=Depends(get_store)):
    token = os.getenv("EVENT_TOKEN", "")
    check(len(token) >= 32 and token not in load_reviewers() and token not in
          (os.getenv("LAB_READ_TOKEN"), os.getenv("LAB_EXEC_TOKEN")), "Intake identity unavailable", 503)
    check(hmac.compare_digest(authorization.encode(), ("Bearer "+token).encode()), "Invalid sender", 401)
    key, eid, seq = event.get("transaction_id"), event.get("event_id"), event.get("sequence")
    check(guard().valid(event, key, seq) and idempotency_key == eid, "Invalid checkout event", 422)
    check(seq <= max(map(len, PATHS)), "Sequence outside checkout journal", 422)
    body = canonical(event)
    with writer(store) as db:
        match = db.execute(select(Event.data, Event.purchase).where(
            or_(Event.id == eid, (Event.purchase == key) & (Event.seq == seq)))).first()
        if match and match.data == body:
            return {"event_id": eid, "duplicate": True}
        reused = None
        for ref in ("receipt_ref", "tracking_ref"):  # one payment or one shipment can't count for two orders
            if event[ref] and not reused:
                reused = db.scalar(select(Event.purchase).where(
                    Event.purchase != key, func.json_extract(Event.data,"$."+ref)==event[ref]))
        previous = history(db, key)
        ordered = sorted(previous + [event], key=lambda row: row["sequence"])
        prefix = contiguous(ordered)
        quarantined = db.scalar(select(Conflict.digest).where(Conflict.purchase == key))
        blocked_gap = quarantined and len(prefix) < len(ordered)
        if not match and not reused and not blocked_gap and consistent(prefix):
            db.execute(Event.__table__.insert().values(id=eid, purchase=key, seq=seq, data=body))
            for row in prefix[len(contiguous(previous)):]:
                if row["event_type"] == "SHIPPING_REJECTED":
                    open_case(db, row)
            if seq > 5 and any(row["event_type"] == "SHIPPING_REJECTED" for row in prefix):
                from . import records
                case = records.get_case(db, case_id(key))
                records.save(db, case, "impact.changed", {"transaction_id": key, "revision": len(prefix)})
            return {"event_id": eid, "duplicate": False}
        for purchase in {key, match.purchase if match else key, reused or key}:
            db.execute(Conflict.__table__.insert().prefix_with("OR IGNORE").values(
                digest=sha256((purchase+body).encode()).hexdigest(), purchase=purchase, data=body))
    raise HTTPException(409, "Event conflict. Order quarantined for review.")


def summary(db, rows):
    first, last = rows[0], rows[-1]
    key = first["transaction_id"]
    paid = sum(r["event_type"] == "PAYMENT_SUCCEEDED" for r in rows)
    latest = last["event_type"]
    retry = bool(last["retry_of"])
    state = {"ORDER_CONFIRMED": "recovered" if retry else "confirmed",
             "PAYMENT_FAILED":"declined", "SHIPPING_REJECTED":"rejected",
             "SHIPPING_OUTCOME_UNKNOWN":"manual_review"}.get(latest, "incomplete" if paid else "pending")
    conflict = db.scalar(select(Conflict.digest).where(Conflict.purchase == key))
    prefix = contiguous(rows)
    if conflict or not consistent(prefix):
        state = "manual_review"
    elif len(prefix) != len(rows):
        state = "incomplete" if paid else "pending"
    attempt = db.execute(select(ShippingPlan.id, ShippingPlan.state, ShippingPlan.data).where(
        ShippingPlan.purchase == key, ShippingPlan.state.in_(["approved","submitted","verified"]))).first()
    if attempt and attempt.state == "approved" and datetime.fromisoformat(
            json.loads(attempt.data)["signed"]["expires_at"]) <= datetime.now(timezone.utc):
        if db.get_execution_options().get("writes"):
            db.execute(ShippingPlan.__table__.update().where(ShippingPlan.id==attempt.id).values(state="expired"))
        attempt = None
    if attempt and state == "rejected":
        # Sent, but the reply was lost and the journal shows nothing new: only a person or the lab's record can tell.
        lost = attempt.state == "submitted" and json.loads(attempt.data).get("unknown")
        state = "manual_review" if lost else "awaiting_verification"
    if state == "recovered" and (not attempt or attempt.state != "verified"):
        state = "awaiting_verification"
    return dict(transaction_id=key, trace_id=first["trace_id"], state=state, revision=len(prefix),
                incident_id=case_id(key) if any(r["event_type"]=="SHIPPING_REJECTED" for r in prefix) else None,
                amount_minor=last["amount_minor"], currency="USD", payment_count=paid,
                shipment_count=sum(r["event_type"] == "SHIPPING_SUCCEEDED" for r in rows),
                exposure_minor=last["amount_minor"] if paid and state not in ("confirmed","recovered") else 0,
                action_id=attempt.id if attempt else None, operation_state=attempt.state if attempt else None,
                steps=[{k:r[k] for k in ("event_type","observed_at","service","operation","trace_id")} for r in rows])


def current(db, key):
    rows = history(db, key)
    check(rows, "Unknown purchase", 404)
    return rows, summary(db, rows)


@router.get("/orders")
def orders(store=Depends(get_store), reviewer=Depends(require_reviewer)):
    with store.engine.connect() as db:
        groups = defaultdict(list)
        for key, data in db.execute(select(Event.purchase, Event.data).order_by(Event.seq)):
            groups[key].append(json.loads(data))
        items = [summary(db, rows) for rows in groups.values()]
    items.sort(key=lambda x:x["steps"][-1]["observed_at"], reverse=True)
    return dict(items=items, currency="USD", exposure_minor=sum(i["exposure_minor"] for i in items),
                recovered_minor=sum(i["amount_minor"] for i in items if i["state"] == "recovered"),
                affected=sum(bool(i["exposure_minor"]) for i in items))
