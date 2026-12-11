from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx
from .validate import invalid_service


def _prom_query_for(service: str, metric: str) -> tuple[str, str]:
    m = metric.lower()
    if "error" in m or "5xx" in m:
        return (
            f'sum(rate(http_requests_total{{app="{service}",status=~"5.."}}[1m])) / '
            f'clamp_min(sum(rate(http_requests_total{{app="{service}"}}[1m])), 1e-6) * 100',
            "%",
        )
    if "mem" in m:
        return (
            f'sum(container_memory_working_set_bytes{{pod=~"{service}.*"}}) / 1048576',
            "MB",
        )
    if "cpu" in m:
        return (
            f'sum(rate(container_cpu_usage_seconds_total{{pod=~"{service}.*"}}[1m]))',
            "cores",
        )
    return (
        f'histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{{app="{service}"}}[1m])) by (le)) * 1000',
        "ms",
    )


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
    prom_url = os.getenv("PROMETHEUS_URL", "http://localhost:9090").rstrip("/")
    promql, unit = _prom_query_for(service, metric)

    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{prom_url}/api/v1/query_range",
                params={"query": promql, "start": start, "end": end, "step": "30s"},
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "prometheus",
            "detail": f"Prometheus unreachable at {prom_url}: {exc}",
        }

    results = payload.get("data", {}).get("result", [])
    if not results:
        return {
            "status": "ok",
            "summary": f"No Prometheus samples found for {service} ({metric}) in [{start}, {end}].",
            "exhibit_id": None,
        }

    raw_values = results[0].get("values", [])
    series: List[Dict[str, Any]] = []
    nums: List[float] = []
    for ts, val_str in raw_values[-24:]:
        try:
            v = round(float(val_str), 2)
        except ValueError:
            continue
        t_label = datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%H:%M")
        nums.append(v)
        series.append({"time": t_label, "value": v, "anomaly": False})

    if not nums:
        return {
            "status": "ok",
            "summary": f"Prometheus returned empty numeric series for {service}.",
            "exhibit_id": None,
        }

    mid = max(1, len(nums) // 2)
    baseline_val = round(sum(nums[:mid]) / len(nums[:mid]), 2)
    peak_val = max(nums)
    for point in series:
        if baseline_val > 0 and point["value"] > baseline_val * 2.0:
            point["anomaly"] = True
        elif baseline_val == 0 and point["value"] > 0:
            point["anomaly"] = True

    exhibit = {
        "id": exhibit_id,
        "type": "metric",
        "title": f"{service} {metric}",
        "service": service,
        "unit": unit,
        "baseline": f"{baseline_val}{unit}",
        "anomaly_peak": f"{peak_val}{unit}",
        "threshold": round(baseline_val * 2.0, 2) if baseline_val > 0 else peak_val,
        "series": series,
    }
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": (
            f"{service} {metric}: baseline={baseline_val}{unit}, "
            f"peak={peak_val}{unit} across {len(series)} samples."
        ),
    }
