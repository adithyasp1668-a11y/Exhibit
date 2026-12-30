from __future__ import annotations

import os
import math
from datetime import datetime, timezone
from statistics import median
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import httpx

from .validate import invalid_service


class MetricSpec(NamedTuple):
    query: str  # {s} is the service name
    unit: str
    ratio: float  # how far above baseline counts as anomalous
    floor: float  # ignore rises smaller than this


# Request metrics come from traces (OpenTelemetry Collector span metrics, see
# infra/monitoring/otel-values.yaml), because Online Boutique exports none itself.
_SPANS = 'service_name="{s}",span_kind="SPAN_KIND_SERVER"'
METRICS: Dict[str, MetricSpec] = {
    "p95_latency": MetricSpec(
        "histogram_quantile(0.95, sum(rate(traces_span_metrics_duration_milliseconds_bucket{{" + _SPANS + "}}[1m])) by (le))",
        "ms", 2.0, 50.0,
    ),
    "error_rate": MetricSpec(
        # spanmetrics creates the error series only after the first failure.
        # A zero denominator must stay NaN (no traffic), never a healthy zero.
        '(sum(rate(traces_span_metrics_calls_total{{' + _SPANS + ',status_code="STATUS_CODE_ERROR"}}[1m])) or vector(0)) / '
        "sum(rate(traces_span_metrics_calls_total{{" + _SPANS + "}}[1m])) * 100",
        "%", 2.0, 2.0,
    ),
    "request_rate": MetricSpec("sum(rate(traces_span_metrics_calls_total{{" + _SPANS + "}}[1m]))", " rps", 2.0, 5.0),
    "memory": MetricSpec('sum(container_memory_working_set_bytes{{pod=~"{s}-.*",container!=""}}) / 1048576', "MB", 1.5, 20.0),
    "cpu": MetricSpec('sum(rate(container_cpu_usage_seconds_total{{pod=~"{s}-.*",container!=""}}[1m]))', " cores", 2.0, 0.1),
    "restarts": MetricSpec('sum(kube_pod_container_status_restarts_total{{pod=~"{s}-.*"}})', " restarts", 1.0, 0.5),
}


NO_ANOMALY = "no anomaly"  # in the summary of a metric that stayed normal; proof_linker looks for it


def canonical_metric(metric: str) -> Optional[str]:
    """Map the names alerts and models use ("http_request_duration_p95_ms", "5xx") onto METRICS."""
    m = (metric or "").lower()
    if m in METRICS:
        return m
    for needles, name in (
        (("restart",), "restarts"),
        (("error", "5xx", "fail"), "error_rate"),
        (("mem",), "memory"),
        (("cpu",), "cpu"),
        (("p95", "p99", "p50", "latency", "duration"), "p95_latency"),
        (("rps", "request_rate", "requests", "traffic", "throughput"), "request_rate"),
    ):
        if any(n in m for n in needles):
            return name
    return None


class MetricsUnavailable(Exception):
    """Prometheus did not give a usable answer."""


def read_range(service: str, metric: str, start: str, end: str, step: str = "30s") -> List[Tuple[float, float]]:
    """(time, value) pairs of one of METRICS. A step without a value, such as an error rate without traffic, is left out."""
    prom_url = os.getenv("PROMETHEUS_URL", "http://localhost:9090").rstrip("/")
    query = METRICS[metric].query.format(s=service)
    if os.getenv("EXIBIT_LAB") == "1":
        query = (query.replace("traces_span_metrics_calls_total","exibit_requests_total")
                 .replace("traces_span_metrics_duration_milliseconds_bucket","exibit_request_duration_seconds_bucket")
                 .replace('service_name=', 'namespace="boutique",service=')
                 .replace('status_code="STATUS_CODE_ERROR"', 'outcome="ERROR"')
                 .replace('pod=~', 'namespace="boutique",pod=~'))
        if metric == "p95_latency":
            query = "(" + query + ") * 1000"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{prom_url}/api/v1/query_range",
                params={"query": query, "start": start, "end": end, "step": step},
            )
            resp.raise_for_status()
            results = resp.json().get("data", {}).get("result", [])
            points = [(float(ts), float(raw)) for ts, raw in (results[0].get("values", []) if results else [])]
    except Exception as exc:
        raise MetricsUnavailable(f"Prometheus unreachable at {prom_url}: {exc}") from exc
    return [(ts, value) for ts, value in points if math.isfinite(value)]


def get_metrics(
    service: str,
    metric: str,
    start: str,
    end: str,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Query Prometheus range API and return a compact summary + MET-n exhibit."""
    refused = invalid_service(service, exhibit_id)
    if refused:
        return refused
    name = canonical_metric(metric)
    if name is None:
        return {
            "status": "invalid_request",
            "summary": f"Unknown metric {str(metric)[:60]!r}. Use one of: {', '.join(METRICS)}.",
            "exhibit_id": None,
        }
    spec = METRICS[name]
    try:
        points = [(ts, round(value, 6 if name == "cpu" else 2)) for ts, value in read_range(service, name, start, end)]
    except MetricsUnavailable as exc:
        return {"status": "unavailable", "source": "prometheus", "detail": str(exc)}

    if not points:
        return {
            "status": "ok",
            "summary": f"No Prometheus samples found for {service} {name} between {start} and {end}.",
            "exhibit_id": None,
        }

    # The window opens well before the alert, so its first third is the normal level.
    values = [v for _, v in points]
    baseline = round(median(values[: max(1, len(values) // 3)]), 2)
    threshold = round(max(baseline * spec.ratio, baseline + spec.floor), 2)
    over = [v > threshold for v in values]
    peak = max(values)

    def at(ts: float, fmt: str = "%H:%M:%S") -> str:
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime(fmt)

    onset = next((points[i][0] for i in range(len(points)) if over[i] and all(over[i : i + 2])), None)

    exhibit = {
        "id": exhibit_id,
        "type": "metric",
        "title": f"{service} {name}",
        "service": service,
        "unit": spec.unit,
        "sampled_at": datetime.fromtimestamp(points[-1][0], timezone.utc).isoformat(),
        "baseline": f"{baseline}{spec.unit}",
        "anomaly_peak": f"{peak}{spec.unit}",
        "threshold": threshold,
        "series": [{"time": at(ts, "%H:%M"), "value": v, "anomaly": over[i]} for i, (ts, v) in enumerate(points)],
    }
    head = f"{service} {name}: baseline {baseline}{spec.unit}, "
    if onset is None:
        low = min(values[len(values) // 3 :] or values)
        tail = f"{NO_ANOMALY} (range {min(values)} to {peak}{spec.unit})"
        if name == "request_rate" and baseline > 0 and low < baseline * 0.5:
            tail = f"traffic DROPPED to {low}{spec.unit}, latest {values[-1]}{spec.unit}"
    else:
        tail = f"ANOMALY from {at(onset)} UTC, peak {peak}{spec.unit}, latest {values[-1]}{spec.unit}"
    return {"status": "ok", "exhibit_id": exhibit_id, "exhibit": exhibit, "summary": head + tail + "."}
