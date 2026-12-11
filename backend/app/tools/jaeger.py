from __future__ import annotations

import os
from typing import Any, Dict, List

import httpx

from .redact import redact_text
from .validate import invalid_service


def get_traces(
    service: str,
    start: str,
    end: str,
    limit: int,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Query Jaeger for slowest/failing traces for a service."""
    refused = invalid_service(service, exhibit_id)
    if refused:
        return refused
    jaeger_url = os.getenv("JAEGER_URL", "http://localhost:16686").rstrip("/")
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{jaeger_url}/api/traces",
                params={"service": service, "limit": min(max(limit, 1), 20)},
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "jaeger",
            "detail": f"Jaeger unreachable at {jaeger_url}: {exc}",
        }

    traces = payload.get("data", [])
    if not traces:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No traces found for {service} in Jaeger.",
        }

    # Pick slowest trace
    def _trace_duration(tr: Dict[str, Any]) -> int:
        spans = tr.get("spans", [])
        if not spans:
            return 0
        min_start = min(s.get("startTime", 0) for s in spans)
        max_end = max(s.get("startTime", 0) + s.get("duration", 0) for s in spans)
        return max_end - min_start

    slowest = max(traces, key=_trace_duration)
    processes = slowest.get("processes", {})
    raw_spans = slowest.get("spans", [])
    if not raw_spans:
        return {"status": "ok", "exhibit_id": None, "summary": "Trace had no spans."}

    t0 = min(s.get("startTime", 0) for s in raw_spans)
    total_us = max(1, _trace_duration(slowest))
    total_ms = round(total_us / 1000.0, 1)

    spans_out: List[Dict[str, Any]] = []
    for sp in sorted(raw_spans, key=lambda s: s.get("startTime", 0))[:15]:
        proc = processes.get(sp.get("processID", ""), {})
        svc = proc.get("serviceName", service)
        dur_ms = round(sp.get("duration", 0) / 1000.0, 1)
        start_ms = round((sp.get("startTime", 0) - t0) / 1000.0, 1)
        has_err = any(
            t.get("key") == "error" and str(t.get("value")).lower() == "true"
            for t in sp.get("tags", [])
        )
        status = "error" if has_err else ("slow" if dur_ms > total_ms * 0.4 else "ok")
        spans_out.append(
            {
                "span_id": sp.get("spanID", ""),
                "service": svc,
                "operation": redact_text(sp.get("operationName", "unknown")),
                "start_ms": start_ms,
                "duration_ms": dur_ms,
                "status": status,
            }
        )

    exhibit = {
        "id": exhibit_id,
        "type": "trace",
        "title": f"{service} — Critical Path Waterfall",
        "trace_id": slowest.get("traceID", ""),
        "total_duration_ms": total_ms,
        "spans": spans_out,
    }
    slowest_child = max(spans_out, key=lambda s: s["duration_ms"])
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": (
            f"Slowest trace {exhibit['trace_id'][:12]} took {total_ms}ms; "
            f"longest span was {slowest_child['service']} ({slowest_child['operation']}) at {slowest_child['duration_ms']}ms."
        ),
    }


def get_service_graph() -> Dict[str, Any]:
    """Query Jaeger dependencies endpoint for caller -> callee edges."""
    jaeger_url = os.getenv("JAEGER_URL", "http://localhost:16686").rstrip("/")
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{jaeger_url}/api/dependencies")
            resp.raise_for_status()
            deps = resp.json().get("data", [])
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "jaeger",
            "detail": f"Jaeger dependencies unreachable at {jaeger_url}: {exc}",
        }

    edges = [
        f"{d.get('parent')} -> {d.get('child')} (calls={d.get('callCount', 0)})"
        for d in deps[:30]
    ]
    return {
        "status": "ok",
        "edges": edges,
        "summary": f"Service graph has {len(edges)} caller->callee edges: " + "; ".join(edges[:8]),
    }
