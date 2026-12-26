"""Builds the API and the services it owns.

Pass a store, orchestrator or copilot to replace the default one, as the offline
demo and the tests do. Routes reach them through api/deps.py.
"""

from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .action_gate import simulator_url
from .api import api_router
from .api.errors import case_error, store_unavailable
from .cases import CaseError, CaseService
from .lab import lab_router
from .orchestrator import InvestigationOrchestrator
from .services.copilot import Copilot
from .store import CaseStore, StoreUnavailable


def create_app(
    store: Optional[CaseStore] = None,
    orchestrator: Optional[InvestigationOrchestrator] = None,
    copilot: Optional[Copilot] = None,
) -> FastAPI:
    app = FastAPI(
        title="Exhibit API",
        description="Evidence-backed AI incident investigation for cloud-native systems.",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000"), "http://127.0.0.1:3000"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Total-Count"],
    )
    app.add_exception_handler(CaseError, case_error)
    app.add_exception_handler(StoreUnavailable, store_unavailable)

    store = store or CaseStore()
    cases = CaseService(store)
    cases.recover_interrupted()
    cases.close_interrupted_transactions()
    app.state.store = store
    app.state.cases = cases
    app.state.orchestrator = orchestrator or InvestigationOrchestrator(store)
    app.state.copilot = copilot or Copilot(store)

    app.include_router(api_router)
    if simulator_url():
        app.include_router(lab_router(cases))
    return app
