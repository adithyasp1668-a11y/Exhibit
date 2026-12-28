"""V2 routes. Only event and service snapshot intake can write. Nothing here can approve or run a recovery."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response

from .. import sessions
from ..auth import require_reviewer
from ..store import CaseStore
from .access import Source, identify_source, load_members, load_sources
from .contract import Event, ServiceSnapshot, load_workflows
from .ledger import EventConflict, Ledger, UnknownWorkflow

ROOT = Path(__file__).resolve().parents[3]
intake = APIRouter(prefix="/api/v2", tags=["v2"])
monitoring = APIRouter(prefix="/api/v2", tags=["v2"])
reading = APIRouter(prefix="/api/v2/transactions", tags=["v2"])


def enabled() -> bool:
    return os.getenv("EXHIBIT_V2", "") == "1"


def mount(app: FastAPI, store: CaseStore) -> None:
    """Reads the V2 settings and adds the routes. A bad setting stops the start instead of losing events later."""
    app.state.v2_sources = load_sources()
    app.state.v2_members = load_members()
    app.state.v2 = Ledger(store.engine)
    directory = os.getenv("EXHIBIT_V2_WORKFLOWS", "")
    if directory:
        app.state.v2.import_workflows(load_workflows(ROOT / directory))
    app.include_router(intake)  # has its own credential, see require_source
    app.include_router(monitoring, dependencies=[Depends(sessions.authorize)])
    app.include_router(reading, dependencies=[Depends(sessions.authorize)])


def require_source(request: Request, authorization: str = Header("")) -> Source:
    if not request.app.state.v2_sources:
        raise HTTPException(503, "No V2 event source is configured")
    source = identify_source(authorization, request.app.state.v2_sources)
    if source is None:
        raise HTTPException(401, "Invalid integration credential", {"WWW-Authenticate": "Bearer"})
    return source


def workspace_of(request: Request, actor: str = Depends(require_reviewer)) -> str:
    workspace = request.app.state.v2_members.get(actor)
    if workspace is None:
        raise HTTPException(403, "Your account is not in a V2 workspace")
    return workspace


@intake.post("/events", status_code=202)
def receive(event: Event, request: Request, source: Source = Depends(require_source)) -> Dict[str, Any]:
    try:
        stored = request.app.state.v2.record(source.workspace, source.name, event)
    except UnknownWorkflow as error:
        raise HTTPException(422, str(error)) from None
    except EventConflict as error:
        raise HTTPException(409, f"{error}. The original evidence is unchanged.") from None
    return {"event_id": event.event_id, "duplicate": not stored}


@reading.get("")
def transactions(request: Request, response: Response, workspace: str = Depends(workspace_of),
                 limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return {"workspace": workspace, **request.app.state.v2.list(workspace, limit, offset)}


@reading.get("/{workflow}/{transaction_id}")
def transaction(workflow: str, transaction_id: str, request: Request, response: Response,
                workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    found = request.app.state.v2.get(workspace, workflow, transaction_id)
    if found is None:
        raise HTTPException(404, "Unknown transaction")
    return found


@intake.post("/service-snapshots", status_code=202)
def receive_snapshot(snapshot: ServiceSnapshot, request: Request, source: Source = Depends(require_source)):
    try:
        stored = request.app.state.v2.record_snapshot(source.workspace, source.name, snapshot)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return {"stored": stored}


@monitoring.get("/service-snapshots")
def service_snapshots(request: Request, response: Response, workspace: str = Depends(workspace_of)):
    response.headers["Cache-Control"] = "no-store"
    return {"sources": request.app.state.v2.snapshots(workspace)}
