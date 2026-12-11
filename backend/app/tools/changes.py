from __future__ import annotations

import os
from typing import Any, Dict, List

from .redact import redact_text


def get_recent_changes(
    namespace: str,
    start: str,
    end: str,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Inspect Deployment ReplicaSets in a namespace to surface recent rollout/env diffs."""
    ns = namespace or os.getenv("K8S_NAMESPACE", "default")
    try:
        from kubernetes import client, config

        try:
            config.load_incluster_config()
        except Exception:
            config.load_kube_config()

        apps = client.AppsV1Api()
        deployments = apps.list_namespaced_deployment(namespace=ns)
        replicasets = apps.list_namespaced_replica_set(namespace=ns)
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "kubernetes-rollouts",
            "detail": f"Kubernetes AppsV1Api unreachable: {exc}",
        }

    diffs: List[Dict[str, str]] = []
    changed_service = ns
    latest_rev = 0
    latest_ts = "unknown"

    for dep in deployments.items:
        dep_name = dep.metadata.name
        owned = [
            rs
            for rs in replicasets.items
            if any(ref.name == dep_name for ref in (rs.metadata.owner_references or []))
        ]
        owned.sort(
            key=lambda r: int((r.metadata.annotations or {}).get("deployment.kubernetes.io/revision", "0")),
            reverse=True,
        )
        if len(owned) >= 2:
            cur, prev = owned[0], owned[1]
            cur_env = {
                e.name: redact_text(str(e.value or ""))
                for c in (cur.spec.template.spec.containers or [])
                for e in (c.env or [])
            }
            prev_env = {
                e.name: redact_text(str(e.value or ""))
                for c in (prev.spec.template.spec.containers or [])
                for e in (c.env or [])
            }
            for k in sorted(set(cur_env) | set(prev_env)):
                if cur_env.get(k) != prev_env.get(k):
                    changed_service = dep_name
                    latest_rev = int((cur.metadata.annotations or {}).get("deployment.kubernetes.io/revision", "0"))
                    latest_ts = cur.metadata.creation_timestamp.isoformat() if cur.metadata.creation_timestamp else "unknown"
                    diffs.append(
                        {
                            "key": f"{dep_name}:{k}",
                            "before": prev_env.get(k, "<unset>"),
                            "after": cur_env.get(k, "<unset>"),
                        }
                    )

    if not diffs:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No recent env/config rollout changes detected across deployments in {ns}.",
        }

    exhibit = {
        "id": exhibit_id,
        "type": "change",
        "title": f"{changed_service} Deployment Revision #{latest_rev} Diff",
        "service": changed_service,
        "revision": latest_rev,
        "timestamp": latest_ts,
        "actor": "kubernetes-deployment",
        "diff": diffs,
    }
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": f"Detected {len(diffs)} env/config diff(s) in {changed_service} revision #{latest_rev}.",
    }
