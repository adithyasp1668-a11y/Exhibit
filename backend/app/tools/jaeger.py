from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Tuple

import httpx

from .redact import redact_text
from .validate import invalid_service
from .window import parse_time

MAX_SPANS = 15


def _tag(span: Dict[str, Any], key: str) -> Any:
    return next((t.get("value") for t in span.get("tags", []) if t.get("key") == key), None)


def _is_error(span: Dict[str, Any]) -> bool:
    return str(_tag(span, "error")).lower() == "true"


def _bounds(trace: Dict[str, Any]) -> Tuple[int, int]:
    spans = trace.get("spans", [])
    if not spans:
        return 0, 0
    return min(s.get("startTime", 0) for s in spans), max(s.get("startTime", 0) + s.get("duration", 0) for s in spans)


def _duration(trace: Dict[str, Any]) -> int:
    lo, hi = _bounds(trace)
    return hi - lo


def _self_times(spans: List[Dict[str, Any]]) -> Dict[str, int]:
    """Time each span spent on its own work, not waiting for a child. This is what locates the slow service."""
    waiting: Dict[str, int] = {}
    for sp in spans:
        for ref in sp.get("references", []):
            if ref.get("refType") == "CHILD_OF":
                waiting[ref.get("spanID", "")] = waiting.get(ref.get("spanID", ""), 0) + sp.get("duration", 0)
    return {sp.get("spanID", ""): max(0, sp.get("duration", 0) - waiting.get(sp.get("spanID", ""), 0)) for sp in spans}


def get_traces(
    service: str,
    start: str,
    end: str,
    limit: int,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Query Jaeger for the failing or slowest trace of a service inside the window."""
    refused = invalid_service(service, exhibit_id)
    if refused:
        return refused
    jaeger_url = os.getenv("JAEGER_URL", "http://localhost:16686").rstrip("/")
    params: Dict[str, Any] = {"service": service, "limit": min(max(int(limit), 1), 20)}
    lo, hi = parse_time(start), parse_time(end)
    if lo and hi:  # Jaeger wants epoch microseconds
        params.update(start=int(lo.timestamp() * 1e6), end=int(hi.timestamp() * 1e6))
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{jaeger_url}/api/traces", params=params)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "jaeger",
            "detail": f"Jaeger unreachable at {jaeger_url}: {exc}",
        }

    traces = [t for t in payload.get("data") or [] if t.get("spans")]
    if not traces:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No traces found for {service} in Jaeger in this window.",
        }

    failing = [t for t in traces if any(_is_error(s) for s in t["spans"])]
    # Show a failing trace when failures are common, otherwise the slowest one.
    chosen = max(failing if len(failing) * 4 >= len(traces) else traces, key=_duration)
    processes = chosen.get("processes", {})
    raw_spans = sorted(chosen["spans"], key=lambda s: s.get("startTime", 0))
    self_times = _self_times(raw_spans)
    t0 = _bounds(chosen)[0]
    total_ms = round(max(1, _duration(chosen)) / 1000.0, 1)

    spans_out: List[Dict[str, Any]] = []
    for sp in raw_spans:
        own_ms = round(self_times.get(sp.get("spanID", ""), 0) / 1000.0, 1)
        dominant = own_ms > total_ms * 0.4
        error = redact_text(str(_tag(sp, "otel.status_description") or ""))[:200] if _is_error(sp) else ""
        out = {
            "span_id": sp.get("spanID", ""),
            "service": processes.get(sp.get("processID", ""), {}).get("serviceName", service),
            "operation": redact_text(sp.get("operationName", "unknown")),
            "start_ms": round((sp.get("startTime", 0) - t0) / 1000.0, 1),
            "duration_ms": round(sp.get("duration", 0) / 1000.0, 1),
            "self_ms": own_ms,
            "status": "error" if _is_error(sp) else ("slow" if dominant else "ok"),
        }
        refusal = _tag(sp, "practice.rejection") if service == "customworks-header-lab" and os.getenv("EXHIBIT_SIMULATOR_URL") else None
        if refusal:
            out["note"] = redact_text(str(refusal))[:180]
            out["status"] = "error"
        elif error:
            out["note"] = error
        elif dominant:
            out["note"] = f"{own_ms}ms spent in this service itself"
        spans_out.append(out)

    shown = spans_out
    if len(spans_out) > MAX_SPANS:  # keep the spans that explain the trace, in time order
        keep = sorted(spans_out, key=lambda s: (s["status"] == "error", s["self_ms"]), reverse=True)[:MAX_SPANS]
        shown = [s for s in spans_out if s in keep]

    exhibit = {
        "id": exhibit_id,
        "type": "trace",
        "title": f"{service}: {'failing' if chosen in failing else 'slowest'} trace in the window",
        "service": service,
        "trace_id": chosen.get("traceID", ""),
        "total_duration_ms": total_ms,
        "spans": shown,
    }
    slowest = sorted(spans_out, key=lambda s: s["self_ms"], reverse=True)[:3]
    errors = [s for s in spans_out if s["status"] == "error"]
    summary = (
        f"{len(traces)} traces sampled, {len(failing)} failing. Trace {exhibit['trace_id'][:12]} took {total_ms}ms. "
        "Most self time: " + "; ".join(f"{s['service']} {s['operation']} {s['self_ms']}ms" for s in slowest) + "."
    )
    if errors:
        deepest = errors[-1]
        summary += f" Deepest error: {deepest['service']} calling {deepest['operation']}: {deepest.get('note', 'error')}."
    return {"status": "ok", "exhibit_id": exhibit_id, "exhibit": exhibit, "summary": summary, "edges": _trace_edges(chosen)}


def _trace_edges(trace: Dict[str, Any]) -> List[Dict[str, str]]:
    """Only explicit parent references within this trace imply a call."""
    processes = trace.get("processes", {})
    spans = trace.get("spans", [])
    services = {
        span["spanID"]: processes.get(span.get("processID"), {}).get("serviceName")
        for span in spans if span.get("spanID")
    }
    pairs = set()
    for span in spans:
        child = services.get(span.get("spanID"))
        for ref in span.get("references", []):
            if ref.get("refType") != "CHILD_OF" or ref.get("traceID", trace.get("traceID")) != trace.get("traceID"):
                continue
            parent = services.get(ref.get("spanID"))
            if parent and child and parent != child:
                pairs.add((parent, child))
    return [{"caller": a, "callee": b} for a, b in sorted(pairs)[:40]]


def get_service_graph() -> Dict[str, Any]:
    """Query Jaeger dependencies endpoint for caller -> callee edges."""
    jaeger_url = os.getenv("JAEGER_URL", "http://localhost:16686").rstrip("/")
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{jaeger_url}/api/dependencies",
                params={"endTs": int(time.time() * 1000), "lookback": 24 * 3600 * 1000},
            )
            resp.raise_for_status()
            deps = resp.json().get("data") or []
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "jaeger",
            "detail": f"Jaeger dependencies unreachable at {jaeger_url}: {exc}",
        }

    edges = []
    for dep in deps:
        caller, callee = dep.get("parent"), dep.get("child")
        if not all(isinstance(name, str) and name.strip() for name in (caller, callee)) or caller == callee:
            continue
        edge = {"caller": caller, "callee": callee}
        if edge not in edges:
            edges.append(edge)
        if len(edges) == 40:
            break
    return {
        "status": "ok",
        "edges": edges,
        "summary": f"Service graph, {len(edges)} caller -> callee edges: " +
                   "; ".join(f"{e['caller']} -> {e['callee']}" for e in edges),
    }
