"""Who approved, rejected, ran or verified what, and when.

Every decision is one row in audit_log, written in the same database transaction as the decision itself. The database
refuses to change or delete a row. This module only reads that table and gives its rows one shape.
"""
import json
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select

from .api.deps import get_store
from .case_api import page
from .db import AuditRow
from .recovery_api import utc
from .autopilot_policy import ACTOR as AUTOPILOT
from .watch import ACTOR as WATCHER

router = APIRouter(prefix="/api/v1/recovery/audit", tags=["recovery"])

Kind = Literal["approval", "rejection", "execution", "verification"]
Result = Literal[
    "approved", "corrected", "rejected", "blocked", "withdrawn",  # decisions
    "started", "ran", "failed", "not_run", "unknown",  # what became of a command or a shipment
    "recovered", "not_recovered", "not_confirmed",  # what a check showed
    "refused", "expired",  # an attempt that Exhibit stopped
]


class AuditItem(BaseModel):
    id: int
    occurred_at: str
    kind: Kind
    result: Result
    subject: Literal["diagnosis", "command", "shipment"]
    actor_id: str
    actor_type: Literal["person", "system"]
    incident_id: str
    action_id: Optional[str]
    transaction_id: Optional[str]  # the customer's order
    command: Optional[str]
    reason: Optional[str]  # as the person gave it, or why Exhibit stopped the attempt


class AuditPage(BaseModel):
    items: List[AuditItem]
    next_cursor: Optional[str]


_STEP = {"approve": "approval", "block": "rejection", "execute": "execution"}
_REVIEW = {"accept": "approved", "confirm": "approved", "correct": "corrected", "reject": "rejected"}
_RETRY = {
    "approved": ("approval", "approved"), "blocked": ("rejection", "blocked"), "invalidated": ("rejection", "withdrawn"),
    "executing": ("execution", "started"), "unknown": ("execution", "unknown"), "failed": ("execution", "not_run"),
    "verified": ("verification", "recovered"), "unverified": ("verification", "not_confirmed"),
}
_WATCH = {"recovered": "recovered", "not_recovered": "not_recovered", "came_back": "not_recovered", "unknown": "not_confirmed"}
_SETTLED = {"ran": ("execution", "ran"), "did_not_run": ("execution", "not_run"),
            "recovered": ("verification", "recovered"), "not_recovered": ("verification", "not_recovered")}


def _shipment(event, said):
    state = event.removeprefix("retry_")
    if state in ("denied", "expired"):
        kind, result = _STEP[said.get("step") or "execute"], "expired" if state == "expired" else "refused"
    elif state in _RETRY:
        kind, result = _RETRY[state]
    else:
        return None  # preparing a retry decides nothing
    return dict(kind=kind, result=result, subject="shipment", actor_id=said["actor_id"], action_id=said["action_id"],
                transaction_id=said.get("transaction_id"), reason=said.get("reason"))


def _command(event, said):
    row = dict(subject="command", actor_id=said.get("actor"), action_id=said.get("action_id"), command=said.get("command"),
               reason=said.get("reason") or said.get("error") or said.get("note"))
    if event == "approval_given":
        return dict(row, kind="approval", result="approved")
    if event == "action_refused":
        return dict(row, kind=_STEP[said["step"]], result="refused")
    if event == "action_blocked":
        return dict(row, kind="rejection", result="blocked")
    if event == "action_approved":
        action = said["action"]
        return dict(row, kind="execution", result="ran", action_id=action.get("id"), command=action.get("command"))
    if event == "action_failed":
        return dict(row, kind="execution", result="failed")
    if event == "action_interrupted" and said["kind"] == "execute":
        return dict(row, kind="execution", result="unknown")
    if event == "recovery_checked":
        healthy = said["observation"]["below_limit"]
        return dict(row, kind="verification", result="recovered" if healthy else "not_recovered")
    if event == "recovery_check_failed":
        return dict(row, kind="verification", result="not_confirmed")
    if event == "recovery_watched":
        return dict(row, kind="verification", result=_WATCH[said["watch"]["status"]], reason=said["watch"]["summary"])
    if event == "step_settled":
        kind, result = _SETTLED[said["result"]]
        return dict(row, kind=kind, result=result)
    return None


def _entries(event, said, known):
    if event in ("human_review", "cause_reviewed"):
        result = _REVIEW[said["decision"]]
        return [dict(kind="rejection" if result == "rejected" else "approval", result=result, subject="diagnosis",
                     actor_id=said.get("actor_id") or said["reviewer"], reason=said["reason"])]
    found = _shipment(event, said) if event.startswith("retry_") else _command(event, said)
    if event == "action_approved" and said.get("transaction_id") not in known:
        # Rows from before approvals had their own: the command only ran because this person approved it.
        return [dict(found, kind="approval", result="approved", reason=found["action_id"] and said["action"].get("approval_reason")), found]
    return [found] if found else []


def read(db, incident_id=None):
    query = select(AuditRow.id, AuditRow.incident_id, AuditRow.event_type, AuditRow.payload, AuditRow.created_at)
    rows = [(row, json.loads(row.payload)) for row in
            db.execute(query if incident_id is None else query.where(AuditRow.incident_id == incident_id))]
    known = {said["transaction_id"] for row, said in rows if row.event_type == "approval_given"}
    empty = dict.fromkeys(("action_id", "transaction_id", "command", "reason"))
    items = []
    for row, said in rows:
        for entry in _entries(row.event_type, said, known):
            items.append({**empty, **entry, "id": row.id, "incident_id": row.incident_id, "occurred_at": utc(row.created_at),
                          "reason": entry.get("reason") or None,
                          "actor_type": "system" if entry["actor_id"] in ("system", WATCHER, AUTOPILOT) else "person"})
    return sorted(items, key=lambda item: (item["occurred_at"], item["id"]), reverse=True)


@router.get("")
def audit(incident_id: Optional[str] = None, action_id: Optional[str] = None, actor_id: Optional[str] = None,
          kind: Optional[Kind] = None, limit: int = Query(25, ge=1, le=100), cursor: int = Query(0, ge=0),
          store=Depends(get_store)) -> AuditPage:
    """Newest first."""
    wanted = {key: value for key, value in dict(action_id=action_id, actor_id=actor_id, kind=kind).items() if value}
    with store.engine.connect() as db:
        items = [item for item in read(db, incident_id) if all(item[key] == value for key, value in wanted.items())]
    return AuditPage(**page(items, limit, cursor))
