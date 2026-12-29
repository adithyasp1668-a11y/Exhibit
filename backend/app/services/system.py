"""What this backend is connected to, and fresh health samples for one service."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from ..action_gate import simulator_url
from ..auth import load_reviewers
from ..cases import Invalid
from ..gemini_client import available_providers, provider_models, selected_provider
from ..schemas import is_valid_service_name
from ..tools import prometheus
from ..tools.source import repositories

WINDOW = timedelta(minutes=5)
STALE_AFTER = timedelta(seconds=90)


def get_config() -> Dict[str, Any]:
    """What this backend is connected to. No secrets."""
    return {
        "data_source": "simulated" if simulator_url() else "cluster",
        "models": provider_models()[selected_provider()],
        "ai_provider": selected_provider(),
        "ai_providers": available_providers(),
        "reviewers_configured": bool(load_reviewers()),
        "repositories": repositories(),
    }


def service_health(service: str) -> Dict[str, Any]:
    """The latest sample of every metric. A missing or old sample is reported as such, never as healthy."""
    if not is_valid_service_name(service):
        raise Invalid("Invalid service")
    now = datetime.now(timezone.utc)
    start = (now - WINDOW).isoformat()

    def sample(metric: str) -> Dict[str, Any]:
        try:
            result = prometheus.get_metrics(service, metric, start, now.isoformat(), "snapshot")
            data = result.get("exhibit")
            if not data:
                return {"status": "empty" if result["status"] == "ok" else "unavailable"}
            if datetime.fromisoformat(data["sampled_at"]) < now - STALE_AFTER:
                return {"status": "stale"}
            return {"status": "ok", "value": data["series"][-1]["value"], "unit": data["unit"]}
        except (ValueError, TypeError, KeyError, IndexError):
            return {"status": "unavailable"}

    with ThreadPoolExecutor(max_workers=3) as pool:
        metrics = dict(zip(prometheus.METRICS, pool.map(sample, prometheus.METRICS)))
    return {
        "service": service,
        "time": now.isoformat(),
        "metrics": metrics,
        "source": "Simulator" if simulator_url() else "Prometheus",
    }
