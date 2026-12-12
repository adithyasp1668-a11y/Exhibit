from __future__ import annotations

import os
from datetime import timedelta
from typing import Any, Dict, List

from .kube import REQUEST_TIMEOUT, kube_client
from .redact import redact_text
from .window import clock, in_window, parse_time

REVISION = "deployment.kubernetes.io/revision"
# A change can take a while to bite, so look a little further back than the other tools.
EXTRA_LOOKBACK = timedelta(minutes=30)


def _revision(rs: Any) -> int:
    return int((rs.metadata.annotations or {}).get(REVISION, "0"))


def _settings(rs: Any) -> Dict[str, str]:
    """The parts of a pod template that commonly break a service: env, image and memory limit."""
    out: Dict[str, str] = {}
    for c in rs.spec.template.spec.containers or []:
        out["image"] = c.image or ""
        limits = (c.resources.limits if c.resources else None) or {}
        if "memory" in limits:
            out["resources.limits.memory"] = str(limits["memory"])
        for e in c.env or []:
            # Redact "NAME=value" together, so a value is hidden when its name says it is a secret.
            redacted = redact_text(f"{e.name}={e.value or ''}")
            out[e.name] = redacted.partition("=")[2] if e.value else ("<from reference>" if e.value_from else "")
    return out


def get_recent_changes(
    namespace: str,
    start: str,
    end: str,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Diff each Deployment's newest rollouts to surface recent env, image and limit changes."""
    ns = namespace or os.getenv("K8S_NAMESPACE", "default")
    try:
        apps = kube_client().AppsV1Api()
        deployments = apps.list_namespaced_deployment(namespace=ns, _request_timeout=REQUEST_TIMEOUT)
        replicasets = apps.list_namespaced_replica_set(namespace=ns, _request_timeout=REQUEST_TIMEOUT)
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "kubernetes-rollouts",
            "detail": f"Kubernetes AppsV1Api unreachable: {str(exc)[:300]}",
        }

    lo = parse_time(start)
    lookback = (lo - EXTRA_LOOKBACK).isoformat() if lo else start
    rollouts: List[Dict[str, Any]] = []
    for dep in deployments.items:
        owned = sorted(
            (rs for rs in replicasets.items if any(ref.name == dep.metadata.name for ref in (rs.metadata.owner_references or []))),
            key=_revision,
        )
        for prev, cur in zip(owned, owned[1:]):
            when = cur.metadata.creation_timestamp
            if not in_window(when, lookback, end):
                continue
            before, after = _settings(prev), _settings(cur)
            diff = [
                {"key": f"{dep.metadata.name}:{k}", "before": before.get(k, "<unset>"), "after": after.get(k, "<unset>")}
                for k in sorted(set(before) | set(after))
                if before.get(k) != after.get(k)
            ]
            if diff:
                rollouts.append({"service": dep.metadata.name, "revision": _revision(cur), "when": when, "diff": diff})

    if not rollouts:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No env, image or memory-limit rollouts in {ns} in this window or the 30 minutes before it.",
        }

    rollouts.sort(key=lambda r: r["when"], reverse=True)
    latest = rollouts[0]
    many = len(rollouts) > 1
    exhibit = {
        "id": exhibit_id,
        "type": "change",
        "title": f"{len(rollouts)} recent rollouts in {ns}" if many else f"{latest['service']} revision {latest['revision']} diff",
        "service": ", ".join(dict.fromkeys(r["service"] for r in rollouts)),
        "revision": latest["revision"],
        "timestamp": clock(latest["when"]),
        "actor": "kubernetes deployment",
        "diff": [
            {**d, "key": f"{clock(r['when'])} {d['key']} (revision {r['revision']})" if many else d["key"]}
            for r in rollouts
            for d in r["diff"]
        ][:20],
    }
    parts = [
        f"{clock(r['when'])} UTC {r['service']} revision {r['revision']}: "
        + ", ".join(f"{d['key'].split(':', 1)[1]} {d['before']!r} -> {d['after']!r}" for d in r["diff"][:5])
        for r in rollouts[:6]
    ]
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": f"{len(rollouts)} recent rollouts, newest first. " + " | ".join(parts),
    }
