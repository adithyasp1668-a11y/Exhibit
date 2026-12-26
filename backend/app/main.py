"""Entry point: `uvicorn app.main:app`. Routes are in api/, wiring is in factory.py."""

from __future__ import annotations

from dotenv import load_dotenv

from .factory import create_app
from .services.system import get_config, service_health

__all__ = ["app", "cases", "get_config", "orchestrator", "service_health", "store"]

load_dotenv()

app = create_app()
store = app.state.store
cases = app.state.cases
orchestrator = app.state.orchestrator
