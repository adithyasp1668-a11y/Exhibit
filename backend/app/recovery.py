"""Read-only post-action observations for the local simulator."""
import math
import re
from datetime import datetime, timezone
from typing import NamedTuple

import httpx

from .schemas import RecoveryCheck, is_valid_service_name
from .tools.prometheus import METRICS


class AlertLimit(NamedTuple):
    metric: str  # one of METRICS
    unit: str
    value: float


def alert_limit(incident):
    """The limit that an error rate or p95 latency alert must stay below. Raises ValueError for other alerts."""
    match = re.fullmatch(r">\s*(\d+(?:\.\d+)?)\s*(ms|%)(?:\s+for\s+\d+[smh])?", incident.threshold.strip())
    spec = {"error_rate_pct": ("error_rate", "%"), "error_rate": ("error_rate", "%"),
            "http_request_duration_p95_ms": ("p95_latency", "ms"), "p95_latency": ("p95_latency", "ms")}.get(incident.metric)
    if not match or not spec or match[2] != spec[1] or not is_valid_service_name(incident.service):
        raise ValueError("This check requires a simulated error percentage or p95 latency alert with a numeric upper limit.")
    limit = float(match[1])
    if not math.isfinite(limit) or limit <= 0 or (spec[1] == "%" and limit > 100):
        raise ValueError("Invalid alert limit.")
    return AlertLimit(*spec, limit)


def observe(base, incident, executed_at, now):
    end = int(now.timestamp())
    start = end - 10
    if start <= executed_at.timestamp():
        raise ValueError("Wait 12 seconds after execution for three fresh samples.")
    metric, unit, limit = alert_limit(incident)

    def read(metric):
        response = httpx.get(base + "/api/v1/query_range", params={
            "query": METRICS[metric].query.format(s=incident.service), "start": start, "end": end, "step": "5s"
        }, timeout=3)
        response.raise_for_status()
        body = response.json()
        series = body["data"]["result"]
        if body["status"] != "success" or len(series) != 1:
            raise ValueError
        rows = series[0]["values"]
        if [float(t) for t, _ in rows] != [start, start + 5, end]:
            raise ValueError
        values = [float(v) for _, v in rows]
        if any(not math.isfinite(v) or v < 0 for v in values):
            raise ValueError
        return values

    try:
        traffic = read("request_rate")
        values = read(metric)
        if min(traffic) <= 0 or (unit == "%" and max(values) > 100):
            raise ValueError
    except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError, OverflowError):
        raise ValueError("Recovery unverified. Fresh metrics and positive traffic are required.") from None
    return RecoveryCheck(service=incident.service, metric=metric, unit=unit, limit=limit,
                         checked_at=datetime.fromtimestamp(end, timezone.utc).isoformat(),
                         values=values, request_rates=traffic, below_limit=max(values) < limit)
