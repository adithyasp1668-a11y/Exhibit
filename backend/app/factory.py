"""Builds the API and the services it owns.

Pass a store, orchestrator or copilot to replace the default one, as the offline
demo and the tests do. Routes reach them through api/deps.py.
"""

from __future__ import annotations

import asyncio
import os
import threading
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from . import action_api, case_api, investigations, observations, records, sessions, watch
from .action_gate import simulator_url
from .api import api_router
from .api.errors import case_error, http_error, store_unavailable, validation_error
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
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        stopped = threading.Event()
        # A thread, because the readings and the database calls would block the event loop.
        def tick():
            app.state.cases.watch_recoveries()
            action_api.reconcile_pending(app.state.store)

        watcher = threading.Thread(target=watch.run, args=(tick, stopped), name="recovery-watch", daemon=True)
        watcher.start()
        # Its own thread, because one investigation can take 45 seconds.
        refusals = threading.Thread(target=watch.run, args=(lambda: investigations.start_refused(app.state.store), stopped),
                                    name="refused-orders", daemon=True)
        refusals.start()
        yield
        stopped.set()
        await asyncio.to_thread(watcher.join, 10)

    app = FastAPI(
        title="Exhibit API",
        description="Evidence-backed AI incident investigation for cloud-native systems.",
        version="1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000"), "http://127.0.0.1:3000"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-CSRF-Token"],
        expose_headers=["X-Total-Count"],
    )
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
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

    app.state.sessions = sessions.Sessions()
    app.include_router(sessions.router)
    protected = [Depends(sessions.authorize)]
    records.backfill(store)
    investigations.recover(store)
    app.include_router(observations.router, dependencies=protected)
    app.include_router(action_api.router, dependencies=protected)
    app.include_router(case_api.router, dependencies=protected)
    app.include_router(investigations.router, dependencies=protected)
    app.include_router(api_router, dependencies=protected)
    from . import shipping, order_dna
    from .purchases import router as purchases
    app.include_router(purchases, dependencies=protected)
    app.include_router(shipping.router, prefix="/api/v1", dependencies=protected)
    app.include_router(order_dna.router, prefix="/api/v1", dependencies=protected)
    if simulator_url():
        app.include_router(lab_router(cases), dependencies=protected)
    return app
