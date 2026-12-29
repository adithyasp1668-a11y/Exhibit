"""Controlled faults in an isolated environment. Off unless EXHIBIT_V2_SANDBOX names a file, which is the allowlist:

    - workspace: customworks
      environment: staging
      scenarios: [CONFIG_PORT_MISMATCH]
      max_duration_s: 300
      adapter: {url: "http://127.0.0.1:8780", token_env: EXHIBIT_V2_SANDBOX_TOKEN}

A person starts a registered scenario by its name. Exhibit sends that name, an ID and an end to Member 4's adapter and
nothing else, so no command, address or target can be passed on. The investigator is never told about an experiment.
The file is read again for every step, so removing an entry stops new experiments at once.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from typing import Annotated, Any, Dict, List, Literal, Optional
from uuid import uuid4

import httpx
import yaml
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, ValidationError, field_validator
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError

from ..sessions import roles_for
from ..tools.redact import redact_text
from . import base, policy
from .access import ConfigError
from .contract import Reason, Slug, describe
from .executor import REFUSED
from .tables import ExperimentRow, IncidentRow

ANSWER_S = 10
STARTING = timedelta(seconds=2 * ANSWER_S)  # as long as an order may still be on its way
transport: Optional[httpx.BaseTransport] = None  # tests put a stand-in here
ScenarioId = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")]
Duration = Annotated[StrictInt, Field(ge=30, le=900)]


class Sandbox(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    workspace: Slug
    environment: Slug
    scenarios: List[ScenarioId] = Field(min_length=1, max_length=20)
    max_duration_s: Duration = 300
    adapter: policy.Executor

    @field_validator("environment")
    @classmethod
    def _isolated(cls, value: str) -> str:
        if re.search("prod|live", value):
            raise ValueError("faults are never allowed in a production environment")
        return value


# --- what the adapter gets and answers ---

class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: ScenarioId
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(max_length=500)
    baseline_healthy: StrictBool
    baseline_detail: str = Field(default="", max_length=300)


class Scenarios(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenarios: List[Scenario] = Field(max_length=50)


class ExperimentOrder(BaseModel):
    reconcile_checkout: StrictBool = False
    model_config = ConfigDict(extra="forbid")
    experiment_id: str
    workspace: str
    environment: str
    scenario_id: ScenarioId
    duration_s: Duration
    ends_at: str


class ExperimentState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experiment_id: str
    state: Literal["running", "stopping", "cleaned_up", "cleanup_failed"]
    detail: str = Field(default="", max_length=300)


# --- what a person sends and sees ---

class ExperimentIn(BaseModel):
    reconcile_checkout: StrictBool = False
    model_config = ConfigDict(extra="forbid")
    environment: Slug
    scenario_id: ScenarioId
    duration_s: Duration
    reason: Reason
    authorize: Literal[True] = Field(description="The person confirms that this fault may be injected now")


class Experiment(BaseModel):
    experiment_id: str
    environment: str
    scenario_id: str
    state: Literal["running", "stopping", "cleaned_up", "refused", "unknown", "cleanup_failed"]
    detail: str
    reason: str
    authorized_by: str
    started_at: str
    ends_at: str
    finished_at: Optional[str]
    incident_ids: List[str]  # opened in this environment while it ran. A match in time, not a proven cause


class ExperimentPage(BaseModel):
    workspace: str
    items: List[Experiment]
    total: int


class SandboxEnvironment(BaseModel):
    environment: str
    available: bool
    detail: str
    max_duration_s: int
    scenarios: List[Scenario]


class SandboxOut(BaseModel):
    enabled: bool
    may_start: bool
    environments: List[SandboxEnvironment]


def read() -> List[Sandbox]:
    name = os.getenv("EXHIBIT_V2_SANDBOX", "")
    if not name:
        return []
    path = policy.ROOT / name
    try:
        rows = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ConfigError(f"{path.name}: must be a list of environments")
        found = [Sandbox.model_validate(row) for row in rows]
    except ValidationError as error:
        raise ConfigError(f"{path.name}: {describe(error.errors())}") from None
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ConfigError(f"{path.name}: cannot be read ({type(error).__name__})") from None
    if len({(s.workspace, s.environment) for s in found}) != len(found):
        raise ConfigError(f"{path.name}: an environment is listed twice")
    executors = {entry.executor.token() for entry in policy.read() if entry.executor}
    if any(entry.adapter.token() in executors for entry in found):
        raise ConfigError(f"{path.name}: the adapter needs another token than the executor")
    return found


def registered(workspace: str) -> List[Sandbox]:
    try:
        return [entry for entry in read() if entry.workspace == workspace]
    except ConfigError as error:
        raise HTTPException(503, str(error)) from None


def _call(entry: Sandbox, method: str, path: str, body: Any = None) -> httpx.Response:
    with httpx.Client(transport=transport, timeout=ANSWER_S, trust_env=False, follow_redirects=False) as client:
        return client.request(method, entry.adapter.url.rstrip("/") + "/v2/sandbox/" + path, json=body,
                              headers={"Authorization": f"Bearer {entry.adapter.token()}"})


def _state(experiment_id: str, answer: httpx.Response) -> ExperimentState:
    """Raises when the answer cannot be used, because then nobody knows what happened."""
    found = ExperimentState.model_validate(answer.raise_for_status().json())
    if found.experiment_id != experiment_id:
        raise ValueError("another experiment")
    return found


def scenarios(entry: Sandbox) -> List[Scenario]:
    """Only those on the allowlist, whatever else the adapter offers."""
    try:
        found = Scenarios.model_validate(_call(entry, "GET", "scenarios").raise_for_status().json()).scenarios
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, f"The sandbox of {entry.environment} does not answer. Nothing was started.") from None
    return [item.model_copy(update={name: redact_text(getattr(item, name)) for name in ("title", "description", "baseline_detail")})
            for item in found if item.scenario_id in entry.scenarios]


class Experiments:
    def __init__(self, engine: Any) -> None:
        self._engine = engine

    def _write(self) -> Any:
        return self._engine.execution_options(writes=True).begin()

    @staticmethod
    def _may_start(actor: str) -> bool:
        return {"operator", "lab_operator"} <= set(roles_for(actor))

    def offered(self, workspace: str, actor: str) -> Dict[str, Any]:
        found = []
        for entry in registered(workspace):
            shown = {"environment": entry.environment, "max_duration_s": entry.max_duration_s,
                     "available": True, "detail": "", "scenarios": []}
            try:
                shown["scenarios"] = scenarios(entry)
            except HTTPException as error:
                shown.update(available=False, detail=str(error.detail))
            found.append(shown)
        return {"enabled": bool(found), "may_start": bool(found) and self._may_start(actor), "environments": found}

    def start(self, workspace: str, given: ExperimentIn, actor: str) -> Dict[str, Any]:
        base.need(self._may_start(actor), "Injecting a fault needs the roles operator and lab_operator.", 403)
        entry = next((item for item in registered(workspace) if item.environment == given.environment), None)
        base.need(entry, f"{given.environment} is not registered as a sandbox.")
        base.need(given.scenario_id in entry.scenarios, "This scenario is not registered for this sandbox.")
        if given.reconcile_checkout:
            base.need((workspace, given.environment) == ("customworks", "staging") and
                      given.scenario_id in {"ORDER_CONFIRMATION_FAILURE", "DUPLICATE_CHECKOUT", "DEPENDENCY_TIMEOUT"},
                      "Only the disposable checkout ledger supports this action.")
        base.need(given.duration_s <= entry.max_duration_s, f"An experiment here may last {entry.max_duration_s} seconds at most.")
        scenario = next((item for item in scenarios(entry) if item.scenario_id == given.scenario_id), None)
        base.need(scenario, "The sandbox does not offer this scenario.")
        base.need(scenario.baseline_healthy, "The sandbox is not healthy, so an experiment would prove nothing.")
        experiment, at = str(uuid4()), base.now()
        ends = (at + timedelta(seconds=given.duration_s)).isoformat()
        order = ExperimentOrder(experiment_id=experiment, workspace=workspace, environment=given.environment,
                                scenario_id=given.scenario_id, duration_s=given.duration_s, ends_at=ends,
                                reconcile_checkout=given.reconcile_checkout)
        try:
            with self._write() as db:  # saved before it is sent, so a crash never hides a running fault
                db.execute(insert(ExperimentRow).values(
                    id=experiment, workspace=workspace, environment=given.environment, scenario_id=given.scenario_id, state="unknown",
                    detail="It is being started.", reason=given.reason, authorized_by=actor, started_at=at.isoformat(), ends_at=ends))
                self._note(db, workspace, given.environment, actor, "authorized", given.reason, experiment,
                           scenario_id=given.scenario_id, reconcile_checkout=given.reconcile_checkout)
        except IntegrityError:
            raise HTTPException(409, f"Another experiment in {given.environment} is not finished yet.") from None
        try:
            answer = _call(entry, "POST", "experiments", order.model_dump(exclude_defaults=True))
            if answer.status_code in REFUSED:
                self._settle(experiment, "refused", f"The sandbox refused it (HTTP {answer.status_code}).")
            else:
                found = _state(experiment, answer)
                self._settle(experiment, found.state, found.detail)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            self._settle(experiment, "refused", "The sandbox could not be reached, so nothing was started.")
        except (httpx.HTTPError, ValueError):
            self._settle(experiment, "unknown", "The answer of the sandbox was lost.")
        return self.get(workspace, experiment)

    def stop(self, workspace: str, experiment_id: str, actor: str) -> Dict[str, Any]:
        """Anybody with the operator role may end a fault. Only starting one needs more."""
        with self._write() as db:
            row = self._row(db, workspace, experiment_id)
            if not row.finished_at:
                self._note(db, workspace, row.environment, actor, "stop_requested", "", experiment_id)
        if not row.finished_at:
            self._ask(row, stop=True)
        return self.get(workspace, experiment_id)

    def follow_up(self) -> None:
        """Without a click: asks how experiments stand, and for the cleanup of those whose time is over."""
        with self._engine.connect() as db:
            rows = db.execute(select(ExperimentRow).where(ExperimentRow.finished_at.is_(None))).all()
        for row in rows:
            if base.now() - datetime.fromisoformat(row.started_at) >= STARTING:
                self._ask(row, stop=base.now() >= datetime.fromisoformat(row.ends_at))

    def _ask(self, row: Any, stop: bool) -> None:
        try:
            entry = next((item for item in read() if (item.workspace, item.environment) == (row.workspace, row.environment)), None)
            if entry is None:
                self._settle(row.id, "unknown", "This sandbox is no longer registered, so it can't be asked.")
                return
            answer = _call(entry, "POST", f"experiments/{row.id}/stop") if stop else _call(entry, "GET", f"experiments/{row.id}")
            if answer.status_code == 404:
                # The adapter refuses an order whose time is over, so after that it can't begin any more.
                over = base.now() >= datetime.fromisoformat(row.ends_at)
                self._settle(row.id, "refused" if over else "unknown",
                             "The sandbox never started it." if over else "The sandbox has no record of it yet.")
                return
            found = _state(row.id, answer)
            self._settle(row.id, found.state, found.detail)
        except (httpx.HTTPError, ValueError):  # a ConfigError is a ValueError
            self._settle(row.id, "unknown", "The sandbox does not answer, so nobody knows whether the fault is still there.")

    def _settle(self, experiment_id: str, state: str, detail: str) -> None:
        with self._write() as db:
            row = db.execute(select(ExperimentRow).where(ExperimentRow.id == experiment_id)).first()
            detail = redact_text(detail)
            if row.finished_at or (row.state, row.detail) == (state, detail):
                return
            over = state in ("cleaned_up", "refused")
            db.execute(update(ExperimentRow).where(ExperimentRow.id == experiment_id).values(
                state=state, detail=detail, finished_at=base.now().isoformat() if over else None))
            if row.state != state:
                self._note(db, row.workspace, row.environment, base.SYSTEM, state, detail, experiment_id)

    @staticmethod
    def _note(db: Any, workspace: str, environment: str, actor: str, result: str, reason: str, experiment_id: str, **data: Any) -> None:
        base.note(db, workspace, environment, actor, "sandbox", result, reason, experiment_id=experiment_id, **data)

    # -- reading ------------------------------------------------------------------------------

    @staticmethod
    def _row(db: Any, workspace: str, experiment_id: str) -> Any:
        row = db.execute(select(ExperimentRow).where(
            ExperimentRow.workspace == workspace, ExperimentRow.id == experiment_id)).first()
        base.need(row, "Unknown experiment", 404)
        return row

    @staticmethod
    def _view(db: Any, row: Any) -> Dict[str, Any]:
        opened = (IncidentRow.workspace == row.workspace) & (IncidentRow.environment == row.environment) & (
            IncidentRow.opened_at >= row.started_at)
        if row.finished_at:
            opened &= IncidentRow.opened_at <= row.finished_at
        return {"experiment_id": row.id, **{name: getattr(row, name) for name in (
                    "environment", "scenario_id", "state", "detail", "reason", "authorized_by", "started_at", "ends_at", "finished_at")},
                "incident_ids": [] if row.state == "refused" else db.scalars(
                    select(IncidentRow.id).where(opened).order_by(IncidentRow.opened_at).limit(20)).all()}

    def get(self, workspace: str, experiment_id: str) -> Dict[str, Any]:
        with self._engine.connect() as db:
            return self._view(db, self._row(db, workspace, experiment_id))

    def list(self, workspace: str, limit: int, offset: int) -> Dict[str, Any]:
        mine = ExperimentRow.workspace == workspace
        with self._engine.connect() as db:
            rows = db.execute(select(ExperimentRow).where(mine).order_by(
                ExperimentRow.started_at.desc(), ExperimentRow.id).limit(limit).offset(offset)).all()
            return {"items": [self._view(db, row) for row in rows],
                    "total": db.scalar(select(func.count()).select_from(ExperimentRow).where(mine))}
