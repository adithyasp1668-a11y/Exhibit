"""Run inside the customer network. Only numeric service aggregates leave it."""

import logging
import math
import os
import re
import time
from datetime import datetime, timezone

import httpx


def services(raw: str) -> list[str]:
    names = [name.strip() for name in raw.split(",")]
    if not 1 <= len(names) <= 50 or len(set(names)) != len(names):
        raise ValueError("Configure 1–50 distinct services")
    if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", name) for name in names):
        raise ValueError("Invalid service name")
    return names


def query(client: httpx.Client, expression: str, sampled_at: str) -> float | None:
    response = client.get("/api/v1/query", params={"query": expression, "time": sampled_at})
    response.raise_for_status()
    result = response.json()
    if result["status"] != "success" or result.get("warnings"):
        raise ValueError("Incomplete Prometheus response")
    rows = result["data"]["result"]
    if not rows:
        return None
    if len(rows) != 1:
        raise ValueError("Expected one aggregate")
    value = float(rows[0]["value"][1])
    return value if math.isfinite(value) else None


def sample(client: httpx.Client, service: str, at: str) -> dict:
    labels = f'service_name="{service}",span_kind="SPAN_KIND_SERVER"'
    count = f"sum(rate(traces_span_metrics_calls_total{{{labels}}}[1m]))"
    errors = f'sum(rate(traces_span_metrics_calls_total{{{labels},status_code="STATUS_CODE_ERROR"}}[1m]))'
    latency = f"sum(rate(traces_span_metrics_duration_milliseconds_bucket{{{labels}}}[1m])) by (le)"
    result = dict(service=service, requests_per_second=None, error_percent=None, p95_ms=None)
    try:
        rate = query(client, count, at)
        result["requests_per_second"] = rate
        if rate and rate > 0:
            result["error_percent"] = query(client, f"({errors} or vector(0)) / {count} * 100", at)
            result["p95_ms"] = query(client, f"histogram_quantile(0.95, {latency})", at)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        result["unavailable"] = True
    return result


def send(prometheus: httpx.Client, exhibit: httpx.Client, names: list[str]) -> None:
    at = datetime.now(timezone.utc).isoformat()
    payload = {"sampled_at": at, "services": [sample(prometheus, name, at) for name in names]}
    deliver(exhibit, payload)


def deliver(exhibit: httpx.Client, payload: dict) -> None:
    response = exhibit.post("/api/v2/service-snapshots", json=payload)
    response.raise_for_status()
    receipt = response.json()
    if response.status_code != 202 or not isinstance(receipt, dict) or receipt.get("stored") is not True:
        raise ValueError("Exhibit did not accept the latest sample")


def main() -> None:
    names = services(os.environ["EXHIBIT_SERVICES"])
    destination = httpx.URL(os.environ["EXHIBIT_URL"])
    if (destination.scheme != "https" or not destination.host or destination.userinfo
            or destination.raw_path != b"/" or destination.fragment):
        raise SystemExit("EXHIBIT_URL must be an HTTPS origin without credentials")
    token = os.environ["EXHIBIT_V2_TOKEN"]
    if len(token) < 32:
        raise SystemExit("Invalid source credential")
    with httpx.Client(base_url=os.environ["PROMETHEUS_URL"], timeout=5, trust_env=False) as prometheus, \
            httpx.Client(base_url=destination, timeout=10, trust_env=False, headers={"Authorization": "Bearer " + token}) as exhibit:
        while True:
            started = time.monotonic()
            try:
                send(prometheus, exhibit, names)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if 400 <= status < 500 and status != 429:
                    raise SystemExit(f"Exhibit rejected the report (HTTP {status})") from None
                logging.warning("Exhibit returned HTTP %s", status)
            except (httpx.HTTPError, ValueError):
                logging.warning("Unable to deliver service metrics")
            time.sleep(max(5, 30 - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
