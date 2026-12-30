"""HTTP routes, one module per resource. Routes translate requests; the rules live in cases.py and services/."""

from __future__ import annotations

from fastapi import APIRouter

from . import actions, alerts, autopilot, code_fixes, evaluation, fixes, incidents, links, system, transactions

api_router = APIRouter()
for module in (system, alerts, incidents, links, fixes, code_fixes, actions, transactions, evaluation, autopilot):
    api_router.include_router(module.router)
