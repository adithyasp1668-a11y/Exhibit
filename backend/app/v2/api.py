"""V2 routes. Connected systems send data, and people manage the keys for that. Nothing here can approve or run a recovery."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

import httpx
import yaml

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response

from .. import sessions
from ..auth import require_reviewer
from ..store import CaseStore
from . import github_map
from .access import Source, identify_source, load_members, load_sources
from .contract import Event, ServiceSnapshot, load_workflows
from .keys import ApiKey, ApiKeys, CreatedKey, KeyLimit, KeyList, NewKey
from .ledger import EventConflict, Ledger, UnknownWorkflow

ROOT = Path(__file__).resolve().parents[3]
intake = APIRouter(prefix="/api/v2", tags=["v2"])
monitoring = APIRouter(prefix="/api/v2", tags=["v2"])
managing = APIRouter(prefix="/api/v2/keys", tags=["v2"])
reading = APIRouter(prefix="/api/v2/transactions", tags=["v2"])


def enabled() -> bool:
    return os.getenv("EXHIBIT_V2", "") == "1"


def mount(app: FastAPI, store: CaseStore) -> None:
    """Reads the V2 settings and adds the routes. A bad setting stops the start instead of losing events later."""
    app.state.v2_sources = load_sources()
    app.state.v2_members = load_members()
    app.state.v2 = Ledger(store.engine)
    app.state.v2_keys = ApiKeys(store.engine)
    directory = os.getenv("EXHIBIT_V2_WORKFLOWS", "")
    if directory:
        app.state.v2.import_workflows(load_workflows(ROOT / directory))
    app.include_router(intake)  # has its own credential, see require_source
    app.include_router(monitoring, dependencies=[Depends(sessions.authorize)])
    app.include_router(managing, dependencies=[Depends(sessions.authorize)])  # changes need the operator role
    app.include_router(reading, dependencies=[Depends(sessions.authorize)])


def require_source(request: Request, authorization: str = Header("")) -> Source:
    source = identify_source(authorization, request.app.state.v2_sources) or request.app.state.v2_keys.identify(authorization)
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


@managing.get("", response_model=KeyList)
def api_keys(request: Request, response: Response, workspace: str = Depends(workspace_of)):
    response.headers["Cache-Control"] = "no-store"
    return KeyList(workspace=workspace, keys=request.app.state.v2_keys.list(workspace))


@managing.post("", status_code=201, response_model=CreatedKey)
def create_key(wanted: NewKey, request: Request, response: Response, actor: str = Depends(require_reviewer),
               workspace: str = Depends(workspace_of)):
    """The only answer that ever contains the key."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return request.app.state.v2_keys.create(workspace, actor, wanted)
    except KeyLimit as error:
        raise HTTPException(409, str(error)) from None


@managing.post("/{key_id}/revoke", response_model=ApiKey)
def revoke_key(key_id: str, request: Request, response: Response, actor: str = Depends(require_reviewer),
               workspace: str = Depends(workspace_of)):
    response.headers["Cache-Control"] = "no-store"
    revoked = request.app.state.v2_keys.revoke(workspace, key_id, actor)
    if revoked is None:
        raise HTTPException(404, "Unknown API key")
    return revoked


@monitoring.post("/github/service-map")
def github_service_map(response: Response, workspace: str = Depends(workspace_of)):
    response.headers["Cache-Control"] = "no-store"
    repos = github_map.repositories(workspace)
    if not repos:
        raise HTTPException(503, "No GitHub repositories are configured for this workspace.")
    try:
        return github_map.scan(repos)
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        detail = "GitHub could not read the configured repositories."
        raise HTTPException(502, f"{detail} GitHub returned HTTP {status}.") from None
    except (httpx.RequestError, ValueError, KeyError, IndexError, TypeError, yaml.YAMLError, RecursionError):
        raise HTTPException(502, "GitHub scan failed or returned unsupported repository data.") from None
