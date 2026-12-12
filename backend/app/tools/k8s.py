from __future__ import annotations

import os
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .kube import REQUEST_TIMEOUT, kube_client
from .redact import redact_text
from .window import clock, in_window

MAX_EVENTS = 20


def _container_terminations(pods: List[Any]) -> List[Tuple[Optional[datetime], Dict[str, Any]]]:
    """Why containers last died. Kubernetes keeps OOMKilled in pod status, not in namespace events."""
    out = []
    for pod in pods:
        for cs in (pod.status.container_statuses if pod.status else None) or []:
            term = cs.last_state.terminated if cs.last_state else None
            if not term or term.reason == "Completed":
                continue
            out.append(
                (
                    term.finished_at,
                    {
                        "type": "Warning",
                        "reason": term.reason or "Terminated",
                        "object": f"pod/{pod.metadata.name}",
                        "message": (
                            f"Container {cs.name} last terminated: {term.reason or 'unknown reason'}, "
                            f"exit code {term.exit_code}, {cs.restart_count} restarts"
                        ),
                    },
                )
            )
    return out


def get_k8s_events(
    namespace: str,
    start: str,
    end: str,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Read-only query for Kubernetes events and container terminations (restarts, OOMKills, probe failures)."""
    ns = namespace or os.getenv("K8S_NAMESPACE", "default")
    try:
        v1 = kube_client().CoreV1Api()
        ev_list = v1.list_namespaced_event(namespace=ns, _request_timeout=REQUEST_TIMEOUT)
        pods = v1.list_namespaced_pod(namespace=ns, _request_timeout=REQUEST_TIMEOUT)
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "kubernetes-events",
            "detail": f"Kubernetes API unreachable: {str(exc)[:300]}",
        }

    found = _container_terminations(pods.items)
    for ev in ev_list.items:
        obj = ev.involved_object
        count = f" (x{ev.count})" if (ev.count or 1) > 1 else ""
        found.append(
            (
                ev.last_timestamp or ev.event_time,
                {
                    "type": ev.type or "Normal",
                    "reason": ev.reason or "Unknown",
                    "object": f"{obj.kind.lower()}/{obj.name}" if obj and obj.kind else "unknown",
                    "message": redact_text((ev.message or "")[:300]) + count,
                },
            )
        )

    found = [(ts, e) for ts, e in found if in_window(ts, start, end)]
    # Warnings first so a busy namespace cannot push them out, then newest first.
    found.sort(key=lambda p: (p[1]["type"] == "Warning", p[0]), reverse=True)
    events = [{"time": clock(ts), **e} for ts, e in found[:MAX_EVENTS]]

    if not events:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No Kubernetes events in namespace {ns} in this window.",
        }

    exhibit = {
        "id": exhibit_id,
        "type": "event",
        "title": f"Kubernetes events in namespace {ns}",
        "namespace": ns,
        "events": events,
    }
    warnings = [e for e in events if e["type"] == "Warning"]
    by_reason = Counter(f"{e['reason']}" for e in events if e["type"] != "Warning")
    parts = [f"{e['time']} {e['reason']} {e['object']}: {e['message'][:180]}" for e in warnings[:8]]
    summary = f"{len(events)} events in {ns}, {len(warnings)} warnings. " + " | ".join(parts)
    if by_reason:
        summary += " Normal events: " + ", ".join(f"{k} x{v}" for k, v in by_reason.most_common(6)) + "."
    return {"status": "ok", "exhibit_id": exhibit_id, "exhibit": exhibit, "summary": summary}
