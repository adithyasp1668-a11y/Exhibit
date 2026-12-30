from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Dict, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse

from ..auth import require_reviewer
from ..cases import CaseService, NotFound
from ..gemini_client import available_providers
from ..orchestrator import InvestigationOrchestrator, subscribe, unsubscribe
from ..schemas import AskIn, AskOut, AuditEntry, Impact, Incident, IncidentStatus, ReviewIn
from ..services.copilot import Copilot
from ..store import CaseStore
from .deps import get_cases, get_copilot, get_orchestrator, get_store
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(prefix="/api", tags=["incidents"])

KEEPALIVE_S = 15.0


def requested_provider(provider: Optional[Literal["gemini", "openai"]] = None) -> Optional[str]:
    if provider and provider not in available_providers():
        raise HTTPException(503, "The selected AI provider is not configured on this backend.")
    return provider


@router.get("/incidents", response_model=List[Incident])
def list_incidents(
    response: Response,
    status: Optional[IncidentStatus] = Query(None, description="Only cases in this status"),
    service: Optional[str] = Query(None, max_length=63, description="Only alerts on this service"),
    severity: Optional[str] = Query(None, max_length=50, description="Only alerts with this severity"),
    limit: Optional[int] = Query(None, ge=1, le=200, description="Page size. Without it every match is returned"),
    offset: int = Query(0, ge=0, description="Matches to skip"),
    cases: CaseService = Depends(get_cases),
) -> List[Incident]:
    """Newest first. `X-Total-Count` holds the number of matches before paging."""
    matches = cases.list(status=status, service=service, severity=severity)
    response.headers["X-Total-Count"] = str(len(matches))
    return matches[offset:] if limit is None else matches[offset : offset + limit]


@router.get("/incidents/{incident_id}", response_model=Incident, responses=errors(404))
def get_incident(incident_id: str, cases: CaseService = Depends(get_cases)) -> Incident:
    return cases.view(incident_id)


@router.get("/incidents/{incident_id}/audit", response_model=List[AuditEntry], responses=errors(404))
def get_incident_audit(incident_id: str, cases: CaseService = Depends(get_cases)) -> List[Dict[str, Any]]:
    """The append-only audit trail for this case, including review and action decisions."""
    return cases.audit(incident_id)


@router.post("/incidents/{incident_id}/investigate", response_model=Incident, responses=errors(404, 409))
def start_investigation(
    incident_id: str,
    background_tasks: BackgroundTasks,
    cases: CaseService = Depends(get_cases),
    orchestrator: InvestigationOrchestrator = Depends(get_orchestrator),
    provider: Optional[str] = Depends(requested_provider),
) -> Incident:
    inc = cases.start_investigation(incident_id)
    if provider:
        background_tasks.add_task(orchestrator.investigate, incident_id, provider)
    else:
        background_tasks.add_task(orchestrator.investigate, incident_id)
    background_tasks.add_task(cases.refresh_impact, incident_id)
    return inc


def _sse(event: Dict[str, Any]) -> str:
    return f"data: {json.dumps(event)}\n\n"


async def _investigation_events(cases: CaseService, incident_id: str) -> AsyncIterator[str]:
    # Subscribe before reading the case file, so a step cannot fall between the two.
    # A step seen twice is fine: each carries its step number.
    q = subscribe(incident_id)
    try:
        inc = cases.get(incident_id)
        for entry in inc.tool_log:
            yield _sse(entry.stream_event())
        if inc.status == "failed":
            yield _sse({"type": "error", "message": inc.error})
            return
        if inc.status != "investigating":
            yield _sse({"type": "complete", "status": inc.status})
            return

        while True:
            try:
                evt = await asyncio.wait_for(q.get(), timeout=KEEPALIVE_S)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
                continue
            yield _sse(evt)
            if evt.get("type") in ("complete", "error"):
                break
    finally:
        unsubscribe(incident_id, q)


@router.get("/incidents/{incident_id}/stream", responses=errors(404))
async def stream_investigation(incident_id: str, cases: CaseService = Depends(get_cases)):
    """Server-sent events: the steps so far, then each new one, ending with `complete` or `error`."""
    cases.get(incident_id)  # 404 before the stream opens
    return StreamingResponse(
        _investigation_events(cases, incident_id),
        media_type="text/event-stream",
        # no-transform: otherwise the website compresses the stream and holds every step until the end.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/incidents/{incident_id}/review", response_model=Incident, responses=errors(400, 404, 409, *REVIEWER_ERRORS))
def submit_review(
    incident_id: str,
    payload: ReviewIn,
    reviewer: str = Depends(require_reviewer),
    cases: CaseService = Depends(get_cases),
) -> Incident:
    return cases.record_review(incident_id, payload, reviewer)


@router.post("/incidents/{incident_id}/impact", response_model=Impact, responses=errors(400, 404, 409, *REVIEWER_ERRORS))
def measure_impact(
    incident_id: str, reviewer: str = Depends(require_reviewer), cases: CaseService = Depends(get_cases)
) -> Impact:
    """Counts the failed requests again and saves the result as `impact` on the incident. Exhibit also does this itself
    after each investigation and recovery check."""
    return cases.measure_impact(incident_id, reviewer)


@router.post("/incidents/{incident_id}/ask", response_model=AskOut, responses=errors(404, 500, 503))
def ask_about_incident(incident_id: str, payload: AskIn, copilot: Copilot = Depends(get_copilot),
                       provider: Optional[str] = Depends(requested_provider)) -> AskOut:
    if provider:
        return copilot.ask(incident_id, payload.question, provider)
    return copilot.ask(incident_id, payload.question)


@router.get("/exhibits/{exhibit_id}", responses=errors(404))
def get_exhibit(exhibit_id: str, store: CaseStore = Depends(get_store)) -> Dict[str, Any]:
    """One piece of evidence. Exhibits are written once and never change."""
    exhibit = store.get_exhibit(exhibit_id)
    if not exhibit:
        raise NotFound(f"Exhibit {exhibit_id} not found")
    return exhibit
