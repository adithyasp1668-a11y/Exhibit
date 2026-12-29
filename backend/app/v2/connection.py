"""What is connected to a workspace: who may send what, and what really arrived. Reads only, and never shows a key."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional

from fastapi import HTTPException
from sqlalchemy import func, select

from . import base, policy
from .access import Source
from .keys import ApiKey
from .tables import EventRow, ObservationRow, TransactionRow

RECENT = timedelta(minutes=5)
# What each capability needs a credential to be allowed to send.
NEEDS = {"metrics": "service_snapshots", "business_events": "events", "request_checks": "observations", "logs": "observations",
         "traces": "observations", "configuration": "observations"}
KINDS = {"metrics": "metric", "request_checks": "request", "logs": "log", "traces": "trace"}


def _newest(times: Iterable[Optional[str]]) -> Optional[str]:
    return max((time for time in times if time), default=None)


def _status(last: Optional[str]) -> str:
    if last is None:
        return "never"
    return "receiving" if base.now() - datetime.fromisoformat(last) <= RECENT else "quiet"


def describe(engine: Any, workspace: str, environments: Iterable[str], static: Iterable[Source], keys: Iterable[ApiKey],
             snapshots: List[Dict[str, Any]], repositories: List[str]) -> Dict[str, Any]:
    static = [source for source in static if source.workspace == workspace]
    keys = [key for key in keys if key.status == "active"]
    row = ObservationRow
    with engine.connect() as db:
        events = {(source, environment): last for source, environment, last in db.execute(
            select(EventRow.source, TransactionRow.environment, func.max(EventRow.received_at)).join(
                TransactionRow, (TransactionRow.workspace == EventRow.workspace) & (TransactionRow.workflow == EventRow.workflow)
                & (TransactionRow.transaction_id == EventRow.transaction_id),
            ).where(EventRow.workspace == workspace).group_by(EventRow.source, TransactionRow.environment))}
        readings = db.execute(select(
            row.source, row.environment, row.kind, (func.json_extract(row.data, "$.config") != "{}").label("config"),
            func.max(row.received_at).label("last"),
        ).where(row.workspace == workspace).group_by(row.source, row.environment, row.kind, "config")).all()
        # SQLite takes the other columns from the row that holds the maximum.
        newest = db.execute(select(
            row.environment, row.source, row.service, (row.kind == "request").label("request"), row.data,
            func.max(row.observed_at).label("at"),
        ).where(row.workspace == workspace).group_by(row.environment, row.source, row.service, "request")).all()

    def services(environment: str) -> List[Dict[str, Any]]:
        found: Dict[Any, Dict[str, Any]] = {}
        for shot in snapshots:
            for sample in shot["services"] if shot["environment"] == environment else ():
                found[sample["service"], shot["source"]] = {
                    "last_observed_at": shot["sampled_at"], "stale": shot["stale"], "healthy": None}
        for item in sorted(newest, key=lambda item: item.request):  # a request check replaces any other reading
            if item.environment == environment:
                said = json.loads(item.data)
                age = (base.now() - datetime.fromisoformat(item.at)).total_seconds()
                found[item.service, item.source] = {
                    "last_observed_at": item.at, "stale": age > said["fresh_for_s"], "healthy": said["healthy"] if item.request else None}
        return [{"service": service, "source": source, **seen} for (service, source), seen in sorted(found.items())]

    def one(environment: str) -> Dict[str, Any]:
        mine = [("server", None, s.name, list(s.permissions)) for s in static if s.environment == environment]
        mine += [("api_key", key.id, key.source, list(key.permissions)) for key in keys if key.environment == environment]
        shots = {shot["source"]: shot["received_at"] for shot in snapshots if shot["environment"] == environment}
        seen = [item for item in readings if item.environment == environment]

        def last(source: str) -> Optional[str]:
            return _newest([events.get((source, environment)), shots.get(source), *(i.last for i in seen if i.source == source)])

        arrived = {
            "metrics": _newest([*shots.values(), *(i.last for i in seen if i.kind == "metric")]),
            "business_events": _newest(time for (_, where), time in events.items() if where == environment),
            "configuration": _newest(i.last for i in seen if i.config),
            **{name: _newest(i.last for i in seen if i.kind == kind) for name, kind in KINDS.items() if name != "metrics"}}
        capabilities = []
        for name, need in NEEDS.items():
            who = sorted({source for _, _, source, may in mine if need in may})
            missing = "No server-configured source." if need == "observations" else "No credential may send them."
            capabilities.append({"name": name, "granted": bool(who), "last_received_at": arrived[name],
                                 "detail": f"{', '.join(who)} may send them." if who else missing})
        capabilities.append({
            "name": "repository_access", "granted": bool(repositories), "last_received_at": None,
            "detail": f"{len(repositories)} connected, read only." if repositories else "No repository is connected."})
        profile, problem = "observe", ""
        try:
            allowed = policy.find(workspace, environment)
            profile = allowed.mode
            problem = ("The policy does not allow changes." if allowed.mode != "controlled" else
                       "No executor is connected." if allowed.executor is None else
                       "The policy names no service or change." if not (allowed.services and allowed.changes) else "")
        except HTTPException:
            problem = "The policy can't be read, so nothing is allowed."
        capabilities.append({"name": "approved_execution", "granted": not problem, "last_received_at": None,
                             "detail": problem or "After a person approved the exact plan."})
        return {
            "environment": environment, "profile": profile, "capabilities": capabilities, "services": services(environment),
            "sources": [{"source": source, "credential": credential, "key_id": key_id, "may_send": sorted(may),
                         "last_received_at": last(source), "status": _status(last(source))}
                        for credential, key_id, source, may in sorted(mine, key=lambda item: (item[2], item[1] or ""))]}

    return {"workspace": workspace, "environments": [one(environment) for environment in sorted(environments)]}
