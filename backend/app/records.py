"""Durable v1 records. Register before opening the SQLite engine."""
from sqlalchemy import Column, ForeignKey, Integer, JSON, String, Table, UniqueConstraint, select, update
from fastapi import HTTPException
from datetime import datetime, UTC
import json
from uuid import uuid4

from .db import AuditRow, Base

metadata = Base.metadata
cases = Table("case_versions", metadata,
    Column("id", ForeignKey("incidents.id"), primary_key=True),
    Column("data", JSON, nullable=False))
alerts = Table("alert_receipts", metadata,
    Column("id", String, primary_key=True),
    Column("incident", ForeignKey("incidents.id"), index=True),
    Column("identity", String, unique=True),
    Column("trace", String, index=True),
    Column("observed", String, index=True),
    Column("data", JSON, nullable=False))
events = Table("case_events", metadata,
    Column("incident", ForeignKey("incidents.id"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("name", String), Column("data", JSON))
jobs = Table("case_jobs", metadata,
    Column("id", String, primary_key=True),
    Column("incident", ForeignKey("incidents.id")),
    Column("version", Integer), Column("state", String),
    Column("data", JSON), UniqueConstraint("incident", "version"))
evidence = Table("case_evidence", metadata,
    Column("id", String, primary_key=True),
    Column("job", ForeignKey("case_jobs.id"), index=True),
    Column("trace", String, index=True), Column("data", JSON))
reviews = Table("case_reviews", metadata,
    Column("id", String, primary_key=True),
    Column("incident", ForeignKey("incidents.id"), index=True), Column("data", JSON))
writes = Table("request_receipts", metadata,
    Column("actor", String, primary_key=True), Column("key", String, primary_key=True),
    Column("digest", String), Column("result", JSON))


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def uid():
    return str(uuid4())


def get_case(db, key):
    case = db.scalar(select(cases.c.data).where(cases.c.id == key))
    if not case:
        raise HTTPException(404, "Unknown incident")
    return case


def create_case(db, incident, traces):
    case = dict(incident_id=incident.id, environment_id="exibit-lab", service=incident.service,
                severity=incident.severity, title=incident.alert_name, status="open",
                opened_at=incident.firing_time, case_version=1, evidence_version=1,
                alert_ids=[], trace_ids=traces, job_id=None, finding=None, review=None,
                exposure=[], verification=dict(service_state="unknown", transaction_state="pending"))
    db.execute(cases.insert().values(id=incident.id, data=case))
    return case


def emit(db, case, name, payload):
    key = case["incident_id"]
    seq = db.scalar(select(events.c.seq).where(events.c.incident == key)
                    .order_by(events.c.seq.desc()).limit(1)) or 0
    data = dict(incident_id=key, case_version=case["case_version"], occurred_at=now(), payload=payload)
    db.execute(events.insert().values(incident=key, seq=seq+1, name=name, data=data))


def trail(db, incident_id, event, payload, at=None):
    """Add one row to the audit trail, in the same transaction as what it describes."""
    db.execute(AuditRow.__table__.insert().values(incident_id=incident_id, event_type=event, payload=json.dumps(payload),
                                                  created_at=at or now()))


def save(db, case, name, payload):
    case["case_version"] += 1
    db.execute(update(cases).where(cases.c.id == case["incident_id"]).values(data=case))
    emit(db, case, name, payload)


def backfill(store):
    """Upgrade checkout cases written before the versioned API was installed."""
    from .db import IncidentRow, PurchaseEvent
    from .purchases import writer, case_id
    from .schemas import Incident

    with writer(store) as db:
        missing = select(IncidentRow.id, IncidentRow.data).where(
            IncidentRow.id.not_in(select(cases.c.id)))
        prior = dict(db.execute(missing).all())
        if not prior:
            return
        for key, raw in db.execute(select(PurchaseEvent.purchase, PurchaseEvent.data)
                                   .where(PurchaseEvent.seq == 5)):
            ident = case_id(key)
            if ident in prior:
                row = json.loads(raw)
                case = create_case(db, Incident.model_validate_json(prior[ident]), [row["trace_id"]])
                emit(db, case, "impact.changed", {"transaction_id": key})


def backfill_trail(store):
    """Copy the decisions that older versions kept only inside a plan or a review, with their own times."""
    from .db import ShippingPlan
    from .purchases import writer

    with writer(store) as db:
        known = {json.loads(raw).get("action_id") or json.loads(raw).get("review_id") for raw in db.scalars(
            select(AuditRow.payload).where(AuditRow.event_type.like("retry_%") | (AuditRow.event_type == "cause_reviewed")))}
        for review in db.execute(select(reviews)).all():
            if review.id not in known:
                trail(db, review.incident, "cause_reviewed", review.data, review.data["created_at"])
        for aid, raw in db.execute(select(ShippingPlan.id, ShippingPlan.data)).all():
            doc = json.loads(raw)
            for entry in doc.get("audit", []) if aid not in known else []:
                about = dict(entry, transaction_id=doc["binding"]["parameters"]["transaction_id"])
                trail(db, doc["binding"]["incident_id"], "retry_" + entry["state"], about, entry["occurred_at"])


def invalidate(db, case):
    """Invalidate only unexecuted case plans. Submitted work still needs reconciliation."""
    from .db import ShippingPlan

    plans = select(ShippingPlan.id, ShippingPlan.data).where(ShippingPlan.state.in_(["preview", "approved"]))
    for aid, raw in db.execute(plans).all():
        doc = json.loads(raw)
        if doc.get("binding", {}).get("incident_id") != case["incident_id"]:
            continue
        entry = dict(actor_id="system", occurred_at=now(), action_id=aid, target=doc["preview"]["target"],
                     state="invalidated", reason="Case evidence or review changed")
        doc["audit"].append(entry)
        trail(db, case["incident_id"], "retry_invalidated",
              dict(entry, transaction_id=doc["binding"]["parameters"]["transaction_id"]), entry["occurred_at"])
        db.execute(update(ShippingPlan).where(ShippingPlan.id == aid)
                   .values(state="invalidated", data=json.dumps(doc)))
        emit(db, case, "action.changed", {"action_id": aid, "state": "invalidated"})
