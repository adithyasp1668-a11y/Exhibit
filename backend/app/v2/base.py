"""Small things the V2 modules share: time, digests, refusals and the audit trail."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Dict, Iterable, Optional

from fastapi import HTTPException
from sqlalchemy import insert

from .tables import AuditRow

SYSTEM = "Exhibit"  # stands where a person's name would, for steps that nobody asked for


def now() -> datetime:
    return datetime.now(timezone.utc)


def canonical(value: Any) -> str:
    """The same text for the same content, so it can be compared and signed. ASCII, sorted keys, no spaces."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value: Any) -> str:
    return sha256(canonical(value).encode()).hexdigest()


def need(ok: Any, detail: str, status: int = 409) -> None:
    if not ok:
        raise HTTPException(status, detail)


def failed(checks: Iterable[Dict[str, Any]]) -> str:
    """Every reason at once, so that a person does not find them one by one."""
    return " ".join(check["detail"] for check in checks if not check["ok"])


def check(name: str, ok: Any, good: str, bad: str) -> Dict[str, Any]:
    return {"check": name, "ok": bool(ok), "detail": good if ok else bad}


def note(db: Any, workspace: str, environment: str, actor: str, kind: str, result: str, reason: str = "",
         incident_id: Optional[str] = None, plan_id: Optional[str] = None, **data: Any) -> None:
    """One audit row, in the same database transaction as what it describes. The database refuses to change it."""
    db.execute(insert(AuditRow).values(
        workspace=workspace, environment=environment, incident_id=incident_id, plan_id=plan_id, actor=actor,
        kind=kind, result=result, reason=reason, data=canonical(data), occurred_at=now().isoformat()))
