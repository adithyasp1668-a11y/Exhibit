"""Opens one incident per failure, collects its evidence and has it investigated once.

An incident opens when a transaction reports a rejected, timed out or contradictory step. While it is open, every
other transaction that fails at the same step of the same workflow and environment joins it. Silence and missing
events open nothing, because they may only be late.

It also opens when one source reports two failed request checks of a service in a row. Such an incident names the
service and no transaction, because a failed check does not say which customers were hit.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
import threading
from datetime import datetime, timedelta
from importlib import import_module
from typing import Any, Callable, Collection, Dict, Iterable, List, Optional
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import func, insert, select, tuple_, update

from . import base
from .access import ConfigError
from .contract import Analysis, Closing, Evidence, Job, Report, Review, describe
from .ledger import Ledger, _of
from .memory import Memory
from .state import trouble
from .tables import AffectedRow, EventRow, IncidentRow, ObservationRow, PlanRow, TransactionRow
from ..tools.redact import redact_obj, redact_text

log = logging.getLogger("exhibit")

LOOK_BACK = timedelta(minutes=30)  # evidence from before the first failure may explain it
SETTLE = timedelta(seconds=15)  # readings and events of the same failure need a moment to arrive
DEADLINE = timedelta(seconds=90)
FAILURES = 2  # failed request checks in a row, so that one lost answer opens nothing
SHOWN = 200
Investigator = Callable[[Job], Any]  # returns a Report, a dict of one, or an awaitable of either


def load_investigator(name: Optional[str] = None) -> Optional[Investigator]:
    """EXHIBIT_V2_INVESTIGATOR=package.module:function. Empty: incidents wait, and nothing pretends to have looked."""
    name = os.getenv("EXHIBIT_V2_INVESTIGATOR", "") if name is None else name
    if not name:
        return None
    module, _, function = name.partition(":")
    try:
        found = getattr(import_module(module), function)
    except (ImportError, AttributeError, ValueError) as error:
        raise ConfigError(f"EXHIBIT_V2_INVESTIGATOR cannot be loaded ({type(error).__name__})") from None
    if not callable(found):
        raise ConfigError("EXHIBIT_V2_INVESTIGATOR must name a function")
    return found


def observations(db: Any, workspace: str, environment: str, since: str, until: Optional[str] = None,
                 service: Optional[str] = None, kind: Optional[str] = None, keep: Collection[str] = (),
                 source: Optional[str] = None, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Newest first. Every reading says whether it is too old to act on. `keep` names some that newer ones never push out."""
    row = ObservationRow
    wanted = (row.workspace == workspace) & (row.environment == environment) & (row.observed_at >= since)
    for column, value in ((row.service, service), (row.kind, kind), (row.source, source)):
        if value:
            wanted &= column == value
    if until:
        wanted &= row.observed_at <= until
    now, found = base.now(), []
    newest = (row.observed_at.desc(), row.received_at.desc())
    if keep:
        first = ("observation:" + row.source + "/" + row.evidence_id).in_(keep)
        wanted &= tuple_(row.source, row.evidence_id).in_(
            select(row.source, row.evidence_id).where(wanted).order_by(first.desc(), *newest).limit(SHOWN))
    for item in db.execute(select(row).where(wanted).order_by(*newest).limit(limit or SHOWN)):
        said = json.loads(item.data)
        found.append({
            "evidence_id": f"observation:{item.source}/{item.evidence_id}", "kind": item.kind, "source": item.source,
            "service": item.service, "observed_at": item.observed_at, "received_at": item.received_at,
            "stale": (now - datetime.fromisoformat(item.observed_at)).total_seconds() > said["fresh_for_s"],
            "healthy": said["healthy"], "deployed_sha": said["deployed_sha"], "config": said["config"],
            "probe": said["probe"], "summary": said["summary"], "evidence_ref": None,
        })
    return found


def _subject(row: Any) -> Dict[str, Optional[str]]:
    """What failed: a step of a workflow, or a service."""
    return {"workflow": row.workflow or None, "step": row.step or None, "service": row.service or None}


def _title(workflow: str, step: str, service: str, problem: str, **_: Any) -> str:
    return f"{service}: requests fail" if service else f"{workflow}: {step} {problem.replace('_', ' ')}"


class Incidents:
    def __init__(self, ledger: Ledger, investigator: Optional[Investigator] = None, memory: Any = None) -> None:
        self.ledger, self.investigator = ledger, investigator
        self.memory = Memory(ledger._engine, memory)
        self._engine, self._write = ledger._engine, ledger._write
        ledger.on_change, ledger.on_failure = self._changed, self._failed
        with self._write() as db:  # one investigation per incident, so an interrupted one is not started again
            for row in db.execute(select(IncidentRow).where(IncidentRow.job == "running")).all():
                self._finish(db, row, "failed", "The backend restarted during the investigation.")

    # -- opening ------------------------------------------------------------------------------

    def _changed(self, db: Any, workspace: str, summary: Dict[str, Any]) -> None:
        found = trouble(summary)
        if found is None:
            return
        step, problem = found
        here = (workspace, summary["workflow"], summary["transaction_id"])
        at = base.now().isoformat()
        already = db.scalar(select(IncidentRow.id).join(AffectedRow, AffectedRow.incident_id == IncidentRow.id).where(
            _of(AffectedRow, *here), IncidentRow.closed_at.is_(None)))
        if already:
            db.execute(update(IncidentRow).where(IncidentRow.id == already).values(updated_at=at))
            return
        incident = self._open(db, at, problem, workspace=workspace, environment=summary["environment"],
                              workflow=summary["workflow"], step=step, service="")
        db.execute(insert(AffectedRow).values(
            incident_id=incident, workspace=workspace, workflow=here[1], transaction_id=here[2], joined_at=at))

    def _failed(self, db: Any, workspace: str, environment: str, source: str, service: str) -> None:
        """Counts per source, so a healthy check from elsewhere does not hide an outage that this source sees."""
        since = (base.now() - timedelta(hours=1)).isoformat()  # nothing older is still fresh
        last = [item for item in observations(db, workspace, environment, since, None, service, "request")
                if item["source"] == source][:FAILURES]
        # Late deliveries of an old outage are stale, or a newer healthy check comes before them.
        if (len(last) == FAILURES and not any(item["healthy"] or item["stale"] for item in last)
                and not self._reported(db, workspace, environment, service)):
            self._open(db, base.now().isoformat(), "request_failed", [item["evidence_id"] for item in last],
                       workspace=workspace, environment=environment, workflow="", step="", service=service)

    @staticmethod
    def _reported(db: Any, workspace: str, environment: str, service: str) -> bool:
        """Whether an open incident of a transaction is about the same request: its receipt is the trace of such a check."""
        said = func.json_extract(EventRow.data, "$.evidence_ref")
        receipts = db.scalars(select(said).join(
            AffectedRow, (AffectedRow.workspace == EventRow.workspace) & (AffectedRow.workflow == EventRow.workflow)
            & (AffectedRow.transaction_id == EventRow.transaction_id),
        ).join(IncidentRow, IncidentRow.id == AffectedRow.incident_id).where(
            IncidentRow.workspace == workspace, IncidentRow.environment == environment, IncidentRow.closed_at.is_(None),
            said.like("trace://%")).limit(SHOWN)).all()
        row = ObservationRow
        return bool(receipts) and db.scalar(select(row.evidence_id).where(
            row.workspace == workspace, row.environment == environment, row.service == service, row.kind == "request",
            func.json_extract(row.data, "$.probe.trace_id").in_([ref.removeprefix("trace://") for ref in receipts]),
        ).limit(1)) is not None

    @staticmethod
    def _open(db: Any, at: str, problem: str, seen: Iterable[str] = (), **same: str) -> str:
        """The incident that is already open for the same failure, or a new one."""
        incident = db.scalar(select(IncidentRow.id).filter_by(**same).where(IncidentRow.closed_at.is_(None)))
        if incident:
            db.execute(update(IncidentRow).where(IncidentRow.id == incident).values(updated_at=at))
            return incident
        incident = str(uuid4())
        db.execute(insert(IncidentRow).values(
            id=incident, **same, problem=problem, opened_at=at, updated_at=at, job="waiting", job_detail=""))
        base.note(db, same["workspace"], same["environment"], base.SYSTEM, "incident", "opened",
                  _title(problem=problem, **same), incident_id=incident, **({"evidence_ids": list(seen)} if seen else {}))
        return incident

    # -- reading ------------------------------------------------------------------------------

    def row(self, db: Any, workspace: str, incident_id: str) -> Any:
        """The same answer for an unknown incident and for one of another workspace."""
        row = db.execute(select(IncidentRow).where(IncidentRow.workspace == workspace, IncidentRow.id == incident_id)).first()
        base.need(row, "Unknown incident", 404)
        return row

    def evidence(self, db: Any, row: Any, wanted: Iterable[str] = ()) -> List[Dict[str, Any]]:
        """Everything that may be cited: the events of its transactions and what sources saw around it.

        The newest ones, and always those that the report, the review or `wanted` cite. A monitor fills the list in minutes.
        """
        since = (datetime.fromisoformat(row.opened_at) - LOOK_BACK).isoformat()
        report, review = (json.loads(text) if text else None for text in (row.report, row.review))
        keep = {*wanted, *(Report.model_validate(report).cited() if report else ()),
                *(review["cause"]["evidence_ids"] if review and review["cause"] else ())}
        events = db.execute(select(EventRow).join(
            AffectedRow, (AffectedRow.workspace == EventRow.workspace) & (AffectedRow.workflow == EventRow.workflow)
            & (AffectedRow.transaction_id == EventRow.transaction_id),
        ).where(AffectedRow.incident_id == row.id).order_by(
            ("event:" + EventRow.source + "/" + EventRow.event_id).in_(keep).desc(), EventRow.received_at.desc()).limit(SHOWN)).all()
        found = []
        for item in events:
            said = json.loads(item.data)
            found.append({
                "evidence_id": f"event:{item.source}/{item.event_id}", "kind": "event", "source": item.source, "service": None,
                "observed_at": said["occurred_at"], "received_at": item.received_at, "stale": False,
                "healthy": said["status"] == "succeeded",
                "deployed_sha": None, "config": {}, "probe": None, "evidence_ref": said["evidence_ref"],
                "summary": f"{item.workflow} {item.transaction_id}: {said['operation']} {said['status'].replace('_', ' ')}",
            })
        return found + observations(db, row.workspace, row.environment, since, row.closed_at, keep=keep)

    def cause(self, row: Any) -> Optional[Dict[str, Any]]:
        """The cause that a person accepted or gave. A model's finding alone is not one."""
        review = json.loads(row.review) if row.review else None
        if review is None or review["decision"] == "reject":
            return None
        if review["decision"] == "correct":
            return review["cause"]
        first = json.loads(row.report)["findings"][0]
        return {"service": first["service"], "summary": first["summary"], "evidence_ids": first["supporting_ids"]}

    def summary(self, db: Any, row: Any) -> Dict[str, Any]:
        affected = select(func.count()).select_from(AffectedRow).join(
            TransactionRow, (AffectedRow.workspace == TransactionRow.workspace) & (AffectedRow.workflow == TransactionRow.workflow)
            & (AffectedRow.transaction_id == TransactionRow.transaction_id)).where(AffectedRow.incident_id == row.id)
        unsettled = (TransactionRow.state != "complete") & (func.coalesce(TransactionRow.outcome_at, "") != TransactionRow.updated_at)
        unresolved = db.scalar(affected.where(unsettled))
        waiting = "" if self.investigator else "No investigator is connected, so nobody has looked yet."
        return {
            "incident_id": row.id, "environment": row.environment, **_subject(row),
            "problem": row.problem, "title": _title(**row._mapping),
            "status": "closed" if row.closed_at else "open", "opened_at": row.opened_at, "updated_at": row.updated_at,
            "closed_at": row.closed_at, "affected": db.scalar(affected), "unresolved": unresolved,
            "service_state": self._service_state(db, row),
            # Without a transaction nobody knows which customers were hit, so nothing is settled either.
            "business_state": "open" if unresolved or row.service else "settled",
            "investigation": {"status": row.job, "detail": row.job_detail or (waiting if row.job == "waiting" else "")},
            "analysis": json.loads(row.analysis) if row.analysis else None,
        }

    def _service_state(self, db: Any, row: Any) -> str:
        """From the newest request check of each service concerned. Old good news is not health, old bad news still counts."""
        cause = self.cause(row)
        services = {row.service} - {""} | ({cause["service"]} if cause else set())
        services |= {json.loads(data)["check_service"] for data in db.scalars(
            select(PlanRow.data).where(PlanRow.incident_id == row.id, PlanRow.state.in_(("applied", "verified", "not_recovered"))))}
        states = []
        for service in services:
            # The checks that opened a monitoring incident are from just before it.
            since = "" if service == row.service else row.opened_at
            seen = observations(db, row.workspace, row.environment, since, row.closed_at, service, "request")
            newest = seen[0] if seen else None
            states.append("unknown" if newest is None else "failing" if not newest["healthy"]
                          else "unknown" if newest["stale"] and not row.closed_at else "healthy")
        return "failing" if "failing" in states else "healthy" if states and set(states) == {"healthy"} else "unknown"

    def list(self, workspace: str, limit: int, offset: int, status: Optional[str] = None,
             environment: Optional[str] = None) -> Dict[str, Any]:
        """Newest first."""
        mine = IncidentRow.workspace == workspace
        if status:
            mine &= IncidentRow.closed_at.is_(None) if status == "open" else IncidentRow.closed_at.is_not(None)
        if environment:
            mine &= IncidentRow.environment == environment
        with self._engine.connect() as db:
            rows = db.execute(select(IncidentRow).where(mine).order_by(
                IncidentRow.opened_at.desc(), IncidentRow.id).limit(limit).offset(offset)).all()
            return {"items": [self.summary(db, row) for row in rows],
                    "total": db.scalar(select(func.count()).select_from(IncidentRow).where(mine))}

    def detail(self, workspace: str, incident_id: str) -> Dict[str, Any]:
        with self._engine.connect() as db:
            row = self.row(db, workspace, incident_id)
            return {
                **self.summary(db, row), "evidence": self.evidence(db, row),
                "report": json.loads(row.report) if row.report else None,
                "review": json.loads(row.review) if row.review else None,
                "close_checks": self._closable(db, row),
                "transactions": self.ledger.list(workspace, SHOWN, 0, incident_id=incident_id)["items"],
            }

    def snapshots(self, workspace: str) -> List[Dict[str, Any]]:
        """The numbers of each source, and what it last observed about the same services: the revision and the check."""
        with self._engine.connect() as db:
            def newest(item: Dict[str, Any], service: str) -> List[Dict[str, Any]]:
                mine = dict(service=service, source=item["source"], limit=1)
                # A request check first: it says that the numbers are from a probe, whatever else the source sends.
                return (observations(db, workspace, item["environment"], "", kind="request", **mine)
                        or observations(db, workspace, item["environment"], "", **mine))

            return [{**item, "observations": [reading for sample in item["services"] if item["environment"]
                                              for reading in newest(item, sample["service"])]}
                    for item in self.ledger.snapshots(workspace)]

    # -- a person decides ---------------------------------------------------------------------

    def review(self, workspace: str, incident_id: str, given: Review, actor: str) -> None:
        with self._write() as db:
            row = self.row(db, workspace, incident_id)
            base.need(not row.closed_at, "This incident is closed.")
            base.need(row.job != "running", "The investigation is still running.")
            if given.decision == "accept":
                base.need(row.report and json.loads(row.report)["findings"],
                          "There is no finding to accept. Give the cause yourself with a correction.")
            if given.cause:
                self.cited(db, row, given.cause.evidence_ids)
            at = base.now().isoformat()
            review = {**given.model_dump(mode="json"), "reviewed_by": actor, "reviewed_at": at}
            db.execute(update(IncidentRow).where(IncidentRow.id == row.id).values(review=base.canonical(review), updated_at=at))
            self.memory.reviewed(db, row, given.decision, actor)
            base.note(db, workspace, row.environment, actor, "diagnosis",
                      {"accept": "accepted", "correct": "corrected", "reject": "rejected"}[given.decision], given.reason,
                      incident_id=row.id, cause=review["cause"])

    def cited(self, db: Any, row: Any, ids: List[str]) -> List[Dict[str, Any]]:
        known = {item["evidence_id"]: item for item in self.evidence(db, row, ids)}
        base.need(set(ids) <= known.keys(), "Some of the cited evidence does not belong to this incident.", 422)
        return [known[i] for i in ids]

    def _closable(self, db: Any, row: Any) -> List[Dict[str, Any]]:
        found = self.summary(db, row)
        live = db.scalar(select(func.count()).select_from(PlanRow).where(
            PlanRow.incident_id == row.id, PlanRow.state.in_(("approved", "executing", "unknown", "applied"))))
        return [
            base.check("customers", not found["unresolved"],
                       "No transaction is linked to this incident, so whether customers were hit is not known."
                       if row.service else "Every affected transaction is settled.",
                       f"{found['unresolved']} of {found['affected']} affected transactions are not settled."),
            base.check("service", found["service_state"] != "failing", "No request check of the service is failing.",
                       "The newest request check of the service still fails."),
            base.check("changes", not live, "No change is under way.", "A change is still under way."),
        ]

    def close(self, workspace: str, incident_id: str, given: Closing, actor: str) -> None:
        with self._write() as db:
            row = self.row(db, workspace, incident_id)
            base.need(not row.closed_at, "This incident is already closed.")
            checks = self._closable(db, row)
            base.need(all(item["ok"] for item in checks), base.failed(checks))
            at = base.now().isoformat()
            state = self._service_state(db, row)
            db.execute(update(IncidentRow).where(IncidentRow.id == row.id).values(closed_at=at, updated_at=at))
            base.note(db, workspace, row.environment, actor, "incident", "closed", given.reason, incident_id=row.id,
                      service_state=state)

    # -- the investigation --------------------------------------------------------------------

    def investigate(self) -> int:
        """Looks into every waiting incident that has settled. Each one is claimed first, so it is never done twice."""
        done = 0
        while self.investigator and (claimed := self._claim()):
            self._look_into(*claimed)
            done += 1
        return done

    def _claim(self) -> Any:
        now = base.now()
        with self._write() as db:
            row = db.execute(select(IncidentRow).where(
                IncidentRow.job == "waiting", IncidentRow.closed_at.is_(None), IncidentRow.opened_at <= (now - SETTLE).isoformat(),
            ).order_by(IncidentRow.opened_at).limit(1)).first()
            if row is None:
                return None
            db.execute(update(IncidentRow).where(IncidentRow.id == row.id).values(job="running", job_detail=""))
            evidence = [Evidence.model_validate(item) for item in self.evidence(db, row)]
            base.note(db, row.workspace, row.environment, base.SYSTEM, "investigation", "started", incident_id=row.id,
                      evidence_ids=[item.evidence_id for item in evidence])
        return row, Job(incident_id=row.id, workspace=row.workspace, environment=row.environment, **_subject(row),
                        problem=row.problem, opened_at=row.opened_at, deadline_at=(now + DEADLINE).isoformat(), evidence=evidence)

    def _look_into(self, row: Any, job: Job) -> None:
        answer: Dict[str, Any] = {}

        def ask() -> None:
            try:
                hooks = {}
                if self.memory.hooked:
                    hooks = self.memory.hooks(job, answer)
                elif self.memory.module:
                    answer["known"], answer["fingerprint"], answer["memory"] = self.memory.recall(job)
                    if answer["known"]:  # the investigator is not called, so no model can be asked
                        answer["report"] = answer["known"]
                        return
                found = self.investigator(job, **hooks)
                answer["report"] = asyncio.run(_await(found)) if inspect.isawaitable(found) else found
            except Exception as error:  # whatever it is, the incident has to say that nobody found a cause
                log.exception("The V2 investigator failed")
                answer["error"] = type(error).__name__

        thread = threading.Thread(target=ask, name="v2-investigation", daemon=True)
        thread.start()
        thread.join(DEADLINE.total_seconds())
        report, problem = None, ""
        if thread.is_alive():
            problem = "The investigator did not answer in time."
        elif "error" in answer:
            problem = f"The investigator failed ({answer['error']})."
        else:
            report, problem = self._valid(job, answer["report"])
            if report and answer.get("known") and report.proposed_change is None:
                report = report.model_copy(update={"proposed_change": answer["known"].change})
        with self._write() as db:
            self._finish(db, row, "failed" if problem else "done", problem, report,
                         self._analysis(report, answer), answer.get("fingerprint"))

    @staticmethod
    def _analysis(report: Optional[Report], answer: Dict[str, Any]) -> Dict[str, Any]:
        """Only what was reported. An investigator that says nothing about its requests leaves their number unknown."""
        memory = answer.get("memory", {})
        if report is None:
            return {"decision_source": "none", **memory}
        if memory.get("memory") == "hit":
            return {"decision_source": "memory", "model_requests": 0, **memory}
        used = report.usage
        return {
            "decision_source": "model" if report.model else "rules", "provider": used and used.provider,
            "model": report.model or (used and used.model), "model_requests": used and used.requests,
            "fallback_reason": redact_text(used.status) if used and not report.model else "", **memory}

    @staticmethod
    def _valid(job: Job, given: Any) -> Any:
        try:
            said = given.model_dump(mode="json") if isinstance(given, Report) else given
            report = Report.model_validate(redact_obj(said))
        except ValidationError as error:
            return None, f"The investigator's report is outside the contract. {describe(error.errors())}"[:400]
        if report.incident_id != job.incident_id:
            return None, "The report belongs to another incident."
        if not report.cited() <= {item.evidence_id for item in job.evidence}:
            return None, "The report cites evidence that it was not given."
        return report, ""

    @staticmethod
    def _finish(db: Any, row: Any, state: str, detail: str, report: Optional[Report] = None,
                analysis: Optional[Dict[str, Any]] = None, fingerprint: Optional[Dict[str, Any]] = None) -> None:
        analysis = Analysis.model_validate(analysis or {"decision_source": "none"}).model_dump()
        at = base.now().isoformat()
        changed = db.execute(update(IncidentRow).where(IncidentRow.id == row.id, IncidentRow.job == "running").values(
            job=state, job_detail=detail, updated_at=at,
            report=base.canonical(report.model_dump(mode="json", exclude_none=True)) if report else None,
            analysis=base.canonical(analysis), fingerprint=base.canonical(fingerprint) if fingerprint else None))
        if changed.rowcount:
            if analysis["memory"] != "off":
                base.note(db, row.workspace, row.environment, base.SYSTEM, "memory",
                          {"hit": "matched", "miss": "not_matched"}.get(analysis["memory"], "unavailable"), analysis["memory_detail"],
                          incident_id=row.id, resolution_id=analysis["resolution_id"], previous_incident_id=analysis["previous_incident_id"])
            base.note(db, row.workspace, row.environment, base.SYSTEM, "investigation", state, detail, incident_id=row.id,
                      model=report.model if report else None, findings=len(report.findings) if report else 0,
                      decision_source=analysis["decision_source"], model_requests=analysis["model_requests"])


async def _await(value: Any) -> Any:
    return await value
