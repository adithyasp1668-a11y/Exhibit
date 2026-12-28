"""Frozen investigation jobs and retained Member 3 evidence."""
import asyncio
import json
import os
import sys
from datetime import datetime, UTC, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select, update

from . import records as r
from .api.deps import get_store
from .gemini_client import provider_models, selected_provider
from .case_api import Input, orders, replay, stamp
from .db import PurchaseEvent
from .purchases import ROOT, case_id, check, current, writer

router = APIRouter(prefix="/api/v1")
# Give a refused order's metrics, logs and traces time to arrive. Start well before it leaves the five-minute window.
SETTLE, TOO_LATE = timedelta(seconds=15), timedelta(minutes=4)
if str(ROOT / "member3") not in sys.path:
    sys.path.append(str(ROOT / "member3"))


class Version(Input):
    evidence_version: int = Field(ge=1, strict=True)


class Correction(Input):
    service: str = Field(pattern=r"^[a-z][a-z0-9-]{0,62}$")
    fault_type: str = Field(min_length=1, max_length=100)
    evidence_ids: list[str] = Field(min_length=1, max_length=100)


class Decision(Version):
    decision: Literal["confirm", "correct", "reject"]
    reason: str = Field(min_length=1, max_length=500)
    correction: Correction | None = None


class Challenge(Version):
    omitted_source: str | None = None
    omitted_evidence_id: str | None = None


def finish(db, job, finding, spans):
    key = job["job_id"]
    state = "completed" if finding else "failed"
    result = db.execute(update(r.jobs).where(r.jobs.c.id == key, r.jobs.c.state == "running")
                        .values(state=state, data=dict(job=job, spans=spans, finding=finding)))
    case = r.get_case(db, job["incident_id"])
    if result.rowcount and case["job_id"] == key:
        case.update(finding=finding, status="awaiting_review" if finding else "open")
        if not finding:
            case["evidence_version"] += 1
            case["job_id"] = None
        r.save(db, case, "finding.ready" if finding else "job.failed", {"job_id": key})


def recover(store):
    with writer(store) as db:
        for data in db.scalars(select(r.jobs.c.data).where(r.jobs.c.state == "running")).all():
            finish(db, data["job"], None, [])


async def investigate(store, job, service, traces, journal):
    from intelligence.handoff import investigate as run
    from intelligence.models import Evidence, InvestigationInput
    from intelligence.sources import Lab

    rows = []

    async def persist(draft):
        row = Evidence(evidence_id=r.uid(), **draft)
        with writer(store) as db:
            case = r.get_case(db, job["incident_id"])
            check(case["job_id"] == job["job_id"], "Superseded job")
            db.execute(r.evidence.insert().values(id=row.evidence_id, job=job["job_id"],
                       trace=row.trace_id, data=row.model_dump(mode="json")))
            r.emit(db, case, "evidence.added", {"evidence_id": row.evidence_id})
        rows.append(row)
        return row

    async def progress(event):
        with writer(store) as db:
            case = r.get_case(db, job["incident_id"])
            if case["job_id"] == job["job_id"]:
                r.emit(db, case, "tool.finished", dict(event, job_id=job["job_id"]))

    for row in journal:
        if row["event_type"] not in ("SHIPPING_REJECTED", "SHIPPING_SUCCEEDED"):
            continue
        when = stamp(datetime.fromisoformat(row["observed_at"]))
        if job["window_start"] <= when < job["window_end"]:
            await persist(dict(incident_id=job["incident_id"], evidence_version=job["evidence_version"],
                window_start=job["window_start"], window_end=job["window_end"], source="journal",
                service="shippingservice", namespace="boutique", query="rejected_before_dispatch",
                observed_at=when, received_at=r.now(), status="ok", unit="bool",
                value=int(row["event_type"] == "SHIPPING_REJECTED"), excerpt=row["event_type"],
                source_ref=row["event_id"], trace_id=row["trace_id"], span_id=None))

    lab = Lab(InvestigationInput.model_validate(job), persist, progress, [service], traces)
    await asyncio.gather(*(lab.read(service, query) for query in ("errors", "ready", "log_error", "rpc_error")))
    job["evidence_ids"] = [row.evidence_id for row in rows]
    finding = await run(job, rows, progress, alerts=[service])
    return finding.model_dump(mode="json"), lab.spans


def failing_traces(job, service):
    from .order_dna import traces
    if not os.getenv("JAEGER_URL"):
        return []
    matched = set()
    for trace in traces():
        for span in trace.get("spans", []):
            process = trace.get("processes", {}).get(span.get("processID"), {})
            if process.get("serviceName") != service:
                continue
            tags = {tag["key"]: tag["value"] for tag in process.get("tags", []) + span.get("tags", [])}
            environment = tags.get("environment_id") or tags.get("deployment.environment.name")
            if environment != job["environment_id"]:
                continue
            if not (tags.get("error") is True or tags.get("otel.status_code") == "ERROR"):
                continue
            when = stamp(datetime.fromtimestamp(span["startTime"]/1e6, UTC))
            if job["window_start"] <= when < job["window_end"]:
                matched.add(trace["traceID"])
    return sorted(matched)


def worker(store, job, service, traces):
    try:
        matched = traces or failing_traces(job, service)
        with writer(store) as db:
            case = r.get_case(db, job["incident_id"])
            check(case["job_id"] == job["job_id"])
            purchases = [order for order in orders(db) if order["trace_id"] in matched]
            if not traces and purchases:
                traces = sorted({order["trace_id"] for order in purchases})
                case["trace_ids"] = traces
                r.save(db, case, "impact.changed", {"trace_ids": traces})
            journal = [row for order in purchases for row in order["events"] if row["trace_id"] in traces]
        finding, spans = asyncio.run(investigate(store, job, service, traces, journal))
    except Exception as exc:
        import logging
        logging.getLogger(__name__).error("Job %s failed (%s)", job["job_id"], type(exc).__name__)
        finding, spans = None, []
    with writer(store) as db:
        finish(db, job, finding, spans)


def begin(db, case):
    """Claim the one investigation of this evidence version. The caller runs it."""
    end = datetime.now(UTC)
    job = dict(job_id=r.uid(), incident_id=case["incident_id"], environment_id=case["environment_id"],
               alert_ids=case["alert_ids"], evidence_version=case["evidence_version"], evidence_ids=[],
               window_start=stamp(end-timedelta(minutes=5)), window_end=stamp(end),
               deadline_at=stamp(end+timedelta(seconds=45)), max_calls=1,
               model_id=provider_models()[selected_provider()][0])
    db.execute(r.jobs.insert().values(id=job["job_id"], incident=case["incident_id"],
               version=case["evidence_version"], state="running", data={"job": job}))
    case.update(job_id=job["job_id"], status="investigating")
    r.save(db, case, "job.started", {"job_id": job["job_id"]})
    return job


def claim_refused(db, order):
    """The job for one refused order, or None when a person or an earlier try got there first."""
    rows, view = current(db, order)
    if view["state"] != "rejected":
        return None
    case = r.get_case(db, case_id(order))
    age = datetime.now(UTC) - datetime.fromisoformat(rows[-1]["observed_at"])
    # A failed try raises the evidence version, so an order is only ever tried once by itself.
    if case["job_id"] or case["evidence_version"] != 1 or not SETTLE <= age <= TOO_LATE:
        return None
    return begin(db, case), case


def start_refused(store):
    """Investigate newly refused orders without a click, one at a time. Nothing is reviewed or sent."""
    with store.engine.connect() as db:
        refused = [row["transaction_id"] for row in map(json.loads, db.scalars(select(PurchaseEvent.data)))
                   if row["event_type"] == "SHIPPING_REJECTED"
                   and datetime.now(UTC) - datetime.fromisoformat(row["observed_at"]) <= TOO_LATE]
    for order in refused:
        with writer(store) as db:
            claimed = claim_refused(db, order)
        if claimed:
            job, case = claimed
            worker(store, job, case["service"], case["trace_ids"])


@router.post("/incidents/{incident_id}/investigate", status_code=202)
def start(incident_id: str, body: Version, request: Request, tasks: BackgroundTasks, store=Depends(get_store)):
    def claim():
        case = r.get_case(db, incident_id)
        check(case["evidence_version"] == body.evidence_version, "Stale evidence")
        if case["job_id"]:
            state = db.scalar(select(r.jobs.c.state).where(r.jobs.c.id == case["job_id"]))
            return dict(job_id=case["job_id"], state=state)
        job = begin(db, case)
        tasks.add_task(worker, store, job, case["service"], case["trace_ids"])
        return dict(job_id=job["job_id"], state="running")

    with writer(store) as db:
        return replay(db, request, body.model_dump(), claim)


@router.get("/evidence/{evidence_id}")
def evidence(evidence_id: str, store=Depends(get_store)):
    with store.engine.connect() as db:
        row = db.scalar(select(r.evidence.c.data).where(r.evidence.c.id == evidence_id))
        check(row, "Unknown evidence", 404)
        return row


@router.get("/traces/{trace_id}")
def trace(trace_id: str, store=Depends(get_store)):
    with store.engine.connect() as db:
        jobs = select(r.evidence.c.job).where(r.evidence.c.trace == trace_id)
        data = db.scalars(select(r.jobs.c.data).where(r.jobs.c.id.in_(jobs))).all()
        check(data, "Unknown trace", 404)
        spans = {s["span_id"]: s for job in data for s in job.get("spans", []) if s["trace_id"] == trace_id}
        return dict(trace_id=trace_id, spans=list(spans.values()), partial=True)


def reviewed_snapshot(db, key, version):
    case = r.get_case(db, key)
    check(case["finding"] and case["evidence_version"] == version, "Missing or stale finding")
    rows = db.scalars(select(r.evidence.c.data).where(r.evidence.c.job == case["job_id"])).all()
    return case, rows


@router.post("/incidents/{incident_id}/review")
def review(incident_id: str, body: Decision, request: Request, store=Depends(get_store)):
    def decide():
        case, rows = reviewed_snapshot(db, incident_id, body.evidence_version)
        check((body.decision == "correct") == bool(body.correction), "Correction required only for correct", 422)
        if body.correction:
            check(set(body.correction.evidence_ids) <= {row["evidence_id"] for row in rows if row["status"] == "ok"},
                  "Correction requires observed case evidence", 422)
        if body.decision == "confirm":
            check(case["finding"]["lead_id"], "No diagnosis to confirm")
        record = dict(**body.model_dump(), review_id=r.uid(), actor_id=request.state.actor, created_at=r.now())
        db.execute(r.reviews.insert().values(id=record["review_id"], incident=incident_id, data=record))
        r.trail(db, incident_id, "cause_reviewed", record, record["created_at"])
        r.invalidate(db, case)
        case.update(review=record, status="reviewed")
        r.save(db, case, "review.saved", {"review_id": record["review_id"]})
        return dict(review_id=record["review_id"], review=record, case_version=case["case_version"])

    with writer(store) as db:
        return replay(db, request, body.model_dump(), decide)


@router.post("/incidents/{incident_id}/challenge")
def challenge(incident_id: str, body: Challenge, request: Request, store=Depends(get_store)):
    from intelligence.models import Evidence, Hypothesis
    from intelligence.dna import analyze

    def compare():
        case, rows = reviewed_snapshot(db, incident_id, body.evidence_version)
        check(bool(body.omitted_source) != bool(body.omitted_evidence_id), "Choose one omission", 422)
        kept = [Evidence.model_validate(row) for row in rows if row["source"] != body.omitted_source
                and row["evidence_id"] != body.omitted_evidence_id]
        check(len(kept) < len(rows), "Unknown omission", 422)
        finding = case["finding"]
        hypotheses = [Hypothesis.model_validate(h) for h in finding["hypotheses"]]
        lead = analyze(hypotheses, kept, {})[0] if hypotheses else None
        outcome = "inconclusive" if not lead else "stable" if lead == finding["lead_id"] else "changed"
        finding["sensitivity"].append(dict(omitted_source=body.omitted_source,
            omitted_evidence_id=body.omitted_evidence_id, lead_id=lead, outcome=outcome))
        return case

    with writer(store) as db:
        return replay(db, request, body.model_dump(), compare)
