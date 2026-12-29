"""Verified solutions. What was proven to work once may be suggested again, but never approved or sent by itself.

Member 3's module recognises a failure and picks a candidate. This file stores, looks up and checks the answer against
the evidence and the policy of right now. On a match the investigator is not called, so no model is asked.

    EXHIBIT_V2_MEMORY=package.module    with fingerprint(job) and match(job, candidates)
    EXHIBIT_V2_MEMORY=v2_investigation.memory    asked by Member 3's investigator itself, see Memory.hooks
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
from dataclasses import fields
from datetime import datetime
from importlib import import_module
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from sqlalchemy import func, insert, select, update

from ..tools.redact import redact_obj, redact_text
from . import base, policy
from .access import ConfigError
from .contract import Evidence, Finding, Fingerprint, Job, MemoryMatch, PlanIn, Report, Resolution
from .tables import AuditRow, ResolutionRow

log = logging.getLogger("exhibit")
CANDIDATES = 5


def load_module(name: Optional[str] = None) -> Any:
    name = os.getenv("EXHIBIT_V2_MEMORY", "") if name is None else name
    if not name:
        return None
    try:
        found = import_module(name)
    except (ImportError, ValueError) as error:
        raise ConfigError(f"EXHIBIT_V2_MEMORY cannot be loaded ({type(error).__name__})") from None
    if not hooked(found) and not all(callable(getattr(found, function, None)) for function in ("fingerprint", "match")):
        raise ConfigError("EXHIBIT_V2_MEMORY must name a module with the functions fingerprint and match")
    if not os.getenv("EXHIBIT_V2_INVESTIGATOR", ""):
        raise ConfigError("EXHIBIT_V2_MEMORY needs EXHIBIT_V2_INVESTIGATOR for failures that it does not know")
    if hooked(found):
        from .incidents import load_investigator
        if "memory_lookup" not in inspect.signature(load_investigator()).parameters:
            raise ConfigError("EXHIBIT_V2_MEMORY needs the investigator that belongs to it")
    return found


def hooked(module: Any) -> bool:
    """Whether the investigator asks this memory itself, in the middle of its work."""
    return all(callable(getattr(module, name, None)) for name in ("evaluate", "Resolution"))


def _call(function: Any, *given: Any) -> Any:
    async def wait(value: Any) -> Any:
        return await value

    found = function(*given)
    return asyncio.run(wait(found)) if inspect.isawaitable(found) else found


def _plain(value: Any) -> Any:
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else value


def against(job: Job, known: Resolution, match: MemoryMatch) -> str:
    """Why this solution may not be suggested now. Empty when nothing speaks against it."""
    given = {item.evidence_id: item for item in job.evidence}
    cited = [given.get(i) for i in match.supporting_ids]
    if match.conflicting_ids:
        return "Some evidence contradicts it."
    if not cited or None in cited:
        return "The match cites no evidence of this incident."
    if any(item.stale for item in cited) or not any(item.healthy is False for item in cited):
        return "The cited evidence is not a fresh failure."

    def newest(service: str, wanted: Any) -> Optional[Evidence]:
        seen = [item for item in job.evidence if item.service == service and wanted(item)]
        return max(seen, key=lambda item: item.observed_at, default=None)

    asked = newest(known.check_service, lambda item: item.kind == "request")
    if asked is None or asked.stale or asked.healthy:
        return f"No fresh request check shows that {known.check_service} fails."
    if known.change.type == "set_config":
        key = known.change.key
        shown = newest(known.service, lambda item: key in item.config)
        if shown is None or shown.stale or shown.config[key] != known.change.from_value:
            return f"{key} is not known to have the value that was replaced then."
    else:
        shown = newest(known.service, lambda item: item.deployed_sha)
        if shown is None or shown.stale or shown.deployed_sha != known.base_revision:
            return f"{known.service} is not known to run the revision that was replaced then."
    return refused(job, known, match.supporting_ids)


def refused(job: Job, known: Resolution, evidence_ids: List[str]) -> str:
    """What the policy says against this change now."""
    allowed = policy.find(job.workspace, job.environment)
    if allowed.mode == "observe":
        return "The policy is read-only, so no change may be suggested."
    return " ".join(allowed.permits(PlanIn(
        service=known.service, base_revision=known.base_revision, change=known.change,
        evidence_ids=evidence_ids, reason="A verified solution")))


class Memory:
    def __init__(self, engine: Any, module: Any) -> None:
        self._engine, self.module, self.hooked = engine, module, hooked(module)

    # -- using --------------------------------------------------------------------------------

    def recall(self, job: Job) -> Tuple[Optional[Report], Optional[Dict[str, Any]], Dict[str, Any]]:
        """A report when a verified solution fits, the fingerprint, and what to say about it. Never raises."""
        mark = None
        try:
            found = _call(self.module.fingerprint, job)
            if found is None:
                return None, None, {"memory": "miss", "memory_detail": "The evidence is not enough to recognise the failure."}
            fingerprint = Fingerprint.model_validate(_plain(found))
            mark = {**fingerprint.model_dump(mode="json"), "parts": redact_obj(fingerprint.parts)}
            known = self._candidates(job, fingerprint)
            if not known:
                return None, mark, {"memory": "miss", "memory_detail": "No verified solution is known for this failure."}
            match = MemoryMatch.model_validate(_plain(_call(self.module.match, job, known)))
            if match.resolution_id is None:
                return None, mark, {"memory": "miss", "memory_detail": redact_text(match.reason)}
            chosen = next((item for item in known if item.resolution_id == match.resolution_id), None)
            if chosen is None:
                return None, mark, {"memory": "miss", "memory_detail": "The match names a solution that was not offered."}
            said = {"resolution_id": chosen.resolution_id, "previous_incident_id": chosen.incident_id}
            problem = against(job, chosen, match)
            if problem:
                return None, mark, {"memory": "miss", "memory_detail": problem, **said}
            report = Report(incident_id=job.incident_id, proposed_change=chosen.change, prevention=chosen.prevention, findings=[Finding(
                service=chosen.service, summary=f"Same failure as in an earlier incident: {chosen.cause}"[:500],
                supporting_ids=match.supporting_ids, confidence=match.confidence,
                uncertainty=match.uncertainty or "The change worked then. It needs a new test and approval for this incident.")])
            return report, mark, {"memory": "hit", "memory_detail": redact_text(match.reason), **said}
        except Exception as error:  # a broken memory must never stop an investigation
            log.exception("The V2 memory failed")
            return None, mark, {"memory": "unavailable", "memory_detail": f"The memory failed ({type(error).__name__})."}

    def hooks(self, job: Job, answer: Dict[str, Any]) -> Dict[str, Any]:
        """The three callbacks of Member 3's investigator. It asks its model only when they lead to no verified solution.

        It compares the failure. The checks in `against` still apply. When one of them objects, `audit` raises, and the
        investigator then goes on as if there were no memory.
        """
        offered: Dict[Any, Resolution] = {}
        answer["memory"] = {"memory": "miss", "memory_detail": "The evidence is not enough to recognise the failure."}

        def lookup(signature: Any) -> List[Any]:
            try:
                parts = {field.name: getattr(signature, field.name) for field in fields(signature)}
                mark = Fingerprint(version=f"m3-{signature.version}", value=signature.digest,
                                   parts={name: str(value) for name, value in parts.items()})
                answer["fingerprint"] = mark.model_dump(mode="json")
                for known in self._candidates(job, mark):  # the newest of each change, since repeating one is no doubt
                    change = known.change
                    if change.type == "set_config" and change.from_value.isdigit() and change.to_value.isdigit():
                        offered.setdefault((change.key, int(change.from_value), int(change.to_value)), known)
                return [self.module.Resolution(
                    signature=type(signature)(**{name: type(value)(known.fingerprint.parts[name]) for name, value in parts.items()}),
                    incident_id=known.incident_id, verified_at=datetime.fromisoformat(known.verified_at),
                    independently_verified=True, successful=True, approved_action=action) for action, known in offered.items()]
            except Exception as error:
                log.exception("The V2 memory failed")
                answer["memory"] = {"memory": "unavailable", "memory_detail": f"The memory failed ({type(error).__name__})."}
                raise

        def allows(signature: Any, action: Any) -> bool:
            return action in offered and not refused(job, offered[action], [job.evidence[0].evidence_id])

        def audit(review: Any) -> None:
            answer["fingerprint"]["prevention"] = [{
                "check": "intended_config", "service": review.prevention["service"], "key": review.prevention["setting"],
                "expected": str(review.prevention["must_equal"]), "summary": "Compare this setting with the port of the health check."}]
            if review.previous is None:
                answer["memory"] = {"memory": "miss", "memory_detail": {
                    "miss": "No verified solution is known for this failure.", "policy_denied": "The policy does not allow that change now.",
                }.get(review.reason, f"Not reused: {review.reason.replace('_', ' ')}.")}
                return
            chosen = next(item for item in offered.values() if item.incident_id == review.previous)
            said = {"resolution_id": chosen.resolution_id, "previous_incident_id": chosen.incident_id}
            problem = against(job, chosen, MemoryMatch(resolution_id=chosen.resolution_id, reason=review.reason,
                                                       supporting_ids=list(review.evidence_ids)))
            if problem:
                answer["memory"] = {"memory": "miss", "memory_detail": problem, **said}
                raise ValueError(problem)
            answer["memory"] = {"memory": "hit", "memory_detail": "The same failure, revision and ports as in an earlier incident.", **said}
            answer["known"] = chosen

        return {"memory_lookup": lookup, "policy_allows": allows, "audit": audit}

    def _candidates(self, job: Job, fingerprint: Fingerprint) -> List[Resolution]:
        row = ResolutionRow
        with self._engine.connect() as db:
            rows = db.execute(select(row).where(
                row.workspace == job.workspace, row.environment == job.environment, row.fingerprint == fingerprint.value,
                row.version == fingerprint.version, row.withdrawn_at.is_(None), row.incident_id != job.incident_id,
            ).order_by(row.verified_at.desc()).limit(CANDIDATES)).all()
            return [Resolution.model_validate(self._view(db, item)) for item in rows]

    # -- keeping ------------------------------------------------------------------------------

    @staticmethod
    def keep(db: Any, incident: Any, cause: Optional[Dict[str, Any]], plan: Dict[str, Any]) -> None:
        """Called in the same database transaction that marks a plan as verified."""
        mark = json.loads(incident.fingerprint) if incident.fingerprint else None
        if mark is None or cause is None or cause["service"] != plan["service"]:
            return
        advice = mark.pop("prevention", None)
        report = json.loads(incident.report) if incident.report else {}
        resolution = str(uuid4())
        db.execute(insert(ResolutionRow).values(
            id=resolution, workspace=incident.workspace, environment=incident.environment, fingerprint=mark["value"],
            version=mark["version"], incident_id=incident.id, plan_id=plan["plan_id"], service=plan["service"],
            verified_at=base.now().isoformat(), withdrawn_reason="", data=base.canonical({
                "fingerprint": mark, "check_service": plan["check_service"], "cause": redact_text(cause["summary"]),
                "evidence_ids": cause["evidence_ids"], "change": plan["change"], "base_revision": plan["base_revision"],
                "prevention": advice or report.get("prevention", []), "verification_ids": plan["verification"]["evidence_ids"]})))
        base.note(db, incident.workspace, incident.environment, base.SYSTEM, "memory", "stored", "", incident.id, plan["plan_id"],
                  resolution_id=resolution)

    @staticmethod
    def _withdraw(db: Any, which: Any, actor: str, reason: str, incident: Any) -> None:
        """For good: a solution that a person or a reading refuted is not offered again."""
        row = ResolutionRow
        for item in db.execute(select(row).where(
                which, row.workspace == incident.workspace, row.environment == incident.environment, row.withdrawn_at.is_(None))).all():
            db.execute(update(row).where(row.id == item.id).values(withdrawn_at=base.now().isoformat(), withdrawn_reason=reason))
            base.note(db, item.workspace, item.environment, actor, "memory", "withdrawn", reason, incident.id, resolution_id=item.id)

    def reviewed(self, db: Any, incident: Any, decision: str, actor: str) -> None:
        if decision == "accept":
            return
        used = json.loads(incident.analysis) if incident.analysis else {}
        which = ResolutionRow.incident_id == incident.id
        if used.get("memory") == "hit":
            which |= ResolutionRow.id == used["resolution_id"]
        self._withdraw(db, which, actor, "A reviewer did not accept this cause.", incident)

    def failed(self, db: Any, incident: Any, plan: Dict[str, Any]) -> None:
        """The same change did not help against the same failure."""
        mark = json.loads(incident.fingerprint) if incident.fingerprint else None
        if mark:
            row = ResolutionRow
            self._withdraw(db, (row.fingerprint == mark["value"]) & (row.version == mark["version"]) & (row.service == plan["service"])
                           & (func.json_extract(row.data, "$.change") == base.canonical(plan["change"])),
                           base.SYSTEM, "The same change did not help later.", incident)

    # -- reading ------------------------------------------------------------------------------

    @staticmethod
    def _view(db: Any, row: Any) -> Dict[str, Any]:
        used = db.execute(select(func.count(), func.max(AuditRow.occurred_at)).where(
            AuditRow.workspace == row.workspace, AuditRow.kind == "memory", AuditRow.result == "matched",
            func.json_extract(AuditRow.data, "$.resolution_id") == row.id)).one()
        return {"resolution_id": row.id, **{name: getattr(row, name) for name in (
                    "environment", "incident_id", "plan_id", "service", "verified_at", "withdrawn_at", "withdrawn_reason")},
                **json.loads(row.data), "times_matched": used[0], "last_matched_at": used[1]}

    def list(self, workspace: str, limit: int, offset: int, environment: Optional[str] = None) -> Dict[str, Any]:
        mine = ResolutionRow.workspace == workspace
        if environment:
            mine &= ResolutionRow.environment == environment
        with self._engine.connect() as db:
            rows = db.execute(select(ResolutionRow).where(mine).order_by(
                ResolutionRow.verified_at.desc(), ResolutionRow.id).limit(limit).offset(offset)).all()
            return {"items": [self._view(db, row) for row in rows],
                    "total": db.scalar(select(func.count()).select_from(ResolutionRow).where(mine))}

    def get(self, workspace: str, resolution_id: str) -> Dict[str, Any]:
        with self._engine.connect() as db:
            row = db.execute(select(ResolutionRow).where(
                ResolutionRow.workspace == workspace, ResolutionRow.id == resolution_id)).first()
            base.need(row, "Unknown resolution", 404)
            return self._view(db, row)
