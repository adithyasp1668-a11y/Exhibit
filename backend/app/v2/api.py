"""V2 routes. A source sends evidence with its own credential or API key. Everything else needs a signed-in member of the workspace.

Roles come from sessions.authorize: a route that ends in /review needs a reviewer, any other write needs an operator.
Only POST /plans/{plan_id}/execute reaches a customer's system, and only with a plan that a person approved. The routes
under /sandbox reach a registered test environment.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import httpx
import yaml

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from sqlalchemy import func, select

from .. import autopilot_policy, sessions
from ..auth import require_reviewer
from ..store import CaseStore
from ..tools import source as source_code
from . import base, connection, github_map, policy, sandbox
from .access import ConfigError, Source, identify_source, load_members, load_sources, may_review
from .contract import (
    Accepted, AuditPage, Closing, ConnectionOut, Decision, EnvironmentList, Event, Execution, IncidentDetail, IncidentPage, Observation, OutcomeIn,
    PlanIn, PlanOut, PlanPage, PolicyOut, Problem, Resolution, ResolutionPage, Review, ServiceSnapshot, Settlement, SnapshotList, TransactionDetail,
    TransactionPage, load_workflows,
)
from .incidents import Incidents, load_investigator
from .github_app import AuthorizationResult, GitHubApps, InstallRequest
from .keys import ApiKey, ApiKeys, CreatedKey, KeyLimit, KeyList, NewKey
from .memory import load_module
from .ledger import EventConflict, Ledger, UnknownWorkflow
from .plans import Plans
from .tables import AuditRow, IncidentRow, TransactionRow

ROOT = Path(__file__).resolve().parents[3]


def problems(*codes: int) -> Dict[Any, Any]:
    return {code: {"model": Problem} for code in codes}


intake = APIRouter(prefix="/api/v2", tags=["v2 sources"], responses=problems(401, 403, 409, 422))
reading = APIRouter(prefix="/api/v2", tags=["v2"], responses=problems(401, 403, 404, 422))
deciding = APIRouter(prefix="/api/v2", tags=["v2 decisions"], responses=problems(401, 403, 404, 409, 422, 503))
monitoring = APIRouter(prefix="/api/v2", tags=["v2"], responses=problems(401, 403, 502, 503))
managing = APIRouter(prefix="/api/v2/keys", tags=["v2 keys"], responses=problems(401, 403, 404, 409, 422))


def enabled() -> bool:
    return os.getenv("EXHIBIT_V2", "") == "1"


def mount(app: FastAPI, store: CaseStore) -> None:
    """Reads the V2 settings and adds the routes. A bad setting stops the start instead of losing events later."""
    if autopilot_policy.enabled():
        raise ConfigError("V2 needs a person for every change. Unset EXHIBIT_AUTOPILOT to use EXHIBIT_V2")
    app.state.v2_sources = load_sources()
    app.state.v2_members = members = load_members()
    policy.read()
    sandbox.read()
    investigator, memory = load_investigator(), load_module()
    app.state.v2 = Ledger(store.engine)
    app.state.v2_incidents = Incidents(app.state.v2, investigator, memory)
    app.state.v2_plans = Plans(app.state.v2_incidents, lambda actor, workspace: may_review(members, actor, workspace))
    app.state.v2_experiments = sandbox.Experiments(store.engine)
    app.state.v2_work = {"v2-investigations": app.state.v2_incidents.investigate, "v2-changes": app.state.v2_plans.follow_up,
                         "v2-experiments": app.state.v2_experiments.follow_up}
    app.state.v2_keys = ApiKeys(store.engine)
    app.state.v2_github = GitHubApps(store.engine)
    directory = os.getenv("EXHIBIT_V2_WORKFLOWS", "")
    if directory:
        app.state.v2.import_workflows(load_workflows(ROOT / directory))
    app.include_router(intake)  # has its own credential, see require_source
    for router in (reading, deciding, monitoring, managing):
        app.include_router(router, dependencies=[Depends(sessions.authorize), Depends(no_store)])


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def require_source(request: Request, authorization: str = Header("")) -> Source:
    static = identify_source(authorization, request.app.state.v2_sources)
    if static is not None:
        return static
    key_source = request.app.state.v2_keys.identify(authorization)
    if key_source is None:
        raise HTTPException(401, "Invalid integration credential", {"WWW-Authenticate": "Bearer"})
    reserved = {(s.workspace, s.name) for s in request.app.state.v2_sources.values()}
    if (key_source.workspace, key_source.name) in reserved:
        raise HTTPException(403, "This API key conflicts with a server-configured source.")
    return key_source


def require_observer(request: Request, authorization: str = Header(""), source: Source = Depends(require_source)) -> Source:
    """A reading can prove that a change worked, and an operator can create an API key. So a key may not send readings."""
    if identify_source(authorization, request.app.state.v2_sources) is None:
        raise HTTPException(403, "An API key can't send observations. The source has to be in the server's settings.")
    return source


def permitted(source: Source, what: str) -> None:
    if what not in source.permissions:
        raise HTTPException(403, f"This API key may not send {what.replace('_', ' ')}.")


def workspace_of(request: Request, actor: str = Depends(require_reviewer)) -> str:
    workspace = request.app.state.v2_members.get(actor)
    if workspace is None:
        raise HTTPException(403, "Your account is not assigned to an Exhibit workspace")
    return workspace


# --- sources ---


@intake.post("/events", status_code=202)
def receive(event: Event, request: Request, source: Source = Depends(require_source)) -> Dict[str, Any]:
    permitted(source, "events")
    try:
        stored = request.app.state.v2.record(source.workspace, source.name, event, source.environment)
    except UnknownWorkflow as error:
        raise HTTPException(422, str(error)) from None
    except EventConflict as error:
        raise HTTPException(409, f"{error}. The original evidence is unchanged.") from None
    return {"event_id": event.event_id, "duplicate": not stored}


@intake.post("/observations", status_code=202)
def observe(observation: Observation, request: Request, source: Source = Depends(require_observer)) -> Accepted:
    try:
        stored = request.app.state.v2.observe(source.workspace, source.name, source.environment, observation)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except EventConflict as error:
        raise HTTPException(409, f"{error}. The original evidence is unchanged.") from None
    return Accepted(evidence_id=f"observation:{source.name}/{observation.evidence_id}", duplicate=not stored)


@intake.post("/service-snapshots", status_code=202)
def receive_snapshot(snapshot: ServiceSnapshot, request: Request, source: Source = Depends(require_source)):
    permitted(source, "service_snapshots")
    try:
        stored = request.app.state.v2.record_snapshot(source.workspace, source.name, snapshot, source.environment)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return {"stored": stored}


# --- reading ---

Limit, Offset = Query(100, ge=1, le=200), Query(0, ge=0)


@reading.get("/service-snapshots", response_model=SnapshotList)
def service_snapshots(request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return {"sources": request.app.state.v2_incidents.snapshots(workspace)}


def _environments(request: Request, workspace: str) -> List[str]:
    found = {source.environment for source in request.app.state.v2_sources.values() if source.workspace == workspace}
    try:
        found |= {entry.environment for entry in policy.read() if entry.workspace == workspace}
    except ConfigError:
        pass  # an unreadable policy must not hide the rest
    found |= {key.environment for key in request.app.state.v2_keys.list(workspace) if key.status == "active"}
    with request.app.state.store.engine.connect() as db:
        for table in (TransactionRow, IncidentRow):
            found.update(db.scalars(select(table.environment).where(table.workspace == workspace).distinct()))
    return sorted(found)


@reading.get("/environments", response_model=EnvironmentList)
def environments(request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    """Those with a policy, a source, a key, a transaction or an incident. GET /policy/{environment} says what is allowed there."""
    return {"workspace": workspace, "items": _environments(request, workspace)}


@reading.get("/connection", response_model=ConnectionOut)
def connected(request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    """Who may send what, what the policy allows, and what really arrived. Never contains a key."""
    state = request.app.state
    repositories = [*state.v2_github.info(workspace)["repositories"], *github_map.repositories(workspace)]
    return connection.describe(state.store.engine, workspace, _environments(request, workspace), state.v2_sources.values(),
                               state.v2_keys.list(workspace), state.v2.snapshots(workspace), list(dict.fromkeys(repositories)))


@reading.get("/resolutions", response_model=ResolutionPage)
def resolutions(request: Request, workspace: str = Depends(workspace_of), limit: int = Limit, offset: int = Offset,
                environment: Optional[str] = Query(None, max_length=64)) -> Dict[str, Any]:
    """Changes that a source proved to work, also those that were withdrawn since. Newest first."""
    return {"workspace": workspace, **request.app.state.v2_incidents.memory.list(workspace, limit, offset, environment)}


@reading.get("/resolutions/{resolution_id}", response_model=Resolution)
def resolution(resolution_id: str, request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_incidents.memory.get(workspace, resolution_id)


@reading.get("/sandbox", response_model=sandbox.SandboxOut, responses=problems(503))
def sandboxes(request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    """The registered scenarios as the adapter describes them. `enabled` is false when nothing is registered."""
    return request.app.state.v2_experiments.offered(workspace, request.state.actor)


@reading.get("/sandbox/experiments", response_model=sandbox.ExperimentPage)
def experiments(request: Request, workspace: str = Depends(workspace_of), limit: int = Limit, offset: int = Offset) -> Dict[str, Any]:
    return {"workspace": workspace, **request.app.state.v2_experiments.list(workspace, limit, offset)}


@reading.get("/sandbox/experiments/{experiment_id}", response_model=sandbox.Experiment)
def experiment(experiment_id: str, request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_experiments.get(workspace, experiment_id)


@reading.get("/transactions", response_model=TransactionPage)
def transactions(request: Request, workspace: str = Depends(workspace_of), limit: int = Limit, offset: int = Offset,
                 state: Optional[List[Literal["complete", "incomplete", "in_progress", "uncertain"]]] = Query(None),
                 environment: Optional[str] = Query(None, max_length=64)) -> Dict[str, Any]:
    """?state=incomplete&state=uncertain lists the transactions that somebody has to look at."""
    return {"workspace": workspace, **request.app.state.v2.list(workspace, limit, offset, state, environment)}


@reading.get("/transactions/{workflow}/{transaction_id}", response_model=TransactionDetail)
def transaction(workflow: str, transaction_id: str, request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    found = request.app.state.v2.get(workspace, workflow, transaction_id)
    if found is None:
        raise HTTPException(404, "Unknown transaction")
    return found


@reading.get("/incidents", response_model=IncidentPage)
def incidents(request: Request, workspace: str = Depends(workspace_of), limit: int = Limit, offset: int = Offset,
              status: Optional[Literal["open", "closed"]] = None,
              environment: Optional[str] = Query(None, max_length=64)) -> Dict[str, Any]:
    return {"workspace": workspace, **request.app.state.v2_incidents.list(workspace, limit, offset, status, environment)}


def _incident(request: Request, workspace: str, incident_id: str) -> Dict[str, Any]:
    return {**request.app.state.v2_incidents.detail(workspace, incident_id),
            "plans": request.app.state.v2_plans.list(workspace, 200, 0, request.state.actor, incident_id)["items"]}


@reading.get("/incidents/{incident_id}", response_model=IncidentDetail)
def incident(incident_id: str, request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return _incident(request, workspace, incident_id)


@reading.get("/plans", response_model=PlanPage)
def plans(request: Request, workspace: str = Depends(workspace_of), limit: int = Limit, offset: int = Offset,
          incident_id: Optional[str] = Query(None, max_length=64)) -> Dict[str, Any]:
    return {"workspace": workspace, **request.app.state.v2_plans.list(workspace, limit, offset, request.state.actor, incident_id)}


@reading.get("/plans/{plan_id}", response_model=PlanOut)
def plan(plan_id: str, request: Request, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_plans.get(workspace, plan_id, request.state.actor)


@reading.get("/policy/{environment}", response_model=PolicyOut, responses=problems(503))
def current_policy(environment: str, workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    """What is allowed right now. An unknown environment is read-only, like one without a policy."""
    try:
        found = policy.find(workspace, environment)
    except ValueError:
        raise HTTPException(422, "environment: not a valid name") from None
    return {**found.model_dump(exclude={"workspace", "executor"}), "executor_connected": found.executor is not None,
            "policy_revision": found.revision}


@reading.get("/audit", response_model=AuditPage)
def audit(request: Request, workspace: str = Depends(workspace_of), limit: int = Limit, offset: int = Offset,
          incident_id: Optional[str] = Query(None, max_length=64),
          plan_id: Optional[str] = Query(None, max_length=64)) -> Dict[str, Any]:
    """Newest first. Nothing in it can be changed or deleted."""
    mine = AuditRow.workspace == workspace
    for column, value in ((AuditRow.incident_id, incident_id), (AuditRow.plan_id, plan_id)):
        if value:
            mine &= column == value
    with request.app.state.store.engine.connect() as db:
        rows = db.execute(select(AuditRow).where(mine).order_by(AuditRow.id.desc()).limit(limit).offset(offset)).all()
        total = db.scalar(select(func.count()).select_from(AuditRow).where(mine))
    return {"workspace": workspace, "total": total, "items": [
        {**{key: getattr(row, key) for key in (
            "id", "occurred_at", "environment", "incident_id", "plan_id", "actor", "kind", "result", "reason")},
         "data": json.loads(row.data),
         "actor_type": "source" if row.kind == "transaction" and row.result == "refused" else
         "system" if row.actor == base.SYSTEM else "person"} for row in rows]}


# --- a person decides ---


@deciding.post("/transactions/{workflow}/{transaction_id}/review", response_model=TransactionDetail)
def settle_transaction(workflow: str, transaction_id: str, body: OutcomeIn, request: Request,
                       actor: str = Depends(require_reviewer), workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    request.app.state.v2.settle(workspace, workflow, transaction_id, body, actor)
    return request.app.state.v2.get(workspace, workflow, transaction_id)


@deciding.post("/incidents/{incident_id}/review", response_model=IncidentDetail)
def review_incident(incident_id: str, body: Review, request: Request, actor: str = Depends(require_reviewer),
                    workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    request.app.state.v2_incidents.review(workspace, incident_id, body, actor)
    return _incident(request, workspace, incident_id)


@deciding.post("/incidents/{incident_id}/close", response_model=IncidentDetail)
def close_incident(incident_id: str, body: Closing, request: Request, actor: str = Depends(require_reviewer),
                   workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    request.app.state.v2_incidents.close(workspace, incident_id, body, actor)
    return _incident(request, workspace, incident_id)


@deciding.post("/incidents/{incident_id}/plans", response_model=PlanOut, status_code=201)
def propose(incident_id: str, body: PlanIn, request: Request, actor: str = Depends(require_reviewer),
            workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_plans.propose(workspace, incident_id, body, actor)


@deciding.post("/plans/{plan_id}/review", response_model=PlanOut)
def review_plan(plan_id: str, body: Decision, request: Request, actor: str = Depends(require_reviewer),
                workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_plans.decide(workspace, plan_id, body, actor)


@deciding.post("/plans/{plan_id}/execute", response_model=PlanOut, status_code=202)
def execute(plan_id: str, body: Execution, request: Request, actor: str = Depends(require_reviewer),
            workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    """Sends an approved plan once. Calling it again only answers where the plan stands."""
    return request.app.state.v2_plans.execute(workspace, plan_id, body, actor)


@deciding.post("/plans/{plan_id}/verify", response_model=PlanOut)
def verify(plan_id: str, request: Request, actor: str = Depends(require_reviewer),
           workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_plans.verify(workspace, plan_id, actor)


@deciding.post("/plans/{plan_id}/reconcile", response_model=PlanOut)
def reconcile(plan_id: str, body: Settlement, request: Request, actor: str = Depends(require_reviewer),
              workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_plans.reconcile(workspace, plan_id, body, actor)


@deciding.post("/sandbox/experiments", response_model=sandbox.Experiment, status_code=202)
def start_experiment(body: sandbox.ExperimentIn, request: Request, actor: str = Depends(require_reviewer),
                     workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    """Asks Member 4's adapter for one registered fault, with an end. Needs the roles operator and lab_operator."""
    return request.app.state.v2_experiments.start(workspace, body, actor)


@deciding.post("/sandbox/experiments/{experiment_id}/stop", response_model=sandbox.Experiment, status_code=202)
def stop_experiment(experiment_id: str, request: Request, actor: str = Depends(require_reviewer),
                    workspace: str = Depends(workspace_of)) -> Dict[str, Any]:
    return request.app.state.v2_experiments.stop(workspace, experiment_id, actor)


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
        reserved = {s.name for s in request.app.state.v2_sources.values() if s.workspace == workspace}
        return request.app.state.v2_keys.create(workspace, actor, wanted, reserved=reserved)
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


@monitoring.get("/github/connection")
def github_connection(request: Request, workspace: str = Depends(workspace_of)):
    return request.app.state.v2_github.info(workspace)


def browser_session(request: Request) -> str:
    sessions.current(request)
    return request.cookies[sessions.COOKIE]


@monitoring.post("/github/authorize")
def github_authorize(body: InstallRequest, request: Request, workspace: str = Depends(workspace_of),
                     session: str = Depends(browser_session)):
    return request.app.state.v2_github.authorize(workspace, request.state.actor, session, body.installation_id)


@monitoring.post("/github/complete")
def github_complete(body: AuthorizationResult, request: Request, workspace: str = Depends(workspace_of),
                    session: str = Depends(browser_session)):
    try:
        return request.app.state.v2_github.complete(workspace, request.state.actor, session, body)
    except httpx.HTTPStatusError as error:
        if error.response.status_code in (401, 403, 404):
            raise HTTPException(403, "GitHub did not grant access to this installation.") from None
        raise HTTPException(502, "GitHub authorization could not be checked.") from None
    except (httpx.RequestError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "GitHub authorization could not be checked.") from None


@monitoring.delete("/github/connection", status_code=204)
def github_disconnect(request: Request, workspace: str = Depends(workspace_of)):
    request.app.state.v2_github.disconnect(workspace)


@monitoring.post("/github/service-map")
def github_service_map(request: Request, workspace: str = Depends(workspace_of)):
    app = request.app.state.v2_github
    binding = app.binding(workspace)
    try:
        if binding:
            repos, token = app.scan_context(binding)
            result = github_map.scan(repos, token=token)
            if app.binding(workspace) != binding:
                raise HTTPException(409, "GitHub connection changed during the scan.")
            return result
        repos = github_map.repositories(workspace)
        own = os.getenv("EXHIBIT_WORKSPACE", "").strip() or "default"
        if not repos and workspace == own and source_code.repositories():
            return github_map.scan_with_git(list(dict.fromkeys(source_code.repositories().values()))[:4])
        if not repos:
            raise HTTPException(503, "Connect GitHub or configure repositories for this workspace.")
        return github_map.scan(repos)
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        detail = "GitHub could not read the configured repositories."
        raise HTTPException(502, f"{detail} GitHub returned HTTP {status}.") from None
    except subprocess.SubprocessError:
        raise HTTPException(502, "GitHub could not be read. Try again.") from None
    except OSError:
        raise HTTPException(503, "GitHub App signing key is unavailable.") from None
    except (httpx.RequestError, ValueError, KeyError, IndexError, TypeError, yaml.YAMLError, RecursionError):
        raise HTTPException(502, "GitHub scan failed or returned unsupported repository data.") from None
