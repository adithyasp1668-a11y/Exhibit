"""HTTP routes, one module per resource. Routes translate requests; the rules live in cases.py and services/."""

from __future__ import annotations

from fastapi import APIRouter

from . import actions, alerts, evaluation, fixes, incidents, system, transactions

api_router = APIRouter()
for module in (system, alerts, incidents, fixes, actions, transactions, evaluation):
    api_router.include_router(module.router)
