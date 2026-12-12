"""Fault controls for demos. Mounted only when EXHIBIT_SIMULATOR_URL is set.

The UI talks to these instead of the simulator directly. They change the simulated
cluster only, and nothing here is given to Gemini: an injected fault reaches the
investigation as telemetry, like any other fault.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .action_gate import simulator_url

router = APIRouter(prefix="/api/sim", tags=["simulator"])


def _forward(method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
    base = simulator_url()
    if not base:
        raise HTTPException(status_code=404, detail="The cluster simulator is not in use")
    try:
        resp = httpx.request(method, f"{base}{path}", json=body, timeout=10.0)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"The cluster simulator did not answer: {exc}")
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail", "Simulator error"))
    return resp.json()


class InjectIn(BaseModel):
    scenario_id: str = Field(..., pattern=r"^[A-Z]\d{2}$")


class OutageIn(BaseModel):
    source: str = Field(..., pattern=r"^(prometheus|jaeger|loki|kubernetes)$")
    down: bool


@router.get("/state")
def state() -> Any:
    return _forward("GET", "/sim/state")


@router.post("/inject")
def inject(body: InjectIn) -> Any:
    return _forward("POST", "/sim/inject", {"scenario_id": body.scenario_id, "notify": True})


@router.post("/clear")
def clear() -> Any:
    return _forward("POST", "/sim/clear")


@router.post("/outage")
def outage(body: OutageIn) -> Any:
    return _forward("POST", "/sim/outage", body.model_dump())
