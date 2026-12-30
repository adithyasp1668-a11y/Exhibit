"""What a route may ask for. Each app instance owns its services on `app.state` (see factory.py)."""

from __future__ import annotations

from fastapi import Request

from ..cases import CaseService
from ..orchestrator import InvestigationOrchestrator
from ..services.copilot import Copilot
from ..store import CaseStore


def get_store(request: Request) -> CaseStore:
    return request.app.state.store


def get_cases(request: Request) -> CaseService:
    return request.app.state.cases


def get_orchestrator(request: Request) -> InvestigationOrchestrator:
    return request.app.state.orchestrator


def get_copilot(request: Request) -> Copilot:
    return request.app.state.copilot
