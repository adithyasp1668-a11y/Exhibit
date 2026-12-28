"""The switch for automatic fixes. The limits live in autopilot_policy.py."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import autopilot_policy as policy
from ..auth import require_reviewer
from ..cases import Conflict
from ..store import CaseStore
from .deps import get_store
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(prefix="/api/autopilot", tags=["autopilot"])


class AutopilotState(BaseModel):
    available: bool  # set up on the backend with EXHIBIT_AUTOPILOT=1
    running: bool
    changed_by: Optional[str] = None
    changed_at: Optional[str] = None
    reason: Optional[str] = None
    limits: List[str]


class SwitchIn(BaseModel):
    reason: str = Field(default="", max_length=2000)


def _state(store: CaseStore) -> AutopilotState:
    last = store.autopilot_switch() if policy.enabled() else None
    given = {key: last[key] for key in ("changed_by", "changed_at", "reason")} if last else {}
    return AutopilotState(available=policy.enabled(), running=policy.running(store), limits=policy.LIMITS, **given)


@router.get("", response_model=AutopilotState)
def autopilot(store: CaseStore = Depends(get_store)) -> AutopilotState:
    return _state(store)


@router.post("/stop", response_model=AutopilotState, responses=errors(409, *REVIEWER_ERRORS))
def stop(body: SwitchIn, actor: str = Depends(require_reviewer), store: CaseStore = Depends(get_store)) -> AutopilotState:
    """Start no further automatic step. A command that is already running finishes, and its recovery is still checked."""
    return _switch(store, False, actor, body.reason)


@router.post("/resume/review", response_model=AutopilotState, responses=errors(409, *REVIEWER_ERRORS))
def resume(body: SwitchIn, actor: str = Depends(require_reviewer), store: CaseStore = Depends(get_store)) -> AutopilotState:
    """Handle alerts that arrive from now on. Older ones stay with people."""
    return _switch(store, True, actor, body.reason)


def _switch(store: CaseStore, on: bool, actor: str, reason: str) -> AutopilotState:
    if not policy.enabled():
        raise Conflict("Automatic fixes are not set up on this backend. Set EXHIBIT_AUTOPILOT=1")
    if policy.running(store) != on:
        store.switch_autopilot(on, actor, reason.strip())
    return _state(store)
