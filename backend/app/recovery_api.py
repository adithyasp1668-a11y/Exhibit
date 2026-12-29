"""Recovery figures for the website: statistics, exposure, and per incident two timestamps and a timeline.

A service can be healthy again while a paid order is still unshipped, so the two recoveries are never merged:
- Service restored: a check or a reviewer found the service healthy, or its alerts ended.
- Business recovered: customers got what they paid for. With orders, every affected one is verified.
  Without orders, requests to the storefront stopped failing.
The time between them is the recovery gap: how long customers waited although the service was healthy.

Everything is read from records that already exist. Nothing here is estimated.
"""
from collections import defaultdict
from datetime import datetime
import json
from typing import List, Literal, NamedTuple, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from . import records as r
from .api.deps import get_store
from .case_api import exposure, linked, orders, page, stamp
from .db import AuditRow, IncidentRow, ShippingPlan as Plan
from .impact import STOREFRONT
from .schemas import Incident
from .tools.window import parse_time

router = APIRouter(prefix="/api/v1/recovery", tags=["recovery"])

ServiceSource = Literal["shipping_check", "alerts_ended", "recovery_check", "recovery_watch", "reviewer"]
# not_affected: nothing failed for customers. unknown: nothing shows whether they were affected.
BusinessState = Literal["open", "manual_review", "recovered", "not_affected", "unknown"]


class Exposure(BaseModel):
    """Paid orders without a verified shipment. Not a realized loss."""

    currency: str
    amount_minor: int
    incomplete_count: int
    uncertain_count: int
    eligible_count: int
    recovered_minor: int


class OpenOrder(BaseModel):
    transaction_id: str
    since: str  # when it was paid, or when it started if no payment was recorded


class IncidentRecovery(BaseModel):
    incident_id: str
    title: str
    service: str
    severity: str
    status: str
    opened_at: Optional[str]
    service_restored_at: Optional[str]  # None: nothing has shown yet that the service is healthy
    service_restored_source: Optional[ServiceSource]
    service_restored_after_s: Optional[int]
    business_state: BusinessState
    business_recovered_at: Optional[str]
    business_recovered_after_s: Optional[int]
    # From the healthy service to the last recovered customer, and 0 if customers were first. None: not known.
    recovery_gap_s: Optional[int]
    recovery_gap_running: bool  # customers still wait, so recovery_gap_s is only the time so far
    orders_open: int
    oldest_open_order: Optional[OpenOrder]
    exposure: List[Exposure]


class TimelineItem(BaseModel):
    occurred_at: str
    kind: Literal["incident", "alert", "order", "investigation", "review", "action", "service_restored", "business_recovered"]
    text: str
    actor_id: Optional[str] = None  # None: no person took this step
    reason: Optional[str] = None
    transaction_id: Optional[str] = None
    action_id: Optional[str] = None
    source: Literal["system", "gemini", "openai"] = "system"


class IncidentRecoveryDetail(IncidentRecovery):
    timeline: List[TimelineItem]  # oldest first


class Statistics(BaseModel):
    incidents: int
    services_restored: int
    businesses_recovered: int
    waiting_for_business: int  # the service is healthy, but customers still wait
    average_service_restoration_s: Optional[int]
    average_business_recovery_s: Optional[int]
    recovery_gaps: int  # finished ones, which the average is made of
    average_recovery_gap_s: Optional[int]
    longest_running_gap_s: Optional[int]
    orders_affected: int
    orders_recovered: int
    orders_open: int
    orders_uncertain: int  # part of orders_open
    fixes_run: int
    fixes_worked: int
    fixes_failed: int
    fixes_unconfirmed: int


class RecoveryOverview(BaseModel):
    generated_at: str
    statistics: Statistics
    exposure: List[Exposure]
    items: List[IncidentRecovery]
    next_cursor: Optional[str]


class Restored(NamedTuple):
    at: Optional[str] = None
    source: Optional[ServiceSource] = None


def utc(value):
    when = parse_time(value) if value else None
    return stamp(when) if when else None


def _after(start, end):
    if not start or not end:
        return None
    seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    return round(seconds) if seconds >= 0 else None


def _gap(restored, business, recovered, seen):
    """The recovery gap in seconds, and whether it still grows. `seen` is when customers were last known to wait."""
    if not restored:
        return None, False
    if business == "recovered" and recovered:
        return _after(restored, max(restored, recovered)), False
    waited = _after(restored, seen) if business in ("open", "manual_review") else None
    return waited, waited is not None


def _waiting(purchases):
    return [p for p in purchases if p["exposure_minor"] or p["state"] == "manual_review"]


def _oldest(waiting):
    def since(purchase):
        paid = (e for e in purchase["events"] if e["event_type"] == "PAYMENT_SUCCEEDED")
        return utc(next(paid, purchase["events"][0])["observed_at"])

    return min((dict(transaction_id=p["transaction_id"], since=since(p)) for p in waiting), key=lambda o: o["since"], default=None)


def _money(purchases):
    recovered = sum(p["amount_minor"] for p in purchases if p["state"] == "recovered")
    return [dict(row, recovered_minor=recovered) for row in exposure(purchases)]


def _row(incident_id, title, service, severity, status, opened, restored, business, recovered, seen, purchases=()):
    opened, recovered = utc(opened), utc(recovered)
    gap, running = _gap(restored.at, business, recovered, utc(seen))
    waiting = _waiting(purchases)
    return dict(incident_id=incident_id, title=title, service=service, severity=severity, status=status, opened_at=opened,
                service_restored_at=restored.at, service_restored_source=restored.source,
                service_restored_after_s=_after(opened, restored.at), business_state=business, business_recovered_at=recovered,
                business_recovered_after_s=_after(opened, recovered), recovery_gap_s=gap, recovery_gap_running=running,
                orders_open=len(waiting), oldest_open_order=_oldest(waiting), exposure=_money(purchases))


# -- incidents of the versioned API, which can have customer orders --------------------------


def _alerts_ended(rows):
    """When the last alert ended, or None while one is still firing."""
    ends = {}
    for data in rows:
        if "fingerprint" not in data:
            continue  # reported by a person, so nothing says when it ended
        key = data["fingerprint"], data["startsAt"]
        ends[key] = utc(data.get("endsAt")) if data["status"] == "resolved" else ends.get(key)
    return max(ends.values()) if ends and all(ends.values()) else None


def _case_restored(checks, alerts):
    for data in checks:
        if data["payload"]["service_state"] == "healthy":
            return Restored(utc(data["occurred_at"]), "shipping_check")
    ended = _alerts_ended(alerts)
    return Restored(ended, "alerts_ended") if ended else Restored()


def _orders_state(purchases):
    states = {p["state"] for p in purchases}
    if "manual_review" in states:
        return "manual_review", None
    if any(p["exposure_minor"] for p in purchases):
        return "open", None
    if "recovered" in states:
        return "recovered", max(p["updated_at"] for p in purchases if p["state"] == "recovered")
    return ("not_affected" if purchases else "unknown"), None


def _cases(db, purchases, now):
    checks, alerts = defaultdict(list), defaultdict(list)
    for key, data in db.execute(select(r.events.c.incident, r.events.c.data)
                                .where(r.events.c.name == "verification.updated").order_by(r.events.c.seq)):
        checks[key].append(data)
    for key, data in db.execute(select(r.alerts.c.incident, r.alerts.c.data)):
        alerts[key].append(data)
    for key, case in db.execute(select(r.cases.c.id, r.cases.c.data)):
        mine = linked(case, purchases)
        business, recovered = _orders_state(mine)
        yield _row(key, case["title"], case["service"], case["severity"], case["status"], case["opened_at"],
                   _case_restored(checks[key], alerts[key]), business, recovered, now, mine)


# -- incidents with a proposed command, where the impact is failed requests ---------------------


def _commands(trail):
    """When the service was restored, and what became of each command that ran: worked, failed or unconfirmed.

    Read from the audit trail, because it outlives the action on the case, which a rerun replaces.
    """
    restored, results = Restored(), []
    for event, payload, at in trail:
        if event == "action_approved" or (event == "step_settled" and payload["result"] == "ran") or event == "code_fix_opened":
            restored = Restored()
            results.append("unconfirmed")
            continue
        if event == "recovery_checked":
            seen = payload["observation"]
            healthy, found = seen["below_limit"], Restored(utc(seen["checked_at"]), "recovery_check")
        elif event == "recovery_watched" and payload["watch"]["status"] != "unknown":
            seen = payload["watch"]
            healthy, found = seen["status"] == "recovered", Restored(utc(seen["healthy_since"]), "recovery_watch")
        elif event == "step_settled" and payload["result"] in ("recovered", "not_recovered"):
            healthy, found = payload["result"] == "recovered", Restored(utc(at), "reviewer")
        elif event == "code_fix_settled":  # a person repeated what the customer did after the deployment
            healthy, found = payload["working"], Restored(utc(at), "reviewer")
        else:
            continue
        restored = found if healthy else Restored()
        if results and not payload.get("health_only"):
            results[-1] = "worked" if healthy else "failed"
    return restored, results


def _requests_state(incident):
    store = next((s for s in incident.impact.services if s.service == STOREFRONT), None) if incident.impact else None
    if not store or store.status == "no_data":
        return "unknown", None
    if store.status == "recovered":
        return "recovered", store.failing_until
    return ("open" if store.status == "failing" else "not_affected"), None


def _incidents(db):
    """Yields each row with the results of its commands."""
    trails = defaultdict(list)
    events = ("action_approved", "recovery_checked", "recovery_watched", "step_settled", "code_fix_opened", "code_fix_settled")
    for row in db.execute(select(AuditRow.incident_id, AuditRow.event_type, AuditRow.payload, AuditRow.created_at)
                          .where(AuditRow.event_type.in_(events)).order_by(AuditRow.id)):
        trails[row.incident_id].append((row.event_type, json.loads(row.payload), row.created_at))
    for raw in db.scalars(select(IncidentRow.data).where(IncidentRow.id.not_in(select(r.cases.c.id)))):
        inc = Incident.model_validate_json(raw)
        restored, results = _commands(trails[inc.id])
        # Failed requests are only measured now and then. Nothing says that customers still wait after the last time.
        yield _row(inc.id, inc.alert_name, inc.service, inc.severity, inc.status, inc.firing_time,
                   restored, *_requests_state(inc), inc.impact and inc.impact.measured_at), results


# -- both together ----------------------------------------------------------------------------


def _average(values):
    known = [value for value in values if value is not None]
    return round(sum(known) / len(known)) if known else None


def _read(db, now):
    purchases = list(orders(db))
    items, results = list(_cases(db, purchases, now)), []
    for row, outcome in _incidents(db):
        items.append(row)
        results += outcome
    results += ["worked" if state == "verified" else "unconfirmed" for state in
                db.scalars(select(Plan.state).where(Plan.state.in_(["submitted", "verified"])))]
    return purchases, items, results


def _statistics(purchases, items, results):
    waiting = _waiting(purchases)
    gaps = [i["recovery_gap_s"] for i in items if i["recovery_gap_s"] is not None and not i["recovery_gap_running"]]
    recovered = sum(p["state"] == "recovered" for p in purchases)
    return dict(
        incidents=len(items),
        services_restored=sum(bool(i["service_restored_at"]) for i in items),
        businesses_recovered=sum(i["business_state"] == "recovered" for i in items),
        waiting_for_business=sum(bool(i["service_restored_at"]) and i["business_state"] in ("open", "manual_review") for i in items),
        average_service_restoration_s=_average(i["service_restored_after_s"] for i in items),
        average_business_recovery_s=_average(i["business_recovered_after_s"] for i in items),
        recovery_gaps=len(gaps), average_recovery_gap_s=_average(gaps),
        longest_running_gap_s=max((i["recovery_gap_s"] for i in items if i["recovery_gap_running"]), default=None),
        orders_affected=len(waiting) + recovered, orders_recovered=recovered, orders_open=len(waiting),
        orders_uncertain=sum(p["state"] == "manual_review" for p in waiting),
        fixes_run=len(results), fixes_worked=results.count("worked"), fixes_failed=results.count("failed"),
        fixes_unconfirmed=results.count("unconfirmed"))


@router.get("")
def overview(limit: int = Query(25, ge=1, le=100), cursor: int = Query(0, ge=0), store=Depends(get_store)) -> RecoveryOverview:
    """Statistics and exposure over everything, and one row per incident, newest first."""
    now = r.now()
    with store.engine.connect() as db:
        purchases, items, results = _read(db, now)
    items.sort(key=lambda i: (i["opened_at"] or "", i["incident_id"]), reverse=True)
    return RecoveryOverview(generated_at=now, statistics=_statistics(purchases, items, results),
                            exposure=_money(purchases), **page(items, limit, cursor))


_ORDER = {
    "CHECKOUT_STARTED": "Checkout started", "CART_VALIDATED": "Cart checked", "PAYMENT_FAILED": "Payment declined",
    "PAYMENT_SUCCEEDED": "Payment taken", "SHIPPING_STARTED": "Shipment requested",
    "SHIPPING_REJECTED": "Shipment refused before it was sent", "SHIPPING_OUTCOME_UNKNOWN": "Nobody knows whether the shipment was sent",
    "SHIPPING_SUCCEEDED": "Shipment sent", "ORDER_CONFIRMED": "Order confirmed",
}
_ACTION = {
    "pending": "Shipping retry prepared", "approved": "Shipping retry approved", "blocked": "Shipping retry blocked",
    "denied": "Shipping retry refused", "executing": "Shipping retry sent", "unknown": "No clear answer about the shipping retry",
    "verified": "Shipping retry verified", "invalidated": "Shipping retry withdrawn", "expired": "Shipping retry expired",
    "failed": "Shipping retry was never sent",
}
_JOB = {"job.started": "Investigation started", "finding.ready": "Investigation finished", "job.failed": "Investigation failed"}
_REVIEW = {"confirm": "Cause confirmed", "correct": "Cause corrected", "reject": "Cause rejected"}


def _case_timeline(db, key, purchases):
    case = r.get_case(db, key)
    yield dict(at=case["opened_at"], kind="incident", text=f"Incident opened: {case['title']}")
    for data in db.scalars(select(r.alerts.c.data).where(r.alerts.c.incident == key)):
        if "fingerprint" not in data:
            yield dict(at=data["observed_at"], kind="alert", text=f"Reported by hand: {data['title']}")
        elif data["status"] == "firing":
            yield dict(at=data["startsAt"], kind="alert", text=f"Alert started: {data['labels'].get('alertname')}")
        else:
            yield dict(at=data.get("endsAt"), kind="alert", text=f"Alert ended: {data['labels'].get('alertname')}")
    for order in linked(case, purchases):
        for step in order["events"]:
            again = " again" if step["retry_of"] and step["event_type"] == "SHIPPING_STARTED" else ""
            yield dict(at=step["observed_at"], kind="order", text=_ORDER[step["event_type"]] + again,
                       transaction_id=order["transaction_id"])
    for name, data in db.execute(select(r.events.c.name, r.events.c.data).where(
            r.events.c.incident == key, r.events.c.name.in_(_JOB)).order_by(r.events.c.seq)):
        yield dict(at=data["occurred_at"], kind="investigation", text=_JOB[name])
    for review in db.scalars(select(r.reviews.c.data).where(r.reviews.c.incident == key)):
        yield dict(at=review["created_at"], kind="review", text=_REVIEW[review["decision"]],
                   actor_id=review["actor_id"], reason=review["reason"])
    for raw in db.scalars(select(Plan.data)):
        doc = json.loads(raw)
        if doc.get("binding", {}).get("incident_id") != key:
            continue
        for entry in doc["audit"]:
            yield dict(at=entry["occurred_at"], kind="action", text=_ACTION[entry["state"]], reason=entry["reason"] or None,
                       actor_id=None if entry["actor_id"] == "system" else entry["actor_id"],
                       action_id=entry["action_id"], transaction_id=doc["binding"]["parameters"]["transaction_id"])


def _incident_timeline(db, key):
    incident = Incident.model_validate_json(db.scalar(select(IncidentRow.data).where(IncidentRow.id == key)))
    for index, entry in enumerate(incident.timeline):
        yield dict(at=entry.time, kind="incident" if index else "alert", text=entry.text, source=entry.source)


@router.get("/{incident_id}")
def detail(incident_id: str, store=Depends(get_store)) -> IncidentRecoveryDetail:
    """One incident's row, with everything that happened to it in order."""
    with store.engine.connect() as db:
        purchases, items, _ = _read(db, r.now())
        row = next((i for i in items if i["incident_id"] == incident_id), None)
        if not row:
            raise HTTPException(404, "Unknown incident")
        versioned = db.scalar(select(r.cases.c.id).where(r.cases.c.id == incident_id))
        found = list(_case_timeline(db, incident_id, purchases) if versioned else _incident_timeline(db, incident_id))
    measured = "shippingservice" if row["service_restored_source"] == "shipping_check" else row["service"]
    found.append(dict(at=row["service_restored_at"], kind="service_restored", text=f"{measured} is healthy again"))
    found.append(dict(at=row["business_recovered_at"], kind="business_recovered", text="Customers have what they paid for"
                      if row["exposure"] else "Customers' requests stopped failing"))
    # An event without a usable time cannot be placed, so it is left out. Milestones that were not reached have none.
    timeline = [dict(entry, occurred_at=utc(entry["at"])) for entry in found if utc(entry["at"])]
    return IncidentRecoveryDetail(**row, timeline=sorted(timeline, key=lambda entry: entry["occurred_at"]))
