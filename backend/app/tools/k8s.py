from __future__ import annotations

import os
from typing import Any, Dict, List

from .redact import redact_text


def get_k8s_events(
    namespace: str,
    start: str,
    end: str,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Read-only query for Kubernetes events (restarts, OOMKills, probe failures)."""
    ns = namespace or os.getenv("K8S_NAMESPACE", "default")
    try:
        from kubernetes import client, config

        try:
            config.load_incluster_config()
        except Exception:
            config.load_kube_config()

        v1 = client.CoreV1Api()
        ev_list = v1.list_namespaced_event(namespace=ns)
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "kubernetes-events",
            "detail": f"Kubernetes API unreachable: {exc}",
        }

    events_out: List[Dict[str, Any]] = []
    for ev in sorted(
        ev_list.items,
        key=lambda e: str(e.last_timestamp or e.event_time or ""),
        reverse=True,
    )[:20]:
        ts = ev.last_timestamp or ev.event_time
        events_out.append(
            {
                "time": ts.isoformat() if ts else "unknown",
                "type": ev.type or "Normal",
                "reason": ev.reason or "Unknown",
                "object": f"{ev.involved_object.kind.lower()}/{ev.involved_object.name}"
                if ev.involved_object
                else "unknown",
                "message": redact_text((ev.message or "")[:300]),
            }
        )

    if not events_out:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No Kubernetes events found in namespace {ns}.",
        }

    warnings = [e for e in events_out if e["type"] == "Warning"]
    exhibit = {
        "id": exhibit_id,
        "type": "event",
        "title": f"Kubernetes events in namespace {ns}",
        "namespace": ns,
        "events": events_out,
    }
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": (
            f"Found {len(events_out)} Kubernetes events in {ns} "
            f"({len(warnings)} Warning)."
        ),
    }
