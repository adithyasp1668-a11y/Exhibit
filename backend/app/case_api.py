"""Versioned incident intake, snapshots, decisions and event replay."""
import asyncio
from .sessions import authorize
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, UTC
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from . import records as r
from .api.deps import get_store
from .auth import load_reviewers
from .db import IncidentRow, PurchaseEvent
from .purchases import canonical, check, current, writer
from .schemas import Incident

router = APIRouter(prefix="/api/v1")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Alert(Input):
    environment_id: Literal["exibit-lab"]
    title: str = Field(min_length=1, max_length=200)
    service: str = Field(pattern=r"^[a-z][a-z0-9-]{0,62}$")
    severity: Literal["critical", "high", "medium", "low"]
    observed_at: AwareDatetime
    trace_id: str | None = Field(None, pattern=r"^[0-9a-f]{32}$")


class Delivery(BaseModel):
    status: Literal["firing", "resolved"]
    fingerprint: str = Field(min_length=1, max_length=256)
    startsAt: AwareDatetime
    endsAt: AwareDatetime | None = None
    labels: dict[str, str]


class Webhook(BaseModel):
    alerts: list[Delivery] = Field(min_length=1, max_length=100)


def stamp(value):
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def intake(db, alert, original, identity, actor=None, related=None):
    prior = db.execute(select(r.alerts).where(r.alerts.c.identity == identity)).first()
    if prior:
        return dict(alert_id=prior.id, incident_id=prior.incident, duplicate=True)
    when = stamp(alert.observed_at)
    if not related and alert.trace_id:
        delta = timedelta(minutes=2)
        related = db.scalar(select(r.alerts.c.incident).where(
            r.alerts.c.trace == alert.trace_id,
            r.alerts.c.observed.between(stamp(alert.observed_at-delta), stamp(alert.observed_at+delta)))
            .order_by(r.alerts.c.observed.desc()).limit(1))
    if related:
        case = r.get_case(db, related)
    else:
        inc = Incident(id=r.uid(), alert_name=alert.title, service=alert.service,
                       severity=alert.severity, metric="alert", threshold="", observed_value="",
                       summary=alert.title, firing_time=when, submitted_by=actor)
        db.execute(IncidentRow.__table__.insert().values(id=inc.id, created_at=r.now(), data=inc.model_dump_json()))
        case = r.create_case(db, inc, [alert.trace_id] if alert.trace_id else [])
    aid = r.uid()
    db.execute(r.alerts.insert().values(id=aid, incident=case["incident_id"], identity=identity,
                                        data=original, trace=alert.trace_id, observed=when))
    case["alert_ids"].append(aid)
    if case["job_id"]:
        r.invalidate(db, case)
        case["evidence_version"] += 1
        case.update(status="open", job_id=None, finding=None, review=None)
    r.save(db, case, "impact.changed", {"alert_id": aid})
    return dict(alert_id=aid, incident_id=case["incident_id"], duplicate=False)


def replay(db, request, payload, operation):
    actor = request.state.actor
    try:
        key = str(UUID(request.headers.get("idempotency-key", "")))
    except ValueError:
        raise HTTPException(422, "Idempotency-Key must be a UUID")
    digest = hashlib.sha256(canonical([request.url.path, payload]).encode()).hexdigest()
    row = db.execute(select(r.writes).where(r.writes.c.actor == actor, r.writes.c.key == key)).first()
    if row:
        check(row.digest == digest, "Idempotency key already used with different input")
        return row.result
    if operation is None:
        return None
    result = operation()
    db.execute(r.writes.insert().values(actor=actor, key=key, digest=digest, result=result))
    return result


@router.post("/alerts", status_code=202)
def manual(body: Alert, request: Request, store=Depends(get_store)):
    data = body.model_dump(mode="json")
    with writer(store) as db:
        return replay(db, request, data, lambda: intake(db, body, data, r.uid(), request.state.actor))


def authenticate_sender(authorization):
    token = os.getenv("ALERTMANAGER_TOKEN", "")
    check(len(token) >= 32 and token not in load_reviewers() and token not in
          (os.getenv("EVENT_TOKEN"), os.getenv("LAB_READ_TOKEN"), os.getenv("LAB_EXEC_TOKEN")),
          "Alertmanager identity unavailable", 503)
    check(hmac.compare_digest(authorization.encode(), ("Bearer " + token).encode()), "Invalid sender", 401)


@router.post("/alerts/webhook", status_code=202)
async def webhook(body: Webhook, request: Request, authorization: str = Header(""), store=Depends(get_store)):
    authenticate_sender(authorization)
    originals = (await request.json())["alerts"]
    items = []
    with writer(store) as db:
        for delivery, original in zip(body.alerts, originals):
            labels = delivery.labels
            try:
                alert = Alert(environment_id=labels["environment_id"], service=labels["service"],
                              title=labels["alertname"], observed_at=delivery.startsAt,
                              severity={"warning": "medium", "info": "low"}.get(labels.get("severity"),
                                      labels.get("severity", "high")), trace_id=labels.get("trace_id"))
            except (KeyError, ValueError):
                raise HTTPException(422, "Invalid alert labels")
            group = [alert.environment_id, delivery.fingerprint, stamp(alert.observed_at)]
            other = "resolved" if delivery.status == "firing" else "firing"
            related = db.scalar(select(r.alerts.c.incident).where(r.alerts.c.identity == canonical(group+[other])))
            items.append(intake(db, alert, original, canonical(group+[delivery.status]), related=related))
    return {"items": items, "created": [item["incident_id"] for item in items if not item["duplicate"]]}


def page(items, limit=25, cursor=0):
    end = cursor + limit
    return dict(items=items[cursor:end], next_cursor=str(end) if end < len(items) else None)


def orders(db):
    for key in db.scalars(select(PurchaseEvent.purchase).distinct()):
        rows, view = current(db, key)
        eligible = view["state"] == "rejected" and len(rows) == 5
        reason = view["state"]
        if view["revision"] < len(rows) and reason != "manual_review":
            reason = "sequence_gap"
            view["state"] = "paid" if view["payment_count"] else "started"
        elif reason in ("pending", "declined", "rejected", "awaiting_verification"):
            view["state"] = {"pending": "started", "declined": "unpaid", "rejected": "incomplete",
                             "awaiting_verification": "shipping_pending"}[reason]
        elif reason == "incomplete":
            view["state"] = "paid" if rows[-1]["event_type"] == "PAYMENT_SUCCEEDED" else "shipping_pending"
        yield dict(**view, events=rows, updated_at=rows[-1]["observed_at"],
                   receipt_ref=rows[-1]["receipt_ref"], tracking_ref=rows[-1]["tracking_ref"],
                   eligible=eligible, eligibility_reason="rejected_before_dispatch" if eligible else reason)


def linked(case, purchases):
    return [p for p in purchases if p["incident_id"] == case["incident_id"] or p["trace_id"] in case["trace_ids"]]


def exposure(purchases):
    if not purchases:
        return []
    exposed = [p for p in purchases if p["exposure_minor"]]
    return [dict(currency="USD", amount_minor=sum(p["exposure_minor"] for p in exposed),
                 incomplete_count=len(exposed), uncertain_count=sum(p["state"] == "manual_review" for p in exposed),
                 eligible_count=sum(p["eligible"] for p in exposed))]


def project(case, purchases):
    matches = linked(case, purchases)
    if matches:
        case["exposure"] = exposure(matches)
        if all(p["state"] == "recovered" for p in matches):
            case["verification"]["transaction_state"] = "recovered"
        elif any(p["state"] == "manual_review" for p in matches):
            case["verification"]["transaction_state"] = "manual_review"
    return case


@router.get("/transactions")
def transactions(incident_id: str | None = None, state: str | None = None,
                 limit: int = Query(25, ge=1, le=100), cursor: int = Query(0, ge=0), store=Depends(get_store)):
    with store.engine.connect() as db:
        traces = r.get_case(db, incident_id)["trace_ids"] if incident_id else []
        items = [p for p in orders(db) if (not incident_id or p["incident_id"] == incident_id or p["trace_id"] in traces)
                 and (not state or p["state"] == state)]
    return page(sorted(items, key=lambda p: (p["updated_at"], p["transaction_id"]), reverse=True), limit, cursor)


@router.get("/transactions/{transaction_id}")
def transaction(transaction_id: UUID, store=Depends(get_store)):
    with store.engine.connect() as db:
        for item in orders(db):
            if item["transaction_id"] == str(transaction_id):
                return item
    raise HTTPException(404, "Unknown order")


@router.get("/incidents")
def incidents(environment_id: str | None = None, service: str | None = None, status: str | None = None,
              q: str = "", limit: int = Query(25, ge=1, le=100), cursor: int = Query(0, ge=0), store=Depends(get_store)):
    with store.engine.connect() as db:
        purchases = list(orders(db))
        filters = dict(environment_id=environment_id, service=service, status=status)
        items = [project(case, purchases) for case in db.scalars(select(r.cases.c.data))
                 if all(not value or case[key] == value for key, value in filters.items())
                 and q.lower() in " ".join([case["title"], case["service"], case["incident_id"]]).lower()]
    return page(sorted(items, key=lambda c: (c["opened_at"], c["incident_id"]), reverse=True), limit, cursor)


@router.get("/incidents/{incident_id}")
def incident(incident_id: str, store=Depends(get_store)):
    with store.engine.connect() as db:
        return project(r.get_case(db, incident_id), orders(db))


@router.get("/incidents/{incident_id}/events", response_class=StreamingResponse)
def stream(incident_id: str, request: Request, last_event_id: int = Header(0, ge=0), store=Depends(get_store)):
    with store.engine.connect() as db:
        r.get_case(db, incident_id)

    async def feed():
        cursor = last_event_id
        idle = 0
        while not await request.is_disconnected():
            try:
                authorize(request)
            except HTTPException:
                return
            exists = True
            with store.engine.connect() as db:
                rows = db.execute(select(r.events).where(r.events.c.incident == incident_id,
                    r.events.c.seq > cursor).order_by(r.events.c.seq).limit(100)).all()
                if not rows and cursor:
                    exists = db.scalar(select(r.events.c.seq).where(r.events.c.incident == incident_id,
                                                                  r.events.c.seq == cursor))
            if not exists:
                yield "event: reset\ndata: {}\n\n"
                return
            for row in rows:
                if row.seq != cursor + 1:
                    yield "event: reset\ndata: {}\n\n"
                    return
                cursor = row.seq
                yield f"id: {cursor}\nevent: {row.name}\ndata: {canonical(row.data)}\n\n"
            idle = 0 if rows else idle + 1
            if idle == 30:
                yield ": heartbeat\n\n"
                idle = 0
            await asyncio.sleep(0.5)
    return StreamingResponse(feed(), media_type="text/event-stream",
                             # no-transform: otherwise the website compresses the stream and holds every event.
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
