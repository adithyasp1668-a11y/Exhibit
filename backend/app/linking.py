"""Finds incidents that share one root cause.

Two incidents are linked without asking anyone only if the records of both name the same rollout:
the same change is in both, a failing request in both involves the service it changed, and the
leading cause of both is that kind of fault in that service. Change records cover the whole cluster,
so a shared change alone proves nothing. The same alerting service or the same diagnosis is only a
suggestion for a reviewer. A reviewer's decision always wins.

Links are worked out from the saved cases each time and never copied into a case. Only the lock on fixes
remembers them, see keep().
Refused orders are left out: each is its own case with its own retry protection.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, NamedTuple, Optional, Set

from pydantic import BaseModel, Field

from . import incomplete
from .schemas import Incident
from .store import CaseStore, Unit
from .tools.window import parse_time

# Without a shared change to pin them together, only alerts this close are worth a reviewer's look.
SUGGEST_WITHIN = timedelta(hours=1)
ORDER_METRIC = "shipment_rejected_after_payment"
MEMORY_LIMIT = "resources.limits.memory"
# "15:03:33 cartservice:LOG_LEVEL (revision 2)" when a record holds several rollouts, else "cartservice:LOG_LEVEL".
_KEY = re.compile(r"^(?:(\d\d:\d\d:\d\d) )?([^:\s]+):(.+?)(?: \(revision (\d+)\))?$")

LinkState = Literal["linked", "suggested", "unlinked"]


class Change(BaseModel):
    """One setting changed by one rollout. Equal only if it is the same rollout."""

    model_config = {"frozen": True}
    service: str
    setting: str
    before: str
    after: str
    revision: int
    changed_at: str  # UTC time of day, as in the change record


class RecordRef(BaseModel):
    incident_id: str
    exhibit_id: str


class RelatedIncident(BaseModel):
    incident_id: str
    alert_name: str
    service: str
    status: str
    firing_time: str
    state: LinkState
    why: List[str]
    change: Optional[Change] = None  # the suspected common cause
    records: List[RecordRef] = Field(default_factory=list)  # what shows it, from both cases
    decided_by: Optional[str] = None  # None: no reviewer has decided
    reason: Optional[str] = None


class _Match(NamedTuple):
    state: LinkState
    why: List[str]
    change: Optional[Change] = None
    records: List[RecordRef] = []


def _cause(inc: Incident) -> Any:
    """What a reviewer settled on, else the leading suggestion. A rejected diagnosis counts for nothing."""
    if inc.status == "rejected":
        return None
    return inc.corrected_cause or next(iter(inc.causes), None)


def _explains(cause: Any, change: Change) -> bool:
    """Whether this change can be that fault. A new log level does not explain slowness."""
    fits = "oom" if change.setting == MEMORY_LIMIT else "bad_config"
    return cause.service == change.service and cause.cause_type == fits


def _ended(inc: Incident) -> Optional[datetime]:
    watched = inc.proposed_action.recovery_watch if inc.proposed_action else None
    return parse_time(watched.healthy_since) if watched and watched.status == "recovered" else None


def _overlap(a: Incident, b: Incident) -> bool:
    starts = parse_time(a.firing_time), parse_time(b.firing_time)
    if None in starts:
        return False
    first, second = (a, b) if starts[0] <= starts[1] else (b, a)
    end = _ended(first)
    return end is None or parse_time(second.firing_time) <= end


def _dependent(a: Incident, b: Incident) -> bool:
    """One service is the other, or calls it directly or through others, in calls that these cases recorded."""
    calls: Dict[str, Set[str]] = {}
    for step in a.tool_log + b.tool_log:
        for edge in step.edges:
            calls.setdefault(edge.caller, set()).add(edge.callee)

    def reaches(start: str, goal: str) -> bool:
        seen, queue = {start}, [start]
        while queue:
            found = calls.get(queue.pop(), set()) - seen
            seen |= found
            queue += found
        return goal in seen

    return reaches(a.service, b.service) or reaches(b.service, a.service)


def _records(store: CaseStore, inc: Incident) -> List[Dict[str, Any]]:
    ids = dict.fromkeys(i for step in inc.tool_log for i in step.exhibits)
    return [record for record in map(store.get_exhibit, ids) if record]


def _changes(records: List[Dict[str, Any]]) -> Dict[Change, str]:
    found: Dict[Change, str] = {}
    for record in records:
        if record.get("type") != "change":
            continue
        for row in record.get("diff", []):
            match = _KEY.match(row["key"])
            if match:
                at, service, setting, revision = match.groups()
                change = Change(service=service, setting=setting, before=row["before"], after=row["after"],
                                revision=int(revision or record["revision"]), changed_at=at or record["timestamp"])
                found.setdefault(change, record["id"])
    return found


def recorded_changes(store: CaseStore, inc: Incident) -> Dict[Change, str]:
    """The rollouts in this case's evidence, each with the ID of the record that shows it."""
    return _changes(_records(store, inc))


def _failing_trace(records: List[Dict[str, Any]], service: str) -> Optional[str]:
    """A saved request with an error in this service, or in a call to it."""
    for record in records:
        for span in record.get("spans", []) if record.get("type") == "trace" else []:
            about = f"{span.get('operation', '')} {span.get('note', '')}".lower()
            if span.get("status") == "error" and (span.get("service") == service or service in about):
                return record["id"]
    return None


def _same_fault(store: CaseStore, a: Incident, b: Incident) -> Optional[_Match]:
    causes = _cause(a), _cause(b)
    if not all(causes) or causes[0].service != causes[1].service:
        return None  # cheap, and spares reading the evidence
    ours, theirs = _records(store, a), _records(store, b)
    mine, other = _changes(ours), _changes(theirs)
    for change in mine:
        if change not in other or not all(_explains(cause, change) for cause in causes):
            continue
        traces = _failing_trace(ours, change.service), _failing_trace(theirs, change.service)
        if all(traces):
            return _Match("linked", [
                f"Both cases recorded the same rollout: {change.service} revision {change.revision} at {change.changed_at} UTC.",
                f"Failing requests in both cases involve {change.service}.",
            ], change, [
                RecordRef(incident_id=a.id, exhibit_id=mine[change]), RecordRef(incident_id=a.id, exhibit_id=traces[0]),
                RecordRef(incident_id=b.id, exhibit_id=other[change]), RecordRef(incident_id=b.id, exhibit_id=traces[1]),
            ])
    return None


def _compare(store: CaseStore, a: Incident, b: Incident) -> Optional[_Match]:
    if not _overlap(a, b) or not _dependent(a, b):
        return None
    found = _same_fault(store, a, b)
    if found:
        return found
    if abs(parse_time(a.firing_time) - parse_time(b.firing_time)) > SUGGEST_WITHIN:
        return None
    why, causes = [], (_cause(a), _cause(b))
    if a.service == b.service:
        why.append(f"Both alerts are about {a.service}.")
    if all(causes) and (causes[0].service, causes[0].cause_type) == (causes[1].service, causes[1].cause_type):
        why.append(f"Both diagnoses blame {causes[0].service}. The records don’t show that it is the same fault.")
    return _Match("suggested", why) if why else None


def can_link(inc: Incident, other: Incident) -> bool:
    return other.id != inc.id and other.data_source == inc.data_source and ORDER_METRIC not in (inc.metric, other.metric)


def related(store: CaseStore, inc: Incident, incidents: Optional[List[Incident]] = None) -> List[RelatedIncident]:
    """Linked incidents first, then suggestions, then the ones a reviewer took apart."""
    decisions = store.link_decisions(inc.id)
    found = []
    for other in store.list_incidents() if incidents is None else incidents:
        if not can_link(inc, other):
            continue
        match, decided = _compare(store, inc, other), decisions.get(other.id)
        if not match and not decided:
            continue
        match = match or _Match("suggested", [])
        found.append(RelatedIncident(
            incident_id=other.id, alert_name=other.alert_name, service=other.service, status=other.status,
            firing_time=other.firing_time, state=decided["state"] if decided else match.state, why=match.why,
            change=match.change, records=match.records, decided_by=decided and decided["actor"], reason=decided and decided["reason"],
        ))
    return sorted(found, key=lambda item: ("linked", "suggested", "unlinked").index(item.state))


def group(store: CaseStore, inc: Incident) -> List[Incident]:
    """Every other incident that is linked to this one, directly or through others."""
    incidents = store.list_incidents()
    by_id = {item.id: item for item in incidents}
    seen, queue = {inc.id}, [by_id.get(inc.id, inc)]
    while queue:
        for item in related(store, queue.pop(), incidents):
            if item.state == "linked" and item.incident_id not in seen:
                seen.add(item.incident_id)
                queue.append(by_id[item.incident_id])
    return [by_id[key] for key in seen - {inc.id}]


# -- one recovery at a time ---------------------------------------------------


def _unfinished(inc: Incident, trail: List[Dict[str, Any]]) -> bool:
    """Whether the last command of a case still has an open result. One that clearly did not help is finished."""
    last = incomplete.last_command(trail)
    if last is None or last.settled:
        return False
    if last.reason == "outcome_unknown":
        return True
    watched = inc.proposed_action.recovery_watch if inc.proposed_action else None
    if last.on_case and watched and watched.status == "watching":
        return True
    result = None
    for row in trail:
        event, payload = row["event"], row["payload"]
        if event == "action_approved" or (event == "step_settled" and payload["result"] == "ran"):
            result = None
        elif event == "recovery_checked" or (event == "recovery_watched" and payload["watch"]["status"] != "unknown"):
            result = event
        elif event == "step_settled":
            result = event
    return result is None


def keep(store: CaseStore, unit: Unit, inc: Incident, running: bool = False) -> None:
    """Save the links of a case that a fix depends on. Call it before the diagnosis changes or a fix starts.

    Links are worked out from the diagnoses, so rejecting one or investigating again makes them disappear.
    What already ran on the cluster does not disappear, and neither may the lock.
    """
    others = group(store, inc)
    if not others or not (running or any(store.list_transactions(incident_id=c.id, kind="execute")[1] for c in (inc, *others))):
        return
    for case, linked in [(inc.id, {o.id for o in others}), *((o.id, {inc.id}) for o in others)]:
        new = linked - _kept(store, case)
        if new:
            unit.audit(case, "incident_links_kept", {"others": sorted(new)})


def _kept(store: CaseStore, incident_id: str) -> Set[str]:
    return {other for row in store.list_audit(incident_id) if row["event"] == "incident_links_kept" for other in row["payload"]["others"]}


def _held_with(store: CaseStore, inc: Incident) -> List[Incident]:
    """The linked cases, and those that were linked when a fix ran. Only a reviewer's unlink ends the second kind."""
    others = {other.id: other for other in group(store, inc)}
    decisions = store.link_decisions(inc.id)
    for key in _kept(store, inc.id) - set(others):
        other = store.get_incident(key)
        if other and decisions.get(key, {}).get("state") != "unlinked":
            others[key] = other
    return list(others.values())


def blocker(store: CaseStore, unit: Unit, inc: Incident, command: str) -> Optional[str]:
    """Why this command must not run now because of a linked case, or None. Call it while holding the write lock."""
    for other in _held_with(store, inc):
        if any(tx.kind == "execute" for tx in unit.running_transactions(other.id)):
            return f"A fix is running on {other.id}, which has the same cause. Wait for its result"
        trail = store.list_audit(other.id)
        if _unfinished(other, trail):
            return f"The fix on {other.id}, which has the same cause, has no confirmed result yet. Settle that first"
        if "rollout undo" in command and _ran(store, other, trail, command):
            return (f"This rollback already ran on {other.id}, which has the same cause. "
                    "Running it again would bring the bad version back. Investigate this incident again")
    return None


def _ran(store: CaseStore, other: Incident, trail: List[Dict[str, Any]], command: str) -> bool:
    settled = {row["payload"].get("transaction_id") for row in trail
               if row["event"] == "step_settled" and row["payload"]["result"] == "ran"}
    return any(tx.command == command and (tx.status == "succeeded" or tx.id in settled)
               for tx in store.list_transactions(incident_id=other.id, kind="execute")[0])
