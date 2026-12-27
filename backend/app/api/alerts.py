from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header

from ..auth import optional_reviewer
from ..cases import CaseService
from ..schemas import AlertIn, AlertmanagerWebhook, Incident
from .deps import get_cases

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.post("", response_model=Incident)
def submit_alert(
    payload: AlertIn,
    reviewer: Optional[str] = Depends(optional_reviewer),
    cases: CaseService = Depends(get_cases),
) -> Incident:
    """Open an incident by hand. A signed-in submitter is recorded and may not approve its action."""
    return cases.create_incident(payload, submitted_by=reviewer)


@router.post("/alertmanager")
def receive_alertmanager(payload: AlertmanagerWebhook, authorization: str = Header(""), cases: CaseService = Depends(get_cases)) -> Dict[str, List[str]]:
    """Alertmanager webhook receiver. Alerts need a `service` label (see infra/alerts)."""
    from ..case_api import authenticate_sender
    authenticate_sender(authorization)
    return {"created": [inc.id for inc in cases.receive_alertmanager(payload.alerts)]}
