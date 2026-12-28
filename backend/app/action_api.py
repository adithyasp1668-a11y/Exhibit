"""Case-bound shipping approvals. Only the private adapter performs a retry."""
from datetime import datetime, timedelta, UTC
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import select, update

from . import records as r, shipping
from .api.deps import get_store
from .case_api import Input, page, replay
from .db import PurchaseEvent, ShippingPlan as Plan
from .purchases import canonical, case_id, check, writer

router = APIRouter(prefix="/api/v1/actions")
# The lab calls shipping healthy after one success in the last minute, which must not be one from before the refusal.
SETTLES = timedelta(seconds=60)


class Target(Input):
    environment_id: Literal["exibit-lab"]
    namespace: Literal["boutique"]
    service: Literal["shippingservice"]


class Retry(Input):
    transaction_id: UUID
    receipt_ref: UUID
    rejected_event_id: UUID
    order_revision: Literal[5]


class Preview(Input):
    kind: Literal["retry_shipping"]
    environment_id: Literal["exibit-lab"]
    target: Target
    parameters: Retry
    incident_id: str
    review_id: str
    evidence_version: int = Field(ge=1, strict=True)


class Version(Input):
    plan_version: Literal[1]


class Decision(Version):
    reason: str = Field(min_length=5, max_length=400)


def binding(db, body):
    case = r.get_case(db, body.incident_id)
    check(body.incident_id == case_id(str(body.parameters.transaction_id)), "Order outside case", 403)
    check(case["review"] and case["review"]["review_id"] == body.review_id and
          case["review"]["decision"] in ("confirm", "correct") and
          case["evidence_version"] == body.evidence_version, "A current accepted review is required")
    return case


def audit(db, case, doc, actor, state, reason=""):
    entry = dict(actor_id=actor, occurred_at=r.now(), state=state, reason=reason,
                 action_id=doc["preview"]["action_id"], target=doc["preview"]["target"])
    doc.setdefault("audit", []).append(entry)
    r.save(db, case, "action.changed", {"action_id": entry["action_id"], "state": state})


def view(doc, state):
    plan = doc["preview"]
    status = {"preview": "pending", "submitted": "verifying"}.get(state, state)
    if state == "submitted" and doc.get("unknown"):
        status = "unknown"
    if status in ("pending", "approved") and datetime.fromisoformat(plan["expires_at"]) <= datetime.now(UTC):
        status = "expired"
    return dict(**doc["binding"], action_id=plan["action_id"], plan_version=plan["plan_version"],
                target_revision=plan["target_revision"], expires_at=plan["expires_at"],
                scope=plan["scope"], preconditions=plan["checks"], state=status,
                effect="At most one shipment and no new payment", verification=doc.get("verification"))


def read(db, aid):
    row = db.execute(select(Plan.state, Plan.data).where(Plan.id == aid)).first()
    check(row, "Unknown action", 404)
    doc = json.loads(row.data)
    check("binding" in doc, "Unknown case action", 404)
    return row.state, doc


@router.get("")
def actions(incident_id: str | None = None, state: str | None = None,
            limit: int = Query(25, ge=1, le=100), cursor: int = Query(0, ge=0), store=Depends(get_store)):
    items = []
    with store.engine.connect() as db:
        for status, raw in db.execute(select(Plan.state, Plan.data)):
            doc = json.loads(raw)
            if "binding" in doc:
                item = view(doc, status)
                if (not incident_id or item["incident_id"] == incident_id) and (not state or item["state"] == state):
                    items.append(item)
    return page(sorted(items, key=lambda item: item["expires_at"], reverse=True), limit, cursor)


@router.get("/{action_id}")
def action(action_id: UUID, store=Depends(get_store)):
    with store.engine.connect() as db:
        state, doc = read(db, str(action_id))
        return view(doc, state)


@router.get("/{action_id}/audit")
def history(action_id: UUID, store=Depends(get_store)):
    with store.engine.connect() as db:
        _, doc = read(db, str(action_id))
        return {"items": doc["audit"], "next_cursor": None}


@router.post("/dry-run")
def preview(body: Preview, request: Request, store=Depends(get_store)):
    actor = request.state.actor
    order = body.parameters.transaction_id
    data = body.model_dump(mode="json")
    with store.engine.connect() as db:
        prior = replay(db, request, data, None)
        if prior:
            return prior
        binding(db, body)
        last = shipping.eligible(db, str(order))
        check(last["event_id"] == str(body.parameters.rejected_event_id) and
              last["receipt_ref"] == str(body.parameters.receipt_ref), "Order changed")
    plan = shipping.prepare(order, store)
    check(plan["parameters"] == data["parameters"] and plan["target"] == data["target"])

    def persist():
        case = binding(db, body)
        check(shipping.eligible(db, str(order)) == last)
        doc = dict(preview=plan, reviewer=actor, binding=data)
        audit(db, case, doc, actor, "pending")
        db.execute(Plan.__table__.insert().values(id=plan["action_id"], purchase=str(order),
                                                   state="preview", data=canonical(doc)))
        return view(doc, "preview")

    with writer(store) as db:
        return replay(db, request, data, persist)


def decide(aid, body, request, store, approve):
    actor = request.state.actor

    def apply():
        state, doc = read(db, aid)
        target = Preview.model_validate(doc["binding"])
        case = r.get_case(db, target.incident_id)
        check(state in ("preview", "approved") and body.plan_version == doc["preview"]["plan_version"])
        if approve:
            binding(db, target)
            check(state == "preview")
            order = str(target.parameters.transaction_id)
            shipping.eligible(db, order)
            plan = doc["preview"]
            check(not db.scalar(select(Plan.id).where(Plan.purchase == order,
                  Plan.state.in_(["approved", "submitted", "verified"]))), "Order already claimed")
            doc["signed"] = shipping.sign_plan(plan, actor)
            doc["reviewer"] = actor
        state = "approved" if approve else "blocked"
        audit(db, case, doc, actor, state, body.reason)
        db.execute(update(Plan).where(Plan.id == aid).values(state=state, data=canonical(doc)))
        return view(doc, state)

    with writer(store) as db:
        return replay(db, request, body.model_dump(), apply)


@router.post("/{action_id}/approve")
def approve(action_id: UUID, body: Decision, request: Request, store=Depends(get_store)):
    return decide(str(action_id), body, request, store, True)


@router.post("/{action_id}/block")
def block(action_id: UUID, body: Decision, request: Request, store=Depends(get_store)):
    return decide(str(action_id), body, request, store, False)


@router.post("/{action_id}/execute", status_code=202)
def execute(action_id: UUID, body: Version, request: Request, store=Depends(get_store)):
    aid = str(action_id)
    actor = request.state.actor
    data = body.model_dump()
    with writer(store) as db:
        prior = replay(db, request, data, None)
        if prior:
            return prior
        state, doc = read(db, aid)
        target = Preview.model_validate(doc["binding"])
        case = r.get_case(db, target.incident_id)
        if state != "approved" or actor != doc["reviewer"]:
            audit(db, case, doc, actor, "denied", "Approval required")
            db.execute(update(Plan).where(Plan.id == aid).values(data=canonical(doc)))
            denied = True
        else:
            denied = False
            binding(db, target)
            key = str(target.parameters.transaction_id)
            rows, order = shipping.current(db, key)
            signed = doc["signed"]
            check(order["action_id"] == aid and order["state"] == "awaiting_verification"
                  and len(rows) == 5 and rows[-1]["event_id"] == signed["parameters"]["rejected_event_id"]
                  and body.plan_version == signed["plan_version"]
                  and datetime.fromisoformat(signed["expires_at"]) > datetime.now(UTC))
            audit(db, case, doc, actor, "executing")
            db.execute(update(Plan).where(Plan.id == aid, Plan.state == "approved")
                       .values(state="submitted", data=canonical(doc)))
            result = replay(db, request, data, lambda: dict(action_id=aid, state="verifying"))
    if denied:
        raise HTTPException(403, "Approval required")
    try:
        shipping.lab("/execute", signed)
    except HTTPException:
        with writer(store) as db:
            state, doc = read(db, aid)
            if state == "submitted":
                audit(db, r.get_case(db, target.incident_id), doc, actor, "unknown")
                doc["unknown"] = True
                db.execute(update(Plan).where(Plan.id == aid).values(data=canonical(doc)))
    return result


@router.post("/{action_id}/verify")
def verify(action_id: UUID, request: Request, store=Depends(get_store)):
    return reconcile(store, str(action_id), request.state.actor)


def reconcile(store, aid, actor):
    with store.engine.connect() as db:
        _, doc = read(db, aid)
    target = Preview.model_validate(doc["binding"])
    shipping.verify(target.parameters.transaction_id, UUID(aid), actor, store)
    healthy = False
    try:
        sample = shipping.health()
        age = datetime.now(UTC) - datetime.fromisoformat(sample["checked_at"])
        healthy = 0 <= age.total_seconds() <= 60
    except (HTTPException, KeyError, TypeError, ValueError):
        pass
    with writer(store) as db:
        state, doc = read(db, aid)
        case = r.get_case(db, target.incident_id)
        if "verification" not in doc or (healthy and doc["verification"]["service_state"] != "healthy"):
            # An earlier healthy reading is not enough to call the case resolved.
            case["verification"]["service_state"] = "healthy" if healthy else "unknown"
            case["verification"]["transaction_state"] = "recovered"
            case["status"] = "resolved" if case["verification"]["service_state"] == "healthy" else "partially_recovered"
            doc["verification"] = case["verification"]
            audit(db, case, doc, actor, "verified")
            r.emit(db, case, "verification.updated", case["verification"])
            db.execute(update(Plan).where(Plan.id == aid).values(data=canonical(doc)))
        return view(doc, state)


def confirm_restored(store):
    """Note when the shipping service is first healthy after it refused a paid order. The order stays open."""
    waiting = {}
    with store.engine.connect() as db:
        for event in map(json.loads, db.scalars(select(PurchaseEvent.data))):
            if event["event_type"] == "SHIPPING_REJECTED":
                key = case_id(event["transaction_id"])
                case = db.scalar(select(r.cases.c.data).where(r.cases.c.id == key))
                if case and case["verification"] == dict(service_state="unknown", transaction_state="pending"):
                    waiting[key] = datetime.fromisoformat(event["observed_at"])
    if not waiting:
        return
    try:
        checked_at = datetime.fromisoformat(shipping.health()["checked_at"])
    except (HTTPException, KeyError, TypeError, ValueError):
        return
    with writer(store) as db:
        for key, refused_at in waiting.items():
            case = r.get_case(db, key)
            if checked_at - refused_at >= SETTLES and case["verification"]["service_state"] == "unknown":
                case["verification"]["service_state"] = "healthy"
                r.save(db, case, "verification.updated", case["verification"])


def reconcile_pending(store):
    """Poll saved operations after a restart or a lost response. Never dispatch here."""
    with store.engine.connect() as db:
        rows = db.execute(select(Plan.id, Plan.data).where(Plan.state.in_(["submitted", "verified"]))).all()
    for aid, raw in rows:
        doc = json.loads(raw)
        if "binding" not in doc or doc.get("verification", {}).get("service_state") == "healthy":
            continue
        try:
            reconcile(store, aid, "system")
        except HTTPException:
            continue
