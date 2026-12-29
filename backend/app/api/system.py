from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from ..auth import require_reviewer
from ..schemas import ConfigOut, ReadyOut
from ..v2.access import owner
from ..services.system import get_config, service_health
from ..store import CaseStore
from .deps import get_store
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> Dict[str, str]:
    """The process is up. Says nothing about the database, telemetry or Gemini."""
    return {"status": "ok"}


@router.get("/ready", response_model=ReadyOut, responses=errors(503))
def ready(store: CaseStore = Depends(get_store)) -> ReadyOut:
    """The case database answers, so requests can be served. Telemetry and Gemini are not checked."""
    store.check()
    return ReadyOut()


@router.get("/api/config", response_model=ConfigOut, response_model_exclude_none=True)
def read_config(request: Request, config: Dict[str, Any] = Depends(get_config)) -> Dict[str, Any]:
    """What this backend is connected to. No secrets."""
    # Only the workspace that owns the configured repositories sees their names.
    members = getattr(request.app.state, "v2_members", None)
    if members is not None and members.get(getattr(request.state, "actor", None)) != owner():
        config = {**config, "repositories": {}}
    return config


@router.get("/api/me", responses=errors(*REVIEWER_ERRORS))
def whoami(reviewer: str = Depends(require_reviewer)) -> Dict[str, str]:
    """Lets the UI check a reviewer token and show who is signed in."""
    return {"reviewer": reviewer}


@router.get("/api/health/{service}")
def read_service_health(service: str) -> Dict[str, Any]:
    """The latest sample of each metric for one service, or why there is none."""
    return service_health(service)
